package com.liangtouwu.business.controller;

import com.liangtouwu.business.service.AuthService;
import com.liangtouwu.common.security.TokenDenylist;
import com.liangtouwu.common.security.VerifiedIdentity;
import com.liangtouwu.common.vo.ApiResponse;
import com.liangtouwu.domain.auth.ForceLogoutRequest;
import com.liangtouwu.domain.auth.JwtResponse;
import com.liangtouwu.domain.auth.LoginRequest;
import jakarta.validation.Valid;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * 认证接口
 * =====================================
 * 响应结构为 {@code ApiResponse<JwtResponse>}，与前端 SDK
 * ({@code backend/frontend-sdk/request-interceptor.ts}) 中
 * {@code response.data.data.token} 的取值路径一致。
 *
 * <p>白名单只包含 {@code /auth/login} 一条，<b>不是</b> {@code /auth/**}：
 * 登录接口自身不能要求先持有令牌，而 {@code /auth/me} 的作用恰恰是校验令牌，
 * 放开它就失去了意义。
 */
@RestController
@RequestMapping("/auth")
public class AuthController {

    private static final Logger log = LoggerFactory.getLogger(AuthController.class);

    private final AuthService authService;
    private final TokenDenylist tokenDenylist;

    public AuthController(AuthService authService, TokenDenylist tokenDenylist) {
        this.authService = authService;
        this.tokenDenylist = tokenDenylist;
    }

    /**
     * 账号口令登录，成功后签发 JWT。
     *
     * <p>失败时由 {@code GlobalExceptionHandler} 统一转换为 401，不在此处
     * 捕获，以免不同分支返回措辞各异的错误、重新引入用户名枚举的可能。
     */
    @PostMapping("/login")
    public ApiResponse<JwtResponse> login(@RequestBody @Valid LoginRequest request) {
        return ApiResponse.success(authService.login(request));
    }

    /**
     * 续期：用当前有效令牌换一枚有效期重新起算的令牌。
     *
     * <p>在此接口出现之前，令牌到期即被硬登出：一名技术员在猪舍连续作业两小时后
     * 会毫无预警地失去登录状态，且丢掉当前未提交的操作。
     *
     * <p><b>本接口不在白名单内</b>，这一点是必需的：它要求请求已经持有一枚有效、
     * 未吊销的令牌。若放开白名单，过期或已吊销的令牌就能换到新令牌，
     * 退出登录与吊销名单会同时失效。
     *
     * <p>续期受会话绝对上限约束，超过后返回 401，由前端引导重新登录。
     */
    @PostMapping("/refresh")
    public ApiResponse<JwtResponse> refresh() {
        Authentication authentication = SecurityContextHolder.getContext().getAuthentication();
        VerifiedIdentity identity =
                authentication != null
                        && authentication.getPrincipal() instanceof VerifiedIdentity current
                        ? current
                        : null;
        return ApiResponse.success(authService.renew(identity));
    }

    /**
     * 退出登录：吊销当前请求所持的令牌。
     *
     * <p>在此接口出现之前，"退出登录"只是前端删掉 localStorage 里的令牌。
     * 令牌本身在到期前（默认 7200 秒）始终有效，因此一枚在退出前已被复制走的
     * 令牌，退出登录对它没有任何影响。
     *
     * <h3>只吊销当前令牌，不接受调用方指定 jti</h3>
     * 刻意不提供 {@code POST /auth/logout {"jti": "..."}} 这样的形态：那会让任何
     * 已认证用户都能吊销他人的会话，把退出登录接口变成一个拒绝服务入口。
     * 要下线他人应当是一个受 ADMIN 保护的独立接口。
     *
     * <h3>幂等</h3>
     * 重复调用不报错。已经吊销过的令牌再吊销一次是无操作——但注意此时请求
     * 根本到不了这里：过滤器会先以 401 拒绝它。
     */
    @PostMapping("/logout")
    public ApiResponse<Map<String, Object>> logout() {
        Authentication authentication = SecurityContextHolder.getContext().getAuthentication();
        Map<String, Object> payload = new LinkedHashMap<>();

        if (authentication == null
                || !(authentication.getPrincipal() instanceof VerifiedIdentity identity)) {
            // 过滤链要求 /auth/logout 已认证，正常不会走到这里。
            payload.put("revoked", false);
            payload.put("detail", "当前请求没有可吊销的身份");
            return ApiResponse.success(payload);
        }

        String jti = identity.getTokenId();
        if (jti == null || jti.isBlank()) {
            // dev_insecure_headers 模式下的自述身份没有 jti；第三方签发的令牌
            // 也可能不带。如实告知"没有吊销任何东西"，不要返回一个让前端以为
            // 已经安全退出的成功响应。
            payload.put("revoked", false);
            payload.put("detail", identity.isVerified()
                    ? "令牌缺少 jti，无法吊销"
                    : "开发模式自述身份没有令牌，无需吊销");
            log.warn("[AUTH] 退出登录未能吊销任何令牌 user={} verified={}",
                    identity.getUserId(), identity.isVerified());
            return ApiResponse.success(payload);
        }

        Long expiresAt = identity.getExpiresAtEpochSeconds();
        tokenDenylist.revoke(jti, identity.getUserId(), identity.getTenantId(),
                TokenDenylist.REASON_LOGOUT,
                expiresAt == null ? null : Instant.ofEpochSecond(expiresAt));

        // 吊销写入成功后再清上下文。顺序反了的话，写入失败时上下文已经清空，
        // 而令牌仍然有效——一个"看起来退出了"的假象。
        SecurityContextHolder.clearContext();

        payload.put("revoked", true);
        payload.put("detail", "令牌已吊销，到期前不再被接受");
        return ApiResponse.success(payload);
    }

    /**
     * 强制下线一个账号：其当前全部会话立即失效，且无法通过续期延续。
     *
     * <p>与 {@link #logout()} 的差别不只是"下线谁"。退出登录吊销的是一枚具体
     * 令牌（按 jti）；本接口写入的是一条<b>账号级会话截止点</b>，凡会话起点早于
     * 该时刻的令牌一律被拒——包括管理员并不知道 jti 的那些，以及对方此后用旧令牌
     * 换来的新令牌。
     *
     * <p>受 ADMIN 保护（见 {@code SecurityConfig} 的匹配式），并在
     * {@code AuthService} 内再校验一次角色与租户归属。
     */
    @PostMapping("/force-logout")
    public ApiResponse<Map<String, Object>> forceLogout(
            @RequestBody @Valid ForceLogoutRequest request) {
        Authentication authentication = SecurityContextHolder.getContext().getAuthentication();
        VerifiedIdentity operator =
                authentication != null
                        && authentication.getPrincipal() instanceof VerifiedIdentity current
                        ? current
                        : null;
        return ApiResponse.success(authService.forceLogout(operator, request.getUserId()));
    }

    /**
     * 返回当前令牌所代表的身份。
     *
     * <p>前端 SDK 目前自行 base64 解码 JWT 载荷来取用户信息——那只是读取未经
     * 验证的声明。此接口给出服务端<b>校验后</b>的身份，同时可用于探测令牌是否
     * 仍然有效。
     */
    @GetMapping("/me")
    public ApiResponse<Map<String, Object>> currentIdentity() {
        Authentication authentication = SecurityContextHolder.getContext().getAuthentication();
        Map<String, Object> payload = new LinkedHashMap<>();
        if (authentication != null && authentication.getPrincipal() instanceof VerifiedIdentity identity) {
            payload.put("userId", identity.getUserId());
            payload.put("tenantId", identity.getTenantId());
            payload.put("role", identity.getRole());
            payload.put("permissions", identity.getPermissions());
            payload.put("channel", identity.getChannel());
            // 让调用方能区分"签名已验证"与"开发模式请求头自述"。
            payload.put("verified", identity.isVerified());
            payload.put("expiresAt", identity.getExpiresAtEpochSeconds());
        }
        return ApiResponse.success(payload);
    }
}

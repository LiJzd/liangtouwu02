package com.liangtouwu.business.controller;

import com.liangtouwu.business.service.AuthService;
import com.liangtouwu.common.security.VerifiedIdentity;
import com.liangtouwu.common.vo.ApiResponse;
import com.liangtouwu.domain.auth.JwtResponse;
import com.liangtouwu.domain.auth.LoginRequest;
import jakarta.validation.Valid;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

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

    private final AuthService authService;

    public AuthController(AuthService authService) {
        this.authService = authService;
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

package com.liangtouwu.business.service.impl;

import com.liangtouwu.business.mapper.SysUserMapper;
import com.liangtouwu.business.service.AuthService;
import com.liangtouwu.common.security.AuthProperties;
import com.liangtouwu.common.security.AuthenticationException;
import com.liangtouwu.common.security.Roles;
import com.liangtouwu.common.security.TokenDenylist;
import com.liangtouwu.common.security.VerifiedIdentity;
import com.liangtouwu.common.util.JwtUtils;
import com.liangtouwu.domain.auth.JwtResponse;
import com.liangtouwu.domain.auth.LoginRequest;
import com.liangtouwu.domain.entity.SysUser;
import lombok.extern.slf4j.Slf4j;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;

import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * 认证服务实现
 * =====================================
 * 此前项目根本没有登录接口：{@code LoginRequest} / {@code JwtResponse} 两个 DTO
 * 与 {@code JwtUtils} 都存在，但没有任何代码把它们连起来，前端 SDK 里对
 * {@code /auth/login} 的调用指向一个不存在的端点。
 */
@Slf4j
@Service
public class AuthServiceImpl implements AuthService {

    /**
     * 对外统一的失败措辞。
     *
     * <p>不区分"用户不存在"与"口令错误"：任何差异都会把登录接口变成用户名枚举
     * 工具，让攻击者先低成本地筛出有效账号，再集中爆破。
     */
    private static final String GENERIC_FAILURE = "用户名或密码错误";

    /**
     * 用于账号不存在时消耗等量计算的占位密文。
     *
     * <p>若账号不存在就直接返回，响应会明显快于口令错误的情形（BCrypt cost=10
     * 在本机实测约 46ms），这条时间差本身就足以枚举有效用户名。因此对不存在的
     * 账号也执行一次等价的 BCrypt 比对。
     *
     * <p>这是一枚<b>真实</b>的 BCrypt 密文，其明文为签发时生成后即丢弃的随机值。
     * 必须如此：格式非法的伪造密文会让 {@code matches()} 打一条告警后立刻返回
     * false，根本不做哈希运算，时间差反而被保留下来。
     */
    private static final String DUMMY_HASH =
            "$2a$10$5q3SD/lZZV6LFdtv6g8fnOTruSLtAyWEQ/82qkiWgeFoT5.D2W19C";

    private final SysUserMapper sysUserMapper;
    private final PasswordEncoder passwordEncoder;
    private final JwtUtils jwtUtils;
    private final AuthProperties authProperties;
    private final TokenDenylist tokenDenylist;

    public AuthServiceImpl(SysUserMapper sysUserMapper,
                           PasswordEncoder passwordEncoder,
                           JwtUtils jwtUtils,
                           AuthProperties authProperties,
                           TokenDenylist tokenDenylist) {
        this.sysUserMapper = sysUserMapper;
        this.passwordEncoder = passwordEncoder;
        this.jwtUtils = jwtUtils;
        this.authProperties = authProperties;
        this.tokenDenylist = tokenDenylist;
    }

    @Override
    public JwtResponse login(LoginRequest request) {
        String username = request.getUsername() == null ? "" : request.getUsername().trim();
        String rawPassword = request.getPassword() == null ? "" : request.getPassword();

        SysUser user = username.isEmpty() ? null : sysUserMapper.findByUsername(username);

        if (user == null || user.getPassword() == null || user.getPassword().isBlank()) {
            // 走完等量的哈希计算再失败，消除账号存在性的时间差。
            passwordEncoder.matches(rawPassword, DUMMY_HASH);
            log.warn("[AUTH] 登录失败：账号不存在 username={}", username);
            throw new AuthenticationException(GENERIC_FAILURE,
                    AuthenticationException.REASON_INVALID_CLAIMS);
        }

        if (!passwordEncoder.matches(rawPassword, user.getPassword())) {
            log.warn("[AUTH] 登录失败：口令不匹配 username={}", username);
            throw new AuthenticationException(GENERIC_FAILURE,
                    AuthenticationException.REASON_INVALID_CLAIMS);
        }

        if (!user.isActive()) {
            // 账号被禁用是管理动作的结果，与凭证是否正确无关，可以如实告知：
            // 到这一步调用方已经证明自己持有正确口令，不存在枚举风险。
            log.warn("[AUTH] 登录被拒：账号已禁用 username={} status={}", username, user.getStatus());
            throw new AuthenticationException("账号已被禁用，请联系管理员",
                    AuthenticationException.REASON_INVALID_CLAIMS);
        }

        String tenantId = resolveTenantId(user);
        String role = Roles.normalize(user.getRole());

        // 令牌主体使用 username 而非自增主键：AI 服务与前端在日志、审计与租户
        // 过滤中一直使用可读的用户标识，改用数字 id 会割裂现有数据。
        String token = jwtUtils.generateToken(username, tenantId, role, null, "web");

        log.info("[AUTH] 登录成功 username={} tenant={} role={}", username, tenantId, role);

        return JwtResponse.builder()
                .token(token)
                .username(username)
                .role(role)
                .tenantId(tenantId)
                .expiresIn(authProperties.getJwt().getExpirationSeconds())
                // 刚登录，续期额度是满的。
                .sessionExpiresIn(authProperties.getJwt().getMaxSessionSeconds())
                .build();
    }

    @Override
    public JwtResponse renew(VerifiedIdentity identity) {
        if (identity == null) {
            throw new AuthenticationException("续期需要已认证身份",
                    AuthenticationException.REASON_MISSING_TOKEN);
        }
        if (!identity.isVerified()) {
            // dev_insecure_headers 模式下的自述身份没有令牌，也就无从续期。
            // 给它签发一枚真令牌等于把开发用的逃生舱变成签发入口。
            throw new AuthenticationException("开发模式自述身份不可续期",
                    AuthenticationException.REASON_INVALID_CLAIMS);
        }

        Long sessionStart = identity.getSessionStartedAtEpochSeconds();
        if (sessionStart == null) {
            // ses 与 iat 都缺失：无法判断这个会话已经存在多久，也就无法执行绝对
            // 上限。放行等于把上限静默取消，因此拒绝，要求重新登录。
            log.warn("[AUTH] 令牌缺少会话起点，拒绝续期 user={}", identity.getUserId());
            throw new AuthenticationException("会话信息不完整，请重新登录",
                    AuthenticationException.REASON_INVALID_CLAIMS);
        }

        long maxSessionSeconds = authProperties.getJwt().getMaxSessionSeconds();
        long sessionAge = Instant.now().getEpochSecond() - sessionStart;
        if (sessionAge >= maxSessionSeconds) {
            log.info("[AUTH] 会话已达绝对上限，拒绝续期 user={} 已存续={}s 上限={}s",
                    identity.getUserId(), sessionAge, maxSessionSeconds);
            throw new AuthenticationException("登录已超过最长有效时间，请重新登录",
                    AuthenticationException.REASON_EXPIRED);
        }

        // 吊销检查在此处<b>再查一遍</b>，尽管过滤链对每个已认证请求都查过一次。
        // 理由与 forceLogout 里重复校验角色相同：把安全性押在一条路由配置上太脆。
        // 具体的失效方式是"把 /auth/renew 当成和 /auth/login 一样的公开端点"——
        // 这个想法看着合理（续期就是换令牌嘛），一旦成立，被强制下线的账号就能
        // 无限续期，截止点对任何还握着令牌的人都形同不存在。
        //
        // 存储不可用时让 TokenDenylistUnavailableException 直接上抛：既然无法判断
        // 是否已被下线，就不能签发新令牌。不转成 401 是因为这不是凭证问题，
        // 谎报成凭证错误会把排查引向错误方向。
        if (tokenDenylist.isRevoked(identity.getTokenId(), identity.getUserId(), sessionStart)) {
            log.warn("[AUTH] 续期被拒：令牌已吊销或账号已被强制下线 user={} jti={}",
                    identity.getUserId(), identity.getTokenId());
            throw new AuthenticationException("登录状态已失效，请重新登录",
                    AuthenticationException.REASON_REVOKED);
        }

        // 重新读库，而不是复制旧令牌里的声明。
        String username = identity.getUserId();
        SysUser user = sysUserMapper.findByUsername(username);
        if (user == null) {
            log.warn("[AUTH] 续期被拒：账号已不存在 username={}", username);
            throw new AuthenticationException("账号不存在，请重新登录",
                    AuthenticationException.REASON_INVALID_CLAIMS);
        }
        if (!user.isActive()) {
            log.warn("[AUTH] 续期被拒：账号已禁用 username={} status={}", username, user.getStatus());
            throw new AuthenticationException("账号已被禁用，请联系管理员",
                    AuthenticationException.REASON_INVALID_CLAIMS);
        }

        String tenantId = resolveTenantId(user);
        String role = Roles.normalize(user.getRole());

        String token = jwtUtils.renewToken(username, tenantId, role, null,
                identity.getChannel(), sessionStart);

        log.info("[AUTH] 令牌已续期 username={} tenant={} role={} 会话已存续={}s",
                username, tenantId, role, sessionAge);

        return JwtResponse.builder()
                .token(token)
                .username(username)
                .role(role)
                .tenantId(tenantId)
                .expiresIn(authProperties.getJwt().getExpirationSeconds())
                .sessionExpiresIn(maxSessionSeconds - sessionAge)
                .build();
    }

    @Override
    public Map<String, Object> forceLogout(VerifiedIdentity operator, String targetUserId) {
        if (operator == null) {
            throw new AuthenticationException("强制下线需要已认证身份",
                    AuthenticationException.REASON_MISSING_TOKEN);
        }
        if (!operator.isVerified()) {
            // 自述身份不得执行下线：dev_insecure_headers 模式下任何人都能声称
            // 自己是 ADMIN，据此下线他人等于把开发逃生舱变成攻击入口。
            throw new AuthenticationException("开发模式自述身份不可执行强制下线",
                    AuthenticationException.REASON_INVALID_CLAIMS);
        }
        // 角色在此处<b>再查一遍</b>，尽管过滤链已按 ADMIN 拦过一次。两层校验的
        // 目的是让路由配置的疏漏（比如新增一条匹配式时顺序写错）不至于直接演变
        // 成越权下线。
        if (!Roles.ADMIN.equals(Roles.normalize(operator.getRole()))) {
            log.warn("[AUTH] 拒绝非管理员的强制下线请求 operator={} role={} target={}",
                    operator.getUserId(), operator.getRole(), targetUserId);
            throw new AuthenticationException("仅管理员可执行强制下线",
                    AuthenticationException.REASON_INVALID_CLAIMS);
        }

        String username = targetUserId == null ? "" : targetUserId.trim();
        if (username.isEmpty()) {
            throw new IllegalArgumentException("必须指定被下线的账号");
        }

        SysUser target = sysUserMapper.findByUsername(username);
        if (target == null) {
            // 如实告知不存在。这里没有枚举顾虑：调用方已经是通过验签的管理员，
            // 而管理员本就能查询账号列表。
            log.warn("[AUTH] 强制下线失败：账号不存在 operator={} target={}",
                    operator.getUserId(), username);
            throw new IllegalArgumentException("账号不存在：" + username);
        }

        String targetTenant = resolveTenantId(target);
        String operatorTenant = operator.getTenantId() == null ? "" : operator.getTenantId().trim();
        if (!targetTenant.equals(operatorTenant)) {
            // 管理员是租户内的角色，不是全局超管。允许跨租户下线会让任一猪场的
            // 管理员能停掉其他猪场的作业。
            log.warn("[AUTH] 拒绝跨租户强制下线 operator={}@{} target={}@{}",
                    operator.getUserId(), operatorTenant, username, targetTenant);
            throw new IllegalArgumentException("不可下线其他猪场的账号");
        }

        Instant notBefore = Instant.now();
        long maxSessionSeconds = authProperties.getJwt().getMaxSessionSeconds();
        // 记录存活到"此刻开始的会话也已达绝对上限"为止。再往后任何会话起点早于
        // notBefore 的令牌都已因自身 exp 失效，记录留着只会让表无界增长。
        Instant expiresAt = notBefore.plusSeconds(maxSessionSeconds);

        tokenDenylist.revokeUserSessions(username, targetTenant, notBefore,
                TokenDenylist.REASON_ADMIN_REVOKE, expiresAt);

        log.info("[AUTH] 管理员强制下线 operator={} target={} tenant={} 截止={}",
                operator.getUserId(), username, targetTenant, notBefore.getEpochSecond());

        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("userId", username);
        payload.put("tenantId", targetTenant);
        payload.put("cutoffAt", notBefore.getEpochSecond());
        payload.put("operator", operator.getUserId());
        payload.put("detail", "该账号当前全部会话已失效，且无法通过续期延续");
        return payload;
    }

    /**
     * 解析账号的租户归属。
     *
     * <p>租户为空时<b>拒绝签发</b>而非兜底到某个默认租户：一个默认值会让该账号
     * 落进某个真实租户的数据范围内，而这恰恰是隔离要防止的事。迁移脚本 002 为
     * 存量账号补齐了该列，此处的拒绝只会在数据被手工改坏时触发。
     */
    private String resolveTenantId(SysUser user) {
        String tenantId = user.getTenantId() == null ? "" : user.getTenantId().trim();
        if (tenantId.isEmpty()) {
            log.error("[AUTH] 账号 {} 未配置 tenant_id，拒绝签发令牌", user.getUsername());
            throw new AuthenticationException(
                    "账号未分配所属猪场，请联系管理员完成配置",
                    AuthenticationException.REASON_INVALID_CLAIMS);
        }
        return tenantId;
    }
}

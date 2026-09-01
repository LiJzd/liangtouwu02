package com.liangtouwu.common.security;

import com.liangtouwu.common.util.JwtUtils;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

import java.io.IOException;
import java.util.List;

/**
 * JWT 认证过滤器
 * =====================================
 * 校验 {@code Authorization: Bearer <token>}，成功后把
 * {@link VerifiedIdentity} 放入 {@code SecurityContextHolder}。
 *
 * <h3>请求属性</h3>
 * 同时写入 {@link #ATTR_USER_ID} / {@link #ATTR_TENANT_ID} 请求属性，供既有的
 * Controller 与拦截器读取，避免它们各自重复解析令牌。
 *
 * <h3>本过滤器不做鉴权决策</h3>
 * 令牌无效时<b>不</b>直接返回 401，而是留空安全上下文继续走过滤链，交由
 * {@code SecurityConfig} 的规则与 {@code AuthenticationEntryPoint} 裁决。
 * 这样白名单路径（如 {@code /auth/login}）即便带着一个过期令牌也仍然可用——
 * 否则用户会陷入"令牌过期 → 无法登录 → 无法换取新令牌"的死循环。
 *
 * <h3>吊销检查的位置</h3>
 * 在验签之后、写入安全上下文之前查询 {@link TokenDenylist}。顺序不可颠倒：
 * 未验签令牌里的 {@code jti} 是攻击者可任意填写的字符串，拿它查名单毫无意义，
 * 还会把名单变成一个可被探测的预言机。
 */
@Component
public class JwtAuthenticationFilter extends OncePerRequestFilter {

    private static final Logger log = LoggerFactory.getLogger(JwtAuthenticationFilter.class);

    public static final String ATTR_IDENTITY = "liangtouwu.identity";
    public static final String ATTR_USER_ID = "userId";
    public static final String ATTR_TENANT_ID = "tenantId";

    private static final String AUTHORIZATION_HEADER = "Authorization";
    private static final String BEARER_PREFIX = "Bearer ";

    private final JwtUtils jwtUtils;
    private final AuthProperties authProperties;

    /**
     * 吊销名单。
     *
     * <p>用 {@link ObjectProvider} 而非直接注入：实现类在 liangtouwu-business
     * 模块，而本模块的测试上下文只扫描 {@code com.liangtouwu.common}，没有
     * 数据源也没有该 Bean。用 {@code @ConditionalOnMissingBean} 提供默认实现
     * 会依赖"配置类处理"与"组件扫描"的先后顺序，那是一个能通过测试、
     * 却在真实启动顺序下失灵的写法。
     */
    private final ObjectProvider<TokenDenylist> denylistProvider;

    /**
     * 解析一次并缓存的吊销名单。
     *
     * <p>{@code volatile} + 惰性解析：不能在构造期解析，那时 business 模块的
     * Bean 定义可能尚未注册；也不该每个请求都解析一次，那样"未配置实现"会在
     * 每条请求上打一行 ERROR，把真正的日志淹掉。
     */
    private volatile TokenDenylist resolvedDenylist;

    public JwtAuthenticationFilter(JwtUtils jwtUtils,
                                   AuthProperties authProperties,
                                   ObjectProvider<TokenDenylist> denylistProvider) {
        this.jwtUtils = jwtUtils;
        this.authProperties = authProperties;
        this.denylistProvider = denylistProvider;
    }

    /**
     * 取得吊销名单实现，首次调用时解析。
     *
     * <p>缺少实现时退回进程内实现而非跳过检查：跳过检查等于让"退出登录"
     * 静默失效。生产环境是否允许进程内实现，由 {@link SecurityConfig} 在装配
     * 过滤链时裁决——那里会直接拒绝以进程内实现启动。
     */
    TokenDenylist denylist() {
        TokenDenylist cached = resolvedDenylist;
        if (cached != null) {
            return cached;
        }
        synchronized (this) {
            if (resolvedDenylist == null) {
                TokenDenylist provided = denylistProvider.getIfAvailable();
                if (provided == null) {
                    log.warn("[AUTH] 未发现 TokenDenylist 实现，退回进程内实现："
                            + "吊销记录不跨实例、不跨重启。生产环境应提供 JdbcTokenDenylist。");
                    provided = new InMemoryTokenDenylist();
                }
                resolvedDenylist = provided;
            }
            return resolvedDenylist;
        }
    }

    @Override
    protected void doFilterInternal(HttpServletRequest request,
                                    HttpServletResponse response,
                                    FilterChain filterChain) throws ServletException, IOException {
        try {
            VerifiedIdentity identity = resolveIdentity(request);
            if (identity != null && !isRevoked(request, identity)) {
                authenticate(request, identity);
            }
        } catch (AuthenticationException e) {
            // 令牌存在但不可信：清空上下文，让请求以匿名身份继续。
            // 受保护路径随后会得到 401，白名单路径不受影响。
            SecurityContextHolder.clearContext();
            log.debug("[AUTH] 令牌校验失败 path={} reason={}",
                    request.getRequestURI(), e.getReason());
        } catch (TokenDenylistUnavailableException e) {
            // 吊销状态未知。清空上下文即等于拒绝：受保护路径 401。
            //
            // 这是刻意选择的失败方向。反过来放行的代价是：一次数据库抖动期间，
            // 所有已吊销令牌——包括因泄露而被吊销的——重新全部可用，而现场
            // 只会看到一条被忽略的告警。拒绝的代价只是用户重新登录。
            SecurityContextHolder.clearContext();
            log.error("[AUTH] 吊销名单不可查询，已拒绝请求 path={}: {}",
                    request.getRequestURI(), e.getMessage());
        } catch (AuthConfigurationException e) {
            // 配置缺陷（如密钥未设置）。此处同样不放行——上下文为空即视为未认证，
            // 受保护资源一律 401，绝不因为"服务端没配好"而放宽访问。
            SecurityContextHolder.clearContext();
            log.error("[AUTH][CONFIG] 认证配置错误，所有受保护请求将被拒绝: {}", e.getMessage());
        }

        filterChain.doFilter(request, response);
    }

    private VerifiedIdentity resolveIdentity(HttpServletRequest request) {
        String token = extractBearerToken(request);

        if (!authProperties.isDevInsecureHeaderMode()) {
            return token == null ? null : jwtUtils.verifyToken(token);
        }

        // 开发模式下仍<b>优先</b>采用真实令牌：AI 服务一旦配了签名密钥，就只发
        // Authorization 而不再发 X-User-ID。若这里直接跳到请求头分支，那些调用
        // 会因为"找不到自述身份"而全部 401——一个只在两侧密钥配置不一致时才出现、
        // 且报错信息完全指不到根因的故障。
        //
        // 校验失败不在此处抛出：开发模式的本意就是"没有可用令牌也能继续"，
        // 因此退回请求头，由下面的自述身份兜底。
        if (token != null) {
            try {
                return jwtUtils.verifyToken(token);
            } catch (AuthenticationException | AuthConfigurationException e) {
                log.warn("[AUTH][INSECURE] 令牌校验失败（{}），退回 X-User-ID 自述身份。"
                                + "两侧签名密钥不一致时会出现这条日志。",
                        e instanceof AuthenticationException ae ? ae.getReason() : "配置缺陷");
            }
        }
        return resolveFromInsecureHeaders(request);
    }

    /**
     * 该身份所持令牌是否已被吊销。
     *
     * <p>只检查已验签的身份。{@code dev_insecure_headers} 模式下由请求头自述的
     * 身份根本没有 {@code jti}，拿它查名单只会得到一个恒为 false 的结果，
     * 徒增一次查询。
     *
     * @throws TokenDenylistUnavailableException 由实现抛出，交给调用方拒绝请求
     */
    private boolean isRevoked(HttpServletRequest request, VerifiedIdentity identity) {
        if (!identity.isVerified()) {
            return false;
        }
        String jti = identity.getTokenId();
        if (jti == null || jti.isBlank()) {
            // 无 jti 的令牌无法被逐枚吊销。这是签发侧的缺陷——本服务与 AI 服务
            // 都会写入 jti，因此出现这条日志意味着令牌来自第三方签发者或旧版本。
            //
            // 但仍然继续查：账号级强制下线不依赖 jti，跳过整个检查会让一枚缺
            // jti 的令牌连强制下线也绕过去。
            log.warn("[AUTH] 令牌缺少 jti，无法按令牌吊销 user={} path={}",
                    identity.getUserId(), request.getRequestURI());
        }

        // 三参数形式：按 jti 与按账号两项检查在实现里一次查完。
        if (denylist().isRevoked(jti, identity.getUserId(),
                identity.getSessionStartedAtEpochSeconds())) {
            log.info("[AUTH] 拒绝已吊销令牌 jti={} user={} tenant={} path={}",
                    jti, identity.getUserId(), identity.getTenantId(), request.getRequestURI());
            return true;
        }
        return false;
    }

    private String extractBearerToken(HttpServletRequest request) {
        String header = request.getHeader(AUTHORIZATION_HEADER);
        if (header == null || header.isBlank()) {
            return null;
        }
        if (!header.regionMatches(true, 0, BEARER_PREFIX, 0, BEARER_PREFIX.length())) {
            return null;
        }
        String token = header.substring(BEARER_PREFIX.length()).trim();
        return token.isEmpty() ? null : token;
    }

    /**
     * 开发模式：从 {@code X-User-ID} 等请求头重建身份。
     *
     * <p>复现历史行为，仅为本地开发与既有前端演示保留。得到的身份标记为
     * {@code verified=false}，审计日志因此能区分"签名已验证"与"调用方自述"。
     * 生产 Profile 下 {@code SecurityConfig} 会拒绝启动，这段代码不可能被执行到。
     */
    private VerifiedIdentity resolveFromInsecureHeaders(HttpServletRequest request) {
        String userId = trimToNull(request.getHeader("X-User-ID"));
        if (userId == null) {
            return null;
        }
        String tenantId = trimToNull(request.getHeader("X-Tenant-ID"));
        String role = Roles.normalize(request.getHeader("X-Role"));
        log.warn("[AUTH][INSECURE] dev_insecure_headers 模式接受了调用方自述身份 "
                        + "user={} tenant={} role={}，生产环境绝不可启用",
                userId, tenantId, role);
        return VerifiedIdentity.builder()
                .userId(userId)
                .tenantId(tenantId == null ? "tenant_default" : tenantId)
                .role(role)
                .channel(defaultIfBlank(request.getHeader("X-Channel"), "web"))
                .verified(false)
                .build();
    }

    private void authenticate(HttpServletRequest request, VerifiedIdentity identity) {
        var authorities = List.of(new SimpleGrantedAuthority(identity.getAuthority()));
        // 凭证位传 null：令牌本身不再需要，留存只会增加它被日志打印出去的机会。
        var authentication = new UsernamePasswordAuthenticationToken(identity, null, authorities);
        SecurityContextHolder.getContext().setAuthentication(authentication);

        request.setAttribute(ATTR_IDENTITY, identity);
        request.setAttribute(ATTR_USER_ID, identity.getUserId());
        request.setAttribute(ATTR_TENANT_ID, identity.getTenantId());
    }

    private static String trimToNull(String value) {
        if (value == null) {
            return null;
        }
        String trimmed = value.trim();
        return trimmed.isEmpty() ? null : trimmed;
    }

    private static String defaultIfBlank(String value, String fallback) {
        String trimmed = trimToNull(value);
        return trimmed == null ? fallback : trimmed.toLowerCase();
    }
}

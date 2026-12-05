package com.liangtouwu.common.security;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.core.env.Environment;
import org.springframework.http.HttpMethod;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.annotation.web.configuration.EnableWebSecurity;
import org.springframework.security.config.annotation.web.configurers.AbstractHttpConfigurer;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.security.web.authentication.UsernamePasswordAuthenticationFilter;
import org.springframework.web.cors.CorsConfiguration;
import org.springframework.web.cors.CorsConfigurationSource;
import org.springframework.web.cors.UrlBasedCorsConfigurationSource;

import java.util.Arrays;
import java.util.List;

/**
 * Spring Security 安全配置
 * =====================================
 *
 * <h3>相对历史实现修正的问题</h3>
 * <ul>
 *   <li><b>{@code .anyRequest().permitAll()} 已移除。</b>此前所有业务接口对
 *       任何人开放，包括批量删除告警、注入模拟告警、TTS 合成等。所谓"演示阶段"
 *       的注释与真实部署之间没有任何机制隔开。</li>
 *   <li><b>CORS 白名单改为配置项。</b>此前 localhost 的四个来源被硬编码进代码，
 *       生产部署时既无法收紧、也无法为真实域名放开。</li>
 *   <li><b>{@code frameOptions} 由完全禁用改为 sameOrigin。</b>此前任意站点都能把
 *       本系统页面嵌入 iframe，配合 {@code allowCredentials} 即构成点击劫持面。</li>
 * </ul>
 *
 * <h3>路径前缀说明</h3>
 * {@code server.servlet.context-path=/api} 由容器剥离，因此下面的匹配式不含
 * {@code /api} 前缀：浏览器请求 {@code /api/auth/login}，此处写 {@code /auth/login}。
 */
@Configuration
@EnableWebSecurity
@EnableConfigurationProperties(AuthProperties.class)
public class SecurityConfig {

    private static final Logger log = LoggerFactory.getLogger(SecurityConfig.class);

    /** 无需认证即可访问的路径。 */
    private static final String[] PUBLIC_PATHS = {
            // 登录接口自身不可要求先持有令牌。
            "/auth/login",
            // 存活探针：必须廉价且无条件，否则依赖抖动会引发重启风暴。
            "/actuator/health",
            "/actuator/health/**",
            "/inspection/health",
    };

    /**
     * 仅管理员可访问的路径。
     *
     * <p>判断依据是"误用或滥用的后果"，而非"是否属于管理功能"：
     * 批量/全量删除告警不可撤销，注入模拟告警会污染真实告警记录并可能触发
     * 现场处置动作。
     */
    private static final String[] ADMIN_ONLY_PATHS = {
            "/alerts/all",
            "/alerts/batch",
            "/alerts/*",
    };

    /**
     * 仅管理员可 POST 的路径。
     *
     * <p>与 {@link #ADMIN_ONLY_PATHS} 分开：那一组只对 DELETE 生效，因为
     * {@code /alerts/batch} 的 GET（查询）本就允许普通角色。强制下线没有对应的
     * 只读语义，只需拦住 POST。
     *
     * <p>{@code /auth/force-logout} 必须<b>在</b> {@code anyRequest().authenticated()}
     * 之前匹配。否则它只会落到"已认证即可"那一条上，任何登录用户都能下线他人。
     */
    private static final String[] ADMIN_ONLY_POST_PATHS = {
            "/auth/force-logout",
    };

    private final AuthProperties authProperties;
    private final JwtAuthenticationFilter jwtAuthenticationFilter;
    private final JsonAuthenticationEntryPoint authenticationEntryPoint;
    private final JsonAccessDeniedHandler accessDeniedHandler;
    private final Environment environment;

    public SecurityConfig(AuthProperties authProperties,
                          JwtAuthenticationFilter jwtAuthenticationFilter,
                          JsonAuthenticationEntryPoint authenticationEntryPoint,
                          JsonAccessDeniedHandler accessDeniedHandler,
                          Environment environment) {
        this.authProperties = authProperties;
        this.jwtAuthenticationFilter = jwtAuthenticationFilter;
        this.authenticationEntryPoint = authenticationEntryPoint;
        this.accessDeniedHandler = accessDeniedHandler;
        this.environment = environment;
        validateConfiguration();
    }

    /** 生产 Profile 是否激活。 */
    private boolean isProduction() {
        return Arrays.stream(environment.getActiveProfiles())
                .anyMatch(profile -> "prod".equalsIgnoreCase(profile)
                        || "production".equalsIgnoreCase(profile));
    }

    /**
     * 启动期配置校验。
     *
     * <p>这些问题必须让服务<b>启动失败</b>：一个"带着不安全配置正常运行"的服务，
     * 比一个起不来的服务危险得多——前者没人会去看日志。
     */
    private void validateConfiguration() {
        boolean production = isProduction();

        if (authProperties.isDevInsecureHeaderMode()) {
            if (production) {
                throw new AuthConfigurationException(
                        "liangtouwu.auth.mode=dev_insecure_headers 在生产 Profile 下被禁止："
                        + "该模式直接信任调用方自述的 X-User-ID 请求头，等于没有认证。");
            }
            log.warn("========================================================");
            log.warn("[AUTH][INSECURE] 当前为 dev_insecure_headers 模式：");
            log.warn("[AUTH][INSECURE] 身份来自调用方自述的 X-User-ID 请求头，未经任何校验。");
            log.warn("[AUTH][INSECURE] 仅供本地开发；生产环境请设为 liangtouwu.auth.mode=jwt。");
            log.warn("========================================================");
        }

        List<String> origins = authProperties.getCors().getAllowedOrigins();
        if (production && (origins == null || origins.isEmpty())) {
            throw new AuthConfigurationException(
                    "生产环境必须显式配置 liangtouwu.auth.cors.allowed-origins："
                    + "留空过去会回退到硬编码的 localhost 列表，对真实部署既不可用也不安全。");
        }
        if (origins != null && origins.contains("*") && authProperties.getCors().isAllowCredentials()) {
            // 浏览器本身也会拒绝这一组合，但在启动期就说清楚，比让它变成一个
            // 难以定位的前端 CORS 报错要好。
            throw new AuthConfigurationException(
                    "liangtouwu.auth.cors.allowed-origins 不可为 '*' 且同时开启 allow-credentials："
                    + "该组合会让任意站点都能携带凭证调用本服务。");
        }
    }

    /**
     * 密码哈希算法。
     *
     * <p>BCrypt，成本因子取 Spring 默认的 10（约 46ms/次，可抵御离线爆破，
     * 同时不至于让登录接口本身成为可被打满的资源）。
     */
    @Bean
    public PasswordEncoder passwordEncoder() {
        return new BCryptPasswordEncoder();
    }

    /**
     * 跨域配置。
     *
     * <p>来源域一律来自配置。开发环境留空时回退到本地前端端口以免影响日常开发，
     * 但该回退在生产 Profile 下已被 {@link #validateConfiguration()} 提前拦死。
     */
    @Bean
    public CorsConfigurationSource corsConfigurationSource() {
        CorsConfiguration configuration = new CorsConfiguration();

        List<String> origins = authProperties.getCors().getAllowedOrigins();
        if (origins == null || origins.isEmpty()) {
            origins = List.of(
                    "http://localhost:5173", "http://127.0.0.1:5173",
                    "http://localhost:3000", "http://127.0.0.1:3000");
            log.warn("[CORS] 未配置 allowed-origins，开发环境回退到本地前端端口: {}", origins);
        }
        configuration.setAllowedOrigins(origins);

        configuration.setAllowedMethods(List.of("GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"));
        // 请求头保持宽松：预检响应中的 allowed-headers 不构成信任边界，真正的
        // 边界是 allowed-origins 与令牌校验。
        configuration.setAllowedHeaders(List.of("*"));
        configuration.setExposedHeaders(List.of("Authorization"));
        configuration.setAllowCredentials(authProperties.getCors().isAllowCredentials());
        configuration.setMaxAge(3600L);

        UrlBasedCorsConfigurationSource source = new UrlBasedCorsConfigurationSource();
        source.registerCorsConfiguration("/**", configuration);
        return source;
    }

    /**
     * 吊销名单实现校验。
     *
     * <p>刻意放在 {@link #securityFilterChain(HttpSecurity)} 而不是构造期
     * （{@link #validateConfiguration()} 所在的位置）：此时组件扫描早已完成，
     * {@code JdbcTokenDenylist} 若存在必定可见。在构造期解析要依赖
     * "配置类实例化晚于 Bean 定义注册"这一实现细节，能通过测试，
     * 但不该把安全校验押在上面。
     */
    private void validateDenylistImplementation() {
        TokenDenylist denylist = jwtAuthenticationFilter.denylist();

        if (denylist instanceof InMemoryTokenDenylist) {
            if (isProduction()) {
                throw new AuthConfigurationException(
                        "生产环境不可使用 InMemoryTokenDenylist：吊销记录不跨实例、不跨重启，"
                        + "多实例部署下在一个实例退出登录，令牌在其余实例仍然可用；"
                        + "进程重启后全部已吊销令牌重新生效。"
                        + "请确保 liangtouwu-business 的 JdbcTokenDenylist 在扫描范围内，"
                        + "且 token_denylist 表已由迁移 005 建好。");
            }
            log.warn("[AUTH] 吊销名单为进程内实现：退出登录仅对当前进程生效，重启后失效。"
                    + "单实例开发可用，生产环境会拒绝启动。");
        } else {
            log.info("[SECURITY] 令牌吊销名单实现: {}", denylist.getClass().getSimpleName());
        }
    }

    @Bean
    public SecurityFilterChain securityFilterChain(HttpSecurity http) throws Exception {
        validateDenylistImplementation();

        http
                // 无状态 Token 认证，不使用 Cookie 会话，故 CSRF 防护不适用。
                .csrf(AbstractHttpConfigurer::disable)
                .cors(cors -> cors.configurationSource(corsConfigurationSource()))
                .sessionManagement(session -> session
                        .sessionCreationPolicy(SessionCreationPolicy.STATELESS))
                .authorizeHttpRequests(auth -> auth
                        // 预检请求不携带凭证，由 CORS 过滤器应答。
                        .requestMatchers(HttpMethod.OPTIONS, "/**").permitAll()
                        .requestMatchers(PUBLIC_PATHS).permitAll()
                        .requestMatchers(HttpMethod.DELETE, ADMIN_ONLY_PATHS).hasRole(Roles.ADMIN)
                        .requestMatchers(HttpMethod.POST, ADMIN_ONLY_POST_PATHS).hasRole(Roles.ADMIN)
                        // 写入告警并全员语音广播会影响现场调度，限于管理员与技术员。
                        .requestMatchers(HttpMethod.POST, "/alerts")
                            .hasAnyRole(Roles.ADMIN, Roles.TECHNICIAN)
                        // 注入模拟告警会污染真实告警数据，限于管理员与技术员。
                        .requestMatchers("/alerts/simulate/**", "/alerts/simulate")
                            .hasAnyRole(Roles.ADMIN, Roles.TECHNICIAN)
                        // 兜底：未显式列出的一切请求都需要已认证身份。
                        // 顺序很重要——这一条必须留在最后。
                        .anyRequest().authenticated())
                .exceptionHandling(handling -> handling
                        .authenticationEntryPoint(authenticationEntryPoint)
                        .accessDeniedHandler(accessDeniedHandler))
                // 由完全禁用改为 sameOrigin：同源页面（如管理大屏）仍可嵌套，
                // 外部站点不再能把本系统嵌入 iframe。
                .headers(headers -> headers.frameOptions(
                        frameOptions -> frameOptions.sameOrigin()))
                .addFilterBefore(jwtAuthenticationFilter, UsernamePasswordAuthenticationFilter.class);

        log.info("[SECURITY] 过滤链已启用: mode={} 生产={} 公开路径={}",
                authProperties.getMode(), isProduction(), PUBLIC_PATHS.length);

        return http.build();
    }
}

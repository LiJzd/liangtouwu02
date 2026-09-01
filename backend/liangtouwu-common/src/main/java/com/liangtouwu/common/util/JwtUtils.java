package com.liangtouwu.common.util;

import com.liangtouwu.common.security.AuthConfigurationException;
import com.liangtouwu.common.security.AuthenticationException;
import com.liangtouwu.common.security.AuthProperties;
import com.liangtouwu.common.security.Roles;
import com.liangtouwu.common.security.VerifiedIdentity;
import io.jsonwebtoken.Claims;
import io.jsonwebtoken.ExpiredJwtException;
import io.jsonwebtoken.JwtException;
import io.jsonwebtoken.JwtParser;
import io.jsonwebtoken.Jws;
import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.security.SignatureException;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;

import javax.crypto.SecretKey;
import javax.crypto.spec.SecretKeySpec;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Date;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/**
 * JWT 签发与校验
 * =====================================
 * 声明契约（与 {@code ai-service/pigbot-dsh/security/auth.py} 共享，任一侧签发的
 * 令牌都必须能被对侧验证）：
 *
 * <pre>
 *   sub      -> userId       用户标识
 *   tid      -> tenantId     租户标识（多租户物理隔离的依据）
 *   role     -> 单一角色名   ADMIN / VET / TECHNICIAN / FARMER / GUEST
 *   perms    -> 细粒度权限列表（可选）
 *   channel  -> 来源渠道 web / qq / voice / api（可选）
 *   jti      -> 令牌唯一 ID，用于审计关联与后续吊销
 *   iss/exp/iat            标准注册声明
 * </pre>
 *
 * <h3>相对历史实现修正的问题</h3>
 * <ul>
 *   <li><b>内置密钥已删除。</b>{@code @Value("${jwt.secret:liangtouwu-secret-key-for-jwt-signing-2024}")}
 *       意味着未配置密钥时，任何人都能用仓库里的这个字符串伪造任意身份的令牌。
 *       现在密钥缺失或短于 32 字节直接抛异常。</li>
 *   <li><b>补齐了租户与角色声明。</b>原实现只签发 {@code sub}，因此令牌根本无法
 *       表达"哪个租户"，多租户隔离只能依赖调用方自述的请求头。</li>
 *   <li><b>算法被钉死为 HS256。</b>原实现用 {@code signWith(SignatureAlgorithm, String)}，
 *       且校验时不检查头部算法，存在算法混淆的空间。这里签名与校验都显式约束
 *       HS256，并在解析后复核头部声明的算法。</li>
 *   <li><b>过期与伪造被区分开。</b>原 {@code validateToken} 让
 *       {@link ExpiredJwtException} 直接抛给调用方，且要求调用方自己传入 username
 *       比对——把校验责任推给了每一个调用点。</li>
 * </ul>
 */
@Component
public class JwtUtils {

    private static final Logger log = LoggerFactory.getLogger(JwtUtils.class);

    /**
     * HS256 要求密钥长度不低于摘要输出长度（256 位 / 32 字节），否则等于自行削弱
     * 了 HMAC 强度。与 AI 服务端 {@code _MIN_SECRET_LENGTH} 一致。
     */
    static final int MIN_SECRET_BYTES = 32;

    private static final String EXPECTED_ALGORITHM = "HS256";

    /**
     * 与 {@code SecretKeySpec} 一同使用的 JCA 算法名。
     *
     * <p>此处不用 {@code Keys.hmacShaKeyFor()}：它会<b>按密钥长度</b>推断算法
     * （≥64 字节推断为 HS512），于是一个较长的密钥会让 Java 端签出 HS512 令牌，
     * 而 Python 端按 HS256 校验时直接拒绝。显式指定 {@code HmacSHA256} 才能保证
     * 两侧字节级一致。
     */
    private static final String JCA_HMAC_ALGORITHM = "HmacSHA256";

    private final AuthProperties authProperties;

    public JwtUtils(AuthProperties authProperties) {
        this.authProperties = authProperties;
    }

    // ------------------------------------------------------------------
    // 密钥
    // ------------------------------------------------------------------

    /**
     * 解析签名密钥。
     *
     * <p>PyJWT 对 {@code str} 密钥取其 UTF-8 原始字节，这里采用完全相同的处理方式，
     * 因此两侧对同一份配置得到同一把密钥。
     */
    SecretKey resolveSigningKey() {
        String secret = authProperties.getJwt().getSecret();
        if (secret == null || secret.trim().isEmpty()) {
            throw new AuthConfigurationException(
                    "liangtouwu.auth.jwt.secret 未配置。请通过环境变量 JWT_SECRET 注入，"
                    + "并与 AI 服务端 PIGBOT_JWT_SECRET 保持一致。"
                    + "生成方式：openssl rand -base64 48");
        }
        byte[] keyBytes = secret.trim().getBytes(StandardCharsets.UTF_8);
        if (keyBytes.length < MIN_SECRET_BYTES) {
            throw new AuthConfigurationException(
                    "liangtouwu.auth.jwt.secret 至少需要 " + MIN_SECRET_BYTES
                    + " 字节以抵御 HMAC-SHA256 的离线暴力破解，当前仅 "
                    + keyBytes.length + " 字节。");
        }
        return new SecretKeySpec(keyBytes, JCA_HMAC_ALGORITHM);
    }

    // ------------------------------------------------------------------
    // 签发
    // ------------------------------------------------------------------

    /**
     * 按共享声明契约签发令牌。
     *
     * @param userId      用户标识，写入 {@code sub}
     * @param tenantId    租户标识，写入 {@code tid}
     * @param role        角色，写入前归一化
     * @param permissions 细粒度权限，可为 {@code null}
     * @param channel     来源渠道，为空时取 {@code web}
     */
    public String generateToken(String userId,
                                String tenantId,
                                String role,
                                List<String> permissions,
                                String channel) {
        return generateToken(userId, tenantId, role, permissions, channel, null);
    }

    /**
     * 签发令牌，可指定会话起点。
     *
     * @param sessionStartedAtEpochSeconds 会话起点（秒）。{@code null} 表示这是一次
     *        全新登录，取当前时刻；续期时应传入原令牌的 {@code ses} 值，
     *        另见 {@link #renewToken}。
     */
    public String generateToken(String userId,
                                String tenantId,
                                String role,
                                List<String> permissions,
                                String channel,
                                Long sessionStartedAtEpochSeconds) {
        if (userId == null || userId.trim().isEmpty()) {
            throw new IllegalArgumentException("userId 不可为空：令牌必须可归属到具体用户");
        }
        if (tenantId == null || tenantId.trim().isEmpty()) {
            throw new IllegalArgumentException("tenantId 不可为空：令牌必须可归属到具体租户");
        }

        AuthProperties.Jwt jwt = authProperties.getJwt();
        long nowMillis = System.currentTimeMillis();
        Date issuedAt = new Date(nowMillis);
        Date expiration = new Date(nowMillis + jwt.getExpirationSeconds() * 1000L);
        long sessionStart = sessionStartedAtEpochSeconds == null
                ? nowMillis / 1000L
                : sessionStartedAtEpochSeconds;

        // LinkedHashMap 保持声明顺序稳定，便于人工比对日志与令牌内容。
        Map<String, Object> claims = new LinkedHashMap<>();
        claims.put("tid", tenantId.trim());
        claims.put("role", Roles.normalize(role));
        claims.put("perms", permissions == null ? List.of() : List.copyOf(permissions));
        claims.put("channel", channel == null || channel.isBlank() ? "web" : channel.trim().toLowerCase());
        // 会话起点。与 iat 不同：iat 每次续期都前移，ses 固定为首次登录时刻，
        // 会话绝对上限就是拿它来判定的。
        claims.put("ses", sessionStart);

        var builder = Jwts.builder()
                .claims(claims)
                .subject(userId.trim())
                .issuedAt(issuedAt)
                .expiration(expiration)
                // 每个令牌唯一：审计关联与后续引入吊销名单都依赖它。
                .id(UUID.randomUUID().toString().replace("-", ""))
                .issuer(jwt.getIssuer());

        if (jwt.getAudience() != null && !jwt.getAudience().isBlank()) {
            builder.audience().add(jwt.getAudience().trim());
        }

        // 显式指定 HS256，不依赖由密钥长度推断出的算法。
        return builder.signWith(resolveSigningKey(), Jwts.SIG.HS256).compact();
    }

    /** 便捷重载：无细粒度权限、来源渠道为 web。 */
    public String generateToken(String userId, String tenantId, String role) {
        return generateToken(userId, tenantId, role, null, "web");
    }

    /**
     * 续期：沿用原会话起点重新签发。
     *
     * <p>关键在于 {@code sessionStartedAtEpochSeconds} 必须<b>透传</b>而非重置。
     * 若每次续期都把它刷成当前时刻，会话绝对上限
     * ({@link AuthProperties.Jwt#getMaxSessionSeconds()}) 就永远不会到达——
     * 一个不断续期的会话可以无限延长，被复制走的令牌也就成了永久凭证。
     * 这正是"滑动过期"最容易写错的地方，且写错之后表现完全正常。
     *
     * <p>角色与租户由调用方从数据库<b>重新读取</b>后传入，不从旧令牌复制：
     * 否则一个被降权或禁用的账号仍会持有原权限直到会话上限。
     */
    public String renewToken(String userId,
                             String tenantId,
                             String role,
                             List<String> permissions,
                             String channel,
                             long sessionStartedAtEpochSeconds) {
        return generateToken(userId, tenantId, role, permissions, channel,
                sessionStartedAtEpochSeconds);
    }

    /**
     * 会话起点。
     *
     * <p>缺少 {@code ses} 声明时退回 {@code iat}：本次改动之前签发的令牌没有这个
     * 声明，若把缺失当作"起点未知"而拒绝，所有在线用户会在部署瞬间被登出。
     * 退回 {@code iat} 对旧令牌得到的正是它自己的签发时刻，语义正确。
     *
     * <p>两者都缺失时返回 {@code null}，由调用方决定——{@code AuthService} 会拒绝
     * 续期，因为无法判断该会话已经存在多久。
     */
    private static Long resolveSessionStart(Claims claims) {
        Object raw = claims.get("ses");
        if (raw instanceof Number number) {
            return number.longValue();
        }
        String text = trimToEmpty(asString(raw));
        if (!text.isEmpty()) {
            try {
                return Long.parseLong(text);
            } catch (NumberFormatException e) {
                log.warn("[AUTH] 令牌 ses 声明不是时间戳: {}", text);
            }
        }
        Date issuedAt = claims.getIssuedAt();
        return issuedAt == null ? null : issuedAt.getTime() / 1000L;
    }

    // ------------------------------------------------------------------
    // 校验
    // ------------------------------------------------------------------

    /**
     * 密码学校验令牌，并投影为 {@link VerifiedIdentity}。
     *
     * @throws AuthenticationException 签名、有效期或声明存在任何问题
     */
    public VerifiedIdentity verifyToken(String token) {
        if (token == null || token.trim().isEmpty()) {
            throw new AuthenticationException("令牌为空", AuthenticationException.REASON_MISSING_TOKEN);
        }

        AuthProperties.Jwt jwtConfig = authProperties.getJwt();
        Jws<Claims> jws;
        try {
            JwtParser parser = buildParser(jwtConfig);
            jws = parser.parseSignedClaims(token.trim());
        } catch (ExpiredJwtException e) {
            // 普通的会话超时，客户端应刷新令牌，不必当作攻击处理。
            log.info("[AUTH] 令牌已过期");
            throw new AuthenticationException("令牌已过期", AuthenticationException.REASON_EXPIRED, e);
        } catch (SignatureException e) {
            // 签名不匹配意味着令牌被篡改或由未知密钥签发。
            log.warn("[AUTH][SECURITY] 令牌签名校验失败，疑似伪造");
            throw new AuthenticationException("令牌无效或已过期",
                    AuthenticationException.REASON_INVALID_SIGNATURE, e);
        } catch (JwtException | IllegalArgumentException e) {
            // 对外统一措辞，细节只进日志，避免成为探测预言机。
            log.warn("[AUTH] 令牌被拒绝: {}: {}", e.getClass().getSimpleName(), e.getMessage());
            throw new AuthenticationException("令牌无效或已过期",
                    AuthenticationException.REASON_INVALID_TOKEN, e);
        }

        // 复核头部算法：即便 verifyWith(SecretKey) 已排除非对称算法与 none，
        // 显式断言可以让"只接受 HS256"这条约束在代码中可见且可测试。
        String algorithm = jws.getHeader().getAlgorithm();
        if (!EXPECTED_ALGORITHM.equalsIgnoreCase(algorithm)) {
            log.warn("[AUTH][SECURITY] 拒绝非预期签名算法: {}", algorithm);
            throw new AuthenticationException("令牌无效或已过期",
                    AuthenticationException.REASON_INVALID_TOKEN);
        }

        Claims claims = jws.getPayload();

        String userId = trimToEmpty(claims.getSubject());
        if (userId.isEmpty()) {
            throw new AuthenticationException("令牌缺少 'sub' (用户标识) 声明",
                    AuthenticationException.REASON_INVALID_CLAIMS);
        }

        // 兼容 tid 与 tenant_id 两种写法，与 Python 端一致。
        String tenantId = trimToEmpty(claims.get("tid", String.class));
        if (tenantId.isEmpty()) {
            tenantId = trimToEmpty(asString(claims.get("tenant_id")));
        }
        if (tenantId.isEmpty()) {
            throw new AuthenticationException("令牌缺少 'tid' (租户标识) 声明",
                    AuthenticationException.REASON_INVALID_CLAIMS);
        }

        // exp 必须存在。JJWT 只在该声明存在时才校验有效期，因此一个不含 exp 的
        // 令牌会被当作合法令牌无限期接受——等同于永久凭证。
        Date expiration = claims.getExpiration();
        if (expiration == null) {
            log.warn("[AUTH][SECURITY] 拒绝无有效期声明的令牌 user={}", userId);
            throw new AuthenticationException("令牌缺少 'exp' (有效期) 声明",
                    AuthenticationException.REASON_INVALID_CLAIMS);
        }

        return VerifiedIdentity.builder()
                .userId(userId)
                .tenantId(tenantId)
                .role(Roles.normalize(asString(claims.get("role"))))
                .permissions(parsePermissions(claims))
                .channel(defaultIfBlank(asString(claims.get("channel")), "web").toLowerCase())
                .tokenId(claims.getId())
                .expiresAtEpochSeconds(expiration.getTime() / 1000L)
                .sessionStartedAtEpochSeconds(resolveSessionStart(claims))
                .verified(true)
                .build();
    }

    private JwtParser buildParser(AuthProperties.Jwt jwtConfig) {
        var parserBuilder = Jwts.parser()
                .verifyWith(resolveSigningKey())
                .clockSkewSeconds(Math.max(0L, jwtConfig.getClockSkewSeconds()));

        if (jwtConfig.getIssuer() != null && !jwtConfig.getIssuer().isBlank()) {
            parserBuilder.requireIssuer(jwtConfig.getIssuer().trim());
        }
        if (jwtConfig.getAudience() != null && !jwtConfig.getAudience().isBlank()) {
            parserBuilder.requireAudience(jwtConfig.getAudience().trim());
        }
        return parserBuilder.build();
    }

    /**
     * 解析 {@code perms} 声明。
     *
     * <p>Python 端允许列表或逗号分隔字符串两种形式，这里保持相同的宽容度，
     * 否则跨栈令牌会因为一个格式差异而丢失全部细粒度权限。
     */
    private List<String> parsePermissions(Claims claims) {
        Object raw = claims.get("perms");
        if (raw == null) {
            raw = claims.get("permissions");
        }
        List<String> permissions = new ArrayList<>();
        if (raw instanceof String s) {
            Arrays.stream(s.split(","))
                    .map(String::trim)
                    .filter(p -> !p.isEmpty())
                    .forEach(permissions::add);
        } else if (raw instanceof Iterable<?> iterable) {
            for (Object item : iterable) {
                String value = trimToEmpty(asString(item));
                if (!value.isEmpty()) {
                    permissions.add(value);
                }
            }
        }
        return permissions;
    }

    private static String asString(Object value) {
        return value == null ? null : String.valueOf(value);
    }

    private static String trimToEmpty(String value) {
        return value == null ? "" : value.trim();
    }

    private static String defaultIfBlank(String value, String fallback) {
        return value == null || value.trim().isEmpty() ? fallback : value.trim();
    }
}

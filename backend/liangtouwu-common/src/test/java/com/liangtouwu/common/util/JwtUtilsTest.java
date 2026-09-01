package com.liangtouwu.common.util;

import com.liangtouwu.common.security.AuthConfigurationException;
import com.liangtouwu.common.security.AuthenticationException;
import com.liangtouwu.common.security.AuthProperties;
import com.liangtouwu.common.security.Roles;
import com.liangtouwu.common.security.VerifiedIdentity;
import io.jsonwebtoken.Jwts;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import javax.crypto.spec.SecretKeySpec;
import java.nio.charset.StandardCharsets;
import java.util.Date;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * {@link JwtUtils} 单元测试
 * =====================================
 * 重点覆盖历史实现中不存在校验的部分：内置密钥、缺失的租户声明、
 * 未被区分的过期与伪造，以及算法混淆。
 */
class JwtUtilsTest {

    /** 32 字节以上，满足 HS256 的最小密钥长度要求。 */
    private static final String TEST_SECRET = "liangtouwu_unit_test_signing_secret_key_v1";

    private AuthProperties authProperties;
    private JwtUtils jwtUtils;

    @BeforeEach
    void setUp() {
        authProperties = new AuthProperties();
        authProperties.getJwt().setSecret(TEST_SECRET);
        authProperties.getJwt().setIssuer("liangtouwu-auth");
        jwtUtils = new JwtUtils(authProperties);
    }

    // ------------------------------------------------------------------
    // 密钥配置
    // ------------------------------------------------------------------

    @Test
    @DisplayName("密钥未配置时拒绝签发，而非回退到内置默认值")
    void missingSecretIsFatal() {
        authProperties.getJwt().setSecret(null);

        AuthConfigurationException ex = assertThrows(AuthConfigurationException.class,
                () -> jwtUtils.generateToken("u1", "t1", Roles.ADMIN));
        assertTrue(ex.getMessage().contains("liangtouwu.auth.jwt.secret"));
    }

    @Test
    @DisplayName("密钥为空白字符串同样视为未配置")
    void blankSecretIsFatal() {
        authProperties.getJwt().setSecret("   ");
        assertThrows(AuthConfigurationException.class,
                () -> jwtUtils.generateToken("u1", "t1", Roles.ADMIN));
    }

    @Test
    @DisplayName("密钥短于 32 字节时拒绝，不接受被削弱的 HMAC 强度")
    void shortSecretIsFatal() {
        authProperties.getJwt().setSecret("too-short-secret");

        AuthConfigurationException ex = assertThrows(AuthConfigurationException.class,
                () -> jwtUtils.generateToken("u1", "t1", Roles.ADMIN));
        assertTrue(ex.getMessage().contains("32"));
    }

    // ------------------------------------------------------------------
    // 签发与校验的往返
    // ------------------------------------------------------------------

    @Test
    @DisplayName("签发的令牌可被校验，且完整承载共享声明契约")
    void roundTripCarriesFullClaimContract() {
        String token = jwtUtils.generateToken(
                "farmer_007", "tenant_jinhua_01", Roles.VET,
                List.of("pig:read", "alert:publish"), "qq");

        VerifiedIdentity identity = jwtUtils.verifyToken(token);

        assertEquals("farmer_007", identity.getUserId());
        assertEquals("tenant_jinhua_01", identity.getTenantId());
        assertEquals(Roles.VET, identity.getRole());
        assertEquals(List.of("pig:read", "alert:publish"), identity.getPermissions());
        assertEquals("qq", identity.getChannel());
        assertTrue(identity.isVerified());
        assertNotNull(identity.getTokenId(), "jti 必须存在，审计关联依赖它");
        assertNotNull(identity.getExpiresAtEpochSeconds());
    }

    @Test
    @DisplayName("每个令牌的 jti 唯一，可用于审计关联与后续吊销")
    void tokenIdIsUniquePerToken() {
        String first = jwtUtils.generateToken("u1", "t1", Roles.FARMER);
        String second = jwtUtils.generateToken("u1", "t1", Roles.FARMER);

        assertNotEquals(jwtUtils.verifyToken(first).getTokenId(),
                jwtUtils.verifyToken(second).getTokenId());
    }

    @Test
    @DisplayName("渠道缺省为 web")
    void channelDefaultsToWeb() {
        String token = jwtUtils.generateToken("u1", "t1", Roles.FARMER, null, null);
        assertEquals("web", jwtUtils.verifyToken(token).getChannel());
    }

    @Test
    @DisplayName("未知角色降级为 GUEST，而非原样信任")
    void unknownRoleDowngradesToGuest() {
        String token = jwtUtils.generateToken("u1", "t1", "SUPER_ROOT");
        assertEquals(Roles.GUEST, jwtUtils.verifyToken(token).getRole());
    }

    @Test
    @DisplayName("拒绝签发不可归属的令牌：userId / tenantId 均不可为空")
    void refusesUnattributableToken() {
        assertThrows(IllegalArgumentException.class,
                () -> jwtUtils.generateToken("", "t1", Roles.ADMIN));
        assertThrows(IllegalArgumentException.class,
                () -> jwtUtils.generateToken("u1", "  ", Roles.ADMIN));
    }

    // ------------------------------------------------------------------
    // 拒绝路径
    // ------------------------------------------------------------------

    @Test
    @DisplayName("被篡改的令牌以 invalid_signature 拒绝")
    void tamperedTokenIsRejectedAsForgery() {
        String token = jwtUtils.generateToken("u1", "t1", Roles.FARMER);

        // 改签名段的<b>首</b>字符，而不是末字符。HMAC-SHA256 的 32 字节用
        // base64url 编码成 43 个字符，末字符只承载 4 个有效位，低 2 位是填充位。
        // 于是 "A"↔"B" 这样的替换有 1/16 的概率只动到填充位：解码回来字节完全
        // 一致，签名照样验得过，assertThrows 什么也等不到。实测 20000 次里
        // 1268 次如此，即这条断言原本约每 16 次跑就假失败一次。
        // 首字符的 6 个位全部有效，任何替换都必然改变解码后的字节。
        int lastDot = token.lastIndexOf('.');
        char firstSigChar = token.charAt(lastDot + 1);
        String tampered = token.substring(0, lastDot + 1)
                + (firstSigChar == 'A' ? 'B' : 'A')
                + token.substring(lastDot + 2);

        AuthenticationException ex = assertThrows(AuthenticationException.class,
                () -> jwtUtils.verifyToken(tampered));
        assertEquals(AuthenticationException.REASON_INVALID_SIGNATURE, ex.getReason());
    }

    @Test
    @DisplayName("由其他密钥签发的令牌被拒绝")
    void tokenFromForeignSecretIsRejected() {
        AuthProperties attacker = new AuthProperties();
        attacker.getJwt().setSecret("a_completely_different_secret_key_32b+");
        attacker.getJwt().setIssuer("liangtouwu-auth");
        String forged = new JwtUtils(attacker).generateToken("admin", "tenant_a", Roles.ADMIN);

        assertThrows(AuthenticationException.class, () -> jwtUtils.verifyToken(forged));
    }

    @Test
    @DisplayName("已过期令牌以 expired 拒绝，与伪造区分开")
    void expiredTokenIsDistinguishedFromForgery() {
        authProperties.getJwt().setClockSkewSeconds(0);
        String expired = Jwts.builder()
                .claims(Map.of("tid", "t1", "role", Roles.FARMER))
                .subject("u1")
                .issuer("liangtouwu-auth")
                .issuedAt(new Date(System.currentTimeMillis() - 7200_000L))
                .expiration(new Date(System.currentTimeMillis() - 3600_000L))
                .signWith(testKey(), Jwts.SIG.HS256)
                .compact();

        AuthenticationException ex = assertThrows(AuthenticationException.class,
                () -> jwtUtils.verifyToken(expired));
        assertEquals(AuthenticationException.REASON_EXPIRED, ex.getReason());
    }

    @Test
    @DisplayName("缺少 tid 声明的令牌被拒绝：无法归属租户的身份不可用于隔离判定")
    void tokenWithoutTenantClaimIsRejected() {
        String noTenant = Jwts.builder()
                .subject("u1")
                .issuer("liangtouwu-auth")
                .issuedAt(new Date())
                .expiration(new Date(System.currentTimeMillis() + 3600_000L))
                .signWith(testKey(), Jwts.SIG.HS256)
                .compact();

        AuthenticationException ex = assertThrows(AuthenticationException.class,
                () -> jwtUtils.verifyToken(noTenant));
        assertEquals(AuthenticationException.REASON_INVALID_CLAIMS, ex.getReason());
    }

    @Test
    @DisplayName("缺少 exp 声明的令牌被拒绝：等同于永久凭证")
    void tokenWithoutExpiryIsRejected() {
        String noExpiry = Jwts.builder()
                .claims(Map.of("tid", "t1"))
                .subject("u1")
                .issuer("liangtouwu-auth")
                .issuedAt(new Date())
                .signWith(testKey(), Jwts.SIG.HS256)
                .compact();

        AuthenticationException ex = assertThrows(AuthenticationException.class,
                () -> jwtUtils.verifyToken(noExpiry));
        assertEquals(AuthenticationException.REASON_INVALID_CLAIMS, ex.getReason());
    }

    @Test
    @DisplayName("签发者不匹配的令牌被拒绝")
    void tokenFromWrongIssuerIsRejected() {
        String wrongIssuer = Jwts.builder()
                .claims(Map.of("tid", "t1"))
                .subject("u1")
                .issuer("some-other-service")
                .issuedAt(new Date())
                .expiration(new Date(System.currentTimeMillis() + 3600_000L))
                .signWith(testKey(), Jwts.SIG.HS256)
                .compact();

        assertThrows(AuthenticationException.class, () -> jwtUtils.verifyToken(wrongIssuer));
    }

    @Test
    @DisplayName("无签名令牌 (alg=none) 被拒绝")
    void unsignedTokenIsRejected() {
        String unsigned = Jwts.builder()
                .claims(Map.of("tid", "t1"))
                .subject("attacker")
                .issuer("liangtouwu-auth")
                .expiration(new Date(System.currentTimeMillis() + 3600_000L))
                .compact();

        assertThrows(AuthenticationException.class, () -> jwtUtils.verifyToken(unsigned));
    }

    @Test
    @DisplayName("空令牌以 missing_token 拒绝")
    void emptyTokenIsRejected() {
        AuthenticationException ex = assertThrows(AuthenticationException.class,
                () -> jwtUtils.verifyToken("   "));
        assertEquals(AuthenticationException.REASON_MISSING_TOKEN, ex.getReason());
        assertThrows(AuthenticationException.class, () -> jwtUtils.verifyToken(null));
    }

    @Test
    @DisplayName("结构损坏的令牌被拒绝而非抛出未受控异常")
    void malformedTokenIsRejected() {
        AuthenticationException ex = assertThrows(AuthenticationException.class,
                () -> jwtUtils.verifyToken("not.a.jwt"));
        assertEquals(AuthenticationException.REASON_INVALID_TOKEN, ex.getReason());
    }

    // ------------------------------------------------------------------
    // 跨栈一致性
    // ------------------------------------------------------------------

    @Test
    @DisplayName("长密钥仍固定使用 HS256，避免与 Python 端算法不一致")
    void longSecretStillSignsWithHs256() {
        // Keys.hmacShaKeyFor() 会把 64 字节以上的密钥推断为 HS512，Python 端按
        // HS256 校验时会直接拒绝。这里断言算法不随密钥长度漂移。
        authProperties.getJwt().setSecret("x".repeat(96));
        String token = jwtUtils.generateToken("u1", "t1", Roles.ADMIN);

        String headerJson = new String(java.util.Base64.getUrlDecoder()
                .decode(token.split("\\.")[0]), StandardCharsets.UTF_8);
        assertTrue(headerJson.contains("HS256"),
                "预期头部算法为 HS256，实际: " + headerJson);
        assertEquals("u1", jwtUtils.verifyToken(token).getUserId());
    }

    @Test
    @DisplayName("perms 以逗号分隔字符串形式出现时同样能解析（兼容 Python 端宽容度）")
    void commaSeparatedPermissionsAreParsed() {
        String token = Jwts.builder()
                .claims(Map.of("tid", "t1", "perms", "pig:read,alert:publish"))
                .subject("u1")
                .issuer("liangtouwu-auth")
                .issuedAt(new Date())
                .expiration(new Date(System.currentTimeMillis() + 3600_000L))
                .signWith(testKey(), Jwts.SIG.HS256)
                .compact();

        assertEquals(List.of("pig:read", "alert:publish"),
                jwtUtils.verifyToken(token).getPermissions());
    }

    @Test
    @DisplayName("tenant_id 别名声明可被识别")
    void tenantIdAliasIsAccepted() {
        String token = Jwts.builder()
                .claims(Map.of("tenant_id", "tenant_alias"))
                .subject("u1")
                .issuer("liangtouwu-auth")
                .issuedAt(new Date())
                .expiration(new Date(System.currentTimeMillis() + 3600_000L))
                .signWith(testKey(), Jwts.SIG.HS256)
                .compact();

        assertEquals("tenant_alias", jwtUtils.verifyToken(token).getTenantId());
    }

    @Test
    @DisplayName("身份的 toString 不泄露 tokenId 与权限明细")
    void toStringDoesNotLeakTokenDetails() {
        String token = jwtUtils.generateToken("u1", "t1", Roles.ADMIN,
                List.of("secret:permission"), "web");
        VerifiedIdentity identity = jwtUtils.verifyToken(token);

        String rendered = identity.toString();
        assertFalse(rendered.contains(identity.getTokenId()));
        assertFalse(rendered.contains("secret:permission"));
    }

    private SecretKeySpec testKey() {
        return new SecretKeySpec(
                authProperties.getJwt().getSecret().getBytes(StandardCharsets.UTF_8),
                "HmacSHA256");
    }
}

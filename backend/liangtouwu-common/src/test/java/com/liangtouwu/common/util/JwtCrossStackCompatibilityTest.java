package com.liangtouwu.common.util;

import com.liangtouwu.common.security.AuthProperties;
import com.liangtouwu.common.security.Roles;
import com.liangtouwu.common.security.VerifiedIdentity;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * 跨栈令牌互认测试 (Java &lt;-&gt; Python)
 * =====================================
 * Java 与 Python 两侧各自独立实现了同一套 JWT 声明契约，这类"双实现共享格式"
 * 的组合最典型的失效方式是：两侧单元测试各自全绿，但互相不认对方的令牌。
 *
 * <p>因此这里固化一枚<b>真实由 PyJWT 签发</b>的令牌
 * （{@code ai-service/pigbot-dsh/security/auth.py} 的 {@code mint_token}），
 * 断言 Java 端能够完整解析。任一侧修改声明名、算法或密钥派生方式，此测试即失败。
 *
 * <p>反向验证（Java 签发 -&gt; Python 校验）由
 * {@code ai-service/pigbot-dsh/tests/test_java_token_interop.py} 覆盖，
 * 两者共用下面这个测试密钥。
 */
class JwtCrossStackCompatibilityTest {

    /**
     * 两侧互认测试共用的密钥。
     *
     * <p>与 {@code JwtUtilsTest.TEST_SECRET} 及 Python 侧
     * {@code tests/conftest.py} 的 {@code TEST_JWT_SECRET} 保持一致。
     * 仅用于测试，从不出现在任何运行时配置中。
     */
    static final String SHARED_TEST_SECRET = "liangtouwu_unit_test_signing_secret_key_v1";

    static final String SHARED_TEST_ISSUER = "liangtouwu-auth";

    /**
     * 由 PyJWT 实际签发的令牌，有效期十年（避免测试因时间流逝而失效）。
     *
     * <p>生成命令：
     * <pre>
     * PIGBOT_JWT_SECRET="liangtouwu_unit_test_signing_secret_key_v1" \
     * PIGBOT_JWT_ISSUER="liangtouwu-auth" python -c "
     *   from security.auth import mint_token
     *   print(mint_token('py_user_42','tenant_py_01',role='TECHNICIAN',
     *                    permissions=['pig:read','iot:dispatch'],
     *                    channel='voice',ttl_seconds=315360000))"
     * </pre>
     */
    private static final String PYTHON_MINTED_TOKEN =
            "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9"
            + ".eyJzdWIiOiJweV91c2VyXzQyIiwidGlkIjoidGVuYW50X3B5XzAxIiwicm9sZSI6IlRFQ0hOSUNJQU4i"
            + "LCJwZXJtcyI6WyJwaWc6cmVhZCIsImlvdDpkaXNwYXRjaCJdLCJjaGFubmVsIjoidm9pY2UiLCJpYXQi"
            + "OjE3ODgyMzQ1NjEsImV4cCI6MjEwMzU5NDU2MSwianRpIjoiNzI5NmRlNjFmMDNiNDRmNjkyMTBkN2Nj"
            + "NDExODY4ZjIiLCJpc3MiOiJsaWFuZ3RvdXd1LWF1dGgifQ"
            + ".HxYv4wG5_Sx7Ipd5PsSX_hBpMbjbngaqqhl_86Vrnd8";

    private JwtUtils jwtUtils;

    @BeforeEach
    void setUp() {
        AuthProperties properties = new AuthProperties();
        properties.getJwt().setSecret(SHARED_TEST_SECRET);
        properties.getJwt().setIssuer(SHARED_TEST_ISSUER);
        jwtUtils = new JwtUtils(properties);
    }

    @Test
    @DisplayName("Python (PyJWT) 签发的令牌可被 Java 端完整解析")
    void javaAcceptsPythonMintedToken() {
        VerifiedIdentity identity = jwtUtils.verifyToken(PYTHON_MINTED_TOKEN);

        assertEquals("py_user_42", identity.getUserId(), "sub -> userId");
        assertEquals("tenant_py_01", identity.getTenantId(), "tid -> tenantId");
        assertEquals(Roles.TECHNICIAN, identity.getRole(), "role 声明");
        assertEquals(List.of("pig:read", "iot:dispatch"), identity.getPermissions(),
                "perms 列表应逐项保留");
        assertEquals("voice", identity.getChannel(), "channel 声明");
        assertEquals("7296de61f03b44f69210d7cc411868f2", identity.getTokenId(), "jti 声明");
        assertTrue(identity.isVerified());
    }

    @Test
    @DisplayName("Java 签发的令牌结构与 Python 端校验要求一致")
    void javaMintedTokenSatisfiesPythonRequirements() {
        // Python 端 verify_token() 的硬性要求：HS256 头部、sub、tid、exp 齐备，
        // 且 iss 与配置匹配。这里直接对头部与载荷断言，等价于在 Java 侧复述
        // Python 的校验前置条件——真正的反向校验在 Python 测试中执行。
        String token = jwtUtils.generateToken("java_user_7", "tenant_java_9",
                Roles.ADMIN, List.of("farm:stats"), "api");

        String[] parts = token.split("\\.");
        assertEquals(3, parts.length, "必须是三段式 JWS");

        String header = decode(parts[0]);
        String payload = decode(parts[1]);

        assertTrue(header.contains("\"HS256\""), "头部算法: " + header);
        assertTrue(payload.contains("\"sub\":\"java_user_7\""), payload);
        assertTrue(payload.contains("\"tid\":\"tenant_java_9\""), payload);
        assertTrue(payload.contains("\"role\":\"ADMIN\""), payload);
        assertTrue(payload.contains("\"channel\":\"api\""), payload);
        assertTrue(payload.contains("\"exp\":"), payload);
        assertTrue(payload.contains("\"jti\":"), payload);
        assertTrue(payload.contains("\"iss\":\"" + SHARED_TEST_ISSUER + "\""), payload);
    }

    private static String decode(String segment) {
        return new String(java.util.Base64.getUrlDecoder().decode(segment),
                java.nio.charset.StandardCharsets.UTF_8);
    }
}

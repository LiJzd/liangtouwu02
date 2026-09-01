package com.liangtouwu.common.security;

import com.liangtouwu.common.util.JwtUtils;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Bean;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.web.servlet.MockMvc;

import java.time.Instant;
import java.util.concurrent.atomic.AtomicInteger;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * 令牌吊销在过滤链上的行为
 * =====================================
 * 名单实现本身的正确性由 {@code InMemoryTokenDenylistTest} 与
 * {@code JdbcTokenDenylistTest} 覆盖。这里要证明的是另一件事：
 * <b>吊销检查真的挂在了请求路径上</b>，且失败方向正确。
 *
 * <p>这个区分不是多余的。整个认证改造的起点就是"{@code JwtUtils} 一直存在，
 * 只是没有任何代码调用它"——一个单元测试全绿、实际毫无作用的组件。
 */
@SpringBootTest(classes = TokenRevocationFilterTest.TestApp.class)
@AutoConfigureMockMvc
@TestPropertySource(properties = {
        "liangtouwu.auth.mode=jwt",
        "liangtouwu.auth.jwt.secret=liangtouwu_revocation_test_signing_secret_v1",
        "liangtouwu.auth.jwt.issuer=liangtouwu-auth",
        "liangtouwu.auth.cors.allowed-origins=http://localhost:5173",
})
class TokenRevocationFilterTest {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private JwtUtils jwtUtils;

    @Autowired
    private ControllableDenylist denylist;

    @Autowired
    private JwtAuthenticationFilter filterUnderTest;

    @BeforeEach
    void reset() {
        denylist.reset();
    }

    private String token() {
        return jwtUtils.generateToken("farmer_01", "tenant_alpha", Roles.FARMER);
    }

    // ------------------------------------------------------------------
    // 正常路径
    // ------------------------------------------------------------------

    @Test
    @DisplayName("未吊销的有效令牌照常放行")
    void validTokenPasses() throws Exception {
        mockMvc.perform(get("/protected/data").header("Authorization", "Bearer " + token()))
                .andExpect(status().isOk())
                .andExpect(content().string(
                        org.hamcrest.Matchers.containsString(SecurityTestEndpoints.SENTINEL)));
    }

    @Test
    @DisplayName("每个已认证请求都会查一次吊销名单，检查没有被短路掉")
    void denylistIsConsultedOnEveryRequest() throws Exception {
        String bearer = "Bearer " + token();
        mockMvc.perform(get("/protected/data").header("Authorization", bearer))
                .andExpect(status().isOk());
        mockMvc.perform(get("/protected/data").header("Authorization", bearer))
                .andExpect(status().isOk());

        assertEquals(2, denylist.queries.get(),
                "吊销检查未在每个请求上执行，名单更新后旧令牌可能继续可用");
    }

    // ------------------------------------------------------------------
    // 吊销生效
    // ------------------------------------------------------------------

    @Test
    @DisplayName("令牌被吊销后，同一枚令牌立刻不再被接受")
    void revokedTokenIsRejected() throws Exception {
        String raw = token();
        String bearer = "Bearer " + raw;

        // 吊销前可用——否则下面的 401 可能来自别的原因。
        mockMvc.perform(get("/protected/data").header("Authorization", bearer))
                .andExpect(status().isOk());

        denylist.revokeAll();

        mockMvc.perform(get("/protected/data").header("Authorization", bearer))
                .andExpect(status().isUnauthorized())
                .andExpect(content().string(org.hamcrest.Matchers.not(
                        org.hamcrest.Matchers.containsString(SecurityTestEndpoints.SENTINEL))));
    }

    @Test
    @DisplayName("吊销按 jti 生效，不影响同一用户的其他令牌")
    void revocationIsPerToken() throws Exception {
        String keep = jwtUtils.generateToken("farmer_01", "tenant_alpha", Roles.FARMER);
        String drop = jwtUtils.generateToken("farmer_01", "tenant_alpha", Roles.FARMER);

        denylist.revoke(jwtUtils.verifyToken(drop).getTokenId(), "farmer_01",
                "tenant_alpha", TokenDenylist.REASON_LOGOUT, Instant.now().plusSeconds(600));

        mockMvc.perform(get("/protected/data").header("Authorization", "Bearer " + drop))
                .andExpect(status().isUnauthorized());
        mockMvc.perform(get("/protected/data").header("Authorization", "Bearer " + keep))
                .andExpect(status().isOk());
    }

    // ------------------------------------------------------------------
    // 失败方向
    // ------------------------------------------------------------------

    @Test
    @DisplayName("名单不可查询时拒绝请求，而不是当作未吊销放行")
    void denylistUnavailableRejectsRequest() throws Exception {
        denylist.breakStorage();

        mockMvc.perform(get("/protected/data").header("Authorization", "Bearer " + token()))
                .andExpect(status().isUnauthorized())
                .andExpect(content().string(org.hamcrest.Matchers.not(
                        org.hamcrest.Matchers.containsString(SecurityTestEndpoints.SENTINEL))));
    }

    @Test
    @DisplayName("名单不可查询不影响登录接口，否则会陷入无法重新登录的死锁")
    void denylistUnavailableStillAllowsLogin() throws Exception {
        denylist.breakStorage();

        mockMvc.perform(org.springframework.test.web.servlet.request.MockMvcRequestBuilders
                        .post("/auth/login"))
                .andExpect(status().isOk());
    }

    @Test
    @DisplayName("存储恢复后无需重启即恢复放行，故障不会固化")
    void recoversAfterStorageComesBack() throws Exception {
        String bearer = "Bearer " + token();
        denylist.breakStorage();
        mockMvc.perform(get("/protected/data").header("Authorization", bearer))
                .andExpect(status().isUnauthorized());

        denylist.reset();
        mockMvc.perform(get("/protected/data").header("Authorization", bearer))
                .andExpect(status().isOk());
    }

    @Test
    @DisplayName("过滤器解析到的名单就是容器里的那一个，而非静默退回进程内实现")
    void containerDenylistIsTheOneInUse() {
        assertTrue(filterUnderTest.denylist() instanceof ControllableDenylist,
                "过滤器用的不是容器提供的实现，吊销将不生效: "
                        + filterUnderTest.denylist().getClass().getName());
    }

    // ------------------------------------------------------------------
    // 测试替身
    // ------------------------------------------------------------------

    /**
     * 可控名单。
     *
     * <p>不用 Mockito：这里需要在同一个 Spring 上下文里跨多个请求改变行为，
     * 一个显式的替身比 {@code @MockBean} 的存根重置更容易读，也不会因为
     * {@code @MockBean} 重建上下文而拖慢整个套件。
     */
    static class ControllableDenylist implements TokenDenylist {

        final AtomicInteger queries = new AtomicInteger();
        private volatile boolean revokeEverything;
        private volatile boolean storageBroken;
        private final java.util.Set<String> revoked =
                java.util.concurrent.ConcurrentHashMap.newKeySet();

        void reset() {
            queries.set(0);
            revokeEverything = false;
            storageBroken = false;
            revoked.clear();
        }

        void revokeAll() {
            revokeEverything = true;
        }

        void breakStorage() {
            storageBroken = true;
        }

        @Override
        public boolean isRevoked(String jti) {
            queries.incrementAndGet();
            if (storageBroken) {
                throw new TokenDenylistUnavailableException("模拟存储故障", null);
            }
            return revokeEverything || revoked.contains(jti);
        }

        @Override
        public boolean isRevoked(String jti, String userId, Long sessionStartedAt) {
            // 该测试未使用账号级下线，退回单参数版本
            return isRevoked(jti);
        }

        @Override
        public void revoke(String jti, String userId, String tenantId, String reason,
                           Instant expiresAt) {
            revoked.add(jti);
        }

        @Override
        public void revokeUserSessions(String userId, String tenantId, Instant notBefore,
                                       String reason, Instant expiresAt) {
            // 本测试未覆盖账号级下线，留空即可
        }

        @Override
        public int purgeExpired() {
            return 0;
        }
    }

    @SpringBootApplication(scanBasePackages = "com.liangtouwu.common")
    static class TestApp {

        @Bean
        ControllableDenylist controllableDenylist() {
            return new ControllableDenylist();
        }
    }
}

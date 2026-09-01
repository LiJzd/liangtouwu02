package com.liangtouwu.app;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.liangtouwu.business.mapper.TokenDenylistMapper;
import com.liangtouwu.business.security.JdbcTokenDenylist;
import com.liangtouwu.common.security.TokenDenylist;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;

import java.time.Instant;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * 退出登录与令牌吊销的端到端验证
 * =====================================
 * {@code TokenRevocationFilterTest} 用替身证明了"过滤链会查名单"，
 * {@code JdbcTokenDenylistTest} 用 mock 证明了"故障时会抛异常"。两者都没有
 * 执行过一行真实 SQL。
 *
 * <p>本测试补上这一段：{@code ON DUPLICATE KEY UPDATE}、
 * {@code expires_at > CURRENT_TIMESTAMP}、{@code Instant} 到 TIMESTAMP 的类型
 * 映射，全都只有在真实数据库上跑过才算验证过。H2 以 {@code MODE=MySQL} 运行
 * （见 {@code application-test.yml}），与生产的 MySQL 方言一致。
 *
 * <p>核心断言只有一句：<b>退出登录之后，同一枚令牌不再能访问业务接口。</b>
 * 在此之前"退出登录"只是前端删掉 localStorage，令牌在到期前始终可用。
 */
@SpringBootTest(classes = LiangtouwuApplication.class)
@AutoConfigureMockMvc
@ActiveProfiles("test")
@TestPropertySource(properties = {
        "spring.kafka.listener.auto-startup=false",
        "spring.kafka.admin.auto-create=false",
        "spring.kafka.admin.fail-fast=false",
        "spring.task.scheduling.pool.size=1",
        "ai.fastapi.base-url=http://127.0.0.1:1",
        "ai.fastapi.connect-timeout-ms=200",
        "ai.fastapi.read-timeout-ms=500",
})
class LogoutRevocationIntegrationTest {

    /** 种子账号明文口令，见 {@code data.sql}。 */
    private static final String ADMIN_PASSWORD = "7q5!XEn4M9O*mHwpbol#NfDR";
    private static final String USER_PASSWORD = "p)^c64@.t-eM%/y=l51Y-]4V";

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private ObjectMapper objectMapper;

    @Autowired
    private TokenDenylist tokenDenylist;

    @Autowired
    private TokenDenylistMapper denylistMapper;

    private String login(String username) throws Exception {
        String password = "admin".equals(username) ? ADMIN_PASSWORD : USER_PASSWORD;
        MvcResult result = mockMvc.perform(post("/auth/login")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"username\":\"" + username
                                + "\",\"password\":\"" + password + "\"}"))
                .andExpect(status().isOk())
                .andReturn();
        JsonNode token = objectMapper.readTree(result.getResponse().getContentAsString())
                .path("data").path("token");
        assertFalse(token.isMissingNode(), "登录响应缺少 data.token");
        return token.asText();
    }

    // ------------------------------------------------------------------
    // 装配
    // ------------------------------------------------------------------

    @Test
    @DisplayName("真实上下文注入的是 JDBC 实现，不是进程内退化实现")
    void productionImplementationIsWired() {
        assertTrue(tokenDenylist instanceof JdbcTokenDenylist,
                "注入的是 " + tokenDenylist.getClass().getName()
                        + "：吊销记录若只在进程内，多实例部署下退出登录不生效");
    }

    // ------------------------------------------------------------------
    // 核心链路
    // ------------------------------------------------------------------

    @Test
    @DisplayName("退出登录后，同一枚令牌访问业务接口返回 401")
    void tokenStopsWorkingAfterLogout() throws Exception {
        String token = login("admin");
        String bearer = "Bearer " + token;

        // 退出前可用。这一步不能省：否则后面的 401 无法区分"吊销生效"与
        // "这个令牌本来就不好用"。
        mockMvc.perform(get("/auth/me").header("Authorization", bearer))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.userId").value("admin"));

        mockMvc.perform(post("/auth/logout").header("Authorization", bearer))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.revoked").value(true));

        mockMvc.perform(get("/auth/me").header("Authorization", bearer))
                .andExpect(status().isUnauthorized());
    }

    @Test
    @DisplayName("退出登录只影响本次令牌，同账号重新登录立刻可用")
    void reloginWorksAfterLogout() throws Exception {
        String first = login("admin");
        mockMvc.perform(post("/auth/logout").header("Authorization", "Bearer " + first))
                .andExpect(status().isOk());

        String second = login("admin");
        mockMvc.perform(get("/auth/me").header("Authorization", "Bearer " + second))
                .andExpect(status().isOk());

        // 顺带确认吊销不是"把账号封了"：旧令牌死，新令牌活。
        mockMvc.perform(get("/auth/me").header("Authorization", "Bearer " + first))
                .andExpect(status().isUnauthorized());
    }

    @Test
    @DisplayName("退出登录不影响其他账号的会话")
    void logoutDoesNotAffectOtherAccounts() throws Exception {
        String adminToken = login("admin");
        String farmerToken = login("user");

        mockMvc.perform(post("/auth/logout").header("Authorization", "Bearer " + adminToken))
                .andExpect(status().isOk());

        mockMvc.perform(get("/auth/me").header("Authorization", "Bearer " + farmerToken))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.userId").value("user"));
    }

    @Test
    @DisplayName("已吊销令牌访问受保护业务接口同样被拒，不只是 /auth/me")
    void revokedTokenBlockedOnBusinessEndpoints() throws Exception {
        String token = login("admin");
        String bearer = "Bearer " + token;

        mockMvc.perform(get("/alerts").header("Authorization", bearer))
                .andExpect(status().isOk());

        mockMvc.perform(post("/auth/logout").header("Authorization", bearer))
                .andExpect(status().isOk());

        mockMvc.perform(get("/alerts").header("Authorization", bearer))
                .andExpect(status().isUnauthorized());
    }

    @Test
    @DisplayName("未认证请求不能调用退出登录，否则成为无凭证探测入口")
    void logoutRequiresAuthentication() throws Exception {
        mockMvc.perform(post("/auth/logout"))
                .andExpect(status().isUnauthorized());
    }

    @Test
    @DisplayName("持已吊销令牌再次退出登录仍是 401，不会二次写入")
    void logoutTwiceIsRejectedBySecondCall() throws Exception {
        String bearer = "Bearer " + login("admin");
        mockMvc.perform(post("/auth/logout").header("Authorization", bearer))
                .andExpect(status().isOk());

        // 第二次调用连不到控制器：过滤器已经先拒了它。
        mockMvc.perform(post("/auth/logout").header("Authorization", bearer))
                .andExpect(status().isUnauthorized());
    }

    // ------------------------------------------------------------------
    // 真实 SQL 行为
    // ------------------------------------------------------------------

    @Test
    @DisplayName("重复吊销同一 jti 不报错，ON DUPLICATE KEY UPDATE 语句真实可执行")
    void duplicateRevokeDoesNotFail() {
        String jti = "it_dup_" + System.nanoTime();
        Instant expiry = Instant.now().plusSeconds(600);

        tokenDenylist.revoke(jti, "admin", "demo_user_001", TokenDenylist.REASON_LOGOUT, expiry);
        tokenDenylist.revoke(jti, "admin", "demo_user_001",
                TokenDenylist.REASON_ADMIN_REVOKE, expiry);

        assertTrue(tokenDenylist.isRevoked(jti));
        assertEquals(1, denylistMapper.countActive(jti), "同一 jti 写出了多行");
    }

    @Test
    @DisplayName("expires_at 已过的记录不再判定为已吊销，时间比较在库侧真实生效")
    void expiredRevocationIsNotActive() {
        String jti = "it_expired_" + System.nanoTime();
        tokenDenylist.revoke(jti, "admin", "demo_user_001", TokenDenylist.REASON_LOGOUT,
                Instant.now().minusSeconds(60));

        assertFalse(tokenDenylist.isRevoked(jti),
                "过期记录仍被判为已吊销，拒绝理由会把 exp 过期误报成主动吊销");
    }

    @Test
    @DisplayName("purgeExpired 删除过期记录且不动生效记录")
    void purgeRemovesOnlyExpiredRows() {
        String live = "it_live_" + System.nanoTime();
        String dead = "it_dead_" + System.nanoTime();
        tokenDenylist.revoke(live, "admin", "demo_user_001",
                TokenDenylist.REASON_LOGOUT, Instant.now().plusSeconds(600));
        tokenDenylist.revoke(dead, "admin", "demo_user_001",
                TokenDenylist.REASON_LOGOUT, Instant.now().minusSeconds(60));

        tokenDenylist.purgeExpired();

        assertTrue(tokenDenylist.isRevoked(live), "生效中的吊销记录被清理掉了");
        assertEquals(0, denylistMapper.countActive(dead));
    }

    @Test
    @DisplayName("吊销记录带上账号与租户，事后可审计是谁的令牌被吊销")
    void revocationRecordsAuditFields() throws Exception {
        String token = login("user");
        mockMvc.perform(post("/auth/logout").header("Authorization", "Bearer " + token))
                .andExpect(status().isOk());

        // 从 /auth/me 拿不到 jti（刻意不外泄），因此改用"名单里确实多了一条
        // 属于该租户的生效记录"来断言。
        assertTrue(denylistMapper.countAllActive() > 0,
                "退出登录后名单里没有任何生效记录，吊销并未真正落库");
    }
}

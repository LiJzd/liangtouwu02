package com.liangtouwu.app;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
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

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * 令牌续期的端到端行为
 * =====================================
 * 服务层测试覆盖了绝对上限与重新读库。这里覆盖的是只有走完整过滤链才能验证的部分：
 * <b>什么样的令牌换得到新令牌</b>。
 *
 * <p>最要紧的一条是 {@code /auth/refresh} 必须要求已认证。若它被放进白名单，
 * 一枚已吊销或已过期的令牌就能换到新令牌——退出登录与吊销名单会同时失效，
 * 而两者的单元测试仍然全绿。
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
class TokenRefreshIntegrationTest {

    private static final String ADMIN_PASSWORD = "7q5!XEn4M9O*mHwpbol#NfDR";
    private static final String USER_PASSWORD = "p)^c64@.t-eM%/y=l51Y-]4V";

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private ObjectMapper objectMapper;

    private JsonNode loginPayload(String username) throws Exception {
        String password = "admin".equals(username) ? ADMIN_PASSWORD : USER_PASSWORD;
        MvcResult result = mockMvc.perform(post("/auth/login")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"username\":\"" + username
                                + "\",\"password\":\"" + password + "\"}"))
                .andExpect(status().isOk())
                .andReturn();
        return objectMapper.readTree(result.getResponse().getContentAsString()).path("data");
    }

    private String login(String username) throws Exception {
        return loginPayload(username).path("token").asText();
    }

    private JsonNode refresh(String token) throws Exception {
        MvcResult result = mockMvc.perform(post("/auth/refresh")
                        .header("Authorization", "Bearer " + token))
                .andExpect(status().isOk())
                .andReturn();
        return objectMapper.readTree(result.getResponse().getContentAsString()).path("data");
    }

    // ------------------------------------------------------------------
    // 成功路径
    // ------------------------------------------------------------------

    @Test
    @DisplayName("持有效令牌可换到一枚可用的新令牌")
    void refreshReturnsUsableToken() throws Exception {
        String original = login("admin");

        String renewed = refresh(original).path("token").asText();

        assertFalse(renewed.isBlank(), "续期响应里没有令牌");
        assertNotEquals(original, renewed, "返回的还是原令牌，续期没有实际发生");

        mockMvc.perform(get("/auth/me").header("Authorization", "Bearer " + renewed))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.userId").value("admin"));
    }

    @Test
    @DisplayName("续期不改变身份与租户")
    void refreshPreservesIdentity() throws Exception {
        JsonNode before = loginPayload("user");
        JsonNode after = refresh(before.path("token").asText());

        assertEquals(before.path("username").asText(), after.path("username").asText());
        assertEquals(before.path("tenantId").asText(), after.path("tenantId").asText());
        assertEquals(before.path("role").asText(), after.path("role").asText());
    }

    @Test
    @DisplayName("响应同时给出令牌寿命与会话剩余额度，且额度不大于上限")
    void refreshReportsBothBudgets() throws Exception {
        JsonNode payload = refresh(login("admin"));

        long expiresIn = payload.path("expiresIn").asLong();
        long sessionExpiresIn = payload.path("sessionExpiresIn").asLong();

        assertTrue(expiresIn > 0, "expiresIn 缺失，前端无法安排静默续期");
        assertTrue(sessionExpiresIn > 0, "sessionExpiresIn 缺失，前端无法提前提示会话到顶");
        // 会话额度是从首次登录算起的剩余量，不该比单枚令牌的寿命还短——
        // 除非会话确实快到顶了，而这里刚登录。
        assertTrue(sessionExpiresIn >= expiresIn,
                "刚登录就出现会话额度小于令牌寿命，说明两者的语义被弄混了");
    }

    @Test
    @DisplayName("原令牌在续期后仍然可用，避免多标签页互相踢下线")
    void originalTokenStaysValidAfterRefresh() throws Exception {
        String original = login("admin");
        refresh(original);

        // 刻意不在续期时吊销旧令牌：两个标签页几乎同时续期是常态，
        // 立即吊销会让其中一个被无故登出。旧令牌自然到期即可。
        mockMvc.perform(get("/auth/me").header("Authorization", "Bearer " + original))
                .andExpect(status().isOk());
    }

    @Test
    @DisplayName("续期得到的令牌可以再次续期")
    void renewedTokenCanBeRenewedAgain() throws Exception {
        String first = refresh(login("admin")).path("token").asText();
        String second = refresh(first).path("token").asText();

        mockMvc.perform(get("/auth/me").header("Authorization", "Bearer " + second))
                .andExpect(status().isOk());
    }

    // ------------------------------------------------------------------
    // 谁换不到新令牌
    // ------------------------------------------------------------------

    @Test
    @DisplayName("未认证请求不能续期：放开它等于给所有过期令牌一条后门")
    void refreshRequiresAuthentication() throws Exception {
        mockMvc.perform(post("/auth/refresh"))
                .andExpect(status().isUnauthorized());
    }

    @Test
    @DisplayName("续期请求由过滤链拒绝，而不是靠控制器兜底")
    void refreshIsRefusedByTheFilterChainNotTheController() throws Exception {
        // 两处都会拒绝：过滤链因为路径需要认证，控制器因为拿不到已验证身份。
        // 只断言 401 无法区分二者——把 /auth/refresh 误加进 PUBLIC_PATHS 时，
        // 状态码依然是 401，测试照样全绿。
        //
        // 两条路径的措辞不同，据此可以确认是哪一层挡下的。这里要求是过滤链：
        // 控制器兜底只是第二道防线，不该是唯一那道。
        MvcResult result = mockMvc.perform(post("/auth/refresh"))
                .andExpect(status().isUnauthorized())
                .andReturn();

        String message = objectMapper.readTree(result.getResponse().getContentAsString())
                .path("message").asText();
        assertTrue(message.contains("未认证"),
                "401 来自控制器而非过滤链，说明 /auth/refresh 被放进了白名单。实际措辞: "
                        + message);
    }

    @Test
    @DisplayName("伪造签名的令牌不能续期")
    void forgedTokenCannotRefresh() throws Exception {
        String forged = login("admin") + "tampered";
        mockMvc.perform(post("/auth/refresh").header("Authorization", "Bearer " + forged))
                .andExpect(status().isUnauthorized());
    }

    @Test
    @DisplayName("已吊销的令牌不能续期，否则退出登录可被绕过")
    void revokedTokenCannotRefresh() throws Exception {
        String token = login("admin");
        mockMvc.perform(post("/auth/logout").header("Authorization", "Bearer " + token))
                .andExpect(status().isOk());

        // 若吊销检查漏掉了续期这条路径，退出登录就可被绕过：拿着刚吊销的令牌
        // 换一枚新的即可恢复访问，而吊销名单自身的测试仍然全绿。
        mockMvc.perform(post("/auth/refresh").header("Authorization", "Bearer " + token))
                .andExpect(status().isUnauthorized());
    }

    @Test
    @DisplayName("续期得到的令牌同样受吊销约束")
    void renewedTokenIsStillRevocable() throws Exception {
        String renewed = refresh(login("admin")).path("token").asText();

        mockMvc.perform(post("/auth/logout").header("Authorization", "Bearer " + renewed))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.revoked").value(true));

        mockMvc.perform(get("/auth/me").header("Authorization", "Bearer " + renewed))
                .andExpect(status().isUnauthorized());
    }
}

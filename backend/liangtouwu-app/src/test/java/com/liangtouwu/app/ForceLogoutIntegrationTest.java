package com.liangtouwu.app;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.liangtouwu.business.mapper.TokenDenylistMapper;
import com.liangtouwu.common.security.TokenDenylist;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;

import java.time.Instant;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * 管理员强制下线的端到端验证
 * =====================================
 * {@code ForceLogoutTest} 用 {@code InMemoryTokenDenylist} 覆盖了权限边界与
 * 判定逻辑，{@code JdbcTokenDenylistTest} 用 mock 覆盖了故障方向。两者都没有
 * 让账号级截止点这条链路执行过一行真实 SQL——补这条测试之前，
 * {@code user_session_cutoff} 表上的 {@code GREATEST}、{@code BIGINT} 与
 * {@code TIMESTAMP} 两种时间表示的混用、以及
 * {@code countActiveRevocations} 里那个子查询，全都只在代码评审里成立过。
 *
 * <p>这段缺口是有分量的：强制下线是"账号已失陷，立刻断掉"时用的手段，而它是
 * 整个认证体系里唯一没有真实数据库证据的一条路径。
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
class ForceLogoutIntegrationTest {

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

    @Autowired
    private JdbcTemplate jdbcTemplate;

    /**
     * 清掉本类写下的下线截止点。
     *
     * <p>不是例行卫生，是必须的：本类会对共享种子账号 {@code user} 写下真实的截止点，
     * 有效期 8 小时。Spring 测试上下文与 H2 库在同一次运行内跨测试类复用，于是记录
     * 会留到后面的测试类。凡在<b>同一秒内</b>登录 {@code user} 的测试都会拿到一枚
     * 立即失效的令牌——这正是本类要验证的语义，但在别处表现为随机 401。
     *
     * <p>这不是假设：{@code LogoutRevocationIntegrationTest} 的
     * {@code logoutDoesNotAffectOtherAccounts} 与 {@code revocationRecordsAuditFields}
     * 已经因此在一次全量运行里失败过，单独跑却是通过的。
     */
    @AfterEach
    void clearSessionCutoffs() {
        jdbcTemplate.update("DELETE FROM user_session_cutoff");
    }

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

    private MvcResult forceLogout(String adminBearer, String targetUserId) throws Exception {
        return mockMvc.perform(post("/auth/force-logout")
                        .header("Authorization", adminBearer)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"userId\":\"" + targetUserId + "\"}"))
                .andReturn();
    }

    // ------------------------------------------------------------------
    // 核心链路
    // ------------------------------------------------------------------

    @Test
    @DisplayName("被下线账号的令牌立即失效，且截止点确实落到了库里")
    void forcedLogoutTokenStopsWorkingAndPersists() throws Exception {
        String victimToken = login("user");
        String victimBearer = "Bearer " + victimToken;
        String adminBearer = "Bearer " + login("admin");

        // 下线前可用。不能省：否则后面的 401 无法区分"下线生效"与"这枚令牌本来就不好用"。
        mockMvc.perform(get("/auth/me").header("Authorization", victimBearer))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.userId").value("user"));

        mockMvc.perform(post("/auth/force-logout")
                        .header("Authorization", adminBearer)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"userId\":\"user\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.userId").value("user"))
                .andExpect(jsonPath("$.data.operator").value("admin"));

        // 真实 SQL 的证据：截止点作为 BIGINT epoch 秒写进去，能再查出来。
        Long cutoff = denylistMapper.findActiveCutoff("user");
        assertNotNull(cutoff, "user_session_cutoff 里没有记录：下线只发生在进程内存里");
        assertTrue(cutoff <= Instant.now().getEpochSecond() + 5,
                "截止点落在了未来：not_before 的时间单位或类型映射有问题，cutoff=" + cutoff);

        mockMvc.perform(get("/auth/me").header("Authorization", victimBearer))
                .andExpect(status().isUnauthorized());
    }

    @Test
    @DisplayName("下线后用旧令牌续期同样被拒，不能靠换新令牌绕过")
    void renewalBlockedAfterForcedLogout() throws Exception {
        String victimBearer = "Bearer " + login("user");
        String adminBearer = "Bearer " + login("admin");

        // 下线前可续期。
        mockMvc.perform(post("/auth/refresh").header("Authorization", victimBearer))
                .andExpect(status().isOk());

        forceLogout(adminBearer, "user");

        // 续期若走通，被下线的账号可以无限延续会话，截止点形同不存在。
        mockMvc.perform(post("/auth/refresh").header("Authorization", victimBearer))
                .andExpect(status().isUnauthorized());
    }

    @Test
    @DisplayName("下线只作用于目标账号，操作者自己的会话不受影响")
    void forcedLogoutDoesNotAffectOperator() throws Exception {
        String adminBearer = "Bearer " + login("admin");
        forceLogout(adminBearer, "user");

        mockMvc.perform(get("/auth/me").header("Authorization", adminBearer))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.userId").value("admin"));
    }

    @Test
    @DisplayName("下线后重新登录立刻可用：这是下线而非封号")
    void reloginWorksAfterForcedLogout() throws Exception {
        String adminBearer = "Bearer " + login("admin");
        String staleBearer = "Bearer " + login("user");

        forceLogout(adminBearer, "user");
        mockMvc.perform(get("/auth/me").header("Authorization", staleBearer))
                .andExpect(status().isUnauthorized());

        // 截止点取的是 Instant.now()，而重新登录的会话起点在其之后，因此新令牌可用。
        // 同秒登录会拿到一枚立即失效的令牌，故等到下一秒再登，还原真实的人工节奏。
        Thread.sleep(1100);
        mockMvc.perform(get("/auth/me").header("Authorization", "Bearer " + login("user")))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.userId").value("user"));
    }

    // ------------------------------------------------------------------
    // 权限边界
    // ------------------------------------------------------------------

    @Test
    @DisplayName("非管理员调用被拒，且不留下任何截止点")
    void nonAdminCannotForceLogout() throws Exception {
        String farmerBearer = "Bearer " + login("user");

        MvcResult result = forceLogout(farmerBearer, "admin");
        assertTrue(result.getResponse().getStatus() == 401
                        || result.getResponse().getStatus() == 403,
                "FARMER 调用强制下线返回了 " + result.getResponse().getStatus()
                        + "：普通账号可以下线管理员");

        assertNull(denylistMapper.findActiveCutoff("admin"),
                "调用被拒却仍写下了截止点：管理员会被一个无权限的请求下线");
    }

    @Test
    @DisplayName("未认证调用被拒，否则成为无凭证的拒绝服务入口")
    void unauthenticatedCannotForceLogout() throws Exception {
        mockMvc.perform(post("/auth/force-logout")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"userId\":\"admin\"}"))
                .andExpect(status().isUnauthorized());

        assertNull(denylistMapper.findActiveCutoff("admin"));
    }

    // ------------------------------------------------------------------
    // 真实 SQL 行为
    // ------------------------------------------------------------------

    @Test
    @DisplayName("重复下线同一账号只留一行，且截止点单调不回退")
    void repeatedCutoffKeepsSingleRowAndNeverMovesBackward() {
        String user = "it_cutoff_" + System.nanoTime();
        Instant later = Instant.now();
        Instant earlier = later.minusSeconds(600);

        tokenDenylist.revokeUserSessions(user, "demo_user_001", later,
                TokenDenylist.REASON_ADMIN_REVOKE, later.plusSeconds(28800));
        Long afterFirst = denylistMapper.findActiveCutoff(user);
        assertEquals(later.getEpochSecond(), afterFirst);

        // 再写一个更早的截止点。GREATEST 必须挡住它：往回挪会让刚被下线的会话
        // 重新可用，而这正是时钟回拨或乱序调用会造成的事。
        tokenDenylist.revokeUserSessions(user, "demo_user_001", earlier,
                TokenDenylist.REASON_COMPROMISED, earlier.plusSeconds(28800));

        assertEquals(later.getEpochSecond(), denylistMapper.findActiveCutoff(user),
                "截止点被一个更早的下线请求挪回去了：期间开始的会话重新可用");
    }

    @Test
    @DisplayName("expires_at 已过的下线记录不再生效，时间比较在库侧真实成立")
    void expiredCutoffIsNotActive() {
        String user = "it_cutoff_expired_" + System.nanoTime();
        Instant notBefore = Instant.now();

        tokenDenylist.revokeUserSessions(user, "demo_user_001", notBefore,
                TokenDenylist.REASON_ADMIN_REVOKE, Instant.now().minusSeconds(60));

        assertNull(denylistMapper.findActiveCutoff(user),
                "过期的下线记录仍被算作生效：该账号将永远无法登录");
        assertFalse(tokenDenylist.isRevoked(null, user, notBefore.getEpochSecond()));
    }

    @Test
    @DisplayName("会话起点与截止点同秒时判定为已失效")
    void sessionStartedInSameSecondIsRevoked() {
        String user = "it_cutoff_same_" + System.nanoTime();
        long now = Instant.now().getEpochSecond();

        tokenDenylist.revokeUserSessions(user, "demo_user_001", Instant.ofEpochSecond(now),
                TokenDenylist.REASON_ADMIN_REVOKE, Instant.ofEpochSecond(now).plusSeconds(28800));

        // 与 InMemoryTokenDenylist 必须同号。ses 与 not_before 都只到秒，同秒无从
        // 判断先后，取拒绝；若这里放行而内存实现拒绝，同一枚令牌换存储后结论相反。
        assertTrue(tokenDenylist.isRevoked(null, user, now),
                "SQL 侧放行了同秒会话：强制下线在该秒内签发的令牌上静默失效");
        assertFalse(tokenDenylist.isRevoked(null, user, now + 1),
                "截止点之后开始的会话被误拒：下线等于把账号封死");
    }

    @Test
    @DisplayName("缺少 ses 声明的令牌在存在下线记录时一律被拒")
    void tokenWithoutSessionStartIsRevoked() {
        String user = "it_cutoff_noses_" + System.nanoTime();
        tokenDenylist.revokeUserSessions(user, "demo_user_001", Instant.now(),
                TokenDenylist.REASON_ADMIN_REVOKE, Instant.now().plusSeconds(28800));

        assertTrue(tokenDenylist.isRevoked(null, user, null),
                "无 ses 的旧令牌绕过了强制下线");
    }

    @Test
    @DisplayName("purgeExpired 清掉过期下线记录，不动生效中的")
    void purgeRemovesOnlyExpiredCutoffs() {
        String live = "it_cutoff_live_" + System.nanoTime();
        String dead = "it_cutoff_dead_" + System.nanoTime();

        tokenDenylist.revokeUserSessions(live, "demo_user_001", Instant.now(),
                TokenDenylist.REASON_ADMIN_REVOKE, Instant.now().plusSeconds(600));
        tokenDenylist.revokeUserSessions(dead, "demo_user_001", Instant.now(),
                TokenDenylist.REASON_ADMIN_REVOKE, Instant.now().minusSeconds(60));

        tokenDenylist.purgeExpired();

        assertNotNull(denylistMapper.findActiveCutoff(live), "生效中的下线记录被清掉了");
        assertNull(denylistMapper.findActiveCutoff(dead), "过期的下线记录没有被清理，表会无界增长");
    }
}

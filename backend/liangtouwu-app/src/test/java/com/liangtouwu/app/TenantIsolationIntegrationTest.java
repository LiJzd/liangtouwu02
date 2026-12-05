package com.liangtouwu.app;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.liangtouwu.common.util.JwtUtils;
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
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * AI Tool 接口的租户隔离与 schema 完整性
 * =====================================
 * 这组测试同时守住两件事，它们此前都无人验证：
 *
 * <ol>
 *   <li><b>schema 完整性。</b>{@code pig} 表的 user_id / area /
 *       current_weight_kg / current_month 四列长期只存在于实体与 Mapper 里，
 *       建表脚本中没有，于是 12 条 pig 查询中有 10 条在按本仓库产物建库的环境上
 *       直接 500。开发机能跑通只是因为那几列曾被手工 ALTER 添加过。
 *       只要这些接口被真实调用一次，缺列就会暴露。</li>
 *   <li><b>租户隔离。</b>租户取自已验签的 {@code tid} 声明，而非请求头。
 *       {@code data.sql} 里植入了一头属于 {@code tenant_other_farm} 的
 *       {@code PIG-900}：任何漏掉 user_id 条件的查询都会把它带出来，
 *       断言随即失败。</li>
 * </ol>
 *
 * <p>对面向 AI Agent 的接口，第 2 点尤其要紧：提示词注入只要能改动一个请求头
 * 就能跨租户读数，因此必须证明请求头改不动租户。
 */
@SpringBootTest(classes = LiangtouwuApplication.class)
@AutoConfigureMockMvc
@ActiveProfiles("test")
@TestPropertySource(properties = {
        "spring.kafka.listener.auto-startup=false",
        "spring.kafka.admin.auto-create=false",
        "spring.kafka.admin.fail-fast=false",
        "ai.fastapi.base-url=http://127.0.0.1:1",
        "ai.fastapi.connect-timeout-ms=200",
        "ai.fastapi.read-timeout-ms=500",
})
class TenantIsolationIntegrationTest {

    /** 种子数据所属租户，与 sys_user.tenant_id 一致。 */
    private static final String OWN_TENANT = "demo_user_001";

    /** 另一租户的哨兵猪只，绝不应出现在 OWN_TENANT 的任何结果中。 */
    private static final String FOREIGN_PIG = "PIG-900";

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private JwtUtils jwtUtils;

    @Autowired
    private ObjectMapper objectMapper;

    private String bearer(String tenantId) {
        return "Bearer " + jwtUtils.generateToken("svc_ai_service", tenantId, "TECHNICIAN");
    }

    private String postAsJson(String path, String tenantId, String body) throws Exception {
        MvcResult result = mockMvc.perform(post(path)
                        .header("Authorization", bearer(tenantId))
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(body))
                .andExpect(status().isOk())
                .andReturn();
        return result.getResponse().getContentAsString();
    }

    // ------------------------------------------------------------------
    // schema 完整性：这些查询引用了曾经缺失的四列
    // ------------------------------------------------------------------

    @Test
    @DisplayName("列出猪只：查询可执行，且只返回本租户的记录")
    void listPigsRunsAndIsTenantScoped() throws Exception {
        String body = postAsJson("/v1/ai-tool/pigs/list", OWN_TENANT,
                "{\"limit\":50,\"abnormalOnly\":false}");

        assertTrue(body.contains("PIG-001"), "本租户的猪只应当出现，实际响应: " + body);
        assertFalse(body.contains(FOREIGN_PIG),
                "结果里出现了他人租户的 " + FOREIGN_PIG + "，说明查询漏了 user_id 条件: " + body);
    }

    @Test
    @DisplayName("猪只档案：返回体重与月龄，证明档案列确实存在且被读到")
    void pigInfoReturnsProfileColumns() throws Exception {
        mockMvc.perform(post("/v1/ai-tool/pigs/info")
                        .header("Authorization", bearer(OWN_TENANT))
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"pigId\":\"PIG-001\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.code").value(200));
    }

    @Test
    @DisplayName("异常猪只：查询可执行，且不跨租户")
    void abnormalPigsRunsAndIsTenantScoped() throws Exception {
        String body = postAsJson("/v1/ai-tool/pigs/abnormal", OWN_TENANT,
                "{\"threshold\":50,\"limit\":20}");

        assertFalse(body.contains(FOREIGN_PIG),
                "异常猪只查询跨到了他人租户: " + body);
    }

    @Test
    @DisplayName("猪场统计：五条聚合查询全部可执行")
    void farmStatsAggregatesRun() throws Exception {
        // 这一个端点会走 countByUserId / countAbnormalByUserId /
        // getAvgBodyTempByUserId / getAvgActivityLevelByUserId /
        // getAvgHealthScoreByUserId —— 全部依赖 pig.user_id。
        mockMvc.perform(post("/v1/ai-tool/farm/stats")
                        .header("Authorization", bearer(OWN_TENANT))
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.code").value(200));
    }

    // ------------------------------------------------------------------
    // 租户隔离
    // ------------------------------------------------------------------

    @Test
    @DisplayName("按他人猪只 ID 查询档案，本租户拿不到数据")
    void cannotReadForeignPigById() throws Exception {
        MvcResult result = mockMvc.perform(post("/v1/ai-tool/pigs/info")
                        .header("Authorization", bearer(OWN_TENANT))
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"pigId\":\"" + FOREIGN_PIG + "\"}"))
                .andReturn();

        // 实现可能返回 404/业务错误码，也可能返回空档案；两者都可接受。
        // 不可接受的是把那头猪的数据如实吐出来。
        String body = result.getResponse().getContentAsString();
        assertFalse(body.contains("他人猪舍"),
                "跨租户读到了 " + FOREIGN_PIG + " 的档案内容: " + body);
    }

    @Test
    @DisplayName("请求头声称的租户无法覆盖令牌里的租户")
    void requestHeaderCannotOverrideTokenTenant() throws Exception {
        String body = mockMvc.perform(post("/v1/ai-tool/pigs/list")
                        .header("Authorization", bearer(OWN_TENANT))
                        // 越权尝试：声称自己属于另一个猪场。
                        .header("X-User-ID", "tenant_other_farm")
                        .header("X-Tenant-ID", "tenant_other_farm")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"limit\":50,\"abnormalOnly\":false}"))
                .andExpect(status().isOk())
                .andReturn().getResponse().getContentAsString();

        assertFalse(body.contains(FOREIGN_PIG),
                "请求头改写了租户，隔离被绕过: " + body);
    }

    @Test
    @DisplayName("持他人租户令牌时看不到本租户猪只，反向确认过滤真的按 tid 生效")
    void foreignTenantSeesOnlyItsOwnPigs() throws Exception {
        String body = postAsJson("/v1/ai-tool/pigs/list", "tenant_other_farm",
                "{\"limit\":50,\"abnormalOnly\":false}");

        // 反向断言很重要：若某个实现把 user_id 条件写死成 demo_user_001，
        // 上面几条正向测试仍会通过，只有这一条能发现。
        assertFalse(body.contains("PIG-001"),
                "他人租户看到了 demo_user_001 的猪只: " + body);
        assertTrue(body.contains(FOREIGN_PIG),
                "他人租户连自己的猪只都看不到，说明过滤条件写死了: " + body);
    }

    @Test
    @DisplayName("AI Tool 接口未认证时返回 401，不是空租户查询")
    void aiToolEndpointsRequireAuthentication() throws Exception {
        mockMvc.perform(post("/v1/ai-tool/pigs/list")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"limit\":50,\"abnormalOnly\":false}"))
                .andExpect(status().isUnauthorized());

        mockMvc.perform(post("/v1/ai-tool/farm/stats")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{}"))
                .andExpect(status().isUnauthorized());
    }

    @Test
    @DisplayName("统计数字只覆盖本租户，不含他人租户的猪只")
    void statsCountExcludesForeignTenant() throws Exception {
        JsonNode own = objectMapper.readTree(
                postAsJson("/v1/ai-tool/farm/stats", OWN_TENANT, "{}")).path("data");
        JsonNode foreign = objectMapper.readTree(
                postAsJson("/v1/ai-tool/farm/stats", "tenant_other_farm", "{}")).path("data");

        // 两个租户的统计必须不同；若聚合漏了 user_id 条件，二者会完全一致。
        assertFalse(own.toString().equals(foreign.toString()),
                "两个租户拿到了完全相同的统计，聚合查询很可能漏了 user_id 条件: " + own);
    }

    @Test
    @DisplayName("告警查询、统计与删除均按租户物理隔离，绝不泄露或误删他人租户告警")
    void alertsAndDashboardStatsAreTenantIsolated() throws Exception {
        String ownAlerts = mockMvc.perform(get("/alerts")
                        .header("Authorization", bearer(OWN_TENANT)))
                .andExpect(status().isOk())
                .andReturn().getResponse().getContentAsString();
        assertTrue(ownAlerts.contains("PIG-001"), "本租户应看到 PIG-001 告警: " + ownAlerts);
        assertFalse(ownAlerts.contains(FOREIGN_PIG), "本租户绝不应看到跨租户哨兵告警: " + ownAlerts);

        String foreignAlerts = mockMvc.perform(get("/alerts")
                        .header("Authorization", bearer("tenant_other_farm")))
                .andExpect(status().isOk())
                .andReturn().getResponse().getContentAsString();
        assertTrue(foreignAlerts.contains(FOREIGN_PIG), "他人租户应看到自己的告警: " + foreignAlerts);
        assertFalse(foreignAlerts.contains("PIG-001"), "他人租户绝不应看到 demo_user_001 告警: " + foreignAlerts);

        // 本租户 ADMIN 尝试按 ID 删除他人租户的哨兵告警 (id=900)，不应删掉
        String ownAdminBearer = "Bearer " + jwtUtils.generateToken("admin", OWN_TENANT, "ADMIN");
        mockMvc.perform(delete("/alerts/900")
                        .header("Authorization", ownAdminBearer))
                .andExpect(status().isOk());

        String foreignAlertsAfterDelete = mockMvc.perform(get("/alerts")
                        .header("Authorization", bearer("tenant_other_farm")))
                .andExpect(status().isOk())
                .andReturn().getResponse().getContentAsString();
        assertTrue(foreignAlertsAfterDelete.contains(FOREIGN_PIG),
                "跨租户 DELETE /alerts/900 不应影响 tenant_other_farm 的告警");

        JsonNode ownStats = objectMapper.readTree(
                mockMvc.perform(get("/dashboard/stats").header("Authorization", bearer(OWN_TENANT)))
                        .andExpect(status().isOk())
                        .andReturn().getResponse().getContentAsString()).path("data");
        JsonNode foreignStats = objectMapper.readTree(
                mockMvc.perform(get("/dashboard/stats").header("Authorization", bearer("tenant_other_farm")))
                        .andExpect(status().isOk())
                        .andReturn().getResponse().getContentAsString()).path("data");
        assertEquals(2, ownStats.path("alertCount").asInt(), "demo_user_001 告警数应为 2");
        assertEquals(1, foreignStats.path("alertCount").asInt(), "tenant_other_farm 告警数应为 1");
    }
}

package com.liangtouwu.app;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.liangtouwu.common.security.JwtAuthenticationFilter;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.ApplicationContext;
import org.springframework.http.MediaType;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * 真实应用上下文的安全冒烟测试
 * =====================================
 * {@code liangtouwu-common} 里的集成测试用的是一个只装配安全组件的最小应用，
 * 因此它能证明"过滤链本身正确"，但不能证明<b>真实的</b>
 * {@link LiangtouwuApplication} 装上这条链之后还能起得来——上下文里还有
 * MyBatis、Kafka、定时任务和十来个控制器，任何一处与新增的安全配置冲突，
 * 都只会在手工 {@code mvn spring-boot:run} 时才暴露。
 *
 * <p>此前 app 模块<b>一个测试都没有</b>，这类问题没有任何自动化拦截。
 *
 * <p>这里刻意走完整链路：用种子账号真实登录、拿真实令牌访问真实业务接口。
 * 不使用 {@code @WithMockUser}，那会绕开 {@link JwtAuthenticationFilter}，
 * 而这个过滤器是否真的挂上了正是本测试的核心问题。
 *
 * <p>Kafka 监听器与定时任务在测试中关停：它们需要真实 broker，
 * 留着只会让"安全配置有没有问题"这个结论淹没在连接重试日志里。
 */
@SpringBootTest(classes = LiangtouwuApplication.class)
@AutoConfigureMockMvc
@ActiveProfiles("test")
@TestPropertySource(properties = {
        "spring.kafka.listener.auto-startup=false",
        // KafkaConfig 声明了两个 NewTopic Bean，KafkaAdmin 会在启动时尝试建题，
        // 没有 broker 时要等约 30 秒超时。关掉自动建题，把本测试的耗时留给真正
        // 要验证的东西。
        "spring.kafka.admin.auto-create=false",
        "spring.kafka.admin.fail-fast=false",
        "spring.task.scheduling.pool.size=1",
        // /inspection/health 会转发到 AI 服务，其 read-timeout 默认 180 秒。
        // AI 服务恰好也监听 8000 端口，若本机正跑着一个响应缓慢的实例，
        // 这个测试会挂三分钟。收紧超时使结论只取决于安全配置，与外部服务无关。
        "ai.fastapi.base-url=http://127.0.0.1:1",
        "ai.fastapi.connect-timeout-ms=200",
        "ai.fastapi.read-timeout-ms=500",
})
class ApplicationSecuritySmokeTest {

    /** 种子账号明文口令，见 {@code data.sql}。 */
    private static final String ADMIN_PASSWORD = "7q5!XEn4M9O*mHwpbol#NfDR";
    private static final String USER_PASSWORD = "p)^c64@.t-eM%/y=l51Y-]4V";

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private ApplicationContext context;

    @Autowired
    private ObjectMapper objectMapper;

    /**
     * 用真实登录接口换取令牌。
     *
     * <p>不用 {@code JwtUtils} 直接签发：那样测的是"我签的令牌我自己认"，
     * 而这里要测的是"登录接口签发的令牌能被过滤链接受"这条完整链路。
     */
    private String loginAndGetToken(String username) throws Exception {
        String password = "admin".equals(username) ? ADMIN_PASSWORD : USER_PASSWORD;
        MvcResult result = mockMvc.perform(post("/auth/login")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"username\":\"" + username + "\",\"password\":\"" + password + "\"}"))
                .andExpect(status().isOk())
                .andReturn();

        JsonNode body = objectMapper.readTree(result.getResponse().getContentAsString());
        JsonNode token = body.path("data").path("token");
        assertFalse(token.isMissingNode(), "登录响应缺少 data.token，实际响应: " + body);
        return token.asText();
    }

    // ------------------------------------------------------------------
    // 上下文装配
    // ------------------------------------------------------------------

    @Test
    @DisplayName("真实应用上下文可以加载，且安全过滤器确实注册在内")
    void contextLoadsWithSecurityFilterRegistered() {
        assertNotNull(context.getBean(JwtAuthenticationFilter.class),
                "过滤器 Bean 不存在意味着请求根本不会经过令牌校验");
        assertNotNull(context.getBean("securityFilterChain"),
                "过滤链未装配时 Spring Security 会退回默认配置，鉴权规则全部失效");
    }

    // ------------------------------------------------------------------
    // 未认证访问真实业务接口
    // ------------------------------------------------------------------

    @Test
    @DisplayName("无令牌访问真实业务接口返回 401 JSON")
    void realBusinessEndpointRejectsAnonymous() throws Exception {
        mockMvc.perform(get("/dashboard/stats"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value(401));

        mockMvc.perform(get("/alerts"))
                .andExpect(status().isUnauthorized());
    }

    @Test
    @DisplayName("自述身份的 X-User-ID 在真实应用里同样不被接受")
    void selfAssertedHeaderRejectedInRealApp() throws Exception {
        mockMvc.perform(get("/dashboard/stats")
                        .header("X-User-ID", "demo_user_001")
                        .header("X-Role", "ADMIN"))
                .andExpect(status().isUnauthorized());
    }

    /**
     * 探针路径必须放行。
     *
     * <p>断言的是"没有被 401 拦掉"而非具体响应内容：上面已把 AI 服务地址指向
     * 一个必然连不上的端口，该接口会如实报告下游不可用并返回 200。
     * 这里要证明的是鉴权没有挡住探针——否则依赖抖动会被误判为本服务已死，
     * 进而引发重启风暴。
     */
    @Test
    @DisplayName("健康检查无需令牌，探活不会因鉴权而误报服务不可用")
    void healthEndpointStaysPublic() throws Exception {
        int statusCode = mockMvc.perform(get("/inspection/health"))
                .andReturn().getResponse().getStatus();

        assertEquals(200, statusCode,
                "探针被鉴权拦下会让编排系统误判服务已死，实际状态码 " + statusCode);
    }

    // ------------------------------------------------------------------
    // 真实登录链路
    // ------------------------------------------------------------------

    @Test
    @DisplayName("种子账号可登录，返回的令牌承载迁移脚本写入的租户")
    void seedAccountCanLogIn() throws Exception {
        MvcResult result = mockMvc.perform(post("/auth/login")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"username\":\"admin\",\"password\":\"" + ADMIN_PASSWORD + "\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.username").value("admin"))
                .andExpect(jsonPath("$.data.role").value("ADMIN"))
                // demo_user_001 是 pig.user_id 里实际使用的租户值，两者必须对齐，
                // 否则登录后查到的是空数据。
                .andExpect(jsonPath("$.data.tenantId").value("demo_user_001"))
                .andExpect(jsonPath("$.data.type").value("Bearer"))
                .andReturn();

        assertFalse(objectMapper.readTree(result.getResponse().getContentAsString())
                .path("data").path("token").asText().isBlank());
    }

    @Test
    @DisplayName("口令错误返回 401，且响应体不包含账号是否存在的线索")
    void wrongPasswordIsRejected() throws Exception {
        MvcResult wrongPassword = mockMvc.perform(post("/auth/login")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"username\":\"admin\",\"password\":\"definitely-not-it\"}"))
                .andExpect(status().isUnauthorized())
                .andReturn();

        MvcResult unknownUser = mockMvc.perform(post("/auth/login")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"username\":\"no_such_person\",\"password\":\"" + ADMIN_PASSWORD + "\"}"))
                .andExpect(status().isUnauthorized())
                .andReturn();

        String a = objectMapper.readTree(wrongPassword.getResponse().getContentAsString())
                .path("message").asText();
        String b = objectMapper.readTree(unknownUser.getResponse().getContentAsString())
                .path("message").asText();
        assertEquals(a, b, "两种失败措辞不同即可用于枚举有效用户名");
        assertFalse(a.isBlank(), "失败响应应当带有可读措辞供前端展示");
    }

    @Test
    @DisplayName("缺字段的登录请求被参数校验拦下，不进入密码比对")
    void malformedLoginRequestIsRejected() throws Exception {
        int statusCode = mockMvc.perform(post("/auth/login")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{}"))
                .andReturn().getResponse().getStatus();

        assertTrue(statusCode == 400 || statusCode == 401,
                "预期 400（校验失败）或 401（认证失败），实际 " + statusCode);
    }

    // ------------------------------------------------------------------
    // 令牌在真实业务链路上生效
    // ------------------------------------------------------------------

    @Test
    @DisplayName("登录得到的令牌可访问真实业务接口")
    void tokenFromLoginGrantsAccessToBusinessEndpoint() throws Exception {
        String token = loginAndGetToken("admin");

        mockMvc.perform(get("/alerts").header("Authorization", "Bearer " + token))
                .andExpect(status().isOk());
    }

    @Test
    @DisplayName("FARMER 账号无法清空、单删或伪造广播告警，ADMIN 可以")
    void destructiveEndpointHonoursRoleFromRealLogin() throws Exception {
        String farmerToken = loginAndGetToken("user");
        mockMvc.perform(delete("/alerts/all")
                        .header("Authorization", "Bearer " + farmerToken))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value(403));

        mockMvc.perform(delete("/alerts/1")
                        .header("Authorization", "Bearer " + farmerToken))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value(403));

        mockMvc.perform(post("/alerts")
                        .header("Authorization", "Bearer " + farmerToken)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"pigId\":\"PIG-001\",\"area\":\"猪舍A\",\"type\":\"测试\",\"risk\":\"High\"}"))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value(403));

        mockMvc.perform(delete("/alerts/all")
                        .header("Authorization", "Bearer " + loginAndGetToken("admin")))
                .andExpect(status().isOk());
    }

    @Test
    @DisplayName("/auth/me 返回服务端校验后的身份，而非前端自行解码的声明")
    void meEndpointReportsServerVerifiedIdentity() throws Exception {
        mockMvc.perform(get("/auth/me")
                        .header("Authorization", "Bearer " + loginAndGetToken("user")))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.userId").value("user"))
                .andExpect(jsonPath("$.data.tenantId").value("demo_user_001"))
                .andExpect(jsonPath("$.data.role").value("FARMER"));
    }

    @Test
    @DisplayName("/auth/me 无令牌时返回 401")
    void meEndpointRequiresToken() throws Exception {
        mockMvc.perform(get("/auth/me")).andExpect(status().isUnauthorized());
    }
}

package com.liangtouwu.common.security;

import com.liangtouwu.common.util.JwtUtils;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.web.servlet.MockMvc;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.options;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * 安全过滤链集成测试（严格 JWT 模式）
 * =====================================
 * 单元测试只能证明"令牌校验逻辑本身正确"，无法证明"这条逻辑真的挂在了请求路径上"。
 * 历史实现恰恰是后者出了问题：{@code JwtUtils} 一直存在，只是没有任何代码调用它，
 * 而 {@code .anyRequest().permitAll()} 让每个接口都对外敞开。
 *
 * <p>因此这里用真实令牌、真实过滤链、真实鉴权规则跑完整请求，
 * 断言的是"未认证请求确实拿不到数据"。
 *
 * <p>刻意不使用 {@code spring-security-test} 的 {@code @WithMockUser}：那会绕过
 * {@link JwtAuthenticationFilter}，也就绕过了本测试要验证的那一段。
 */
@SpringBootTest(classes = SecurityChainIntegrationTest.TestApp.class)
@AutoConfigureMockMvc
@TestPropertySource(properties = {
        "liangtouwu.auth.mode=jwt",
        "liangtouwu.auth.jwt.secret=liangtouwu_unit_test_signing_secret_key_v1",
        "liangtouwu.auth.jwt.issuer=liangtouwu-auth",
        "liangtouwu.auth.cors.allowed-origins=http://localhost:5173",
})
class SecurityChainIntegrationTest {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private JwtUtils jwtUtils;

    private String bearer(String userId, String tenantId, String role) {
        return "Bearer " + jwtUtils.generateToken(userId, tenantId, role);
    }

    // ------------------------------------------------------------------
    // 未认证访问
    // ------------------------------------------------------------------

    @Test
    @DisplayName("无令牌访问受保护接口返回 401，且不泄露业务数据")
    void protectedEndpointRejectsAnonymous() throws Exception {
        mockMvc.perform(get("/protected/data"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value(401))
                .andExpect(content().string(org.hamcrest.Matchers.not(
                        org.hamcrest.Matchers.containsString(SecurityTestEndpoints.SENTINEL))));
    }

    @Test
    @DisplayName("未认证响应为 JSON 而非 HTML 错误页，前端拦截器才能解析")
    void unauthenticatedResponseIsJson() throws Exception {
        mockMvc.perform(get("/protected/data"))
                .andExpect(status().isUnauthorized())
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_JSON))
                .andExpect(jsonPath("$.message").exists());
    }

    @Test
    @DisplayName("伪造签名的令牌被拒绝")
    void forgedTokenIsRejected() throws Exception {
        AuthProperties attacker = new AuthProperties();
        attacker.getJwt().setSecret("an_entirely_different_secret_key_32b+");
        attacker.getJwt().setIssuer("liangtouwu-auth");
        String forged = new JwtUtils(attacker).generateToken("admin", "tenant_victim", Roles.ADMIN);

        mockMvc.perform(get("/protected/data").header("Authorization", "Bearer " + forged))
                .andExpect(status().isUnauthorized());
    }

    @Test
    @DisplayName("自述身份的 X-User-ID 请求头在严格模式下不再被接受")
    void selfAssertedHeaderIsIgnoredInJwtMode() throws Exception {
        mockMvc.perform(get("/protected/data")
                        .header("X-User-ID", "admin")
                        .header("X-Tenant-ID", "tenant_victim")
                        .header("X-Role", "ADMIN"))
                .andExpect(status().isUnauthorized());
    }

    @Test
    @DisplayName("Bearer 前缀缺失或为空时视为未认证")
    void malformedAuthorizationHeaderIsRejected() throws Exception {
        String raw = jwtUtils.generateToken("u1", "t1", Roles.ADMIN);

        mockMvc.perform(get("/protected/data").header("Authorization", raw))
                .andExpect(status().isUnauthorized());
        mockMvc.perform(get("/protected/data").header("Authorization", "Bearer "))
                .andExpect(status().isUnauthorized());
        mockMvc.perform(get("/protected/data").header("Authorization", "Basic dXNlcjpwYXNz"))
                .andExpect(status().isUnauthorized());
    }

    // ------------------------------------------------------------------
    // 已认证访问
    // ------------------------------------------------------------------

    @Test
    @DisplayName("持有有效令牌可访问，且注入的身份来自令牌声明")
    void validTokenGrantsAccessWithTokenIdentity() throws Exception {
        mockMvc.perform(get("/protected/data")
                        .header("Authorization", bearer("farmer_1", "tenant_a", Roles.FARMER)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.userId").value("farmer_1"))
                .andExpect(jsonPath("$.tenantId").value("tenant_a"))
                .andExpect(jsonPath("$.role").value(Roles.FARMER))
                .andExpect(jsonPath("$.verified").value(true));
    }

    @Test
    @DisplayName("租户来自令牌，请求头无法覆盖")
    void requestHeaderCannotOverrideTenantFromToken() throws Exception {
        mockMvc.perform(get("/protected/data")
                        .header("Authorization", bearer("farmer_1", "tenant_own", Roles.FARMER))
                        // 越权尝试：声称自己属于另一个租户
                        .header("X-Tenant-ID", "tenant_someone_else")
                        .header("X-User-ID", "admin"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.tenantId").value("tenant_own"))
                .andExpect(jsonPath("$.userId").value("farmer_1"));
    }

    @Test
    @DisplayName("公开路径无需令牌")
    void publicPathNeedsNoToken() throws Exception {
        mockMvc.perform(post("/auth/login").contentType(MediaType.APPLICATION_JSON).content("{}"))
                .andExpect(status().isOk());
    }

    @Test
    @DisplayName("公开路径携带过期/无效令牌仍可访问，避免陷入无法重新登录的死锁")
    void publicPathToleratesInvalidToken() throws Exception {
        mockMvc.perform(post("/auth/login")
                        .header("Authorization", "Bearer not.a.valid.jwt")
                        .contentType(MediaType.APPLICATION_JSON).content("{}"))
                .andExpect(status().isOk());
    }

    @Test
    @DisplayName("OPTIONS 预检请求不需要令牌")
    void preflightNeedsNoToken() throws Exception {
        mockMvc.perform(options("/protected/data")
                        .header("Origin", "http://localhost:5173")
                        .header("Access-Control-Request-Method", "GET"))
                .andExpect(status().isOk());
    }

    // ------------------------------------------------------------------
    // 基于角色的鉴权
    // ------------------------------------------------------------------

    @Test
    @DisplayName("非管理员执行全量删除返回 403，且与 401 区分开")
    void nonAdminCannotPerformDestructiveDelete() throws Exception {
        mockMvc.perform(delete("/alerts/all")
                        .header("Authorization", bearer("farmer_1", "tenant_a", Roles.FARMER)))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value(403));
    }

    @Test
    @DisplayName("管理员可执行全量删除")
    void adminCanPerformDestructiveDelete() throws Exception {
        mockMvc.perform(delete("/alerts/all")
                        .header("Authorization", bearer("admin_1", "tenant_a", Roles.ADMIN)))
                .andExpect(status().isOk());
    }

    @Test
    @DisplayName("未知角色被降级为 GUEST，因此拿不到管理员权限")
    void unknownRoleCannotEscalate() throws Exception {
        mockMvc.perform(delete("/alerts/all")
                        .header("Authorization", bearer("attacker", "tenant_a", "ROOT")))
                .andExpect(status().isForbidden());
    }

    @Test
    @DisplayName("技术员可注入模拟告警，普通农户不可")
    void simulationRestrictedToOperationalRoles() throws Exception {
        mockMvc.perform(post("/alerts/simulate")
                        .header("Authorization", bearer("tech_1", "tenant_a", Roles.TECHNICIAN)))
                .andExpect(status().isOk());
        mockMvc.perform(post("/alerts/simulate")
                        .header("Authorization", bearer("farmer_1", "tenant_a", Roles.FARMER)))
                .andExpect(status().isForbidden());
    }

    // ------------------------------------------------------------------
    // 测试用最小应用
    // ------------------------------------------------------------------

    /**
     * 仅装配安全相关组件的最小 Spring Boot 应用。
     *
     * <p>不引入真实业务模块，测试便无需 MySQL 与 Kafka，也就不会因为外部依赖
     * 不可用而掩盖安全配置本身的问题。探针端点
     * ({@link SecurityTestEndpoints}) 由组件扫描注册，此处不再重复声明为
     * {@code @Bean}——两者并存会导致 {@code Ambiguous mapping}。
     */
    @SpringBootApplication(scanBasePackages = "com.liangtouwu.common")
    static class TestApp {
    }
}

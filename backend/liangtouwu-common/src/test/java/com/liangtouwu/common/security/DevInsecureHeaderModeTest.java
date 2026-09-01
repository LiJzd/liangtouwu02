package com.liangtouwu.common.security;

import com.liangtouwu.common.util.JwtUtils;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Nested;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.WebApplicationType;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.web.servlet.MockMvc;

import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * 开发模式 (dev_insecure_headers) 与其生产禁令
 * =====================================
 * 这个逃生舱是为了让现有前端（仍以 {@code X-User-ID} 表达身份）在本地继续可用。
 * 它的风险显而易见，因此约束必须是<b>机制性</b>的而非文档性的：
 *
 * <ol>
 *   <li>必须显式开启——默认配置为严格 JWT；</li>
 *   <li>生产 Profile 下必须让服务<b>启动失败</b>，而不是打一条告警继续跑；</li>
 *   <li>由此得到的身份必须标记为 {@code verified=false}，使审计能区分
 *       "签名已验证"与"调用方自述"。</li>
 * </ol>
 *
 * <p>第 2 条是本测试最要紧的部分：一条"生产环境请勿启用"的注释拦不住任何人，
 * 而一个起不来的服务可以。
 */
class DevInsecureHeaderModeTest {

    @Nested
    @SpringBootTest(classes = DevModeApp.class)
    @AutoConfigureMockMvc
    @TestPropertySource(properties = {
            "liangtouwu.auth.mode=dev_insecure_headers",
            "liangtouwu.auth.jwt.secret=liangtouwu_unit_test_signing_secret_key_v1",
            "liangtouwu.auth.cors.allowed-origins=http://localhost:5173",
    })
    @DisplayName("开发模式下的行为")
    class WhenDevModeEnabled {

        @Autowired
        private MockMvc mockMvc;

        @Autowired
        private JwtUtils jwtUtils;

        @Test
        @DisplayName("接受 X-User-ID 自述身份，但标记为未验证")
        void acceptsSelfAssertedHeadersButMarksUnverified() throws Exception {
            mockMvc.perform(get("/protected/whoami")
                            .header("X-User-ID", "dev_user")
                            .header("X-Tenant-ID", "tenant_dev")
                            .header("X-Role", "ADMIN"))
                    .andExpect(status().isOk())
                    .andExpect(jsonPath("$.userId").value("dev_user"))
                    .andExpect(jsonPath("$.tenantId").value("tenant_dev"))
                    .andExpect(jsonPath("$.role").value(Roles.ADMIN))
                    // 关键：审计必须能看出这条身份未经密码学验证。
                    .andExpect(jsonPath("$.verified").value(false));
        }

        @Test
        @DisplayName("即使在开发模式下，完全不带身份的请求仍被拒绝")
        void stillRejectsRequestWithNoIdentityAtAll() throws Exception {
            mockMvc.perform(get("/protected/whoami"))
                    .andExpect(status().isUnauthorized());
        }

        @Test
        @DisplayName("未知角色同样被降级为 GUEST")
        void unknownRoleStillDowngrades() throws Exception {
            mockMvc.perform(get("/protected/whoami")
                            .header("X-User-ID", "dev_user")
                            .header("X-Role", "SUPERUSER"))
                    .andExpect(status().isOk())
                    .andExpect(jsonPath("$.role").value(Roles.GUEST));
        }

        @Test
        @DisplayName("未提供租户头时落到默认租户，而非留空")
        void missingTenantFallsBackToDefault() throws Exception {
            mockMvc.perform(get("/protected/whoami").header("X-User-ID", "dev_user"))
                    .andExpect(status().isOk())
                    .andExpect(jsonPath("$.tenantId").value("tenant_default"));
        }

        // --------------------------------------------------------------
        // 与真实令牌共存
        // --------------------------------------------------------------

        /**
         * 开发模式必须接受真实令牌，且优先于自述请求头。
         *
         * <p>AI 服务配了签名密钥之后只发 {@code Authorization}、不再发
         * {@code X-User-ID}。若开发模式只认请求头，这些调用会全部 401，
         * 而报错信息完全指不到"两侧密钥配置不一致"这个根因。
         */
        @Test
        @DisplayName("携带有效令牌时按令牌认定身份，并标记为已验证")
        void validTokenIsPreferredOverHeaders() throws Exception {
            String token = jwtUtils.generateToken("svc_ai_service", "tenant_real", Roles.TECHNICIAN);

            mockMvc.perform(get("/protected/whoami")
                            .header("Authorization", "Bearer " + token)
                            // 自述请求头声称的是另一个身份，必须被令牌压过。
                            .header("X-User-ID", "someone_else")
                            .header("X-Tenant-ID", "tenant_other"))
                    .andExpect(status().isOk())
                    .andExpect(jsonPath("$.userId").value("svc_ai_service"))
                    .andExpect(jsonPath("$.tenantId").value("tenant_real"))
                    .andExpect(jsonPath("$.role").value(Roles.TECHNICIAN))
                    // 真实令牌通过校验，因此是 true —— 与请求头兜底的 false 相区分。
                    .andExpect(jsonPath("$.verified").value(true));
        }

        @Test
        @DisplayName("令牌签名不匹配时退回自述请求头，而非直接 401")
        void invalidTokenFallsBackToHeaders() throws Exception {
            AuthProperties other = new AuthProperties();
            other.getJwt().setSecret("an_entirely_different_secret_key_32b+");
            String foreign = new JwtUtils(other)
                    .generateToken("attacker", "tenant_victim", Roles.ADMIN);

            mockMvc.perform(get("/protected/whoami")
                            .header("Authorization", "Bearer " + foreign)
                            .header("X-User-ID", "dev_user"))
                    .andExpect(status().isOk())
                    // 关键：身份来自请求头，绝不能来自那枚验不过的令牌。
                    .andExpect(jsonPath("$.userId").value("dev_user"))
                    .andExpect(jsonPath("$.verified").value(false));
        }

        @Test
        @DisplayName("令牌无效且无自述请求头时仍然拒绝")
        void invalidTokenWithoutHeadersIsStillRejected() throws Exception {
            mockMvc.perform(get("/protected/whoami")
                            .header("Authorization", "Bearer not.a.valid.jwt"))
                    .andExpect(status().isUnauthorized());
        }
    }

    @Nested
    @DisplayName("生产 Profile 下的禁令")
    class WhenProductionProfile {

        @Test
        @DisplayName("prod Profile + dev_insecure_headers => 服务拒绝启动")
        void devInsecureModeRefusesToStartUnderProdProfile() {
            SpringApplication application = new SpringApplication(DevModeApp.class);
            application.setWebApplicationType(WebApplicationType.NONE);
            application.setAdditionalProfiles("prod");

            Exception failure = assertThrows(Exception.class, () -> {
                try (ConfigurableApplicationContext ignored = application.run(
                        "--liangtouwu.auth.mode=dev_insecure_headers",
                        "--liangtouwu.auth.jwt.secret=liangtouwu_unit_test_signing_secret_key_v1",
                        "--liangtouwu.auth.cors.allowed-origins=https://farm.example.com")) {
                    // 走到这里即意味着不安全配置被放行，测试应当失败。
                }
            });

            assertTrue(rootCauseMessage(failure).contains("dev_insecure_headers"),
                    "预期因认证模式被拒而启动失败，实际: " + rootCauseMessage(failure));
        }

        @Test
        @DisplayName("prod Profile + 未配置 CORS 来源 => 服务拒绝启动，不回退 localhost")
        void missingCorsOriginsRefusesToStartUnderProdProfile() {
            SpringApplication application = new SpringApplication(DevModeApp.class);
            application.setWebApplicationType(WebApplicationType.NONE);
            application.setAdditionalProfiles("prod");

            Exception failure = assertThrows(Exception.class, () -> {
                try (ConfigurableApplicationContext ignored = application.run(
                        "--liangtouwu.auth.mode=jwt",
                        "--liangtouwu.auth.jwt.secret=liangtouwu_unit_test_signing_secret_key_v1",
                        "--liangtouwu.auth.cors.allowed-origins=")) {
                    // 同上。
                }
            });

            assertTrue(rootCauseMessage(failure).contains("allowed-origins"),
                    "预期因 CORS 未配置而启动失败，实际: " + rootCauseMessage(failure));
        }

        @Test
        @DisplayName("通配来源 + 携带凭证 => 服务拒绝启动")
        void wildcardOriginWithCredentialsRefusesToStart() {
            SpringApplication application = new SpringApplication(DevModeApp.class);
            application.setWebApplicationType(WebApplicationType.NONE);

            Exception failure = assertThrows(Exception.class, () -> {
                try (ConfigurableApplicationContext ignored = application.run(
                        "--liangtouwu.auth.mode=jwt",
                        "--liangtouwu.auth.jwt.secret=liangtouwu_unit_test_signing_secret_key_v1",
                        "--liangtouwu.auth.cors.allowed-origins=*",
                        "--liangtouwu.auth.cors.allow-credentials=true")) {
                    // 同上。
                }
            });

            assertTrue(rootCauseMessage(failure).contains("allow-credentials"),
                    "预期因通配来源与凭证共用而启动失败，实际: " + rootCauseMessage(failure));
        }

        private String rootCauseMessage(Throwable throwable) {
            Throwable current = throwable;
            StringBuilder messages = new StringBuilder();
            while (current != null) {
                if (current.getMessage() != null) {
                    messages.append(current.getMessage()).append(" | ");
                }
                current = current.getCause();
            }
            return messages.toString();
        }
    }

    /**
     * 最小应用。探针端点 ({@link SecurityTestEndpoints}) 由组件扫描注册。
     */
    @SpringBootApplication(scanBasePackages = "com.liangtouwu.common")
    static class DevModeApp {
    }
}

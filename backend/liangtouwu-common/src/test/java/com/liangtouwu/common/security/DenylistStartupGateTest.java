package com.liangtouwu.common.security;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.WebApplicationType;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.context.annotation.Bean;

import java.time.Instant;

import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * 生产环境对吊销名单实现的准入
 * =====================================
 * {@link InMemoryTokenDenylist} 是正确的，但只在一个进程内正确。多实例部署时
 * 在 A 实例退出登录，令牌在 B 实例仍然可用；进程重启后名单清空，此前吊销的
 * 令牌全部复活。
 *
 * <p>问题在于这种失效<b>没有任何外部症状</b>：退出登录接口照样返回成功，
 * 前端照样跳回登录页。只有拿着旧令牌直接调接口才会发现它还能用。因此约束必须
 * 是机制性的——生产 Profile 下让服务起不来。
 *
 * <p>用真实 Servlet 容器（随机端口）而不是 {@code WebApplicationType.NONE}：
 * 这项校验发生在装配过滤链时，没有 {@code HttpSecurity} 就根本不会执行到。
 * 用 NONE 写出来的测试会一直是绿的，无论校验是否存在。
 */
class DenylistStartupGateTest {

    private static final String[] BASE_ARGS = {
            "--server.port=0",
            "--liangtouwu.auth.mode=jwt",
            "--liangtouwu.auth.jwt.secret=liangtouwu_unit_test_signing_secret_key_v1",
            "--liangtouwu.auth.cors.allowed-origins=https://farm.example.com",
    };

    private static SpringApplication servletApp(Class<?> configuration, String... profiles) {
        SpringApplication application = new SpringApplication(configuration);
        application.setWebApplicationType(WebApplicationType.SERVLET);
        if (profiles.length > 0) {
            application.setAdditionalProfiles(profiles);
        }
        return application;
    }

    private static String rootCauseMessage(Throwable throwable) {
        StringBuilder messages = new StringBuilder();
        Throwable current = throwable;
        while (current != null) {
            if (current.getMessage() != null) {
                messages.append(current.getMessage()).append(" | ");
            }
            current = current.getCause();
        }
        return messages.toString();
    }

    // ------------------------------------------------------------------

    @Test
    @DisplayName("prod Profile + 进程内吊销名单 => 服务拒绝启动")
    void inMemoryDenylistRefusesToStartUnderProdProfile() {
        Exception failure = assertThrows(Exception.class, () -> {
            try (ConfigurableApplicationContext ignored =
                         servletApp(NoDenylistApp.class, "prod").run(BASE_ARGS)) {
                // 走到这里说明生产环境接受了一个吊销不可靠的配置。
            }
        });

        String message = rootCauseMessage(failure);
        assertTrue(message.contains("InMemoryTokenDenylist"),
                "预期因吊销名单实现不可用于生产而启动失败，实际: " + message);
    }

    @Test
    @DisplayName("prod Profile + 持久化吊销名单 => 正常启动")
    void persistentDenylistStartsUnderProdProfile() {
        try (ConfigurableApplicationContext context =
                     servletApp(PersistentDenylistApp.class, "prod").run(BASE_ARGS)) {
            // 这条断言是上一个测试的对照：若生产 Profile 因为别的原因起不来，
            // 上面那个 assertThrows 会假绿。
            assertNotNull(context.getBean(TokenDenylist.class));
            assertTrue(context.getBean(JwtAuthenticationFilter.class)
                            .denylist() instanceof RecordingDenylist,
                    "过滤器没有采用容器提供的实现");
        }
    }

    @Test
    @DisplayName("非生产环境允许进程内实现，本地开发不必先架数据库")
    void inMemoryDenylistIsAllowedOutsideProduction() {
        try (ConfigurableApplicationContext context =
                     servletApp(NoDenylistApp.class).run(BASE_ARGS)) {
            assertTrue(context.getBean(JwtAuthenticationFilter.class)
                            .denylist() instanceof InMemoryTokenDenylist,
                    "缺少实现时应退回进程内实现，而不是跳过吊销检查");
        }
    }

    // ------------------------------------------------------------------
    // 测试应用
    // ------------------------------------------------------------------

    /** 不提供任何 TokenDenylist，模拟只装配了 common 模块的部署。 */
    @SpringBootApplication(scanBasePackages = "com.liangtouwu.common")
    static class NoDenylistApp {
    }

    /** 提供一个跨实例可用的实现，模拟装配了 business 模块的真实部署。 */
    @SpringBootApplication(scanBasePackages = "com.liangtouwu.common")
    static class PersistentDenylistApp {

        @Bean
        TokenDenylist recordingDenylist() {
            return new RecordingDenylist();
        }
    }

    /**
     * 冒充持久化实现。
     *
     * <p>只要不是 {@link InMemoryTokenDenylist}，启动校验就应放行——校验的判据是
     * 类型，而不是"能否真的连上数据库"。后者要到第一次查询才知道，那时启动早已
     * 完成，正是 {@link TokenDenylistUnavailableException} 负责的场景。
     */
    static class RecordingDenylist implements TokenDenylist {

        @Override
        public boolean isRevoked(String jti) {
            return false;
        }

        @Override
        public boolean isRevoked(String jti, String userId, Long sessionStartedAt) {
            return false;
        }

        @Override
        public void revoke(String jti, String userId, String tenantId, String reason,
                           Instant expiresAt) {
        }

        @Override
        public void revokeUserSessions(String userId, String tenantId, Instant notBefore,
                                       String reason, Instant expiresAt) {
        }

        @Override
        public int purgeExpired() {
            return 0;
        }
    }
}

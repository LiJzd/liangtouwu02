package com.liangtouwu.common.security;

import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * 安全测试探针端点
 * =====================================
 * 覆盖各类鉴权规则的最小端点集合，由 {@link SecurityChainIntegrationTest} 与
 * {@link DevInsecureHeaderModeTest} 共用。
 *
 * <p>刻意独立成类并<b>只</b>依赖组件扫描注册：早先这些端点是各测试类内部的
 * {@code @RestController} 静态嵌套类，同时又被 {@code @Bean} 显式声明了一次，
 * 于是两个测试应用都把同一个控制器注册两遍，报
 * {@code Ambiguous mapping}。注意该错误只在两个测试类<b>同时</b>运行时出现：
 * 单独跑任一个都是绿的。
 */
@RestController
public class SecurityTestEndpoints {

    /** 哨兵字符串：只要它出现在响应里，就说明请求被放行到了业务代码。 */
    public static final String SENTINEL = "SENSITIVE_LIVESTOCK_RECORD";

    /**
     * 受保护端点：回显过滤器注入的身份。
     *
     * <p>{@code payload} 携带哨兵字符串，使"未认证请求拿不到业务数据"这条断言
     * 真正可证伪——若过滤链失效放行了请求，哨兵会出现在响应体中。
     */
    @GetMapping("/protected/data")
    public IdentityView protectedData(@AuthenticationPrincipal VerifiedIdentity identity) {
        return IdentityView.of(identity);
    }

    /** 与上者等价，供开发模式测试使用，避免两套测试争用同一路径。 */
    @GetMapping("/protected/whoami")
    public IdentityView whoami(@AuthenticationPrincipal VerifiedIdentity identity) {
        return IdentityView.of(identity);
    }

    @PostMapping("/auth/login")
    public String login() {
        return "{\"ok\":true}";
    }

    @DeleteMapping("/alerts/all")
    public String deleteAll() {
        return "{\"deleted\":true}";
    }

    @PostMapping("/alerts/simulate")
    public String simulate() {
        return "{\"simulated\":true}";
    }

    /** 身份回显视图。字段名与各测试的 {@code jsonPath} 断言一一对应。 */
    public record IdentityView(String userId, String tenantId, String role, boolean verified,
                               String payload) {

        public static IdentityView of(VerifiedIdentity identity) {
            return new IdentityView(identity.getUserId(), identity.getTenantId(),
                    identity.getRole(), identity.isVerified(), SENTINEL);
        }
    }
}

package com.liangtouwu.common.security;

import org.springframework.boot.context.properties.ConfigurationProperties;

import java.util.ArrayList;
import java.util.List;

/**
 * 认证与跨域配置
 * =====================================
 * 所有安全相关开关集中于此，避免散落在各处的 {@code @Value} 默认值成为隐式后门。
 *
 * <p>与 AI 服务端环境变量的对应关系（两侧必须配置相同的 secret / issuer）：
 * <pre>
 *   liangtouwu.auth.jwt.secret    &lt;-&gt;  PIGBOT_JWT_SECRET
 *   liangtouwu.auth.jwt.issuer    &lt;-&gt;  PIGBOT_JWT_ISSUER
 *   liangtouwu.auth.jwt.audience  &lt;-&gt;  PIGBOT_JWT_AUDIENCE
 *   liangtouwu.auth.mode          &lt;-&gt;  PIGBOT_AUTH_MODE
 * </pre>
 */
@ConfigurationProperties(prefix = "liangtouwu.auth")
public class AuthProperties {

    /** 严格 JWT 校验模式（生产默认）。 */
    public static final String MODE_JWT = "jwt";

    /**
     * 开发专用的请求头自述身份模式。
     *
     * <p>复现历史行为（信任 {@code X-User-ID}），仅为本地开发与既有前端演示保留。
     * 必须显式开启，且在 {@code prod} Profile 下拒绝启动。
     */
    public static final String MODE_DEV_INSECURE_HEADERS = "dev_insecure_headers";

    private String mode = MODE_JWT;

    private final Jwt jwt = new Jwt();

    private final Cors cors = new Cors();

    public String getMode() {
        return mode;
    }

    public void setMode(String mode) {
        this.mode = mode;
    }

    public Jwt getJwt() {
        return jwt;
    }

    public Cors getCors() {
        return cors;
    }

    public boolean isDevInsecureHeaderMode() {
        return MODE_DEV_INSECURE_HEADERS.equalsIgnoreCase(mode == null ? "" : mode.trim());
    }

    public static class Jwt {

        /**
         * HMAC-SHA256 签名密钥。
         *
         * <p><b>刻意没有默认值。</b>历史实现内置了
         * {@code liangtouwu-secret-key-for-jwt-signing-2024}，任何读过仓库的人都能
         * 用它伪造任意用户、任意租户、任意角色的令牌。
         */
        private String secret;

        /** 令牌签发者，两侧共用。 */
        private String issuer = "liangtouwu-auth";

        /** 受众，留空表示不校验。 */
        private String audience = "";

        /** 令牌有效期（秒），默认 2 小时。 */
        private long expirationSeconds = 7200L;

        /**
         * 会话绝对上限（秒），默认 12 小时。
         *
         * <p>续期是滑动的：每次 {@code POST /auth/refresh} 都签发一枚有效期重新
         * 起算的令牌。若只有这一条规则，一个持续活跃的会话可以无限延长下去，
         * 被盗令牌也就永久可用——攻击者只要不停续期即可。
         *
         * <p>因此另设一条以<b>首次登录</b>为起点的硬上限。超过它必须重新提供口令，
         * 届时账号状态、角色与租户都会被重新读取。
         *
         * <p>取 12 小时是按现场作业估的：涵盖一整个白班，又不至于让一枚在班中
         * 被复制走的令牌跨到第二天。
         */
        private long maxSessionSeconds = 43200L;

        /**
         * 允许的时钟偏移（秒）。
         *
         * <p>Java 与 Python 服务可能部署在不同主机上，少量偏移容忍是必要的；
         * 但不宜过大，否则等于延长了已过期令牌的可用窗口。
         */
        private long clockSkewSeconds = 30L;

        public String getSecret() {
            return secret;
        }

        public void setSecret(String secret) {
            this.secret = secret;
        }

        public String getIssuer() {
            return issuer;
        }

        public void setIssuer(String issuer) {
            this.issuer = issuer;
        }

        public String getAudience() {
            return audience;
        }

        public void setAudience(String audience) {
            this.audience = audience;
        }

        public long getExpirationSeconds() {
            return expirationSeconds;
        }

        public void setExpirationSeconds(long expirationSeconds) {
            this.expirationSeconds = expirationSeconds;
        }

        public long getMaxSessionSeconds() {
            return maxSessionSeconds;
        }

        public void setMaxSessionSeconds(long maxSessionSeconds) {
            this.maxSessionSeconds = maxSessionSeconds;
        }

        public long getClockSkewSeconds() {
            return clockSkewSeconds;
        }

        public void setClockSkewSeconds(long clockSkewSeconds) {
            this.clockSkewSeconds = clockSkewSeconds;
        }
    }

    public static class Cors {

        /**
         * 允许的来源域白名单。
         *
         * <p>生产环境必须显式配置；空值在 prod 下会导致启动失败，而不是回退到
         * 内置的 localhost 列表。
         */
        private List<String> allowedOrigins = new ArrayList<>();

        private boolean allowCredentials = true;

        public List<String> getAllowedOrigins() {
            return allowedOrigins;
        }

        public void setAllowedOrigins(List<String> allowedOrigins) {
            this.allowedOrigins = allowedOrigins;
        }

        public boolean isAllowCredentials() {
            return allowCredentials;
        }

        public void setAllowCredentials(boolean allowCredentials) {
            this.allowCredentials = allowCredentials;
        }
    }
}

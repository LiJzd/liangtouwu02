package com.liangtouwu.common.security;

import java.util.Collections;
import java.util.List;
import java.util.Objects;

/**
 * 已验证身份 (Verified Identity)
 * =====================================
 * 一次成功的凭证校验结果，是系统中 userId / tenantId / role 的<b>唯一</b>合法来源。
 *
 * <p>与 AI 服务端 {@code ai-service/pigbot-dsh/security/auth.py} 的
 * {@code VerifiedIdentity} 保持字段级一致，两侧共用同一套 JWT 声明契约，
 * 因此任一侧签发的令牌都可被对侧验证。
 *
 * <p><b>关键约束</b>：请求体、查询参数、自定义 Header 以及大模型的输出
 * 均<b>不得</b>覆盖此处的任何字段。历史实现直接信任 {@code X-User-ID} 请求头，
 * 等价于把租户隔离的决定权交给调用方。
 */
public final class VerifiedIdentity {

    private final String userId;
    private final String tenantId;
    private final String role;
    private final List<String> permissions;
    private final String channel;
    private final String tokenId;
    private final Long expiresAtEpochSeconds;

    /**
     * 会话起点（{@code ses} 声明，秒）。
     *
     * <p>与 {@code iat} 的区别是续期行为：{@code iat} 每次续期都前移，本字段固定
     * 为首次登录时刻。会话绝对上限依此判定，否则不断续期即可无限延长会话。
     *
     * <p>本次改动之前签发的令牌没有该声明，此时退回其 {@code iat}；两者都缺失
     * 时为 {@code null}，续期将被拒绝。
     */
    private final Long sessionStartedAtEpochSeconds;

    /**
     * 标识该身份是否经过密码学验证。
     *
     * <p>{@code dev_insecure_headers} 模式下由请求头自述的身份为 {@code false}，
     * 以便审计日志能区分"已验证签名"与"开发模式自述"。
     */
    private final boolean verified;

    private VerifiedIdentity(Builder builder) {
        this.userId = Objects.requireNonNull(builder.userId, "userId");
        this.tenantId = Objects.requireNonNull(builder.tenantId, "tenantId");
        this.role = builder.role == null ? Roles.GUEST : builder.role;
        this.permissions = builder.permissions == null
                ? Collections.emptyList()
                : List.copyOf(builder.permissions);
        this.channel = builder.channel == null || builder.channel.isBlank() ? "web" : builder.channel;
        this.tokenId = builder.tokenId;
        this.expiresAtEpochSeconds = builder.expiresAtEpochSeconds;
        this.sessionStartedAtEpochSeconds = builder.sessionStartedAtEpochSeconds;
        this.verified = builder.verified;
    }

    public static Builder builder() {
        return new Builder();
    }

    public String getUserId() {
        return userId;
    }

    public String getTenantId() {
        return tenantId;
    }

    public String getRole() {
        return role;
    }

    public List<String> getPermissions() {
        return permissions;
    }

    public String getChannel() {
        return channel;
    }

    public String getTokenId() {
        return tokenId;
    }

    public Long getExpiresAtEpochSeconds() {
        return expiresAtEpochSeconds;
    }

    public Long getSessionStartedAtEpochSeconds() {
        return sessionStartedAtEpochSeconds;
    }

    public boolean isVerified() {
        return verified;
    }

    /** Spring Security 权限名：{@code ROLE_} 前缀是 {@code hasRole()} 的约定要求。 */
    public String getAuthority() {
        return "ROLE_" + role;
    }

    @Override
    public String toString() {
        // 不输出权限明细与 tokenId，避免审计日志成为令牌信息的泄露面。
        return "VerifiedIdentity{userId='" + userId + "', tenantId='" + tenantId
                + "', role='" + role + "', channel='" + channel
                + "', verified=" + verified + '}';
    }

    public static final class Builder {
        private String userId;
        private String tenantId;
        private String role;
        private List<String> permissions;
        private String channel;
        private String tokenId;
        private Long expiresAtEpochSeconds;
        private Long sessionStartedAtEpochSeconds;
        private boolean verified = true;

        public Builder userId(String userId) {
            this.userId = userId;
            return this;
        }

        public Builder tenantId(String tenantId) {
            this.tenantId = tenantId;
            return this;
        }

        public Builder role(String role) {
            this.role = role;
            return this;
        }

        public Builder permissions(List<String> permissions) {
            this.permissions = permissions;
            return this;
        }

        public Builder channel(String channel) {
            this.channel = channel;
            return this;
        }

        public Builder tokenId(String tokenId) {
            this.tokenId = tokenId;
            return this;
        }

        public Builder expiresAtEpochSeconds(Long expiresAtEpochSeconds) {
            this.expiresAtEpochSeconds = expiresAtEpochSeconds;
            return this;
        }

        public Builder sessionStartedAtEpochSeconds(Long sessionStartedAtEpochSeconds) {
            this.sessionStartedAtEpochSeconds = sessionStartedAtEpochSeconds;
            return this;
        }

        public Builder verified(boolean verified) {
            this.verified = verified;
            return this;
        }

        public VerifiedIdentity build() {
            return new VerifiedIdentity(this);
        }
    }
}

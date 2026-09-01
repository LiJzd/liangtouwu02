package com.liangtouwu.common.security;

/**
 * 凭证校验失败
 * =====================================
 * 与 AI 服务端 {@code security/auth.py} 的 {@code AuthenticationError} 对应，
 * 同样携带机器可读的 {@code reason}。
 *
 * <p>区分 {@code EXPIRED} 与其他失败原因是有意义的：前者是普通的会话超时，
 * 客户端应当去刷新令牌；后者（尤其是签名不匹配）是伪造迹象，应当告警。
 */
public class AuthenticationException extends RuntimeException {

    /** 缺少 Authorization 头或头格式不正确。 */
    public static final String REASON_MISSING_TOKEN = "missing_token";
    /** 令牌已过期。 */
    public static final String REASON_EXPIRED = "expired";
    /** 签名校验失败——伪造迹象。 */
    public static final String REASON_INVALID_SIGNATURE = "invalid_signature";
    /** 令牌结构损坏、算法不符或声明缺失。 */
    public static final String REASON_INVALID_TOKEN = "invalid_token";
    /** 必需声明缺失（sub / tid）。 */
    public static final String REASON_INVALID_CLAIMS = "invalid_claims";
    /**
     * 令牌本身有效，但已被吊销（退出登录）或所属账号已被管理员强制下线。
     *
     * <p>与 {@link #REASON_INVALID_CLAIMS} 分开：那是"这枚令牌不成立"，这里是
     * "令牌成立但已被作废"。前者可能是伪造，后者是正常的管理动作，客户端应当
     * 引导重新登录而非重试。</p>
     */
    public static final String REASON_REVOKED = "revoked";

    private final String reason;

    public AuthenticationException(String message, String reason) {
        super(message);
        this.reason = reason;
    }

    public AuthenticationException(String message, String reason, Throwable cause) {
        super(message, cause);
        this.reason = reason;
    }

    public String getReason() {
        return reason;
    }
}

package com.liangtouwu.common.security;

import java.time.Instant;

/**
 * 令牌吊销名单
 * =====================================
 * JWT 是无状态凭证：签名有效、未过期，服务端就该接受它。这带来一个后果——
 * 在引入本接口之前，"退出登录"只是前端删掉本地令牌，令牌本身在到期前
 * （默认 7200 秒）始终可用。改口令也不影响它，因为签名用的是服务端密钥。
 *
 * <p>本接口按 {@code jti}（签发时写入的令牌唯一标识）记录被吊销的令牌，
 * 由 {@link JwtAuthenticationFilter} 在验签之后、放行之前查询。
 *
 * <h3>为何存 jti 而不是令牌全文</h3>
 * 令牌全文就是凭证本身。把它落库等于在另一处多存一份可重放的密钥，
 * 一旦库被读走，吊销名单反倒成了凭证仓库。{@code jti} 只是标识符，
 * 单独持有它无法通过认证。
 *
 * <h3>实现要求</h3>
 * {@link #isRevoked(String)} 处在每个已认证请求的关键路径上，必须廉价。
 * 更重要的是：查询失败时<b>不得</b>当作"未吊销"放行——那会让一次数据库抖动
 * 变成吊销机制的静默失效。实现应当抛出异常，由调用方决定拒绝。
 */
public interface TokenDenylist {

    /** 吊销原因：用户主动退出。 */
    String REASON_LOGOUT = "logout";

    /** 吊销原因：管理员强制下线。 */
    String REASON_ADMIN_REVOKE = "admin_revoke";

    /** 吊销原因：凭证疑似泄露。 */
    String REASON_COMPROMISED = "compromised";

    /**
     * 该令牌是否已被吊销。
     *
     * @param jti 令牌唯一标识；为 {@code null} 或空白时返回 {@code false}
     *            （无 jti 的令牌无法被吊销，另见
     *            {@link JwtAuthenticationFilter} 对此的处理）
     * @throws TokenDenylistUnavailableException 名单不可查询时抛出。
     *         刻意不返回 {@code false}：把"查不到"等同于"未吊销"会让存储故障
     *         静默地放行所有已吊销令牌。
     */
    boolean isRevoked(String jti);

    /**
     * 吊销一枚令牌。
     *
     * <p>幂等：重复吊销同一 {@code jti} 不应报错，也不应覆盖首次吊销的时刻——
     * 审计需要的是"最早何时被吊销"。
     *
     * @param jti       令牌唯一标识
     * @param userId    令牌所属账号，供审计追溯
     * @param tenantId  令牌所属租户
     * @param reason    吊销原因，取本接口的 {@code REASON_*} 常量
     * @param expiresAt 原令牌到期时刻；到期后该记录可被清理，因为令牌自身的
     *                  exp 校验此时已经会拒绝它
     */
    void revoke(String jti, String userId, String tenantId, String reason, Instant expiresAt);

    /**
     * 清理已过期的吊销记录。
     *
     * <p>只删除 {@code expires_at} 早于当前时刻的行：这些令牌即使不在名单上
     * 也会因为过期而被拒绝，留着只是让表无界增长。
     *
     * @return 删除的行数
     */
    int purgeExpired();
}

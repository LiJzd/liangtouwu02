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
 * <h3>两种粒度</h3>
 * 按 jti 吊销只能作用于<b>某一枚已知的令牌</b>，够用于"用户点了退出"。
 * 管理员发现账号异常时并不知道对方持有哪些 jti，且对方还能不断续期换新令牌，
 * 因此还需要按账号下线：{@link #revokeUserSessions} 记录一个会话截止点，
 * 会话起点早于它的令牌全部被拒。
 *
 * <h3>实现要求</h3>
 * {@link #isRevoked(String, String, Long)} 处在每个已认证请求的关键路径上，
 * 必须廉价——两种粒度应当在<b>一次</b>查询里判完，而不是各查一次。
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
     * 该令牌是否已被吊销——按 jti，或因所属账号被强制下线。
     *
     * <p>两项检查刻意合成一个方法：分成两个方法的话，一个实现可以只覆写其中
     * 一个而完全满足接口，另一项检查于是静默失效，且接口自身的测试照样全绿。
     *
     * @param jti              令牌唯一标识；为 {@code null} 或空白时跳过按 jti
     *                         的检查（无 jti 的令牌无法被单独吊销，另见
     *                         {@link JwtAuthenticationFilter} 对此的处理）
     * @param userId           令牌所属账号；为 {@code null} 时跳过账号下线检查
     * @param sessionStartedAt 会话起点（{@code ses} 声明，epoch 秒）。
     *                         为 {@code null} 时——即令牌没有这个声明——只要该
     *                         账号存在生效中的下线记录就一律拒绝：无从判断这个
     *                         会话是下线之前还是之后开始的，而放行会让一枚旧
     *                         令牌绕过强制下线。
     * @throws TokenDenylistUnavailableException 名单不可查询时抛出。
     *         刻意不返回 {@code false}：把"查不到"等同于"未吊销"会让存储故障
     *         静默地放行所有已吊销令牌。
     */
    boolean isRevoked(String jti, String userId, Long sessionStartedAt);

    /**
     * 只按 jti 检查。
     *
     * <p>便捷重载，供不关心账号下线的调用方与既有测试使用。生产路径应当调用
     * 三参数形式，否则强制下线不会生效。
     */
    default boolean isRevoked(String jti) {
        return isRevoked(jti, null, null);
    }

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
     * 强制下线一个账号：其在 {@code notBefore} 之前开始的会话全部失效。
     *
     * <p>与 {@link #revoke} 的区别在粒度。按 jti 吊销需要先知道 jti，而管理员
     * 手上没有；即便逐个吊销，对方续期后拿到的新 jti 也不在名单上。
     *
     * <p>比对的是会话起点（{@code ses}）而非令牌签发时刻（{@code iat}）。
     * 用 iat 的写法看起来能用，但用户下一次续期就会拿到一枚 iat 更新的令牌，
     * 强制下线的有效期于是不足一个续期周期。ses 在续期时原值不变，因此该次
     * 登录派生出的每一枚令牌都会被拒。
     *
     * <p>幂等且可重复：再次下线同一账号应覆盖为更晚的截止点。
     *
     * @param userId    被下线的账号
     * @param tenantId  账号所属租户，供审计
     * @param notBefore 截止时刻，会话起点早于它的令牌一律拒绝。通常取"当前"
     * @param reason    下线原因，取本接口的 {@code REASON_*} 常量
     * @param expiresAt 本条记录可被清理的时刻，通常取 {@code notBefore} 加上
     *                  会话绝对上限：过后 ses 早于截止点的令牌必定已失效
     */
    void revokeUserSessions(String userId, String tenantId, Instant notBefore,
                            String reason, Instant expiresAt);

    /**
     * 清理已过期的吊销记录与下线记录。
     *
     * <p>只删除 {@code expires_at} 早于当前时刻的行：这些令牌即使不在名单上
     * 也会因为过期而被拒绝，留着只是让表无界增长。
     *
     * @return 删除的行数
     */
    int purgeExpired();
}

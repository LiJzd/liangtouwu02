package com.liangtouwu.business.mapper;

import org.apache.ibatis.annotations.Delete;
import org.apache.ibatis.annotations.Insert;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import org.apache.ibatis.annotations.Select;

import java.time.Instant;

/**
 * 令牌吊销名单数据访问
 * =====================================
 * 对应迁移 005 建立的 {@code token_denylist} 表。
 *
 * <p>沿用 {@link SysUserMapper} 的注解式写法：四条语句都没有动态条件，
 * 单独建一个 XML 只会多一处需要同步维护的地方。
 */
@Mapper
public interface TokenDenylistMapper {

    /**
     * 该 jti 是否存在<b>且尚未到期</b>的吊销记录。
     *
     * <p>{@code expires_at > CURRENT_TIMESTAMP} 这个条件不是优化：清理任务落后时，
     * 表里会残留已过期的行，命中它们会把早已失效的令牌当作"被吊销"——结论虽然
     * 一致（都拒绝），但会让诊断日志把 exp 过期误报成主动吊销。
     *
     * <p>走主键 + {@code idx_token_denylist_expires}，代价与令牌验签同量级。
     */
    @Select("SELECT COUNT(1) FROM token_denylist "
            + "WHERE jti = #{jti} AND expires_at > CURRENT_TIMESTAMP")
    int countActive(@Param("jti") String jti);

    /**
     * 一次查完两种粒度：这枚令牌被吊销了，<b>或者</b>它所属账号被强制下线且
     * 本次会话开始于截止点之前。
     *
     * <p>合成一条 SQL 而非查两次：这条语句在每个已认证请求的关键路径上，
     * 两次往返的代价会直接加在每个接口的响应时间上。
     *
     * <p>{@code #{sessionStartedAt} IS NULL} 那一支让缺少 {@code ses} 声明的
     * 令牌在存在下线记录时一律命中：无从判断它是下线之前还是之后签发的，
     * 放行等于给旧令牌留一条绕过强制下线的路。
     *
     * <p>{@code not_before >= sessionStartedAt} 用的是非严格比较，与
     * {@code InMemoryTokenDenylist.isSessionCutOff} 保持一致：两处都只有秒级精度，
     * 同秒的会话起点无从判断先后，取拒绝。两个实现必须同号——一边严格一边非严格
     * 会让同一枚令牌在换存储后结论相反。
     */
    @Select("SELECT ("
            + "  SELECT COUNT(1) FROM token_denylist "
            + "   WHERE jti = #{jti} AND expires_at > CURRENT_TIMESTAMP"
            + ") + ("
            + "  SELECT COUNT(1) FROM user_session_cutoff "
            + "   WHERE user_id = #{userId} AND expires_at > CURRENT_TIMESTAMP "
            + "     AND (#{sessionStartedAt} IS NULL OR not_before >= #{sessionStartedAt})"
            + ")")
    int countActiveRevocations(@Param("jti") String jti,
                               @Param("userId") String userId,
                               @Param("sessionStartedAt") Long sessionStartedAt);

    /**
     * 写入或更新账号会话截止点。
     *
     * <p>与 {@link #insertIgnoreDuplicate} 相反，这里<b>要</b>覆盖：截止点是
     * 生效范围而非审计时刻，重复下线应当取更晚的那个。{@code GREATEST} 防止
     * 一次时钟回拨或乱序调用把截止点往回挪，那会让刚下线的会话重新可用。
     */
    @Insert("INSERT INTO user_session_cutoff "
            + "(user_id, tenant_id, not_before, reason, operator_id, expires_at) "
            + "VALUES (#{userId}, #{tenantId}, #{notBefore}, #{reason}, #{operatorId}, #{expiresAt}) "
            + "ON DUPLICATE KEY UPDATE "
            + "  not_before = GREATEST(not_before, VALUES(not_before)), "
            + "  tenant_id = VALUES(tenant_id), "
            + "  reason = VALUES(reason), "
            + "  operator_id = VALUES(operator_id), "
            + "  revoked_at = CURRENT_TIMESTAMP, "
            + "  expires_at = GREATEST(expires_at, VALUES(expires_at))")
    int upsertSessionCutoff(@Param("userId") String userId,
                            @Param("tenantId") String tenantId,
                            @Param("notBefore") long notBefore,
                            @Param("reason") String reason,
                            @Param("operatorId") String operatorId,
                            @Param("expiresAt") Instant expiresAt);

    /** 删除已到期的下线记录。 */
    @Delete("DELETE FROM user_session_cutoff WHERE expires_at <= CURRENT_TIMESTAMP")
    int deleteExpiredCutoffs();

    /** 某账号当前生效的下线截止点；无记录时返回 {@code null}。供诊断与测试。 */
    @Select("SELECT not_before FROM user_session_cutoff "
            + "WHERE user_id = #{userId} AND expires_at > CURRENT_TIMESTAMP")
    Long findActiveCutoff(@Param("userId") String userId);

    /**
     * 写入吊销记录。
     *
     * <p>{@code ON DUPLICATE KEY UPDATE jti = jti} 是一个刻意的空更新：
     * 重复吊销同一枚令牌不报错，也不覆盖 {@code revoked_at}——审计要的是
     * "最早何时被吊销"，被第二次调用刷新成后来的时刻就失去了意义。
     */
    @Insert("INSERT INTO token_denylist (jti, user_id, tenant_id, reason, expires_at) "
            + "VALUES (#{jti}, #{userId}, #{tenantId}, #{reason}, #{expiresAt}) "
            + "ON DUPLICATE KEY UPDATE jti = jti")
    int insertIgnoreDuplicate(@Param("jti") String jti,
                              @Param("userId") String userId,
                              @Param("tenantId") String tenantId,
                              @Param("reason") String reason,
                              @Param("expiresAt") Instant expiresAt);

    /**
     * 删除已到期的吊销记录。
     *
     * <p>只删 {@code expires_at} 已过的行：这些令牌即使不在名单上也会因自身
     * exp 校验被拒，留着只是让表无界增长。
     */
    @Delete("DELETE FROM token_denylist WHERE expires_at <= CURRENT_TIMESTAMP")
    int deleteExpired();

    /** 当前仍然生效的吊销记录数。供健康检查与诊断。 */
    @Select("SELECT COUNT(1) FROM token_denylist WHERE expires_at > CURRENT_TIMESTAMP")
    int countAllActive();
}

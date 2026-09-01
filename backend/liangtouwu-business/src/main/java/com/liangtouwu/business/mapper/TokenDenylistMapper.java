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

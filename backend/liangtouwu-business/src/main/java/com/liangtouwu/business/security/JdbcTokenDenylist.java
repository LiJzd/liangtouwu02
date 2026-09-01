package com.liangtouwu.business.security;

import com.liangtouwu.business.mapper.TokenDenylistMapper;
import com.liangtouwu.common.security.TokenDenylist;
import com.liangtouwu.common.security.TokenDenylistUnavailableException;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.dao.DataAccessException;
import org.springframework.stereotype.Component;

import java.time.Instant;

/**
 * 数据库支撑的吊销名单
 * =====================================
 * 生产实现。相对 {@code InMemoryTokenDenylist} 的区别只有一点，但很关键：
 * 吊销记录跨实例、跨重启有效。
 *
 * <h3>查询失败时抛异常而非返回 false</h3>
 * 这是本类最重要的一行代码。{@code catch (Exception e) { return false; }} 会让
 * 一次数据库抖动把吊销机制整体静默关闭——所有已吊销令牌在抖动期间重新可用，
 * 而现场只看到一条被忽略的告警。因此查询失败一律转成
 * {@link TokenDenylistUnavailableException}，由过滤器拒绝请求。
 *
 * <p>写入路径的取舍相反：{@link #revoke} 失败时<b>抛出</b>，让退出登录接口返回
 * 5xx。让它静默成功更糟——用户以为已经退出，令牌却仍然有效。
 */
@Component
public class JdbcTokenDenylist implements TokenDenylist {

    private static final Logger log = LoggerFactory.getLogger(JdbcTokenDenylist.class);

    /** 无 expires_at 时的兜底存活期，与默认令牌有效期（7200 秒）留足余量。 */
    private static final long FALLBACK_TTL_SECONDS = 86400L;

    private final TokenDenylistMapper mapper;

    public JdbcTokenDenylist(TokenDenylistMapper mapper) {
        this.mapper = mapper;
    }

    @Override
    public boolean isRevoked(String jti) {
        if (jti == null || jti.isBlank()) {
            return false;
        }
        try {
            return mapper.countActive(jti) > 0;
        } catch (DataAccessException e) {
            // 见类注释：绝不降级为"未吊销"。
            throw new TokenDenylistUnavailableException(
                    "查询令牌吊销名单失败，无法判定 jti=" + jti + " 是否已吊销", e);
        }
    }

    @Override
    public void revoke(String jti, String userId, String tenantId, String reason, Instant expiresAt) {
        if (jti == null || jti.isBlank()) {
            // 无 jti 的令牌无法被精确吊销。如实记录，不假装成功。
            log.warn("[AUTH] 收到无 jti 的吊销请求 user={} reason={}，无法吊销", userId, reason);
            return;
        }
        Instant effectiveExpiry = expiresAt == null
                ? Instant.now().plusSeconds(FALLBACK_TTL_SECONDS)
                : expiresAt;

        try {
            mapper.insertIgnoreDuplicate(jti, userId, tenantId,
                    reason == null ? REASON_LOGOUT : reason, effectiveExpiry);
        } catch (DataAccessException e) {
            throw new TokenDenylistUnavailableException(
                    "写入令牌吊销记录失败 jti=" + jti + "，该令牌仍然有效", e);
        }

        log.info("[AUTH] 令牌已吊销 jti={} user={} tenant={} reason={} 到期={}",
                jti, userId, tenantId, reason, effectiveExpiry);
    }

    @Override
    public int purgeExpired() {
        try {
            int removed = mapper.deleteExpired();
            if (removed > 0) {
                log.info("[AUTH] 已清理过期吊销记录 {} 条，剩余生效记录 {} 条",
                        removed, mapper.countAllActive());
            }
            return removed;
        } catch (DataAccessException e) {
            // 清理失败不影响正确性，只影响表的大小。记录后返回 0，不要因为
            // 一次清理失败把定时任务线程打挂。
            log.error("[AUTH] 清理过期吊销记录失败，表将继续增长: {}", e.getMessage());
            return 0;
        }
    }
}

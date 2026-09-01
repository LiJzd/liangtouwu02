package com.liangtouwu.common.security;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.time.Instant;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/**
 * 进程内吊销名单
 * =====================================
 * 单实例开发与测试用的实现。它是<b>正确的</b>，但只在一个进程内正确：
 *
 * <ul>
 *   <li>多实例部署时，在 A 实例退出登录，B 实例并不知道，令牌在 B 上仍然可用；</li>
 *   <li>进程重启后名单清空，所有此前吊销的令牌重新可用。</li>
 * </ul>
 *
 * 因此 {@link SecurityConfig} 在生产 Profile 下会拒绝以本实现启动——
 * 一个"看起来能退出登录、实际吊销不掉"的系统比明确不支持吊销更危险。
 * 生产环境请提供 {@code JdbcTokenDenylist}（在 liangtouwu-business 模块）。
 *
 * <p>容量有上界：吊销记录只在令牌到期前有意义，因此每次写入时顺带清理过期项。
 * 没有这一步，一个长期运行的进程会把每次退出登录都永久累积下来。
 */
public class InMemoryTokenDenylist implements TokenDenylist {

    private static final Logger log = LoggerFactory.getLogger(InMemoryTokenDenylist.class);

    /** jti → 原令牌到期时刻。 */
    private final Map<String, Instant> revoked = new ConcurrentHashMap<>();

    @Override
    public boolean isRevoked(String jti) {
        if (jti == null || jti.isBlank()) {
            return false;
        }
        Instant expiresAt = revoked.get(jti);
        if (expiresAt == null) {
            return false;
        }
        // 已过期的记录等价于不存在：令牌自身的 exp 校验已经会拒绝它。
        if (expiresAt.isBefore(Instant.now())) {
            revoked.remove(jti);
            return false;
        }
        return true;
    }

    @Override
    public void revoke(String jti, String userId, String tenantId, String reason, Instant expiresAt) {
        if (jti == null || jti.isBlank()) {
            // 无 jti 的令牌无法被精确吊销。如实记录，不假装成功。
            log.warn("[AUTH] 收到无 jti 的吊销请求 user={} reason={}，无法吊销", userId, reason);
            return;
        }
        Instant effectiveExpiry = expiresAt == null ? Instant.now().plusSeconds(86400) : expiresAt;

        // putIfAbsent：重复吊销不覆盖首次记录，审计需要最早的吊销时刻。
        revoked.putIfAbsent(jti, effectiveExpiry);
        purgeExpired();

        log.info("[AUTH] 令牌已吊销 jti={} user={} tenant={} reason={}",
                jti, userId, tenantId, reason);
    }

    @Override
    public int purgeExpired() {
        Instant now = Instant.now();
        int before = revoked.size();
        revoked.entrySet().removeIf(entry -> entry.getValue().isBefore(now));
        return before - revoked.size();
    }

    /** 当前名单规模。仅供测试与诊断。 */
    public int size() {
        return revoked.size();
    }
}

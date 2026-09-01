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

    /** userId → 会话截止点，会话起点早于它的令牌一律拒绝。 */
    private final Map<String, SessionCutoff> cutoffs = new ConcurrentHashMap<>();

    /** 一条强制下线记录：截止点，以及本记录自身可被清理的时刻。 */
    private record SessionCutoff(Instant notBefore, Instant expiresAt) {
    }

    @Override
    public boolean isRevoked(String jti, String userId, Long sessionStartedAt) {
        return isJtiRevoked(jti) || isSessionCutOff(userId, sessionStartedAt);
    }

    private boolean isJtiRevoked(String jti) {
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

    private boolean isSessionCutOff(String userId, Long sessionStartedAt) {
        if (userId == null || userId.isBlank()) {
            return false;
        }
        SessionCutoff cutoff = cutoffs.get(userId);
        if (cutoff == null) {
            return false;
        }
        if (cutoff.expiresAt().isBefore(Instant.now())) {
            cutoffs.remove(userId);
            return false;
        }
        if (sessionStartedAt == null) {
            // 无从判断这个会话是下线之前还是之后开始的。拒绝：放行会让一枚
            // 没有 ses 声明的旧令牌绕过强制下线。
            return true;
        }
        // 用 <= 而非 <：ses 与 not_before 都只到秒。会话起点与截止点落在同一秒时，
        // 无从判断它是在管理员点下"强制下线"之前还是之后签发的——这与上面
        // sessionStartedAt == null 的处境相同，因此同样取拒绝。
        //
        // 若用严格小于，同秒签发的令牌会在整个会话上限（默认 8 小时）内继续可用，
        // 而管理员已经收到"该账号当前全部会话已失效"的回执：一次静默失效的安全
        // 控制。反方向的代价是同一秒内重新登录会拿到一枚立即失效的令牌，下一秒
        // 重登即可恢复。8 小时的静默失效比 1 秒的登录重试严重得多，故取拒绝。
        return sessionStartedAt <= cutoff.notBefore().getEpochSecond();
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
    public void revokeUserSessions(String userId, String tenantId, Instant notBefore,
                                   String reason, Instant expiresAt) {
        if (userId == null || userId.isBlank()) {
            log.warn("[AUTH] 收到无账号的强制下线请求 reason={}，无法下线", reason);
            return;
        }
        Instant effectiveNotBefore = notBefore == null ? Instant.now() : notBefore;
        Instant effectiveExpiry = expiresAt == null
                ? effectiveNotBefore.plusSeconds(86400)
                : expiresAt;

        // merge 取更晚的截止点：与 revoke 的 putIfAbsent 相反。那里保留最早的
        // 吊销时刻是为了审计；这里截止点是<b>生效范围</b>，往回退会让刚下线的
        // 会话重新可用。
        cutoffs.merge(
                userId,
                new SessionCutoff(effectiveNotBefore, effectiveExpiry),
                (existing, incoming) -> incoming.notBefore().isAfter(existing.notBefore())
                        ? incoming
                        : existing);
        purgeExpired();

        log.info("[AUTH] 账号会话已强制下线 user={} tenant={} notBefore={} reason={}",
                userId, tenantId, effectiveNotBefore, reason);
    }

    @Override
    public int purgeExpired() {
        Instant now = Instant.now();
        int before = revoked.size() + cutoffs.size();
        revoked.entrySet().removeIf(entry -> entry.getValue().isBefore(now));
        cutoffs.entrySet().removeIf(entry -> entry.getValue().expiresAt().isBefore(now));
        return before - revoked.size() - cutoffs.size();
    }

    /** 当前名单规模（吊销令牌数，不含下线记录）。仅供测试与诊断。 */
    public int size() {
        return revoked.size();
    }

    /** 当前生效的强制下线记录数。仅供测试与诊断。 */
    public int cutoffCount() {
        return cutoffs.size();
    }
}

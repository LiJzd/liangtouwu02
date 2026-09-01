package com.liangtouwu.business.security;

import com.liangtouwu.common.security.TokenDenylist;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

/**
 * 吊销名单清理任务
 * =====================================
 * 吊销记录只在原令牌到期前有意义：过期之后，令牌自身的 {@code exp} 校验已经会
 * 拒绝它，名单里那一行不再影响任何判断。没有这个任务，表会随每次退出登录
 * 单向增长，而 {@code countActive} 的索引扫描也会随之变慢。
 *
 * <p>每小时整点执行。频率不必更高：过期记录多留一会儿不影响正确性
 * （{@code countActive} 本身带 {@code expires_at > CURRENT_TIMESTAMP} 条件），
 * 只是占些空间。
 *
 * <p>失败不抛出：{@link TokenDenylist#purgeExpired()} 内部已捕获并记录。
 * 一次清理失败不该让调度线程停摆，也不该影响认证路径。
 */
@Component
public class TokenDenylistMaintenanceTask {

    private static final Logger log = LoggerFactory.getLogger(TokenDenylistMaintenanceTask.class);

    private final TokenDenylist tokenDenylist;

    public TokenDenylistMaintenanceTask(TokenDenylist tokenDenylist) {
        this.tokenDenylist = tokenDenylist;
    }

    @Scheduled(cron = "0 5 * * * ?")
    public void purgeExpiredRevocations() {
        int removed = tokenDenylist.purgeExpired();
        if (removed > 0) {
            log.debug("[AUTH] 定时清理移除过期吊销记录 {} 条", removed);
        }
    }
}

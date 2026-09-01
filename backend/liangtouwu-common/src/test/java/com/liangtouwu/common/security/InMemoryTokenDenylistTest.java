package com.liangtouwu.common.security;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import java.time.Instant;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * 进程内吊销名单
 * =====================================
 * 与 {@code JdbcTokenDenylistTest} 断言同一组语义。两份实现必须在这些点上
 * 表现一致，否则"开发环境能退出登录、生产环境退不掉"这类问题只会在部署后暴露。
 */
class InMemoryTokenDenylistTest {

    private final InMemoryTokenDenylist denylist = new InMemoryTokenDenylist();

    private static Instant inTenMinutes() {
        return Instant.now().plusSeconds(600);
    }

    @Test
    @DisplayName("未吊销的 jti 返回 false")
    void unknownJtiIsNotRevoked() {
        assertFalse(denylist.isRevoked("never_seen_before"));
    }

    @Test
    @DisplayName("吊销后同一 jti 返回 true")
    void revokedJtiIsReported() {
        denylist.revoke("jti_a", "u1", "t1", TokenDenylist.REASON_LOGOUT, inTenMinutes());
        assertTrue(denylist.isRevoked("jti_a"));
    }

    @Test
    @DisplayName("吊销只影响指定 jti")
    void revocationDoesNotLeakToOtherTokens() {
        denylist.revoke("jti_a", "u1", "t1", TokenDenylist.REASON_LOGOUT, inTenMinutes());
        assertFalse(denylist.isRevoked("jti_b"));
    }

    @Test
    @DisplayName("重复吊销不报错，且不新增记录")
    void revokeIsIdempotent() {
        denylist.revoke("jti_a", "u1", "t1", TokenDenylist.REASON_LOGOUT, inTenMinutes());
        denylist.revoke("jti_a", "u1", "t1", TokenDenylist.REASON_ADMIN_REVOKE, inTenMinutes());
        assertEquals(1, denylist.size());
        assertTrue(denylist.isRevoked("jti_a"));
    }

    @Test
    @DisplayName("null 与空白 jti 视为未吊销，且不写入名单")
    void blankJtiIsIgnored() {
        assertFalse(denylist.isRevoked(null));
        assertFalse(denylist.isRevoked("   "));

        denylist.revoke(null, "u1", "t1", TokenDenylist.REASON_LOGOUT, inTenMinutes());
        denylist.revoke("  ", "u1", "t1", TokenDenylist.REASON_LOGOUT, inTenMinutes());
        assertEquals(0, denylist.size(), "空白 jti 被写进了名单，会污染后续查询");
    }

    @Test
    @DisplayName("已过期的吊销记录视为不存在：拒绝理由应回到令牌自身过期")
    void expiredRecordIsNotReportedAsRevoked() {
        denylist.revoke("jti_old", "u1", "t1", TokenDenylist.REASON_LOGOUT,
                Instant.now().minusSeconds(1));
        assertFalse(denylist.isRevoked("jti_old"));
    }

    @Test
    @DisplayName("purgeExpired 只删过期记录，生效中的记录必须留下")
    void purgeRemovesOnlyExpired() {
        denylist.revoke("jti_live", "u1", "t1", TokenDenylist.REASON_LOGOUT, inTenMinutes());
        denylist.revoke("jti_dead_1", "u1", "t1", TokenDenylist.REASON_LOGOUT,
                Instant.now().minusSeconds(10));
        denylist.revoke("jti_dead_2", "u1", "t1", TokenDenylist.REASON_LOGOUT,
                Instant.now().minusSeconds(20));

        // revoke 内部已顺带清理，因此这里断言的是"清理没有把生效记录一起删掉"。
        assertTrue(denylist.isRevoked("jti_live"));
        assertEquals(1, denylist.size(), "生效中的吊销记录被清理掉了，令牌会重新可用");

        denylist.purgeExpired();
        assertTrue(denylist.isRevoked("jti_live"));
    }

    @Test
    @DisplayName("expiresAt 为 null 时按兜底存活期处理，不能变成永不吊销")
    void nullExpiryFallsBackToDefaultTtl() {
        denylist.revoke("jti_no_exp", "u1", "t1", TokenDenylist.REASON_COMPROMISED, null);
        assertTrue(denylist.isRevoked("jti_no_exp"));
    }

    @Test
    @DisplayName("名单不会随退出登录次数无界增长")
    void listDoesNotGrowUnbounded() {
        for (int i = 0; i < 500; i++) {
            denylist.revoke("expired_" + i, "u1", "t1", TokenDenylist.REASON_LOGOUT,
                    Instant.now().minusSeconds(1));
        }
        assertEquals(0, denylist.size(),
                "过期吊销记录持续累积，长期运行的进程会把内存吃光");
    }
}

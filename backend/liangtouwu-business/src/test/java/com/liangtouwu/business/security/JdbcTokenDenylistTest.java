package com.liangtouwu.business.security;

import com.liangtouwu.business.mapper.TokenDenylistMapper;
import com.liangtouwu.common.security.TokenDenylist;
import com.liangtouwu.common.security.TokenDenylistUnavailableException;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.dao.QueryTimeoutException;
import org.springframework.dao.RecoverableDataAccessException;

import java.time.Instant;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

/**
 * {@link JdbcTokenDenylist} 单元测试
 * =====================================
 * 重点不在"能不能查到记录"——那是 SQL 的事，由 app 模块的
 * {@code LogoutRevocationIntegrationTest}（按 jti 吊销）与
 * {@code ForceLogoutIntegrationTest}（账号级截止点）在真实数据库上覆盖。
 * 这里覆盖的是<b>故障方向</b>：存储出问题时，本类必须让请求被拒绝，
 * 而不是悄悄放行。
 *
 * <p>这条断言值得单独存在，因为它要防的是一个非常容易被"顺手写出来"的实现：
 * {@code catch (Exception e) { log.warn(...); return false; }}。那样写测试照样能过，
 * 而吊销机制会在数据库抖动的整个窗口内静默失效。
 */
class JdbcTokenDenylistTest {

    private TokenDenylistMapper mapper;
    private JdbcTokenDenylist denylist;

    @BeforeEach
    void setUp() {
        mapper = mock(TokenDenylistMapper.class);
        denylist = new JdbcTokenDenylist(mapper);
    }

    // ------------------------------------------------------------------
    // 查询
    // ------------------------------------------------------------------

    @Test
    @DisplayName("存在生效记录时判定为已吊销")
    void activeRecordMeansRevoked() {
        when(mapper.countActiveRevocations("jti_a", null, null)).thenReturn(1);
        assertTrue(denylist.isRevoked("jti_a"));
    }

    @Test
    @DisplayName("无记录时判定为未吊销")
    void noRecordMeansNotRevoked() {
        when(mapper.countActiveRevocations("jti_a", null, null)).thenReturn(0);
        assertFalse(denylist.isRevoked("jti_a"));
    }

    @Test
    @DisplayName("空白 jti 不查库，直接判定未吊销")
    void blankJtiSkipsQuery() {
        assertFalse(denylist.isRevoked(null));
        assertFalse(denylist.isRevoked("  "));
        verify(mapper, never()).countActiveRevocations(anyString(), any(), any());
    }

    @Test
    @DisplayName("查询失败抛 TokenDenylistUnavailableException，绝不降级为未吊销")
    void queryFailureThrowsRatherThanReturningFalse() {
        when(mapper.countActiveRevocations("jti_a", null, null))
                .thenThrow(new QueryTimeoutException("连接池耗尽"));

        TokenDenylistUnavailableException raised = assertThrows(
                TokenDenylistUnavailableException.class,
                () -> denylist.isRevoked("jti_a"),
                "查询失败被当成了'未吊销'：数据库抖动期间所有已吊销令牌会重新可用");

        assertTrue(raised.getMessage().contains("jti_a"),
                "异常信息应带上 jti，否则现场无法判断是哪一次查询失败");
    }

    @Test
    @DisplayName("查询失败的异常保留原始 cause，便于定位是超时还是连接失败")
    void queryFailurePreservesCause() {
        RecoverableDataAccessException cause = new RecoverableDataAccessException("链路中断");
        when(mapper.countActiveRevocations("jti_a", null, null)).thenThrow(cause);

        TokenDenylistUnavailableException raised = assertThrows(
                TokenDenylistUnavailableException.class, () -> denylist.isRevoked("jti_a"));
        assertEquals(cause, raised.getCause());
    }

    // ------------------------------------------------------------------
    // 写入
    // ------------------------------------------------------------------

    @Test
    @DisplayName("吊销写入 jti、用户、租户、原因与到期时刻")
    void revokeWritesAllAuditFields() {
        Instant expiry = Instant.now().plusSeconds(600);
        denylist.revoke("jti_a", "user_1", "tenant_1", TokenDenylist.REASON_LOGOUT, expiry);

        verify(mapper).insertIgnoreDuplicate("jti_a", "user_1", "tenant_1",
                TokenDenylist.REASON_LOGOUT, expiry);
    }

    @Test
    @DisplayName("空白 jti 不写库：没有 jti 的令牌无法被精确吊销")
    void revokeWithBlankJtiWritesNothing() {
        denylist.revoke(null, "user_1", "tenant_1", TokenDenylist.REASON_LOGOUT, null);
        denylist.revoke("   ", "user_1", "tenant_1", TokenDenylist.REASON_LOGOUT, null);

        verify(mapper, never()).insertIgnoreDuplicate(anyString(), anyString(), anyString(),
                anyString(), any());
    }

    @Test
    @DisplayName("expiresAt 为 null 时补一个兜底到期时刻，不能写入 null")
    void revokeSubstitutesFallbackExpiry() {
        denylist.revoke("jti_a", "user_1", "tenant_1", TokenDenylist.REASON_COMPROMISED, null);

        // expires_at 在表上是 NOT NULL；真写 null 会在运行时炸在吊销这条路径上。
        verify(mapper).insertIgnoreDuplicate(eq("jti_a"), eq("user_1"), eq("tenant_1"),
                eq(TokenDenylist.REASON_COMPROMISED),
                org.mockito.ArgumentMatchers.argThat(instant ->
                        instant != null && instant.isAfter(Instant.now().plusSeconds(3600))));
    }

    @Test
    @DisplayName("reason 为 null 时落为 logout，不写入 null 破坏 NOT NULL 约束")
    void revokeDefaultsReason() {
        denylist.revoke("jti_a", "user_1", "tenant_1", null, Instant.now().plusSeconds(60));

        verify(mapper).insertIgnoreDuplicate(eq("jti_a"), eq("user_1"), eq("tenant_1"),
                eq(TokenDenylist.REASON_LOGOUT), any());
    }

    @Test
    @DisplayName("写入失败必须抛出：静默成功会让用户以为已经退出登录")
    void revokeFailureThrows() {
        doThrow(new QueryTimeoutException("写超时"))
                .when(mapper).insertIgnoreDuplicate(anyString(), anyString(), anyString(),
                        anyString(), any());

        assertThrows(TokenDenylistUnavailableException.class,
                () -> denylist.revoke("jti_a", "user_1", "tenant_1",
                        TokenDenylist.REASON_LOGOUT, Instant.now().plusSeconds(60)),
                "吊销写入失败被吞掉了：前端会显示退出成功，而令牌仍然有效");
    }

    // ------------------------------------------------------------------
    // 清理
    // ------------------------------------------------------------------

    @Test
    @DisplayName("purgeExpired 返回删除行数")
    void purgeReturnsDeletedCount() {
        when(mapper.deleteExpired()).thenReturn(7);
        when(mapper.countAllActive()).thenReturn(3);

        assertEquals(7, denylist.purgeExpired());
    }

    @Test
    @DisplayName("清理失败返回 0 而不抛出：不能让一次清理故障打挂调度线程")
    void purgeFailureIsContained() {
        when(mapper.deleteExpired()).thenThrow(new QueryTimeoutException("删超时"));

        assertEquals(0, denylist.purgeExpired());
    }

    @Test
    @DisplayName("无过期记录时不去查生效记录数，避免每小时一次无谓查询")
    void purgeSkipsCountWhenNothingRemoved() {
        when(mapper.deleteExpired()).thenReturn(0);

        denylist.purgeExpired();

        verify(mapper, never()).countAllActive();
        verify(mapper, times(1)).deleteExpired();
    }
}

package com.liangtouwu.business.service.impl;

import com.liangtouwu.business.mapper.SysUserMapper;
import com.liangtouwu.common.security.AuthProperties;
import com.liangtouwu.common.security.AuthenticationException;
import com.liangtouwu.common.security.InMemoryTokenDenylist;
import com.liangtouwu.common.security.Roles;
import com.liangtouwu.common.security.VerifiedIdentity;
import com.liangtouwu.common.util.JwtUtils;
import com.liangtouwu.domain.auth.JwtResponse;
import com.liangtouwu.domain.entity.SysUser;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.security.crypto.password.PasswordEncoder;

import java.time.Instant;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

/**
 * 令牌续期
 * =====================================
 * 续期把"令牌到期"从硬登出变成可延续的会话。风险随之而来：一枚被复制走的令牌
 * 如果也能续期，就成了永久凭证。
 *
 * <p>因此这里的重点是两条约束：
 *
 * <ol>
 *   <li><b>会话绝对上限</b>——以首次登录为起点，续期不重置它。最容易写错的
 *       地方是把 {@code ses} 也刷成当前时刻，那样上限永远到不了，而功能表现
 *       完全正常。</li>
 *   <li><b>重新读库</b>——角色、租户与账号状态不从旧令牌复制，否则被降权或
 *       禁用的账号会带着原权限续期到上限。</li>
 * </ol>
 */
class AuthServiceRenewTest {

    private static final String TEST_SECRET = "liangtouwu_unit_test_signing_secret_key_v1";
    private static final long MAX_SESSION_SECONDS = 43200L;

    private SysUserMapper sysUserMapper;
    private JwtUtils jwtUtils;
    private AuthProperties properties;
    private AuthServiceImpl authService;

    @BeforeEach
    void setUp() {
        sysUserMapper = org.mockito.Mockito.mock(SysUserMapper.class);
        PasswordEncoder passwordEncoder = new BCryptPasswordEncoder();

        properties = new AuthProperties();
        properties.getJwt().setSecret(TEST_SECRET);
        properties.getJwt().setIssuer("liangtouwu-auth");
        properties.getJwt().setMaxSessionSeconds(MAX_SESSION_SECONDS);
        jwtUtils = new JwtUtils(properties);

        authService = new AuthServiceImpl(sysUserMapper, passwordEncoder, jwtUtils, properties,
                new InMemoryTokenDenylist());
    }

    private SysUser user(String username, String role, String tenantId, String status) {
        SysUser user = new SysUser();
        user.setUsername(username);
        user.setPassword("$2a$10$5q3SD/lZZV6LFdtv6g8fnOTruSLtAyWEQ/82qkiWgeFoT5.D2W19C");
        user.setRole(role);
        user.setTenantId(tenantId);
        user.setStatus(status);
        return user;
    }

    /** 一个已验证身份，会话起点可控。 */
    private VerifiedIdentity identity(String username, String role, long sessionAgeSeconds) {
        return VerifiedIdentity.builder()
                .userId(username)
                .tenantId("tenant_jinhua_01")
                .role(role)
                .channel("web")
                .tokenId("jti_" + username)
                .expiresAtEpochSeconds(Instant.now().getEpochSecond() + 60)
                .sessionStartedAtEpochSeconds(Instant.now().getEpochSecond() - sessionAgeSeconds)
                .verified(true)
                .build();
    }

    // ------------------------------------------------------------------
    // 成功路径
    // ------------------------------------------------------------------

    @Test
    @DisplayName("续期签发的新令牌可被校验，身份不变")
    void renewIssuesVerifiableToken() {
        when(sysUserMapper.findByUsername("farmer_zhang"))
                .thenReturn(user("farmer_zhang", Roles.FARMER, "tenant_jinhua_01", "0"));

        JwtResponse response = authService.renew(identity("farmer_zhang", Roles.FARMER, 60));

        assertNotNull(response.getToken());
        VerifiedIdentity renewed = jwtUtils.verifyToken(response.getToken());
        assertEquals("farmer_zhang", renewed.getUserId());
        assertEquals("tenant_jinhua_01", renewed.getTenantId());
        assertEquals(Roles.FARMER, renewed.getRole());
    }

    @Test
    @DisplayName("续期后的令牌有效期重新起算")
    void renewResetsTokenLifetime() {
        when(sysUserMapper.findByUsername("farmer_zhang"))
                .thenReturn(user("farmer_zhang", Roles.FARMER, "tenant_jinhua_01", "0"));

        VerifiedIdentity old = identity("farmer_zhang", Roles.FARMER, 3600);
        JwtResponse response = authService.renew(old);

        VerifiedIdentity renewed = jwtUtils.verifyToken(response.getToken());
        assertTrue(renewed.getExpiresAtEpochSeconds() > old.getExpiresAtEpochSeconds(),
                "新令牌的到期时刻没有后移，续期没有实际效果");
    }

    @Test
    @DisplayName("续期保留原会话起点：这是绝对上限能生效的前提")
    void renewPreservesSessionStart() {
        when(sysUserMapper.findByUsername("farmer_zhang"))
                .thenReturn(user("farmer_zhang", Roles.FARMER, "tenant_jinhua_01", "0"));

        VerifiedIdentity old = identity("farmer_zhang", Roles.FARMER, 7200);
        JwtResponse response = authService.renew(old);

        VerifiedIdentity renewed = jwtUtils.verifyToken(response.getToken());
        assertEquals(old.getSessionStartedAtEpochSeconds(),
                renewed.getSessionStartedAtEpochSeconds(),
                "会话起点被刷新了：如此则可无限续期，被复制走的令牌成为永久凭证");
    }

    @Test
    @DisplayName("反复续期不会把会话额度重新充满")
    void repeatedRenewalDoesNotResetTheBudget() {
        when(sysUserMapper.findByUsername("farmer_zhang"))
                .thenReturn(user("farmer_zhang", Roles.FARMER, "tenant_jinhua_01", "0"));

        VerifiedIdentity current = identity("farmer_zhang", Roles.FARMER, 10800);
        Long firstBudget = null;

        for (int i = 0; i < 3; i++) {
            JwtResponse response = authService.renew(current);
            if (firstBudget == null) {
                firstBudget = response.getSessionExpiresIn();
            }
            assertTrue(response.getSessionExpiresIn() <= firstBudget,
                    "续期后剩余额度反而变大了，绝对上限形同虚设");
            current = jwtUtils.verifyToken(response.getToken());
        }
    }

    @Test
    @DisplayName("剩余会话额度随会话年龄递减")
    void reportedBudgetShrinksWithSessionAge() {
        when(sysUserMapper.findByUsername("farmer_zhang"))
                .thenReturn(user("farmer_zhang", Roles.FARMER, "tenant_jinhua_01", "0"));

        long youngBudget = authService.renew(identity("farmer_zhang", Roles.FARMER, 600))
                .getSessionExpiresIn();
        long oldBudget = authService.renew(identity("farmer_zhang", Roles.FARMER, 36000))
                .getSessionExpiresIn();

        assertTrue(oldBudget < youngBudget,
                "额度没有随时间递减，前端无法在会话到顶前给出提示");
    }

    // ------------------------------------------------------------------
    // 绝对上限
    // ------------------------------------------------------------------

    @Test
    @DisplayName("会话超过绝对上限时拒绝续期，且不去查库")
    void refusesRenewalPastMaxSession() {
        AuthenticationException raised = assertThrows(AuthenticationException.class,
                () -> authService.renew(
                        identity("farmer_zhang", Roles.FARMER, MAX_SESSION_SECONDS + 1)));

        assertEquals(AuthenticationException.REASON_EXPIRED, raised.getReason());
        // 已经确定要拒绝，就不必再打扰数据库。
        verify(sysUserMapper, never()).findByUsername(anyString());
    }

    @Test
    @DisplayName("恰好到达上限即拒绝，边界不留一秒余地")
    void refusesRenewalExactlyAtMaxSession() {
        assertThrows(AuthenticationException.class,
                () -> authService.renew(
                        identity("farmer_zhang", Roles.FARMER, MAX_SESSION_SECONDS)));
    }

    @Test
    @DisplayName("缺少会话起点时拒绝续期，而不是当作全新会话放行")
    void refusesRenewalWithoutSessionStart() {
        VerifiedIdentity noSession = VerifiedIdentity.builder()
                .userId("farmer_zhang")
                .tenantId("tenant_jinhua_01")
                .role(Roles.FARMER)
                .tokenId("jti_x")
                .expiresAtEpochSeconds(Instant.now().getEpochSecond() + 60)
                .verified(true)
                .build();

        // 放行等于把绝对上限静默取消：无从判断这个会话已经存在多久。
        assertThrows(AuthenticationException.class, () -> authService.renew(noSession));
        verify(sysUserMapper, never()).findByUsername(anyString());
    }

    // ------------------------------------------------------------------
    // 重新读库
    // ------------------------------------------------------------------

    @Test
    @DisplayName("续期采用数据库中的当前角色，而非旧令牌里的角色")
    void renewReadsCurrentRoleFromDatabase() {
        // 账号已被降权为 FARMER，但手上的令牌仍写着 ADMIN。
        when(sysUserMapper.findByUsername("was_admin"))
                .thenReturn(user("was_admin", Roles.FARMER, "tenant_jinhua_01", "0"));

        JwtResponse response = authService.renew(identity("was_admin", Roles.ADMIN, 600));

        assertEquals(Roles.FARMER, response.getRole());
        assertEquals(Roles.FARMER, jwtUtils.verifyToken(response.getToken()).getRole(),
                "续期把旧令牌里的 ADMIN 抄了过去，降权在会话上限前不生效");
    }

    @Test
    @DisplayName("续期采用数据库中的当前租户，防止调岗后仍看旧猪场数据")
    void renewReadsCurrentTenantFromDatabase() {
        when(sysUserMapper.findByUsername("moved"))
                .thenReturn(user("moved", Roles.FARMER, "tenant_new_farm", "0"));

        JwtResponse response = authService.renew(identity("moved", Roles.FARMER, 600));

        assertEquals("tenant_new_farm", response.getTenantId());
        assertEquals("tenant_new_farm",
                jwtUtils.verifyToken(response.getToken()).getTenantId());
    }

    @Test
    @DisplayName("账号已被禁用时拒绝续期")
    void refusesRenewalForDisabledAccount() {
        when(sysUserMapper.findByUsername("disabled"))
                .thenReturn(user("disabled", Roles.FARMER, "tenant_jinhua_01", "1"));

        assertThrows(AuthenticationException.class,
                () -> authService.renew(identity("disabled", Roles.FARMER, 600)),
                "被禁用的账号仍能续期，等于禁用要等到会话上限才起效");
    }

    @Test
    @DisplayName("账号已被删除时拒绝续期")
    void refusesRenewalForDeletedAccount() {
        when(sysUserMapper.findByUsername("gone")).thenReturn(null);

        assertThrows(AuthenticationException.class,
                () -> authService.renew(identity("gone", Roles.FARMER, 600)));
    }

    @Test
    @DisplayName("账号租户被清空时拒绝续期，不兜底到默认租户")
    void refusesRenewalWhenTenantMissing() {
        when(sysUserMapper.findByUsername("orphan"))
                .thenReturn(user("orphan", Roles.FARMER, "  ", "0"));

        assertThrows(AuthenticationException.class,
                () -> authService.renew(identity("orphan", Roles.FARMER, 600)));
    }

    // ------------------------------------------------------------------
    // 身份来源
    // ------------------------------------------------------------------

    @Test
    @DisplayName("无身份时拒绝续期")
    void refusesRenewalWithoutIdentity() {
        assertThrows(AuthenticationException.class, () -> authService.renew(null));
    }

    @Test
    @DisplayName("开发模式自述身份不可续期：否则逃生舱变成签发入口")
    void refusesRenewalForUnverifiedIdentity() {
        VerifiedIdentity selfAsserted = VerifiedIdentity.builder()
                .userId("farmer_zhang")
                .tenantId("tenant_jinhua_01")
                .role(Roles.ADMIN)
                .sessionStartedAtEpochSeconds(Instant.now().getEpochSecond() - 60)
                .verified(false)
                .build();

        assertThrows(AuthenticationException.class, () -> authService.renew(selfAsserted));
        verify(sysUserMapper, never()).findByUsername(anyString());
    }

    @Test
    @DisplayName("续期保留原渠道，QQ 会话不会在续期后变成 web")
    void renewPreservesChannel() {
        when(sysUserMapper.findByUsername("farmer_zhang"))
                .thenReturn(user("farmer_zhang", Roles.FARMER, "tenant_jinhua_01", "0"));

        VerifiedIdentity qq = VerifiedIdentity.builder()
                .userId("farmer_zhang")
                .tenantId("tenant_jinhua_01")
                .role(Roles.FARMER)
                .channel("qq")
                .tokenId("jti_qq")
                .expiresAtEpochSeconds(Instant.now().getEpochSecond() + 60)
                .sessionStartedAtEpochSeconds(Instant.now().getEpochSecond() - 600)
                .verified(true)
                .build();

        JwtResponse response = authService.renew(qq);

        assertEquals("qq", jwtUtils.verifyToken(response.getToken()).getChannel());
    }
}

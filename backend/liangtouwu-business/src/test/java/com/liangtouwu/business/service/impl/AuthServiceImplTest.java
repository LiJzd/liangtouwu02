package com.liangtouwu.business.service.impl;

import com.liangtouwu.business.mapper.SysUserMapper;
import com.liangtouwu.common.security.AuthProperties;
import com.liangtouwu.common.security.AuthenticationException;
import com.liangtouwu.common.security.InMemoryTokenDenylist;
import com.liangtouwu.common.security.Roles;
import com.liangtouwu.common.security.VerifiedIdentity;
import com.liangtouwu.common.util.JwtUtils;
import com.liangtouwu.domain.auth.JwtResponse;
import com.liangtouwu.domain.auth.LoginRequest;
import com.liangtouwu.domain.entity.SysUser;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.security.crypto.password.PasswordEncoder;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

/**
 * {@link AuthServiceImpl} 单元测试
 * =====================================
 * 登录是整个系统唯一的凭证签发入口，因此这里既验证"正确凭证能拿到可用令牌"，
 * 也验证各条拒绝路径不会泄露多余信息。
 */
class AuthServiceImplTest {

    private static final String TEST_SECRET = "liangtouwu_unit_test_signing_secret_key_v1";
    private static final String RAW_PASSWORD = "correct-horse-battery-staple";

    private SysUserMapper sysUserMapper;
    private PasswordEncoder passwordEncoder;
    private JwtUtils jwtUtils;
    private AuthServiceImpl authService;

    @BeforeEach
    void setUp() {
        sysUserMapper = mock(SysUserMapper.class);
        passwordEncoder = new BCryptPasswordEncoder();

        AuthProperties properties = new AuthProperties();
        properties.getJwt().setSecret(TEST_SECRET);
        properties.getJwt().setIssuer("liangtouwu-auth");
        jwtUtils = new JwtUtils(properties);

        authService = new AuthServiceImpl(sysUserMapper, passwordEncoder, jwtUtils, properties,
                new InMemoryTokenDenylist());
    }

    private SysUser user(String username, String role, String tenantId, String status) {
        SysUser user = new SysUser();
        user.setUsername(username);
        user.setPassword(passwordEncoder.encode(RAW_PASSWORD));
        user.setRole(role);
        user.setTenantId(tenantId);
        user.setStatus(status);
        return user;
    }

    // ------------------------------------------------------------------
    // 成功路径
    // ------------------------------------------------------------------

    @Test
    @DisplayName("凭证正确时签发的令牌可被校验，且承载该账号的租户与角色")
    void successfulLoginIssuesVerifiableToken() {
        when(sysUserMapper.findByUsername("farmer_zhang"))
                .thenReturn(user("farmer_zhang", Roles.FARMER, "tenant_jinhua_01", "0"));

        JwtResponse response = authService.login(
                LoginRequest.builder().username("farmer_zhang").password(RAW_PASSWORD).build());

        assertEquals("farmer_zhang", response.getUsername());
        assertEquals(Roles.FARMER, response.getRole());
        assertEquals("tenant_jinhua_01", response.getTenantId());
        assertEquals("Bearer", response.getType(), "@Builder.Default 缺失会让此处为 null");
        assertNotNull(response.getExpiresIn());

        // 关键：签发的令牌必须真的能通过校验，而不只是一个非空字符串。
        VerifiedIdentity identity = jwtUtils.verifyToken(response.getToken());
        assertEquals("farmer_zhang", identity.getUserId());
        assertEquals("tenant_jinhua_01", identity.getTenantId());
        assertEquals(Roles.FARMER, identity.getRole());
    }

    @Test
    @DisplayName("用户名两侧空白被裁剪后仍可登录")
    void usernameIsTrimmed() {
        when(sysUserMapper.findByUsername("admin"))
                .thenReturn(user("admin", Roles.ADMIN, "tenant_a", "0"));

        JwtResponse response = authService.login(
                LoginRequest.builder().username("  admin  ").password(RAW_PASSWORD).build());

        assertEquals("admin", response.getUsername());
    }

    @Test
    @DisplayName("数据库中的未知角色被降级为 GUEST，不会原样成为令牌声明")
    void unknownRoleInDatabaseDowngradesToGuest() {
        when(sysUserMapper.findByUsername("legacy"))
                .thenReturn(user("legacy", "SUPER_ADMIN", "tenant_a", "0"));

        JwtResponse response = authService.login(
                LoginRequest.builder().username("legacy").password(RAW_PASSWORD).build());

        assertEquals(Roles.GUEST, response.getRole());
    }

    @Test
    @DisplayName("status 为 null 的历史数据视为可用账号")
    void nullStatusIsTreatedAsActive() {
        when(sysUserMapper.findByUsername("legacy"))
                .thenReturn(user("legacy", Roles.FARMER, "tenant_a", null));

        assertNotNull(authService.login(
                LoginRequest.builder().username("legacy").password(RAW_PASSWORD).build()));
    }

    // ------------------------------------------------------------------
    // 拒绝路径
    // ------------------------------------------------------------------

    @Test
    @DisplayName("口令错误与账号不存在返回完全相同的措辞，避免用户名枚举")
    void wrongPasswordAndUnknownUserAreIndistinguishable() {
        when(sysUserMapper.findByUsername("exists"))
                .thenReturn(user("exists", Roles.FARMER, "tenant_a", "0"));
        when(sysUserMapper.findByUsername("ghost")).thenReturn(null);

        AuthenticationException wrongPassword = assertThrows(AuthenticationException.class,
                () -> authService.login(LoginRequest.builder()
                        .username("exists").password("wrong-password").build()));
        AuthenticationException unknownUser = assertThrows(AuthenticationException.class,
                () -> authService.login(LoginRequest.builder()
                        .username("ghost").password(RAW_PASSWORD).build()));

        assertEquals(wrongPassword.getMessage(), unknownUser.getMessage(),
                "两种失败必须给出一致措辞，否则登录接口可用于枚举有效账号");
    }

    @Test
    @DisplayName("被禁用的账号即使口令正确也拒绝登录")
    void disabledAccountCannotLogIn() {
        when(sysUserMapper.findByUsername("suspended"))
                .thenReturn(user("suspended", Roles.ADMIN, "tenant_a", "1"));

        AuthenticationException ex = assertThrows(AuthenticationException.class,
                () -> authService.login(LoginRequest.builder()
                        .username("suspended").password(RAW_PASSWORD).build()));
        assertEquals("账号已被禁用，请联系管理员", ex.getMessage());
    }

    @Test
    @DisplayName("账号缺少 tenant_id 时拒绝签发，而非兜底到某个默认租户")
    void accountWithoutTenantIsRefused() {
        when(sysUserMapper.findByUsername("orphan"))
                .thenReturn(user("orphan", Roles.FARMER, "   ", "0"));

        AuthenticationException ex = assertThrows(AuthenticationException.class,
                () -> authService.login(LoginRequest.builder()
                        .username("orphan").password(RAW_PASSWORD).build()));
        assertEquals("账号未分配所属猪场，请联系管理员完成配置", ex.getMessage());
    }

    @Test
    @DisplayName("数据库中口令为空的账号不可登录，空口令也不能通过")
    void accountWithBlankStoredPasswordCannotLogIn() {
        SysUser broken = user("broken", Roles.ADMIN, "tenant_a", "0");
        broken.setPassword("");
        when(sysUserMapper.findByUsername("broken")).thenReturn(broken);

        assertThrows(AuthenticationException.class,
                () -> authService.login(LoginRequest.builder()
                        .username("broken").password("").build()));
    }

    @Test
    @DisplayName("空用户名不会触发数据库查询，直接拒绝")
    void blankUsernameIsRejectedWithoutLookup() {
        assertThrows(AuthenticationException.class,
                () -> authService.login(LoginRequest.builder()
                        .username("   ").password(RAW_PASSWORD).build()));

        org.mockito.Mockito.verify(sysUserMapper, org.mockito.Mockito.never())
                .findByUsername(anyString());
    }

    @Test
    @DisplayName("null 口令被当作错误凭证而非抛出空指针")
    void nullPasswordIsRejectedGracefully() {
        when(sysUserMapper.findByUsername("someone"))
                .thenReturn(user("someone", Roles.FARMER, "tenant_a", "0"));

        assertThrows(AuthenticationException.class,
                () -> authService.login(LoginRequest.builder()
                        .username("someone").password(null).build()));
    }
}

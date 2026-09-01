package com.liangtouwu.business.service;

import com.liangtouwu.business.mapper.SysUserMapper;
import com.liangtouwu.business.mapper.TokenDenylistMapper;
import com.liangtouwu.business.security.JdbcTokenDenylist;
import com.liangtouwu.business.service.impl.AuthServiceImpl;
import com.liangtouwu.common.security.AuthProperties;
import com.liangtouwu.common.security.AuthenticationException;
import com.liangtouwu.common.security.InMemoryTokenDenylist;
import com.liangtouwu.common.security.Roles;
import com.liangtouwu.common.security.TokenDenylist;
import com.liangtouwu.common.security.VerifiedIdentity;
import com.liangtouwu.common.util.JwtUtils;
import com.liangtouwu.domain.auth.JwtResponse;
import com.liangtouwu.domain.entity.SysUser;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.security.crypto.password.PasswordEncoder;

import java.time.Instant;
import java.util.List;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

/**
 * 管理员强制下线功能测试
 * =====================================
 * 单元测试，用 Mockito 模拟数据访问层。
 * 验证强制下线机制在以下维度的正确性：
 * <ul>
 *   <li>权限边界：只有 ADMIN 可执行，且不可跨租户下线；</li>
 *   <li>立即生效：下线后目标账号的旧令牌被拒；</li>
 *   <li>阻止续期：下线后无法用旧令牌换新令牌；</li>
 * </ul>
 */
class ForceLogoutTest {

    private static final String TEST_SECRET = "test-secret-key-for-jwt-signing-minimum-256-bits-required";

    private AuthService authService;
    private JwtUtils jwtUtils;
    private SysUserMapper sysUserMapper;
    private InMemoryTokenDenylist tokenDenylist;
    private AuthProperties authProperties;

    private VerifiedIdentity adminIdentity;
    private VerifiedIdentity technicianIdentity;
    private VerifiedIdentity adminFromOtherTenant;

    @BeforeEach
    void setUp() {
        SecurityContextHolder.clearContext();

        sysUserMapper = mock(SysUserMapper.class);
        PasswordEncoder passwordEncoder = new BCryptPasswordEncoder();

        authProperties = new AuthProperties();
        authProperties.getJwt().setSecret(TEST_SECRET);
        authProperties.getJwt().setIssuer("liangtouwu-auth");
        authProperties.getJwt().setMaxSessionSeconds(28800L);
        jwtUtils = new JwtUtils(authProperties);

        tokenDenylist = new InMemoryTokenDenylist();
        authService = new AuthServiceImpl(sysUserMapper, passwordEncoder, jwtUtils,
                authProperties, tokenDenylist);

        // 管理员身份：tenant_farm_001
        adminIdentity = VerifiedIdentity.builder()
                .userId("admin_user")
                .tenantId("tenant_farm_001")
                .role(Roles.ADMIN)
                .channel("web")
                .verified(true)
                .sessionStartedAtEpochSeconds(Instant.now().getEpochSecond())
                .build();

        // 技术员身份：同租户但非管理员
        technicianIdentity = VerifiedIdentity.builder()
                .userId("tech_user")
                .tenantId("tenant_farm_001")
                .role(Roles.TECHNICIAN)
                .channel("web")
                .verified(true)
                .sessionStartedAtEpochSeconds(Instant.now().getEpochSecond())
                .build();

        // 另一个租户的管理员
        adminFromOtherTenant = VerifiedIdentity.builder()
                .userId("admin_other")
                .tenantId("tenant_farm_002")
                .role(Roles.ADMIN)
                .channel("web")
                .verified(true)
                .sessionStartedAtEpochSeconds(Instant.now().getEpochSecond())
                .build();
    }

    /**
     * 正常流程：ADMIN 下线同租户账号后，该账号的令牌被拒。
     */
    @Test
    void forceLogout_AdminDownsSameTenantUser_TokenRefused() {
        // 模拟目标账号
        SysUser target = new SysUser();
        target.setUsername("tech01");
        target.setRole(Roles.TECHNICIAN);
        target.setTenantId("tenant_farm_001");
        target.setStatus("0");
        when(sysUserMapper.findByUsername("tech01")).thenReturn(target);

        // 目标账号持有一枚有效令牌
        String token = jwtUtils.generateToken("tech01", "tenant_farm_001",
                Roles.TECHNICIAN, null, "web");
        VerifiedIdentity targetIdentity = jwtUtils.verifyToken(token);
        assertThat(targetIdentity).isNotNull();

        // 令牌在下线前通过吊销检查
        assertThat(tokenDenylist.isRevoked(targetIdentity.getTokenId(),
                targetIdentity.getUserId(),
                targetIdentity.getSessionStartedAtEpochSeconds())).isFalse();

        // 管理员执行强制下线
        setSecurityContext(adminIdentity);
        Map<String, Object> result = authService.forceLogout(adminIdentity, "tech01");

        assertThat(result).containsEntry("userId", "tech01");
        assertThat(result).containsEntry("tenantId", "tenant_farm_001");
        assertThat(result).containsEntry("operator", "admin_user");
        assertThat(result).containsKey("cutoffAt");

        // 令牌在下线后被拒绝
        assertThat(tokenDenylist.isRevoked(targetIdentity.getTokenId(),
                targetIdentity.getUserId(),
                targetIdentity.getSessionStartedAtEpochSeconds())).isTrue();
    }

    /**
     * 下线后无法续期：用旧令牌换新令牌的请求被拒。
     */
    @Test
    void forceLogout_RenewalBlockedAfterCutoff() {
        SysUser target = new SysUser();
        target.setUsername("tech01");
        target.setRole(Roles.TECHNICIAN);
        target.setTenantId("tenant_farm_001");
        target.setStatus("0");
        when(sysUserMapper.findByUsername("tech01")).thenReturn(target);

        // 会话起点取一分钟前，测的是"明确早于截止点"这一支。同秒的边界另由
        // sessionStartedInSameSecondAsCutoffIsRevoked 单独覆盖。
        String token = jwtUtils.renewToken("tech01", "tenant_farm_001",
                Roles.TECHNICIAN, null, "web", Instant.now().getEpochSecond() - 60);
        VerifiedIdentity targetIdentity = jwtUtils.verifyToken(token);

        // 续期在下线前可用
        setSecurityContext(targetIdentity);
        JwtResponse renewed = authService.renew(targetIdentity);
        assertThat(renewed.getToken()).isNotBlank();

        // 管理员下线该账号
        setSecurityContext(adminIdentity);
        authService.forceLogout(adminIdentity, "tech01");

        // 续期在下线后被拒：旧令牌的 ses 早于截止点
        setSecurityContext(targetIdentity);
        assertThatThrownBy(() -> authService.renew(targetIdentity))
                .isInstanceOf(AuthenticationException.class)
                .hasMessageContaining("登录状态已失效");
    }

    /**
     * 会话起点与截止点同秒时判定为已下线。
     *
     * <p>这条边界值得单独钉住。{@code ses} 与 {@code not_before} 都只到秒，同秒
     * 时无从判断令牌是在下线动作之前还是之后签发的。若按"存疑放行"处理，同秒
     * 签发的令牌会在整个会话上限内继续可用，而管理员已经收到"全部会话已失效"
     * 的回执——强制下线静默失效，且失效窗口长达 8 小时。
     *
     * <p>此前 {@code forceLogout_AdminDownsSameTenantUser_TokenRefused} 恰好会落进
     * 这一秒，于是那条测试约 3/4 的运行都在失败，看着像随机抖动。
     */
    @Test
    void forceLogout_SessionStartedInSameSecondAsCutoffIsRevoked() {
        long now = Instant.now().getEpochSecond();
        tokenDenylist.revokeUserSessions("tech01", "tenant_farm_001",
                Instant.ofEpochSecond(now), TokenDenylist.REASON_ADMIN_REVOKE,
                Instant.ofEpochSecond(now).plusSeconds(28800));

        assertThat(tokenDenylist.isRevoked("jti_same_second", "tech01", now))
                .as("同秒签发的令牌被放行：强制下线在该秒内签发的会话上静默失效")
                .isTrue();

        // 截止点之后开始的会话不受影响，否则下线等于把账号封死。
        assertThat(tokenDenylist.isRevoked("jti_later", "tech01", now + 1)).isFalse();
    }

    /**
     * 跨租户下线被拒：管理员不可下线其他猪场的账号。
     */
    @Test
    void forceLogout_CrossTenantAttemptRefused() {
        SysUser target = new SysUser();
        target.setUsername("tech01");
        target.setRole(Roles.TECHNICIAN);
        target.setTenantId("tenant_farm_001");
        target.setStatus("0");
        when(sysUserMapper.findByUsername("tech01")).thenReturn(target);

        // tenant_farm_002 的管理员试图下线 tenant_farm_001 的 tech01
        setSecurityContext(adminFromOtherTenant);

        assertThatThrownBy(() -> authService.forceLogout(adminFromOtherTenant, "tech01"))
                .isInstanceOf(IllegalArgumentException.class)
                .hasMessageContaining("不可下线其他猪场的账号");

        // 关键：拒绝之后不能留下任何截止点，否则跨租户请求虽然报错却已生效。
        assertThat(tokenDenylist.cutoffCount()).isZero();
    }

    /**
     * 非管理员无法执行下线。
     */
    @Test
    void forceLogout_NonAdminRefused() {
        setSecurityContext(technicianIdentity);

        assertThatThrownBy(() -> authService.forceLogout(technicianIdentity, "tech01"))
                .isInstanceOf(AuthenticationException.class)
                .hasMessageContaining("仅管理员可执行强制下线");
    }

    /**
     * 开发模式自述身份被拒：dev_insecure_headers 来的身份不可执行下线。
     */
    @Test
    void forceLogout_UnverifiedIdentityRefused() {
        VerifiedIdentity unverified = VerifiedIdentity.builder()
                .userId("admin_user")
                .tenantId("tenant_farm_001")
                .role(Roles.ADMIN)
                .verified(false)  // 自述身份
                .build();

        setSecurityContext(unverified);

        assertThatThrownBy(() -> authService.forceLogout(unverified, "tech01"))
                .isInstanceOf(AuthenticationException.class)
                .hasMessageContaining("开发模式自述身份不可执行强制下线");
    }

    /**
     * 目标账号不存在时如实告知。
     */
    @Test
    void forceLogout_TargetNotFound() {
        when(sysUserMapper.findByUsername("nonexistent")).thenReturn(null);
        setSecurityContext(adminIdentity);

        assertThatThrownBy(() -> authService.forceLogout(adminIdentity, "nonexistent"))
                .isInstanceOf(IllegalArgumentException.class)
                .hasMessageContaining("账号不存在");
    }

    private void setSecurityContext(VerifiedIdentity identity) {
        var authorities = List.of(new SimpleGrantedAuthority("ROLE_" + identity.getRole()));
        Authentication authentication = new UsernamePasswordAuthenticationToken(
                identity, null, authorities);
        SecurityContextHolder.getContext().setAuthentication(authentication);
    }
}

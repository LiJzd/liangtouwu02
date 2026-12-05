package com.liangtouwu.business.service.impl;

import com.liangtouwu.business.mapper.AlertMapper;
import com.liangtouwu.business.mapper.PigMapper;
import com.liangtouwu.common.security.VerifiedIdentity;
import com.liangtouwu.domain.dto.DashboardStats;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.context.SecurityContextHolder;

import java.math.BigDecimal;
import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.Mockito.when;

@ExtendWith(MockitoExtension.class)
public class DashboardServiceImplTest {

    @Mock
    private PigMapper pigMapper;

    @Mock
    private AlertMapper alertMapper;

    @InjectMocks
    private DashboardServiceImpl dashboardService;

    @BeforeEach
    public void clearSecurityContextBefore() {
        SecurityContextHolder.clearContext();
    }

    @AfterEach
    public void clearSecurityContextAfter() {
        SecurityContextHolder.clearContext();
    }

    @Test
    public void testGetStats() {
        when(pigMapper.getAverageBodyTemp()).thenReturn(38.65);
        when(pigMapper.getAverageActivityLevel()).thenReturn(85);
        when(alertMapper.countTodayAlerts()).thenReturn(5);

        DashboardStats stats = dashboardService.getStats();

        assertEquals(new BigDecimal("38.7"), stats.getAverageTemp());
        assertEquals(85, stats.getActivityLevel());
        assertEquals(5, stats.getAlertCount());
    }

    @Test
    public void testGetStats_WithNulls() {
        when(pigMapper.getAverageBodyTemp()).thenReturn(null);
        when(pigMapper.getAverageActivityLevel()).thenReturn(null);
        when(alertMapper.countTodayAlerts()).thenReturn(null);

        DashboardStats stats = dashboardService.getStats();

        assertEquals(BigDecimal.ZERO, stats.getAverageTemp());
        assertEquals(0, stats.getActivityLevel());
        assertEquals(0, stats.getAlertCount());
    }

    @Test
    public void testGetStats_TenantScoped() {
        VerifiedIdentity identity = VerifiedIdentity.builder()
                .userId("admin")
                .tenantId("demo_user_001")
                .role("ADMIN")
                .build();
        SecurityContextHolder.getContext().setAuthentication(
                new UsernamePasswordAuthenticationToken(identity, null, List.of())
        );

        when(pigMapper.getAvgBodyTempByUserId("demo_user_001")).thenReturn(38.54);
        when(pigMapper.getAvgActivityLevelByUserId("demo_user_001")).thenReturn(88);
        when(alertMapper.countTodayAlertsByTenant("demo_user_001")).thenReturn(2);

        DashboardStats stats = dashboardService.getStats();

        assertEquals(new BigDecimal("38.5"), stats.getAverageTemp());
        assertEquals(88, stats.getActivityLevel());
        assertEquals(2, stats.getAlertCount());
    }
}

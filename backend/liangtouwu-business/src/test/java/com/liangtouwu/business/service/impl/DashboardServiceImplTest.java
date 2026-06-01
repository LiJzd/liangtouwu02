package com.liangtouwu.business.service.impl;

import com.liangtouwu.business.mapper.AlertMapper;
import com.liangtouwu.business.mapper.PigMapper;
import com.liangtouwu.domain.dto.DashboardStats;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

import java.math.BigDecimal;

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
}

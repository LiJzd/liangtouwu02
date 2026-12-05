package com.liangtouwu.business.service.impl;

import com.liangtouwu.domain.dto.DashboardStats;
import com.liangtouwu.business.mapper.AlertMapper;
import com.liangtouwu.business.mapper.PigMapper;
import com.liangtouwu.business.service.DashboardService;
import com.liangtouwu.common.security.VerifiedIdentity;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.stereotype.Service;
import java.math.BigDecimal;
import java.math.RoundingMode;

/**
 * 仪表盘统计业务实现类
 * =====================================
 * 本服务负责为养殖场指挥中心（Dashboard）提供实时概览数据。
 * 它从生猪档案、实时监测数据以及预警库中提取核心指标，并进行汇总计算。
 */
@Service
public class DashboardServiceImpl implements DashboardService {

    @Autowired
    private PigMapper pigMapper;

    @Autowired
    private AlertMapper alertMapper;

    private String currentTenantId() {
        Authentication auth = SecurityContextHolder.getContext().getAuthentication();
        if (auth != null && auth.getPrincipal() instanceof VerifiedIdentity identity) {
            String tid = identity.getTenantId();
            if (tid != null && !tid.isBlank()) {
                return tid;
            }
        }
        return null;
    }

    @Override
    public DashboardStats getStats() {
        String tenantId = currentTenantId();
        Double avgTemp = tenantId != null
                ? pigMapper.getAvgBodyTempByUserId(tenantId)
                : pigMapper.getAverageBodyTemp();
        Integer avgActivity = tenantId != null
                ? pigMapper.getAvgActivityLevelByUserId(tenantId)
                : pigMapper.getAverageActivityLevel();
        Integer alertCount = tenantId != null
                ? alertMapper.countTodayAlertsByTenant(tenantId)
                : alertMapper.countTodayAlerts();

        return DashboardStats.builder()
                .averageTemp(avgTemp != null ? BigDecimal.valueOf(avgTemp).setScale(1, RoundingMode.HALF_UP) : BigDecimal.ZERO)
                .activityLevel(avgActivity != null ? avgActivity : 0)
                .alertCount(alertCount != null ? alertCount : 0)
                .build();
    }
}

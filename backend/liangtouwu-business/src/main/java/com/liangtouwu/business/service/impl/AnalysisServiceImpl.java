package com.liangtouwu.business.service.impl;

import com.liangtouwu.business.mapper.EnvironmentTrendMapper;
import com.liangtouwu.business.mapper.PigMapper;
import com.liangtouwu.business.service.AnalysisService;
import com.liangtouwu.common.security.VerifiedIdentity;
import com.liangtouwu.domain.dto.AreaStats;
import com.liangtouwu.domain.entity.EnvironmentTrend;
import com.liangtouwu.domain.entity.Pig;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.stereotype.Service;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.List;

@Service
public class AnalysisServiceImpl implements AnalysisService {
    @Autowired
    private EnvironmentTrendMapper environmentTrendMapper;
    
    @Autowired
    private PigMapper pigMapper;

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
    public List<EnvironmentTrend> getTrends() {
        return environmentTrendMapper.findRecentTrends();
    }

    @Override
    public List<AreaStats> getAreaStats() {
        return environmentTrendMapper.findLatestAreaStats();
    }

    @Override
    public List<Pig> getAbnormalPigs() {
        String tenantId = currentTenantId();
        if (tenantId != null) {
            return pigMapper.findAbnormalByUserId(tenantId, 60, 50);
        }
        return pigMapper.findAbnormalPigs();
    }

    @Override
    public List<Pig> getAllPigs() {
        String tenantId = currentTenantId();
        List<Pig> pigs = tenantId != null
                ? pigMapper.findByUserId(tenantId, 500)
                : pigMapper.findAllPigs();
        // 为缺失的字段设置确定性默认值（用于生长曲线功能，杜绝每次请求随机跳变）
        for (Pig pig : pigs) {
            int hash = Math.abs(pig.getId() != null ? pig.getId().hashCode() : 0);
            if (pig.getArea() == null) {
                pig.setArea(hash % 3 == 0 ? "猪舍A" : hash % 3 == 1 ? "猪舍B" : "猪舍C");
            }
            if (pig.getCurrentMonth() == null) {
                pig.setCurrentMonth(2 + (hash % 6));
            }
            if (pig.getCurrentWeightKg() == null) {
                double baseW = pig.getCurrentMonth() * 9.2 + 2.0 + (hash % 5);
                pig.setCurrentWeightKg(BigDecimal.valueOf(baseW).setScale(1, RoundingMode.HALF_UP));
            }
        }
        return pigs;
    }
}

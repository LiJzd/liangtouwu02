package com.liangtouwu.business.service.impl;

import com.liangtouwu.business.dto.AlertBroadcastRequest;
import com.liangtouwu.business.dto.ai.*;
import com.liangtouwu.business.mapper.PigMapper;
import com.liangtouwu.business.service.AlertService;
import com.liangtouwu.domain.entity.Alert;
import com.liangtouwu.domain.entity.Pig;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

import java.math.BigDecimal;
import java.util.Arrays;
import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

@ExtendWith(MockitoExtension.class)
public class AiToolServiceImplTest {

    @Mock
    private PigMapper pigMapper;

    @Mock
    private AlertService alertService;

    @InjectMocks
    private AiToolServiceImpl aiToolService;

    @Test
    public void testListPigs_Normal() {
        PigListRequest request = new PigListRequest();
        request.setAbnormalOnly(false);
        request.setLimit(10);

        Pig pig = new Pig();
        pig.setId("PIG1");
        pig.setScore(90);
        pig.setIssue("None");
        List<Pig> pigs = Arrays.asList(pig);

        when(pigMapper.findByUserId("user1", 10)).thenReturn(pigs);

        PigListResponse response = aiToolService.listPigs("user1", request);

        assertEquals(1, response.getTotal());
        assertEquals("PIG1", response.getPigs().get(0).getId());
    }

    @Test
    public void testGetPigInfo_Normal() {
        PigInfoRequest request = new PigInfoRequest();
        request.setPigId("PIG1");
        request.setIncludeLifecycle(true);

        Pig pig = new Pig();
        pig.setId("PIG1");
        pig.setScore(95);
        pig.setIssue("None");
        pig.setBodyTemp(BigDecimal.valueOf(38.5));
        pig.setActivityLevel(80);

        when(pigMapper.findByIdAndUserId("PIG1", "user1")).thenReturn(pig);

        PigInfoResponse response = aiToolService.getPigInfo("user1", request);

        assertNotNull(response);
        assertEquals("PIG1", response.getId());
        assertEquals(95, response.getHealthScore());
        assertEquals(BigDecimal.valueOf(38.5), response.getBodyTemp());
        assertNotNull(response.getLifecycle());
        assertEquals(3, response.getLifecycle().size());
    }

    @Test
    public void testGetFarmStats() {
        FarmStatsRequest request = new FarmStatsRequest();

        when(pigMapper.countByUserId("user1")).thenReturn(100);
        when(pigMapper.countAbnormalByUserId("user1", 60)).thenReturn(5);
        when(pigMapper.getAvgHealthScoreByUserId("user1")).thenReturn(92);
        when(pigMapper.getAvgBodyTempByUserId("user1")).thenReturn(38.65);
        when(pigMapper.getAvgActivityLevelByUserId("user1")).thenReturn(85);

        FarmStatsResponse response = aiToolService.getFarmStats("user1", request);

        assertEquals(100, response.getTotalPigs());
        assertEquals(5, response.getAbnormalCount());
        assertEquals(new BigDecimal("38.65"), response.getAvgBodyTemp());
    }

    @Test
    public void testPublishAlert() {
        AlertBroadcastRequest request = new AlertBroadcastRequest();
        request.setPigId("PIG1");
        request.setType("TypeA");

        Alert expectedAlert = new Alert();
        expectedAlert.setId(1L);

        when(alertService.createAndBroadcastAlert(request)).thenReturn(expectedAlert);

        Alert result = aiToolService.publishAlert("user1", request);

        assertEquals(1L, result.getId());
        verify(alertService).createAndBroadcastAlert(request);
    }
}

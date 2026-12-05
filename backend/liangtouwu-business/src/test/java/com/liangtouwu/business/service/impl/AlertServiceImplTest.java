package com.liangtouwu.business.service.impl;

import com.liangtouwu.business.dto.AlertBroadcastRequest;
import com.liangtouwu.business.mapper.AlertMapper;
import com.liangtouwu.business.service.AlertRealtimeService;
import com.liangtouwu.common.security.VerifiedIdentity;
import com.liangtouwu.domain.entity.Alert;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

import java.util.Arrays;
import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.*;

@ExtendWith(MockitoExtension.class)
public class AlertServiceImplTest {

    @Mock
    private AlertMapper alertMapper;

    @Mock
    private AlertRealtimeService alertRealtimeService;

    @InjectMocks
    private AlertServiceImpl alertService;

    @BeforeEach
    public void clearContextBefore() {
        SecurityContextHolder.clearContext();
    }

    @AfterEach
    public void clearContextAfter() {
        SecurityContextHolder.clearContext();
    }

    @Test
    public void testGetAlerts() {
        List<Alert> alerts = Arrays.asList(Alert.builder().id(1L).build());
        when(alertMapper.findByCondition("search", "High", "A")).thenReturn(alerts);

        List<Alert> result = alertService.getAlerts("search", "High", "A");
        assertEquals(1, result.size());
    }

    @Test
    public void testCreateAndBroadcastAlert_CustomAnnouncement() {
        AlertBroadcastRequest request = new AlertBroadcastRequest();
        request.setPigId("PIG1");
        request.setArea("AreaA");
        request.setType("TypeA");
        request.setRisk("High");
        request.setAnnouncementText("Custom text");

        Alert result = alertService.createAndBroadcastAlert(request);

        assertNotNull(result);
        assertEquals("PIG1", result.getPigId());
        assertEquals("Custom text", result.getMessage());

        verify(alertMapper).insertAlert(any(Alert.class));
        verify(alertRealtimeService).publish(any(Alert.class), eq("Custom text"));
    }

    @Test
    public void testCreateAndBroadcastAlert_DefaultAnnouncement() {
        AlertBroadcastRequest request = new AlertBroadcastRequest();
        request.setPigId("PIG1");
        request.setArea("AreaA");
        request.setType("TypeA");
        request.setRisk("Critical");

        Alert result = alertService.createAndBroadcastAlert(request);

        assertNotNull(result);
        assertEquals("两头乌告警，猪只PIG1，区域AreaA，异常类型TypeA，风险等级紧急，请及时处理。", result.getMessage());

        verify(alertMapper).insertAlert(any(Alert.class));
        verify(alertRealtimeService).publish(any(Alert.class), anyString());
    }

    @Test
    public void testDeleteAlert() {
        alertService.deleteAlert(1L);
        verify(alertMapper).deleteAlertById(1L);
    }

    @Test
    public void testDeleteAlerts() {
        List<Long> ids = Arrays.asList(1L, 2L);
        alertService.deleteAlerts(ids);
        verify(alertMapper).deleteAlertsByIds(ids);
    }

    @Test
    public void testClearAllAlerts() {
        alertService.clearAllAlerts();
        verify(alertMapper).deleteAll();
    }

    @Test
    public void testSubscribe() {
        SseEmitter emitter = new SseEmitter();
        when(alertRealtimeService.subscribe()).thenReturn(emitter);

        SseEmitter result = alertService.subscribe();
        assertEquals(emitter, result);
    }

    @Test
    public void testTenantScopedOperations() {
        VerifiedIdentity identity = VerifiedIdentity.builder()
                .userId("admin")
                .tenantId("demo_user_001")
                .role("ADMIN")
                .build();
        SecurityContextHolder.getContext().setAuthentication(
                new UsernamePasswordAuthenticationToken(identity, null, List.of())
        );

        List<Alert> alerts = List.of(Alert.builder().id(1L).tenantId("demo_user_001").build());
        when(alertMapper.findByConditionForTenant("demo_user_001", "PIG", "High", "猪舍A"))
                .thenReturn(alerts);
        assertEquals(1, alertService.getAlerts("PIG", "High", "猪舍A").size());

        alertService.deleteAlert(900L);
        verify(alertMapper).deleteAlertByIdForTenant(900L, "demo_user_001");

        SseEmitter emitter = new SseEmitter();
        when(alertRealtimeService.subscribe("demo_user_001")).thenReturn(emitter);
        assertEquals(emitter, alertService.subscribe());
    }
}

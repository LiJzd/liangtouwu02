package com.liangtouwu.business.service.impl;

import com.liangtouwu.business.dto.InspectionGenerateRequest;
import com.liangtouwu.business.dto.InspectionGenerateResponse;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.boot.web.client.RestTemplateBuilder;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestTemplate;

import java.time.Duration;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.when;

@ExtendWith(MockitoExtension.class)
public class InspectionServiceImplTest {

    @Mock
    private RestTemplateBuilder restTemplateBuilder;

    @Mock
    private RestTemplate restTemplate;

    private InspectionServiceImpl inspectionService;

    @BeforeEach
    public void setup() {
        when(restTemplateBuilder.setConnectTimeout(any(Duration.class))).thenReturn(restTemplateBuilder);
        when(restTemplateBuilder.setReadTimeout(any(Duration.class))).thenReturn(restTemplateBuilder);
        when(restTemplateBuilder.build()).thenReturn(restTemplate);

        inspectionService = new InspectionServiceImpl(restTemplateBuilder, "http://localhost:8000", 3000, 180000);
    }

    @Test
    public void testGenerateReport_Success() {
        InspectionGenerateRequest request = new InspectionGenerateRequest("pig123");
        InspectionGenerateResponse expectedResponse = new InspectionGenerateResponse(
                200, "success", "pig123", "md", "content", null
        );

        when(restTemplate.postForEntity(
                eq("http://localhost:8000/api/v1/inspection/generate"),
                eq(request),
                eq(InspectionGenerateResponse.class)
        )).thenReturn(new ResponseEntity<>(expectedResponse, HttpStatus.OK));

        InspectionGenerateResponse actualResponse = inspectionService.generateReport(request);
        assertEquals(200, actualResponse.code());
        assertEquals("pig123", actualResponse.pigId());
        assertEquals("content", actualResponse.detail());
    }

    @Test
    public void testGenerateReport_Failure() {
        InspectionGenerateRequest request = new InspectionGenerateRequest("pig123");

        when(restTemplate.postForEntity(
                eq("http://localhost:8000/api/v1/inspection/generate"),
                eq(request),
                eq(InspectionGenerateResponse.class)
        )).thenThrow(new RestClientException("Connection refused"));

        InspectionGenerateResponse actualResponse = inspectionService.generateReport(request);
        assertEquals(500, actualResponse.code());
        assertEquals("pig123", actualResponse.pigId());
        assertEquals("Connection refused", actualResponse.detail());
    }

    @Test
    public void testHealthCheck_Success() {
        Map<String, Object> mockResponse = Map.of("status", "UP", "version", "1.0.0");
        when(restTemplate.getForObject(eq("http://localhost:8000/api/v1/inspection/health"), eq(Map.class)))
                .thenReturn(mockResponse);

        Map<String, Object> actualResponse = inspectionService.healthCheck();
        assertEquals("UP", actualResponse.get("status"));
        assertEquals("1.0.0", actualResponse.get("version"));
    }

    @Test
    public void testHealthCheck_Down() {
        when(restTemplate.getForObject(eq("http://localhost:8000/api/v1/inspection/health"), eq(Map.class)))
                .thenThrow(new RestClientException("Timeout"));

        Map<String, Object> actualResponse = inspectionService.healthCheck();
        assertEquals("DOWN", actualResponse.get("status"));
        assertNotNull(actualResponse.get("detail"));
    }
}

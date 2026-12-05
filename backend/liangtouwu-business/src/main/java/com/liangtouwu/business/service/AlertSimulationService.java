package com.liangtouwu.business.service;

import com.liangtouwu.business.dto.AlertSimulationRequest;
import com.liangtouwu.common.security.Roles;
import com.liangtouwu.common.util.JwtUtils;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.web.client.RestTemplateBuilder;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestTemplate;
import org.springframework.web.context.request.RequestContextHolder;
import org.springframework.web.context.request.ServletRequestAttributes;

import java.time.Duration;
import java.util.List;
import java.util.Map;

@Slf4j
@Service
public class AlertSimulationService {

    private static final String SIMULATION_PATH = "/api/v1/agent/simulations/ingest";

    private final RestTemplate restTemplate;
    private final String fastApiBaseUrl;

    @Autowired(required = false)
    private JwtUtils jwtUtils;

    public AlertSimulationService(
            RestTemplateBuilder restTemplateBuilder,
            @Value("${ai.fastapi.base-url:http://localhost:8000}") String fastApiBaseUrl,
            @Value("${ai.fastapi.connect-timeout-ms:3000}") long connectTimeoutMs,
            @Value("${ai.fastapi.read-timeout-ms:180000}") long readTimeoutMs) {
        this.restTemplate = restTemplateBuilder
                .setConnectTimeout(Duration.ofMillis(connectTimeoutMs))
                .setReadTimeout(Duration.ofMillis(readTimeoutMs))
                .build();
        this.fastApiBaseUrl = normalizeBaseUrl(fastApiBaseUrl);
    }

    private String resolveOutboundAuthorization() {
        if (RequestContextHolder.getRequestAttributes() instanceof ServletRequestAttributes attrs) {
            String auth = attrs.getRequest().getHeader(HttpHeaders.AUTHORIZATION);
            if (auth != null && !auth.isBlank()) {
                return auth;
            }
        }
        if (jwtUtils != null) {
            try {
                return "Bearer " + jwtUtils.generateToken(
                        "svc_java_simulation", "demo_user_001", Roles.TECHNICIAN, List.of(), "api");
            } catch (Exception e) {
                log.warn("Failed to mint service-to-service JWT for simulation: {}", e.getMessage());
            }
        }
        return null;
    }

    public Map<String, Object> forwardSimulation(AlertSimulationRequest request) {
        HttpHeaders headers = new HttpHeaders();
        headers.setContentType(MediaType.APPLICATION_JSON);
        String auth = resolveOutboundAuthorization();
        if (auth != null && !auth.isBlank()) {
            headers.set(HttpHeaders.AUTHORIZATION, auth);
        }
        HttpEntity<AlertSimulationRequest> entity = new HttpEntity<>(request, headers);

        @SuppressWarnings("unchecked")
        Map<String, Object> response = restTemplate.postForObject(
                fastApiBaseUrl + SIMULATION_PATH,
                entity,
                Map.class
        );
        if (response == null) {
            throw new IllegalStateException("AI simulation service returned empty response");
        }
        return response;
    }

    private String normalizeBaseUrl(String baseUrl) {
        if (baseUrl == null || baseUrl.isBlank()) {
            return "http://localhost:8000";
        }
        return baseUrl.endsWith("/") ? baseUrl.substring(0, baseUrl.length() - 1) : baseUrl;
    }
}

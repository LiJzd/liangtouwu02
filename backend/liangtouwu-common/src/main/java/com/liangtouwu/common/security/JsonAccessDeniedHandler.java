package com.liangtouwu.common.security;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.web.access.AccessDeniedHandler;
import org.springframework.stereotype.Component;

import java.io.IOException;

/**
 * 权限不足响应 (403)
 * =====================================
 * 与 401 区分开：401 表示"你是谁我不知道"，403 表示"我知道你是谁，但你不能做这件事"。
 * 把两者混为一谈会让前端无法判断该跳登录页还是该提示权限不足。
 */
@Component
public class JsonAccessDeniedHandler implements AccessDeniedHandler {

    private static final Logger log = LoggerFactory.getLogger(JsonAccessDeniedHandler.class);

    @Override
    public void handle(HttpServletRequest request,
                       HttpServletResponse response,
                       AccessDeniedException accessDeniedException) throws IOException {
        Authentication authentication = SecurityContextHolder.getContext().getAuthentication();
        // 越权尝试按 warn 记录：这是审计线索，不该只在 debug 级别可见。
        if (authentication != null && authentication.getPrincipal() instanceof VerifiedIdentity identity) {
            log.warn("[AUTH][DENIED] {} {} 被拒绝 user={} tenant={} role={}",
                    request.getMethod(), request.getRequestURI(),
                    identity.getUserId(), identity.getTenantId(), identity.getRole());
        } else {
            log.warn("[AUTH][DENIED] {} {} 被拒绝（无可归属身份）",
                    request.getMethod(), request.getRequestURI());
        }
        SecurityResponses.write(response, HttpServletResponse.SC_FORBIDDEN,
                "权限不足：当前角色无权访问该资源");
    }
}

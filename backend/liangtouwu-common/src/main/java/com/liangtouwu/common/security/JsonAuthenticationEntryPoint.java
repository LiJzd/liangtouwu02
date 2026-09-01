package com.liangtouwu.common.security;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.security.core.AuthenticationException;
import org.springframework.security.web.AuthenticationEntryPoint;
import org.springframework.stereotype.Component;

import java.io.IOException;

/**
 * 未认证响应 (401)
 * =====================================
 * 以项目统一的 {@code ApiResponse} 结构返回，而非 Spring Security 默认的 HTML
 * 错误页——前端 SDK 的响应拦截器按 {@code {code, message}} 解析，遇到 HTML 会
 * 在 JSON 解析处炸掉，把"未登录"变成一个看不出原因的前端异常。
 */
@Component
public class JsonAuthenticationEntryPoint implements AuthenticationEntryPoint {

    private static final Logger log = LoggerFactory.getLogger(JsonAuthenticationEntryPoint.class);

    @Override
    public void commence(HttpServletRequest request,
                         HttpServletResponse response,
                         AuthenticationException authException) throws IOException {
        log.debug("[AUTH] 拒绝未认证请求 {} {}", request.getMethod(), request.getRequestURI());
        SecurityResponses.write(response, HttpServletResponse.SC_UNAUTHORIZED,
                "未认证：请先登录并在 Authorization 头中携带 Bearer 令牌");
    }
}

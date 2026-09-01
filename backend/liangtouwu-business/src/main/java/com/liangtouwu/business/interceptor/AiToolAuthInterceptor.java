package com.liangtouwu.business.interceptor;

import com.liangtouwu.common.security.JwtAuthenticationFilter;
import com.liangtouwu.common.security.VerifiedIdentity;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import lombok.extern.slf4j.Slf4j;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.stereotype.Component;
import org.springframework.web.servlet.HandlerInterceptor;

/**
 * 租户上下文拦截器
 * =====================================
 * 把已认证身份中的 {@code userId} / {@code tenantId} 落到 request 属性上，
 * 供下游 Controller 与 Service 读取。
 *
 * <h3>它不再做的事</h3>
 * 此前本类的职责是"强制校验 X-User-ID 请求头，缺失则 401"，注释写的是
 * "防止 AI 提示词注入越权"。但请求头由调用方自行填写，
 * {@code X-User-ID: admin} 与 {@code X-User-ID: 任意租户} 一样会被放行——
 * 它拦住的只是"忘记传头"，而非"越权"。真正的越权防线是 JWT 签名校验，
 * 现由 {@link JwtAuthenticationFilter} 与 Spring Security 过滤链承担。
 *
 * <p>因此这里只做上下文透传：能走到本拦截器的请求，其认证与鉴权都已裁决完毕。
 */
@Slf4j
@Component
public class AiToolAuthInterceptor implements HandlerInterceptor {

    @Override
    public boolean preHandle(HttpServletRequest request,
                             HttpServletResponse response,
                             Object handler) {
        // 过滤器已写入属性时直接沿用，避免重复解析令牌。
        if (request.getAttribute(JwtAuthenticationFilter.ATTR_USER_ID) != null) {
            return true;
        }

        Authentication authentication = SecurityContextHolder.getContext().getAuthentication();
        if (authentication != null
                && authentication.getPrincipal() instanceof VerifiedIdentity identity) {
            request.setAttribute(JwtAuthenticationFilter.ATTR_IDENTITY, identity);
            request.setAttribute(JwtAuthenticationFilter.ATTR_USER_ID, identity.getUserId());
            request.setAttribute(JwtAuthenticationFilter.ATTR_TENANT_ID, identity.getTenantId());
        }

        // 一律放行：是否需要认证由过滤链决定。在此重复判断会造成两套规则，
        // 且公开路径（如 /auth/login）会被误伤。
        return true;
    }
}

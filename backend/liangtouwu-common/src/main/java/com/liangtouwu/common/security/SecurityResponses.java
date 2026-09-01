package com.liangtouwu.common.security;

import jakarta.servlet.http.HttpServletResponse;

import java.io.IOException;
import java.nio.charset.StandardCharsets;

/**
 * 安全相关的错误响应写出
 * =====================================
 * 过滤器链早于 {@code @RestControllerAdvice} 生效，因此这里不能依赖
 * {@code GlobalExceptionHandler}，需要自行写出响应体。
 */
final class SecurityResponses {

    private SecurityResponses() {
    }

    /**
     * 写出 {@code ApiResponse} 形状的错误响应。
     *
     * <p>手工拼接 JSON 而非引入 {@code ObjectMapper}：消息文本由本类内部提供，
     * 不含用户输入，且只需转义引号与反斜杠。这样过滤器不必依赖 Web 层的序列化配置。
     */
    static void write(HttpServletResponse response, int status, String message) throws IOException {
        if (response.isCommitted()) {
            return;
        }
        response.setStatus(status);
        response.setContentType("application/json;charset=UTF-8");
        response.setCharacterEncoding(StandardCharsets.UTF_8.name());
        String body = "{\"code\":" + status + ",\"message\":\"" + escape(message) + "\",\"data\":null}";
        response.getWriter().write(body);
    }

    private static String escape(String value) {
        if (value == null) {
            return "";
        }
        return value.replace("\\", "\\\\").replace("\"", "\\\"");
    }
}

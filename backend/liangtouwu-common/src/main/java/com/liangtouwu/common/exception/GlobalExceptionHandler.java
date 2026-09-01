package com.liangtouwu.common.exception;

import com.liangtouwu.common.security.AuthConfigurationException;
import com.liangtouwu.common.security.AuthenticationException;
import com.liangtouwu.common.vo.ApiResponse;
import jakarta.validation.ConstraintViolationException;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.validation.BindException;
import org.springframework.validation.BindingResult;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException;
import org.springframework.web.servlet.NoHandlerFoundException;

import java.util.stream.Collectors;

@RestControllerAdvice
public class GlobalExceptionHandler {

    private static final Logger log = LoggerFactory.getLogger(GlobalExceptionHandler.class);

    /**
     * 认证失败 -> 401。
     *
     * <p>必须先于下面的 {@code Exception} 兜底分支声明，否则登录失败会被当作
     * "服务器内部错误"返回 500，并把内部信息拼进响应体。
     *
     * <p>响应只回传异常自带的对外措辞（如统一的"用户名或密码错误"），不附加
     * {@code reason} 等细节——那些只进日志，避免接口沦为账号枚举的预言机。
     */
    @ExceptionHandler(AuthenticationException.class)
    @ResponseStatus(HttpStatus.UNAUTHORIZED)
    public ApiResponse<Void> handleAuthenticationException(AuthenticationException e) {
        log.warn("[AUTH] 认证失败 reason={}", e.getReason());
        return ApiResponse.error(401, e.getMessage());
    }

    /**
     * 认证配置错误 -> 500。
     *
     * <p>属于部署缺陷而非调用方过错，因此对外只给出笼统提示，具体原因（如
     * "密钥未配置"）仅记入日志，以免向外暴露部署状态。
     */
    @ExceptionHandler(AuthConfigurationException.class)
    @ResponseStatus(HttpStatus.INTERNAL_SERVER_ERROR)
    public ApiResponse<Void> handleAuthConfigurationException(AuthConfigurationException e) {
        log.error("[AUTH][CONFIG] 认证配置错误: {}", e.getMessage());
        return ApiResponse.error(500, "服务端认证配置错误，请联系管理员");
    }

    @ExceptionHandler(Exception.class)
    @ResponseStatus(HttpStatus.INTERNAL_SERVER_ERROR)
    public ApiResponse<Void> handleException(Exception e) {
        // 原实现使用 e.printStackTrace()，绕过日志框架：输出既无时间戳与请求上下文，
        // 也不受日志级别与采集管道约束，线上等于把异常写进了黑洞。
        log.error("未处理异常", e);
        // 不再把 e.getMessage() 拼进响应：异常文本常含 SQL 片段、内部路径与
        // 类名，对调用方无用，对探测者有用。
        return ApiResponse.error(500, "服务器内部错误");
    }

    @ExceptionHandler(MethodArgumentNotValidException.class)
    @ResponseStatus(HttpStatus.BAD_REQUEST)
    public ApiResponse<Void> handleMethodArgumentNotValidException(MethodArgumentNotValidException e) {
        String message = formatBindingResult(e.getBindingResult());
        return ApiResponse.error(400, "参数校验失败: " + message);
    }

    @ExceptionHandler(BindException.class)
    @ResponseStatus(HttpStatus.BAD_REQUEST)
    public ApiResponse<Void> handleBindException(BindException e) {
        String message = formatBindingResult(e.getBindingResult());
        return ApiResponse.error(400, "参数绑定失败: " + message);
    }

    @ExceptionHandler(ConstraintViolationException.class)
    @ResponseStatus(HttpStatus.BAD_REQUEST)
    public ApiResponse<Void> handleConstraintViolationException(ConstraintViolationException e) {
        return ApiResponse.error(400, "参数校验错误: " + e.getMessage());
    }

    @ExceptionHandler(MethodArgumentTypeMismatchException.class)
    @ResponseStatus(HttpStatus.BAD_REQUEST)
    public ApiResponse<Void> handleMethodArgumentTypeMismatchException(MethodArgumentTypeMismatchException e) {
        return ApiResponse.error(400, String.format("参数类型错误: 参数名 %s 需要类型 %s", 
                e.getName(), e.getRequiredType() != null ? e.getRequiredType().getSimpleName() : "未知"));
    }

    @ExceptionHandler(NoHandlerFoundException.class)
    @ResponseStatus(HttpStatus.NOT_FOUND)
    public ApiResponse<Void> handleNoHandlerFoundException(NoHandlerFoundException e) {
        return ApiResponse.error(404, "请求的资源未找到: " + e.getRequestURL());
    }

    private String formatBindingResult(BindingResult bindingResult) {
        return bindingResult.getFieldErrors().stream()
                .map(error -> error.getField() + ": " + error.getDefaultMessage())
                .collect(Collectors.joining(", "));
    }
}

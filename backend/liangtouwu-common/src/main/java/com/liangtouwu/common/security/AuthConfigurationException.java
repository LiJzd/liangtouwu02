package com.liangtouwu.common.security;

/**
 * 认证配置错误
 * =====================================
 * 密钥缺失或强度不足等配置问题。刻意与 {@link AuthenticationException} 分开：
 * 配置错误是<b>部署缺陷</b>，必须在启动期暴露，绝不能退化为"放行"或"静默降级"。
 */
public class AuthConfigurationException extends RuntimeException {

    public AuthConfigurationException(String message) {
        super(message);
    }
}

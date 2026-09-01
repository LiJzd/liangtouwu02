package com.liangtouwu.business.service;

import com.liangtouwu.domain.auth.JwtResponse;
import com.liangtouwu.domain.auth.LoginRequest;

/**
 * 认证服务
 */
public interface AuthService {

    /**
     * 校验账号口令并签发 JWT。
     *
     * @throws com.liangtouwu.common.security.AuthenticationException 账号不存在、口令错误或账号被禁用
     */
    JwtResponse login(LoginRequest request);
}

package com.liangtouwu.business.service;

import com.liangtouwu.common.security.VerifiedIdentity;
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

    /**
     * 用当前有效令牌换取一枚有效期重新起算的令牌。
     *
     * <p>不引入独立的 refresh token。那会是第二枚长效凭证，同样存放在浏览器里：
     * 能读到访问令牌的攻击者也能读到它，安全性没有提升。真正的收益要靠
     * HttpOnly Cookie，而那需要重新引入 CSRF 防护——本服务正因为无状态才把它
     * 关掉了。因此这里选择滑动续期，代价是必须有一条绝对上限来兜底。
     *
     * <p>角色、租户与账号状态一律<b>从数据库重新读取</b>，不从旧令牌复制：
     * 否则一个已被降权或禁用的账号会带着原权限一路续期到会话上限。
     *
     * @param identity 当前请求已验证的身份，由过滤器写入安全上下文
     * @throws com.liangtouwu.common.security.AuthenticationException
     *         会话已超过绝对上限、账号已被禁用或删除、身份未经签名验证
     */
    JwtResponse renew(VerifiedIdentity identity);
}

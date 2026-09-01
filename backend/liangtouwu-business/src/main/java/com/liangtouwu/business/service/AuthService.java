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

    /**
     * 强制下线一个账号：其当前全部会话立即失效，且无法通过续期延续。
     *
     * <p>在此之前，管理员发现账号异常（口令泄露、人员离职）时没有任何手段让
     * 已签发的令牌失效：改口令不影响它们，因为签名用的是服务端密钥；
     * {@code /auth/logout} 只能吊销请求自己所持的那一枚。
     *
     * <p>下线按<b>会话起点</b>生效，而非按令牌签发时刻。后者看似等价，但对方
     * 下一次续期就会拿到一枚签发时刻更新的令牌，下线的有效期不足一个续期周期。
     *
     * <h3>为什么单独一个接口而不是给 logout 加参数</h3>
     * {@code POST /auth/logout {"userId": "..."}} 那种形态会让任何已认证用户
     * 都能下线他人，把退出登录变成拒绝服务入口。本接口受 ADMIN 保护。
     *
     * @param operator 执行操作的管理员身份，须已验签
     * @param targetUserId 被下线的账号
     * @return 本次下线的截止时刻（epoch 秒）与受影响账号
     * @throws com.liangtouwu.common.security.AuthenticationException
     *         操作者身份缺失或未经签名验证
     * @throws com.liangtouwu.common.exception.BusinessException
     *         目标账号不存在，或与操作者不属同一租户
     */
    java.util.Map<String, Object> forceLogout(VerifiedIdentity operator, String targetUserId);
}

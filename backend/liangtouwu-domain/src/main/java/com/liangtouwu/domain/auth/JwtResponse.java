package com.liangtouwu.domain.auth;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

/**
 * 登录成功响应
 * =====================================
 * 字段与前端 SDK ({@code backend/frontend-sdk/request-interceptor.ts}) 的
 * {@code LoginResponse} 对齐。
 *
 * <p>刻意<b>不</b>返回 refresh token。它会是第二枚长效凭证，且同样存放在浏览器
 * 里——能读到访问令牌的攻击者也能读到它，安全性并无提升。真正的收益要靠
 * HttpOnly Cookie，而那需要重新引入 CSRF 防护，与本服务的无状态设计相冲突。
 *
 * <p>取而代之的是滑动续期：{@code POST /auth/refresh} 用当前有效令牌换一枚新的，
 * 但受 {@link #sessionExpiresIn} 所表达的会话绝对上限约束。
 */
@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class JwtResponse {

    private String token;

    /**
     * 令牌类型，固定为 {@code Bearer}。
     *
     * <p>{@code @Builder.Default} 是必需的：Lombok 的 builder 会忽略字段初始化表达式，
     * 缺少该注解时 {@code JwtResponse.builder().build().getType()} 返回 {@code null}，
     * 前端拼出的请求头就会变成 "null &lt;token&gt;"。
     */
    @Builder.Default
    private String type = "Bearer";

    private String username;

    private String role;

    /** 所属租户，便于前端展示当前猪场，不作为任何权限判定依据。 */
    private String tenantId;

    /** 令牌有效期（秒），供前端安排静默刷新或到期提示。 */
    private Long expiresIn;

    /**
     * 本次会话还能续期多久（秒）。
     *
     * <p>与 {@link #expiresIn} 是两回事：{@code expiresIn} 是这枚令牌的寿命，续期
     * 后重新起算；本字段是从首次登录算起的剩余额度，只会递减。归零后必须重新
     * 提供口令。
     *
     * <p>前端据此在会话即将到顶前给出提示，而不是让用户在操作中途被无预警登出。
     */
    private Long sessionExpiresIn;
}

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
 * <p>刻意<b>不</b>返回 refresh token：当前没有令牌吊销名单，签发长效凭证
 * 会让"退出登录"变成纯前端行为。有需要时应连同吊销机制一并设计。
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
}

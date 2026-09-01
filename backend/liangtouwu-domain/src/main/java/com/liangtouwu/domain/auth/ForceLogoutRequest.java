package com.liangtouwu.domain.auth;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;
import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

/**
 * 强制下线请求
 * =====================================
 * 只有被下线的账号，没有租户字段：租户一律由服务端从该账号的记录里读，
 * 不接受调用方指定。否则管理员只要改一个字段就能越过租户边界去下线他人。
 *
 * <p>长度上限与 {@link LoginRequest#getUsername()} 对齐（{@code sys_user.username}
 * 为 VARCHAR(50)）：超长输入不可能匹配到任何账号，在进数据库之前拒掉即可。
 */
@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class ForceLogoutRequest {

    @NotBlank(message = "必须指定被下线的账号")
    @Size(max = 50, message = "用户名长度不可超过 50")
    private String userId;
}

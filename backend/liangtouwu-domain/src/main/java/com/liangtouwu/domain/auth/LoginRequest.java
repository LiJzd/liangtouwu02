package com.liangtouwu.domain.auth;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;
import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

/**
 * 登录请求
 * =====================================
 * 长度上限的作用不是校验业务规则，而是避免把任意长度的输入喂给 BCrypt：
 * BCrypt 的计算成本随输入增长，无上限的口令字段可被用来做算法复杂度攻击。
 */
@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class LoginRequest {

    @NotBlank(message = "用户名不可为空")
    @Size(max = 50, message = "用户名长度不可超过 50")
    private String username;

    @NotBlank(message = "密码不可为空")
    @Size(max = 128, message = "密码长度不可超过 128")
    private String password;
}

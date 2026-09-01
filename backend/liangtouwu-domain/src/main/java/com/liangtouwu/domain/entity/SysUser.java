package com.liangtouwu.domain.entity;

import lombok.Data;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.LocalDateTime;

@Data
@Entity
@Table(name = "sys_user")
public class SysUser {

    /** 账号状态：正常。与既有 data.sql 中的 '0' 取值保持一致。 */
    public static final String STATUS_ACTIVE = "0";

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;
    private String username;
    private String password;
    private String nickname;
    private String email;
    private String phone;
    private String avatar;
    private String status;

    /**
     * 角色：ADMIN / VET / TECHNICIAN / FARMER / GUEST。
     *
     * <p>此前该表没有角色列，因此登录令牌无法表达"这个人能做什么"，
     * 权限只能依赖调用方自述的 {@code X-Role} 请求头。
     */
    private String role;

    /**
     * 所属租户（猪场）标识。
     *
     * <p>多租户物理隔离的依据。此前该表没有租户列，前端便以
     * {@code localStorage.getItem('user_id') || 'demo_user'} 充当租户号，
     * 等于把隔离边界交给了客户端。
     */
    private String tenantId;

    private LocalDateTime createdAt;
    private LocalDateTime updatedAt;

    /** 账号是否可用于登录。 */
    public boolean isActive() {
        return status == null || STATUS_ACTIVE.equals(status.trim());
    }
}

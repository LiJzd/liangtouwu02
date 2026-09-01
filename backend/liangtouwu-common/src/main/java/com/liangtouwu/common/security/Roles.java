package com.liangtouwu.common.security;

import java.util.Set;

/**
 * 角色常量与归一化
 * =====================================
 * 与 AI 服务端 {@code security/auth.py} 的 {@code _KNOWN_ROLES} 逐项对齐。
 * 任一侧新增角色时，两侧必须同步修改，否则跨栈令牌会在对侧被降级为 GUEST。
 */
public final class Roles {

    public static final String ADMIN = "ADMIN";
    public static final String VET = "VET";
    public static final String TECHNICIAN = "TECHNICIAN";
    public static final String FARMER = "FARMER";
    public static final String GUEST = "GUEST";

    public static final Set<String> KNOWN = Set.of(ADMIN, VET, TECHNICIAN, FARMER, GUEST);

    private Roles() {
    }

    /**
     * 将任意角色输入归一化为已知角色。
     *
     * <p>未知角色<b>降级</b>为最低权限的 GUEST，而非原样信任。若数据库中出现拼写错误
     * 或历史遗留的角色值，结果是权限收紧而不是意外放开。
     */
    public static String normalize(String raw) {
        if (raw == null) {
            return GUEST;
        }
        String role = raw.trim().toUpperCase();
        return KNOWN.contains(role) ? role : GUEST;
    }
}

-- ============================================
-- 数据库迁移脚本: 为 sys_user 添加角色与租户字段
-- 版本: 002
-- 日期: 2026-09-01
-- 描述: 登录令牌 (JWT) 需要携带 role 与 tenant_id 声明，但 sys_user 表此前
--       两者皆无。缺失的后果不是"功能不全"，而是隔离边界只能由客户端自述：
--       前端以 localStorage 的 user_id 充当租户号，AI 服务以 X-User-ID 请求头
--       充当身份，任何调用方都能改写。
-- 依赖: 001_add_user_id_to_pig.sql
-- ============================================

-- --------------------------------------------
-- 1. role 字段
-- --------------------------------------------
SET @role_exists = (
    SELECT COUNT(*)
    FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'sys_user'
      AND COLUMN_NAME = 'role'
);

-- 默认值刻意取最低权限的 GUEST：迁移期间尚未分配角色的账号应当"什么都不能做"，
-- 而不是继承一个便于演示的高权限值。
SET @sql = IF(
    @role_exists = 0,
    'ALTER TABLE sys_user ADD COLUMN role VARCHAR(20) NOT NULL DEFAULT ''GUEST'' COMMENT ''ADMIN/VET/TECHNICIAN/FARMER/GUEST'' AFTER status',
    'SELECT ''Column sys_user.role already exists'' AS message'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- --------------------------------------------
-- 2. tenant_id 字段
-- --------------------------------------------
SET @tenant_exists = (
    SELECT COUNT(*)
    FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'sys_user'
      AND COLUMN_NAME = 'tenant_id'
);

SET @sql = IF(
    @tenant_exists = 0,
    'ALTER TABLE sys_user ADD COLUMN tenant_id VARCHAR(64) NOT NULL DEFAULT ''tenant_default'' COMMENT ''所属猪场，多租户隔离依据'' AFTER role',
    'SELECT ''Column sys_user.tenant_id already exists'' AS message'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- --------------------------------------------
-- 3. 索引
-- --------------------------------------------
-- 登录按 username 查询（该列已有 UNIQUE 约束）；按租户列出成员是运维常用查询。
CREATE INDEX IF NOT EXISTS idx_sys_user_tenant ON sys_user(tenant_id);

-- --------------------------------------------
-- 4. 存量数据处理
-- --------------------------------------------
-- ⚠️ 人工确认项：以下仅为 001 迁移所使用的演示租户号 'demo_user_001' 做对齐，
--    使 sys_user.tenant_id 与 pig.user_id 落在同一租户命名空间下，否则登录后
--    按 tenant_id 过滤会查不到任何猪只记录。
--
--    真实部署中请按实际猪场划分逐个账号赋值，并逐个复核角色，不要整表批量更新：
--        UPDATE sys_user SET role='ADMIN', tenant_id='<真实猪场编号>' WHERE username='<账号>';
UPDATE sys_user
SET tenant_id = 'demo_user_001'
WHERE tenant_id = 'tenant_default';

-- admin 账号提升为 ADMIN；其余账号保持 GUEST，待人工逐个核定。
UPDATE sys_user
SET role = 'ADMIN'
WHERE username = 'admin' AND role = 'GUEST';

-- --------------------------------------------
-- 5. 验证迁移结果
-- --------------------------------------------
SELECT
    username,
    role,
    tenant_id,
    status
FROM sys_user
ORDER BY id;

SELECT
    COUNT(*) AS total_users,
    COUNT(DISTINCT tenant_id) AS unique_tenants,
    SUM(CASE WHEN role = 'GUEST' THEN 1 ELSE 0 END) AS pending_role_assignment
FROM sys_user;

-- ============================================
-- 迁移完成
--
-- 后续必做（无法由脚本代劳）：
--   1. 逐个核定上面 pending_role_assignment 计数中的账号角色。
--   2. 重置所有账号密码：仓库内的种子数据使用明文口令 "password"，
--      任何沿用该口令的账号都应视为已泄露。
-- ============================================

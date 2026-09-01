-- ============================================
-- 回滚脚本: 移除 sys_user 的角色与租户字段
-- 版本: 002
-- 日期: 2026-09-01
-- 警告: 此操作将删除 role / tenant_id 字段及相关索引。
--       回滚后 JWT 无法再携带租户与角色声明，服务将退回到"由调用方自述身份"
--       的状态，请勿在生产环境执行。
-- ============================================

DROP INDEX IF EXISTS idx_sys_user_tenant ON sys_user;

ALTER TABLE sys_user DROP COLUMN IF EXISTS tenant_id;
ALTER TABLE sys_user DROP COLUMN IF EXISTS role;

-- 验证回滚结果
DESCRIBE sys_user;

-- ============================================
-- 回滚完成
-- ============================================

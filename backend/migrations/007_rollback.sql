-- ============================================
-- 回滚脚本: 移除 alert.tenant_id 列及索引
-- 版本: 007
-- ============================================

DROP INDEX IF EXISTS idx_alert_tenant_id ON alert;
ALTER TABLE alert DROP COLUMN IF EXISTS tenant_id;

-- ============================================
-- 数据库迁移脚本: 告警表补充多租户隔离列
-- 版本: 007
-- 日期: 2026-12-05
-- 描述: 为 alert 表增加 tenant_id 列及索引，并按 pig.user_id 回填历史数据，
--       防止多租户环境下告警查询、仪表盘统计、SSE 实时推流与删除操作跨租户越权。
-- ============================================

ALTER TABLE alert
    ADD COLUMN IF NOT EXISTS tenant_id VARCHAR(64) NOT NULL DEFAULT 'demo_user_001'
    COMMENT '所属租户，多租户隔离依据' AFTER id;

UPDATE alert a
JOIN pig p ON a.pig_id = p.id
SET a.tenant_id = p.user_id
WHERE p.user_id IS NOT NULL AND p.user_id <> '';

CREATE INDEX IF NOT EXISTS idx_alert_tenant_id ON alert(tenant_id);

-- 验证迁移结果
SELECT
    COLUMN_NAME,
    DATA_TYPE,
    IS_NULLABLE,
    COLUMN_DEFAULT
FROM INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_SCHEMA = DATABASE()
  AND TABLE_NAME = 'alert'
  AND COLUMN_NAME = 'tenant_id';

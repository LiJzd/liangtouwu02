-- ============================================
-- 数据库迁移脚本: 为 alert 添加 message 字段
-- 版本: 003
-- 日期: 2026-09-01
-- 描述: alert.message 此前只存在于两处——Alert 实体与 AlertMapper.xml 的 SQL，
--       而 schema.sql 与 001/002 两个迁移脚本里都没有它。
--
--       后果不是"字段缺省"，而是三个接口在任何按本仓库产物建库的环境上直接报错：
--         - AlertMapper.findByCondition   → GET  /alerts
--         - AlertMapper.countTodayAlerts  → GET  /dashboard/stats
--         - AlertMapper.insertAlert       → POST /alerts
--       （报错为 Column "MESSAGE" not found）
--
--       现有开发库能跑通，说明该列曾被手工 ALTER 添加、但未沉淀成迁移脚本；
--       这类"只存在于某台机器上的 schema"在换环境时必然复现故障。
-- 依赖: 无（仅涉及 alert 表）
-- ============================================

-- --------------------------------------------
-- 1. message 字段
-- --------------------------------------------
SET @message_exists = (
    SELECT COUNT(*)
    FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'alert'
      AND COLUMN_NAME = 'message'
);

-- 允许为 NULL：mapper 中的过滤条件写作
--   (message NOT LIKE '模拟告警%' OR message IS NULL)
-- 已显式处理 NULL，存量行无需回填即可正确参与查询。
SET @sql = IF(
    @message_exists = 0,
    'ALTER TABLE alert ADD COLUMN message VARCHAR(500) NULL COMMENT ''告警描述；前缀"模拟告警"用于把演练数据排除在统计之外'' AFTER timestamp',
    'SELECT ''Column alert.message already exists'' AS message'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- --------------------------------------------
-- 2. 验证迁移结果
-- --------------------------------------------
SELECT
    COLUMN_NAME,
    DATA_TYPE,
    IS_NULLABLE,
    CHARACTER_MAXIMUM_LENGTH
FROM INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_SCHEMA = DATABASE()
  AND TABLE_NAME = 'alert'
ORDER BY ORDINAL_POSITION;

-- 演练数据占比：若该值异常偏高，说明模拟告警曾被写入真实告警表。
SELECT
    COUNT(*) AS total_alerts,
    SUM(CASE WHEN message LIKE '模拟告警%' THEN 1 ELSE 0 END) AS simulated_alerts
FROM alert;

-- ============================================
-- 迁移完成
-- ============================================

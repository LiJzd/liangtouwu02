-- ============================================
-- 回滚脚本: 移除 alert.message 字段
-- 版本: 003
-- 日期: 2026-09-01
-- 警告: 该列被 AlertMapper 的 findByCondition / countTodayAlerts / insertAlert
--       直接引用，删除后这三条 SQL 立即报 Column "MESSAGE" not found，
--       即 GET /alerts、GET /dashboard/stats、POST /alerts 全部 500。
--       只有在同步回退到不引用该列的代码版本时才可执行。
--
--       删除会丢弃全部告警描述文本，且无法恢复。
-- ============================================

ALTER TABLE alert DROP COLUMN IF EXISTS message;

-- 验证回滚结果
DESCRIBE alert;

-- ============================================
-- 回滚完成
-- ============================================

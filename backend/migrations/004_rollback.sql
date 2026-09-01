-- ============================================
-- 回滚脚本: 移除 pig 的 area / current_weight_kg / current_month
-- 版本: 004
-- 日期: 2026-09-01
-- 警告: 这三列被 PigMapper 的 5 条查询直接引用（findAbnormalPigs / findAllPigs /
--       findByUserId / findByIdAndUserId / findAbnormalByUserId），删除后
--       /api/v1/ai-tool/pigs/* 立即全部 500。
--       只有在同步回退到不引用这些列的代码版本时才可执行。
--
--       删除会丢弃全部体重与月龄记录，无法恢复；这些是生长曲线的历史输入。
-- ============================================

DROP INDEX IF EXISTS idx_pig_user_score ON pig;

ALTER TABLE pig DROP COLUMN IF EXISTS current_month;
ALTER TABLE pig DROP COLUMN IF EXISTS current_weight_kg;
ALTER TABLE pig DROP COLUMN IF EXISTS area;

-- 验证回滚结果
DESCRIBE pig;

-- ============================================
-- 回滚完成
-- ============================================

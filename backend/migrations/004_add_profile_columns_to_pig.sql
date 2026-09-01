-- ============================================
-- 数据库迁移脚本: 为 pig 补齐 area / current_weight_kg / current_month
-- 版本: 004
-- 日期: 2026-09-01
-- 描述: 这三列此前只存在于 Pig 实体与 PigMapper.xml 的 SQL 中，建表脚本与
--       001/002/003 迁移里都没有。与 003 (alert.message) 是同一类问题：
--       schema 只活在某台开发机上，换环境即复现故障。
--
--       12 条 pig 查询里有 10 条会因此报 Column not found：
--         area / current_weight_kg / current_month 缺失 →
--           findAbnormalPigs, findAllPigs, findByUserId,
--           findByIdAndUserId, findAbnormalByUserId
--         user_id 缺失（由迁移 001 补齐） →
--           countByUserId, countAbnormalByUserId, getAvgBodyTempByUserId,
--           getAvgActivityLevelByUserId, getAvgHealthScoreByUserId
--
--       影响面是 /api/v1/ai-tool/pigs/* 与 /api/v1/ai-tool/farm/stats 整个
--       接口面——AI 服务的猪只查询工具全部走这里。
-- 依赖: 001_add_user_id_to_pig.sql（user_id 列）
-- ============================================

-- --------------------------------------------
-- 1. area
-- --------------------------------------------
SET @area_exists = (
    SELECT COUNT(*)
    FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'pig'
      AND COLUMN_NAME = 'area'
);

SET @sql = IF(
    @area_exists = 0,
    'ALTER TABLE pig ADD COLUMN area VARCHAR(100) NULL COMMENT ''所在猪舍/区域'' AFTER breed',
    'SELECT ''Column pig.area already exists'' AS message'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- --------------------------------------------
-- 2. current_weight_kg
-- --------------------------------------------
SET @weight_exists = (
    SELECT COUNT(*)
    FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'pig'
      AND COLUMN_NAME = 'current_weight_kg'
);

-- 允许 NULL：存量猪只没有体重记录时，"未称重"与"体重为 0"必须可区分。
-- 用 0 兜底会让生长曲线把未称重个体当作零重量参与拟合。
SET @sql = IF(
    @weight_exists = 0,
    'ALTER TABLE pig ADD COLUMN current_weight_kg DECIMAL(10,2) NULL COMMENT ''当前体重 (kg)；NULL 表示未称重'' AFTER area',
    'SELECT ''Column pig.current_weight_kg already exists'' AS message'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- --------------------------------------------
-- 3. current_month
-- --------------------------------------------
SET @month_exists = (
    SELECT COUNT(*)
    FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'pig'
      AND COLUMN_NAME = 'current_month'
);

SET @sql = IF(
    @month_exists = 0,
    'ALTER TABLE pig ADD COLUMN current_month INT NULL COMMENT ''当前月龄；NULL 表示未登记'' AFTER current_weight_kg',
    'SELECT ''Column pig.current_month already exists'' AS message'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- --------------------------------------------
-- 4. 索引
-- --------------------------------------------
-- 所有租户维度的查询都以 user_id 起头（countByUserId / findByUserId 等），
-- 且多按 score 排序取前 N 条。
CREATE INDEX IF NOT EXISTS idx_pig_user_score ON pig(user_id, score);

-- --------------------------------------------
-- 5. 验证迁移结果
-- --------------------------------------------
SELECT
    COLUMN_NAME,
    DATA_TYPE,
    IS_NULLABLE
FROM INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_SCHEMA = DATABASE()
  AND TABLE_NAME = 'pig'
ORDER BY ORDINAL_POSITION;

-- 数据完备度：这两个计数偏高说明档案信息尚未回填，生长预测会缺少输入。
SELECT
    COUNT(*) AS total_pigs,
    SUM(CASE WHEN current_weight_kg IS NULL THEN 1 ELSE 0 END) AS missing_weight,
    SUM(CASE WHEN current_month IS NULL THEN 1 ELSE 0 END) AS missing_month,
    COUNT(DISTINCT user_id) AS distinct_tenants
FROM pig;

-- ============================================
-- 迁移完成
--
-- 后续必做（无法由脚本代劳）：
--   回填 area / current_weight_kg / current_month。三者为 NULL 时，
--   生长曲线与出栏预测拿不到输入，相关工具会如实报数据不可用
--   （PIGBOT_DATA_MODE=live 下不再编造默认值）。
-- ============================================

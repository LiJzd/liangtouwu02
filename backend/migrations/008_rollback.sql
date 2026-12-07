-- ============================================
-- 回滚脚本: 008_sync_demo_farm_data.sql
-- 日期: 2026-12-07
-- 说明:
--   1. 若需完整回退迁移前线上文件型 H2 库状态，推荐在停服后直接使用部署流水线保存的物理备份：
--      $BASE/backups/db_pre_008/ 目录下的 .mv.db 还原覆盖，并删除 $BASE/backend/.migration_008_applied。
--   2. 若仅需在 SQL 层恢复变更前种子记录参考，可执行下方还原语句（不触碰 sys_user）：
-- ============================================

DELETE FROM pig WHERE id IN ('PIG-004', 'PIG-005', 'PIG-006', 'PIG-007', 'PIG-008');

UPDATE pig SET area = '猪舍A-A区' WHERE id = 'PIG-001';
UPDATE pig SET area = '猪舍B-B区' WHERE id = 'PIG-002';
UPDATE pig SET breed = '长白', area = '猪舍A-B区' WHERE id = 'PIG-003';

UPDATE alert SET area = '猪舍A', timestamp = '2023-10-27 10:00:00' WHERE id = 1;
UPDATE alert SET area = '猪舍A', timestamp = '2023-10-27 11:30:00' WHERE id = 2;

INSERT INTO camera (id, name, status, location)
VALUES (4, '隔离廊道 #04', 'offline', '隔离观察区')
ON DUPLICATE KEY UPDATE name=VALUES(name), status=VALUES(status), location=VALUES(location);

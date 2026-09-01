-- ============================================
-- 回滚脚本: 移除令牌吊销名单
-- 版本: 005
-- 日期: 2026-09-01
-- 警告: 删表会让所有尚未到期的吊销记录失效 —— 那些已被吊销的令牌将重新被
--       接受，直到各自的 exp 到达。若吊销原因是"令牌疑似泄露"，这等于把
--       泄露的凭证重新放行。
--
--       执行前应确认：所有被吊销令牌均已自然过期（即表中无 expires_at 大于
--       当前时刻的行）。
-- ============================================

-- 先确认没有仍然生效的吊销记录。结果不为 0 时不应继续。
SELECT COUNT(*) AS still_active_revocations
FROM token_denylist
WHERE expires_at > CURRENT_TIMESTAMP;

DROP INDEX IF EXISTS idx_token_denylist_user ON token_denylist;
DROP INDEX IF EXISTS idx_token_denylist_expires ON token_denylist;

DROP TABLE IF EXISTS token_denylist;

-- ============================================
-- 回滚完成
-- ============================================

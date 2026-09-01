-- ============================================
-- 回滚脚本: 移除账号会话截止点
-- 版本: 006
-- 日期: 2026-09-01
-- 警告: 删表会让所有尚未到期的强制下线失效 —— 被下线的账号手上的令牌将重新
--       被接受，直到各自的会话上限到达（默认 12 小时）。若下线原因是"账号
--       疑似泄露"，这等于把泄露的凭证重新放行。
--
--       执行前应确认：所有下线记录均已过期（即表中无 expires_at 大于当前
--       时刻的行）。
-- ============================================

-- 先确认没有仍然生效的下线记录。结果不为 0 时不应继续。
SELECT COUNT(*) AS still_active_cutoffs
FROM user_session_cutoff
WHERE expires_at > CURRENT_TIMESTAMP;

DROP INDEX IF EXISTS idx_user_session_cutoff_expires ON user_session_cutoff;

DROP TABLE IF EXISTS user_session_cutoff;

-- ============================================
-- 回滚完成
-- ============================================

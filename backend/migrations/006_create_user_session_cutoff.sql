-- ============================================
-- 数据库迁移脚本: 账号会话截止点
-- 版本: 006
-- 日期: 2026-09-01
-- 描述: 迁移 005 的吊销名单按 jti 记录，只能吊销"某一枚已知的令牌"。管理员
--       发现账号异常时并不知道对方持有哪些 jti，因此无法下线一个账号——
--       REASON_ADMIN_REVOKE 常量因此一直没有使用者。
--
--       本表按账号记录一个截止时刻：该账号在此之前开始的会话全部失效。
--
-- 设计取舍：
--   1. 比对 `ses`（会话起点，固定在首次登录）而非 `iat`（本枚令牌的签发时刻）。
--      比 iat 的写法看起来能用，但用户下一次续期就会拿到一枚 iat 更新的令牌，
--      强制下线的有效期于是不足一个续期周期（默认 90 分钟）。而 ses 在续期时
--      原值不变，因此该次登录派生出的每一枚令牌都会被拒，续期也逃不掉。
--   2. 一个账号一行，重复下线覆盖为更晚的截止点。保留历史下线记录没有用处，
--      审计信息在 revoked_at / reason 里。
--   3. expires_at 存"截止点 + 会话绝对上限"，使清理与 005 表同样是一条按时间
--      的删除。过了这一刻，ses 早于截止点的令牌必定已因会话上限而失效。
-- 依赖: 005_create_token_denylist.sql
-- ============================================

CREATE TABLE IF NOT EXISTS user_session_cutoff (
    user_id VARCHAR(64) NOT NULL PRIMARY KEY COMMENT '被下线的账号',
    tenant_id VARCHAR(64) NOT NULL COMMENT '账号所属租户，供审计与跨租户校验',
    not_before BIGINT NOT NULL COMMENT '会话起点（ses）早于此 epoch 秒的令牌一律拒绝',
    reason VARCHAR(32) NOT NULL DEFAULT 'admin_revoke' COMMENT 'admin_revoke / compromised',
    operator_id VARCHAR(64) NULL COMMENT '执行下线的管理员账号',
    revoked_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '下线时刻',
    expires_at TIMESTAMP NOT NULL COMMENT '截止点 + 会话上限；过后本行可安全清理'
) COMMENT '账号会话截止点；ses 早于 not_before 即拒绝，续期同样受限';

-- 清理任务按 expires_at 扫描。
CREATE INDEX IF NOT EXISTS idx_user_session_cutoff_expires ON user_session_cutoff(expires_at);

-- --------------------------------------------
-- 验证迁移结果
-- --------------------------------------------
SELECT
    COLUMN_NAME,
    DATA_TYPE,
    IS_NULLABLE
FROM INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_SCHEMA = DATABASE()
  AND TABLE_NAME = 'user_session_cutoff'
ORDER BY ORDINAL_POSITION;

-- ============================================
-- 迁移完成
--
-- 说明：手工 TRUNCATE 会让尚未到期的下线记录失效，被下线的账号重新可用。
-- 清理交给服务端定时任务按 expires_at 执行。
-- ============================================

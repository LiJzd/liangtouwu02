-- ============================================
-- 数据库迁移脚本: 令牌吊销名单
-- 版本: 005
-- 日期: 2026-09-01
-- 描述: 在此之前"退出登录"只是前端删掉 localStorage 里的令牌。令牌本身仍然
--       有效直到过期（默认 7200 秒），因此：
--         - 用户在公共电脑上点了退出，令牌依旧可用；
--         - 管理员发现账号异常，除了改密码之外没有任何手段让已签发的令牌失效
--           （改密码也不影响已签发令牌，因为签名用的是服务端密钥而非口令）。
--
--       本表按 jti（令牌唯一标识，签发时即写入声明）记录被吊销的令牌。
--
-- 设计取舍：
--   1. 按 jti 而非按 token 全文存储。全文是凭证本身，落库等于多存一份可重放的
--      密钥；jti 只是个不可用于认证的标识符。
--   2. 保留 expires_at，使清理无需解析令牌：过了这个时刻的记录可以安全删除，
--      因为令牌自身的 exp 校验此时已经会拒绝它。
--   3. 用数据库而不是进程内存：多实例部署时，在 A 实例退出登录必须让 B 实例
--      也认这笔吊销。进程内存做不到，且重启即失效。
-- 依赖: 无
-- ============================================

CREATE TABLE IF NOT EXISTS token_denylist (
    jti VARCHAR(64) NOT NULL PRIMARY KEY COMMENT '令牌唯一标识 (JWT jti 声明)',
    user_id VARCHAR(64) NOT NULL COMMENT '令牌所属账号，供审计追溯',
    tenant_id VARCHAR(64) NOT NULL COMMENT '令牌所属租户',
    reason VARCHAR(32) NOT NULL DEFAULT 'logout' COMMENT 'logout / admin_revoke / compromised',
    revoked_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '吊销时刻',
    expires_at TIMESTAMP NOT NULL COMMENT '原令牌到期时刻；过后本行可安全清理'
) COMMENT '令牌吊销名单；命中即拒绝，不论签名是否有效';

-- 清理任务按 expires_at 扫描，需要索引；否则随着表增长会退化成全表扫描，
-- 而这条查询会周期性执行。
CREATE INDEX IF NOT EXISTS idx_token_denylist_expires ON token_denylist(expires_at);

-- 按账号吊销其全部令牌是运维常用操作（账号疑似泄露时）。
CREATE INDEX IF NOT EXISTS idx_token_denylist_user ON token_denylist(user_id);

-- --------------------------------------------
-- 验证迁移结果
-- --------------------------------------------
SELECT
    COLUMN_NAME,
    DATA_TYPE,
    IS_NULLABLE
FROM INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_SCHEMA = DATABASE()
  AND TABLE_NAME = 'token_denylist'
ORDER BY ORDINAL_POSITION;

-- ============================================
-- 迁移完成
--
-- 说明：本表只增不改。清理由服务端定时任务按 expires_at 删除过期行，
-- 不要手工 TRUNCATE —— 那会让尚未到期的吊销记录失效，被吊销的令牌重新可用。
-- ============================================

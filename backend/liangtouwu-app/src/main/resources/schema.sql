-- 每日简报表
CREATE TABLE IF NOT EXISTS daily_briefings (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    briefing_date DATE NOT NULL,
    content TEXT,
    summary TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 系统用户表
CREATE TABLE IF NOT EXISTS sys_user (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(50) NOT NULL UNIQUE,
    password VARCHAR(100) NOT NULL COMMENT 'BCrypt 密文，禁止明文',
    nickname VARCHAR(50),
    email VARCHAR(100),
    phone VARCHAR(20),
    avatar VARCHAR(255),
    status CHAR(1) DEFAULT '0' COMMENT '0=正常，其他值禁止登录',
    role VARCHAR(20) NOT NULL DEFAULT 'GUEST' COMMENT 'ADMIN/VET/TECHNICIAN/FARMER/GUEST',
    tenant_id VARCHAR(64) NOT NULL DEFAULT 'tenant_default' COMMENT '所属猪场，多租户隔离依据',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
);

-- 猪只信息表
--
-- 下面 4 列（user_id / area / current_weight_kg / current_month）此前只存在于
-- Pig 实体与 PigMapper.xml 中，建表脚本里没有，导致 12 条 pig 查询里有 10 条
-- 在按本仓库产物建库的环境上直接报 Column not found —— 即整个
-- /v1/ai-tool/pigs/* 与 /farm/stats 接口面（AI 服务正是调这些）全部不可用。
-- user_id 由迁移 001 补齐，其余三列见迁移 004。
CREATE TABLE IF NOT EXISTS pig (
    id VARCHAR(64) PRIMARY KEY COMMENT '猪只唯一标识 (耳标号)',
    user_id VARCHAR(64) NOT NULL DEFAULT 'default_user' COMMENT '所属租户，多租户隔离依据',
    score INT DEFAULT 100 COMMENT '健康评分 (0-100)',
    issue VARCHAR(255) COMMENT '异常问题描述',
    body_temp DECIMAL(10, 2) COMMENT '实时体温',
    activity_level INT COMMENT '活跃度 (0-100)',
    breed VARCHAR(32) NOT NULL COMMENT '品种',
    area VARCHAR(100) COMMENT '所在猪舍/区域',
    current_weight_kg DECIMAL(10, 2) COMMENT '当前体重 (kg)',
    current_month INT COMMENT '当前月龄',
    lifecycle JSON COMMENT '生命周期数据 (AI 预测使用)',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 告警信息表
CREATE TABLE IF NOT EXISTS alert (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    tenant_id VARCHAR(64) NOT NULL DEFAULT 'demo_user_001' COMMENT '所属租户，多租户隔离依据',
    pig_id VARCHAR(64) COMMENT '关联猪只 ID',
    area VARCHAR(100) COMMENT '发生位置',
    type VARCHAR(50) COMMENT '报警类型',
    risk VARCHAR(20) COMMENT '风险等级 (Low, Medium, High, Critical)',
    timestamp VARCHAR(50) COMMENT '报警时间戳',
    -- 见迁移 003：此列被 AlertMapper 引用却从未在建表脚本中声明，
    -- 导致 GET /alerts、GET /dashboard/stats、POST /alerts 在新建库上全部 500。
    message VARCHAR(500) NULL COMMENT '告警描述；前缀"模拟告警"用于把演练数据排除在统计之外',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 令牌吊销名单（见迁移 005）
--
-- 按 jti 记录被吊销的令牌，命中即拒绝。存 jti 而非令牌全文：全文本身就是凭证，
-- 落库等于多存一份可重放的密钥。
CREATE TABLE IF NOT EXISTS token_denylist (
    jti VARCHAR(64) NOT NULL PRIMARY KEY COMMENT '令牌唯一标识 (JWT jti 声明)',
    user_id VARCHAR(64) NOT NULL COMMENT '令牌所属账号，供审计追溯',
    tenant_id VARCHAR(64) NOT NULL COMMENT '令牌所属租户',
    reason VARCHAR(32) NOT NULL DEFAULT 'logout' COMMENT 'logout / admin_revoke / compromised',
    revoked_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '吊销时刻',
    expires_at TIMESTAMP NOT NULL COMMENT '原令牌到期时刻；过后本行可安全清理'
);

-- 账号会话截止点表（见 migrations/006）
--
-- 与上表的分工：上表吊销"某一枚已知令牌"，本表下线"某个账号的全部会话"。
-- 管理员并不知道对方持有哪些 jti，因此强制下线只能按账号做。
CREATE TABLE IF NOT EXISTS user_session_cutoff (
    user_id VARCHAR(64) NOT NULL PRIMARY KEY COMMENT '被下线的账号',
    tenant_id VARCHAR(64) NOT NULL COMMENT '账号所属租户',
    not_before BIGINT NOT NULL COMMENT '会话起点（ses）早于此 epoch 秒的令牌一律拒绝',
    reason VARCHAR(32) NOT NULL DEFAULT 'admin_revoke' COMMENT 'admin_revoke / compromised',
    operator_id VARCHAR(64) NULL COMMENT '执行下线的管理员账号',
    revoked_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '下线时刻',
    expires_at TIMESTAMP NOT NULL COMMENT '截止点 + 会话上限；过后本行可安全清理'
);

-- 摄像头表
CREATE TABLE IF NOT EXISTS camera (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    status VARCHAR(20) DEFAULT 'online' COMMENT 'online/offline',
    location VARCHAR(100),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 环境趋势表
CREATE TABLE IF NOT EXISTS environment_trend (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    time VARCHAR(20) NOT NULL COMMENT '采样点 (如 08:00)',
    area VARCHAR(50) COMMENT '区域',
    temperature DECIMAL(10, 2) COMMENT '环境温度',
    humidity DECIMAL(10, 2) COMMENT '环境湿度'
);

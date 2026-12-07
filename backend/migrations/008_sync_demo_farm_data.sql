-- ============================================
-- 数据库迁移脚本: 同步生产库演示牧场核心口径（幂等，兼容 H2 MySQL 模式与 MySQL 8.0）
-- 版本: 008
-- 日期: 2026-12-07
-- 说明: 绝不修改 sys_user 表（保留线上账号与口令），仅同步 camera、environment_trend、
--       pig、alert 与过期简报记录，使线上页面与全栈统一口径保持一致。
-- ============================================

-- 1. 监控摄像头统一为 3 路在线保育舍通道（3/3 在线）
DELETE FROM camera WHERE id = 4;
INSERT INTO camera (id, name, status, location) VALUES (1, '保育舍 · 全景通道 #01', 'online', '测温保育舍 · 东侧全景') ON DUPLICATE KEY UPDATE name=VALUES(name), status=VALUES(status), location=VALUES(location);
INSERT INTO camera (id, name, status, location) VALUES (2, '保育舍 · AI 追踪主路 #02', 'online', '测温保育舍 · 中央栏位') ON DUPLICATE KEY UPDATE name=VALUES(name), status=VALUES(status), location=VALUES(location);
INSERT INTO camera (id, name, status, location) VALUES (3, '保育舍 · 近景巡检 #03', 'online', '测温保育舍 · 西侧近景') ON DUPLICATE KEY UPDATE name=VALUES(name), status=VALUES(status), location=VALUES(location);

-- 2. 舍内微环境趋势统一为 6 采样点（00:00~20:00），温度 22.8~24.6 °C
DELETE FROM environment_trend WHERE id <= 12;
INSERT INTO environment_trend (id, time, area, temperature, humidity) VALUES (1, '00:00', '一号舍', 22.8, 62.5) ON DUPLICATE KEY UPDATE time=VALUES(time), area=VALUES(area), temperature=VALUES(temperature), humidity=VALUES(humidity);
INSERT INTO environment_trend (id, time, area, temperature, humidity) VALUES (2, '04:00', '一号舍', 22.9, 63.4) ON DUPLICATE KEY UPDATE time=VALUES(time), area=VALUES(area), temperature=VALUES(temperature), humidity=VALUES(humidity);
INSERT INTO environment_trend (id, time, area, temperature, humidity) VALUES (3, '08:00', '一号舍', 23.5, 61.2) ON DUPLICATE KEY UPDATE time=VALUES(time), area=VALUES(area), temperature=VALUES(temperature), humidity=VALUES(humidity);
INSERT INTO environment_trend (id, time, area, temperature, humidity) VALUES (4, '12:00', '一号舍', 24.4, 58.6) ON DUPLICATE KEY UPDATE time=VALUES(time), area=VALUES(area), temperature=VALUES(temperature), humidity=VALUES(humidity);
INSERT INTO environment_trend (id, time, area, temperature, humidity) VALUES (5, '16:00', '一号舍', 24.6, 57.8) ON DUPLICATE KEY UPDATE time=VALUES(time), area=VALUES(area), temperature=VALUES(temperature), humidity=VALUES(humidity);
INSERT INTO environment_trend (id, time, area, temperature, humidity) VALUES (6, '20:00', '一号舍', 23.8, 60.4) ON DUPLICATE KEY UPDATE time=VALUES(time), area=VALUES(area), temperature=VALUES(temperature), humidity=VALUES(humidity);
INSERT INTO environment_trend (id, time, area, temperature, humidity) VALUES (7, '00:00', '二号舍', 23.0, 61.8) ON DUPLICATE KEY UPDATE time=VALUES(time), area=VALUES(area), temperature=VALUES(temperature), humidity=VALUES(humidity);
INSERT INTO environment_trend (id, time, area, temperature, humidity) VALUES (8, '04:00', '二号舍', 23.1, 64.0) ON DUPLICATE KEY UPDATE time=VALUES(time), area=VALUES(area), temperature=VALUES(temperature), humidity=VALUES(humidity);
INSERT INTO environment_trend (id, time, area, temperature, humidity) VALUES (9, '08:00', '二号舍', 23.7, 60.5) ON DUPLICATE KEY UPDATE time=VALUES(time), area=VALUES(area), temperature=VALUES(temperature), humidity=VALUES(humidity);
INSERT INTO environment_trend (id, time, area, temperature, humidity) VALUES (10, '12:00', '二号舍', 24.3, 56.9) ON DUPLICATE KEY UPDATE time=VALUES(time), area=VALUES(area), temperature=VALUES(temperature), humidity=VALUES(humidity);
INSERT INTO environment_trend (id, time, area, temperature, humidity) VALUES (11, '16:00', '二号舍', 24.5, 56.0) ON DUPLICATE KEY UPDATE time=VALUES(time), area=VALUES(area), temperature=VALUES(temperature), humidity=VALUES(humidity);
INSERT INTO environment_trend (id, time, area, temperature, humidity) VALUES (12, '20:00', '二号舍', 23.9, 59.2) ON DUPLICATE KEY UPDATE time=VALUES(time), area=VALUES(area), temperature=VALUES(temperature), humidity=VALUES(humidity);

-- 3. 猪只主档统一为纯种「两头乌」且耳均体温精准收敛至 38.8 °C，租户与 admin 账号对齐
INSERT INTO pig (id, user_id, score, issue, body_temp, activity_level, breed, area, current_weight_kg, current_month)
VALUES ('PIG-001', COALESCE((SELECT tenant_id FROM sys_user WHERE username = 'admin' LIMIT 1), 'demo_user_001'), 95, '体温过高', 40.5, 60, '两头乌', '一号舍-A区', 47.5, 5)
ON DUPLICATE KEY UPDATE user_id=VALUES(user_id), score=VALUES(score), issue=VALUES(issue), body_temp=VALUES(body_temp), activity_level=VALUES(activity_level), breed=VALUES(breed), area=VALUES(area), current_weight_kg=VALUES(current_weight_kg), current_month=VALUES(current_month);

INSERT INTO pig (id, user_id, score, issue, body_temp, activity_level, breed, area, current_weight_kg, current_month)
VALUES ('PIG-002', COALESCE((SELECT tenant_id FROM sys_user WHERE username = 'admin' LIMIT 1), 'demo_user_001'), 10, NULL, 38.5, 90, '两头乌', '二号舍-B区', 74.0, 8)
ON DUPLICATE KEY UPDATE user_id=VALUES(user_id), score=VALUES(score), issue=VALUES(issue), body_temp=VALUES(body_temp), activity_level=VALUES(activity_level), breed=VALUES(breed), area=VALUES(area), current_weight_kg=VALUES(current_weight_kg), current_month=VALUES(current_month);

INSERT INTO pig (id, user_id, score, issue, body_temp, activity_level, breed, area, current_weight_kg, current_month)
VALUES ('PIG-003', COALESCE((SELECT tenant_id FROM sys_user WHERE username = 'admin' LIMIT 1), 'demo_user_001'), 80, '跛行', 38.6, 40, '两头乌', '一号舍-B区', 29.1, 3)
ON DUPLICATE KEY UPDATE user_id=VALUES(user_id), score=VALUES(score), issue=VALUES(issue), body_temp=VALUES(body_temp), activity_level=VALUES(activity_level), breed=VALUES(breed), area=VALUES(area), current_weight_kg=VALUES(current_weight_kg), current_month=VALUES(current_month);

INSERT INTO pig (id, user_id, score, issue, body_temp, activity_level, breed, area, current_weight_kg, current_month)
VALUES ('PIG-004', COALESCE((SELECT tenant_id FROM sys_user WHERE username = 'admin' LIMIT 1), 'demo_user_001'), 12, NULL, 38.4, 88, '两头乌', '保育舍-A区', 20.5, 2)
ON DUPLICATE KEY UPDATE user_id=VALUES(user_id), score=VALUES(score), issue=VALUES(issue), body_temp=VALUES(body_temp), activity_level=VALUES(activity_level), breed=VALUES(breed), area=VALUES(area), current_weight_kg=VALUES(current_weight_kg), current_month=VALUES(current_month);

INSERT INTO pig (id, user_id, score, issue, body_temp, activity_level, breed, area, current_weight_kg, current_month)
VALUES ('PIG-005', COALESCE((SELECT tenant_id FROM sys_user WHERE username = 'admin' LIMIT 1), 'demo_user_001'), 15, NULL, 38.5, 86, '两头乌', '一号舍-A区', 56.8, 6)
ON DUPLICATE KEY UPDATE user_id=VALUES(user_id), score=VALUES(score), issue=VALUES(issue), body_temp=VALUES(body_temp), activity_level=VALUES(activity_level), breed=VALUES(breed), area=VALUES(area), current_weight_kg=VALUES(current_weight_kg), current_month=VALUES(current_month);

INSERT INTO pig (id, user_id, score, issue, body_temp, activity_level, breed, area, current_weight_kg, current_month)
VALUES ('PIG-006', COALESCE((SELECT tenant_id FROM sys_user WHERE username = 'admin' LIMIT 1), 'demo_user_001'), 11, NULL, 38.6, 91, '两头乌', '二号舍-A区', 38.4, 4)
ON DUPLICATE KEY UPDATE user_id=VALUES(user_id), score=VALUES(score), issue=VALUES(issue), body_temp=VALUES(body_temp), activity_level=VALUES(activity_level), breed=VALUES(breed), area=VALUES(area), current_weight_kg=VALUES(current_weight_kg), current_month=VALUES(current_month);

INSERT INTO pig (id, user_id, score, issue, body_temp, activity_level, breed, area, current_weight_kg, current_month)
VALUES ('PIG-007', COALESCE((SELECT tenant_id FROM sys_user WHERE username = 'admin' LIMIT 1), 'demo_user_001'), 14, NULL, 38.7, 84, '两头乌', '保育舍-B区', 21.8, 2)
ON DUPLICATE KEY UPDATE user_id=VALUES(user_id), score=VALUES(score), issue=VALUES(issue), body_temp=VALUES(body_temp), activity_level=VALUES(activity_level), breed=VALUES(breed), area=VALUES(area), current_weight_kg=VALUES(current_weight_kg), current_month=VALUES(current_month);

INSERT INTO pig (id, user_id, score, issue, body_temp, activity_level, breed, area, current_weight_kg, current_month)
VALUES ('PIG-008', COALESCE((SELECT tenant_id FROM sys_user WHERE username = 'admin' LIMIT 1), 'demo_user_001'), 8, NULL, 38.6, 92, '两头乌', '二号舍-B区', 65.2, 7)
ON DUPLICATE KEY UPDATE user_id=VALUES(user_id), score=VALUES(score), issue=VALUES(issue), body_temp=VALUES(body_temp), activity_level=VALUES(activity_level), breed=VALUES(breed), area=VALUES(area), current_weight_kg=VALUES(current_weight_kg), current_month=VALUES(current_month);

-- 4. 告警时间戳更新至 2026-12-07 并统一区域口径
INSERT INTO alert (id, tenant_id, pig_id, area, type, risk, timestamp, message)
VALUES (1, COALESCE((SELECT tenant_id FROM sys_user WHERE username = 'admin' LIMIT 1), 'demo_user_001'), 'PIG-001', '一号舍', '发热', 'High', '2026-12-07 09:42:00', NULL)
ON DUPLICATE KEY UPDATE tenant_id=VALUES(tenant_id), pig_id=VALUES(pig_id), area=VALUES(area), type=VALUES(type), risk=VALUES(risk), timestamp=VALUES(timestamp), message=VALUES(message);

INSERT INTO alert (id, tenant_id, pig_id, area, type, risk, timestamp, message)
VALUES (2, COALESCE((SELECT tenant_id FROM sys_user WHERE username = 'admin' LIMIT 1), 'demo_user_001'), 'PIG-003', '一号舍', '受伤', 'Medium', '2026-12-07 10:15:00', NULL)
ON DUPLICATE KEY UPDATE tenant_id=VALUES(tenant_id), pig_id=VALUES(pig_id), area=VALUES(area), type=VALUES(type), risk=VALUES(risk), timestamp=VALUES(timestamp), message=VALUES(message);

-- 5. 清理含旧版统计口径的历史简报
DELETE FROM daily_briefings WHERE content LIKE '%1,580%' OR content LIKE '%38.6%';

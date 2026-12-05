INSERT INTO camera (id, name, status, location) VALUES (1, '猪舍A - 北区', 'online', '猪舍A') ON DUPLICATE KEY UPDATE name=VALUES(name), status=VALUES(status), location=VALUES(location);
INSERT INTO camera (id, name, status, location) VALUES (2, '猪舍B - 南区', 'online', '猪舍B') ON DUPLICATE KEY UPDATE name=VALUES(name), status=VALUES(status), location=VALUES(location);
INSERT INTO camera (id, name, status, location) VALUES (3, '育肥区 - 01', 'online', '育肥舍') ON DUPLICATE KEY UPDATE name=VALUES(name), status=VALUES(status), location=VALUES(location);
INSERT INTO camera (id, name, status, location) VALUES (4, '监控廊道', 'offline', '办公区') ON DUPLICATE KEY UPDATE name=VALUES(name), status=VALUES(status), location=VALUES(location);

INSERT INTO environment_trend (id, time, area, temperature, humidity) VALUES (1, '0:00', '猪舍A', 37.5, 55.2) ON DUPLICATE KEY UPDATE time=VALUES(time), area=VALUES(area), temperature=VALUES(temperature), humidity=VALUES(humidity);
INSERT INTO environment_trend (id, time, area, temperature, humidity) VALUES (2, '4:00', '猪舍A', 36.8, 60.1) ON DUPLICATE KEY UPDATE time=VALUES(time), area=VALUES(area), temperature=VALUES(temperature), humidity=VALUES(humidity);
INSERT INTO environment_trend (id, time, area, temperature, humidity) VALUES (3, '8:00', '猪舍A', 38.2, 50.5) ON DUPLICATE KEY UPDATE time=VALUES(time), area=VALUES(area), temperature=VALUES(temperature), humidity=VALUES(humidity);
INSERT INTO environment_trend (id, time, area, temperature, humidity) VALUES (4, '0:00', '猪舍B', 36.5, 53.2) ON DUPLICATE KEY UPDATE time=VALUES(time), area=VALUES(area), temperature=VALUES(temperature), humidity=VALUES(humidity);
INSERT INTO environment_trend (id, time, area, temperature, humidity) VALUES (5, '4:00', '猪舍B', 35.8, 58.1) ON DUPLICATE KEY UPDATE time=VALUES(time), area=VALUES(area), temperature=VALUES(temperature), humidity=VALUES(humidity);
INSERT INTO environment_trend (id, time, area, temperature, humidity) VALUES (6, '8:00', '猪舍B', 37.2, 48.5) ON DUPLICATE KEY UPDATE time=VALUES(time), area=VALUES(area), temperature=VALUES(temperature), humidity=VALUES(humidity);

-- ⚠️ user_id 必须与 sys_user.tenant_id 一致（下方两个种子账号均为 demo_user_001）。
--    不一致时登录本身会成功，但所有按租户过滤的猪只查询都返回空——
--    表现为"能登录、看不到数据"，排查起来远比一个明确的报错费时。
--    体重与月龄给出符合两头乌生长常识的值（约 9.2kg/月），避免生长曲线
--    拿到自相矛盾的输入。
INSERT INTO pig (id, user_id, score, issue, body_temp, activity_level, breed, area, current_weight_kg, current_month) VALUES ('PIG-001', 'demo_user_001', 95, '体温过高', 40.5, 60, '两头乌', '猪舍A-A区', 47.5, 5) ON DUPLICATE KEY UPDATE user_id=VALUES(user_id), score=VALUES(score), issue=VALUES(issue), body_temp=VALUES(body_temp), activity_level=VALUES(activity_level), area=VALUES(area), current_weight_kg=VALUES(current_weight_kg), current_month=VALUES(current_month);
INSERT INTO pig (id, user_id, score, issue, body_temp, activity_level, breed, area, current_weight_kg, current_month) VALUES ('PIG-002', 'demo_user_001', 10, NULL, 38.5, 90, '杜洛克', '猪舍B-B区', 74.0, 8) ON DUPLICATE KEY UPDATE user_id=VALUES(user_id), score=VALUES(score), issue=VALUES(issue), body_temp=VALUES(body_temp), activity_level=VALUES(activity_level), area=VALUES(area), current_weight_kg=VALUES(current_weight_kg), current_month=VALUES(current_month);
INSERT INTO pig (id, user_id, score, issue, body_temp, activity_level, breed, area, current_weight_kg, current_month) VALUES ('PIG-003', 'demo_user_001', 80, '跛行', 38.6, 40, '长白', '猪舍A-B区', 29.1, 3) ON DUPLICATE KEY UPDATE user_id=VALUES(user_id), score=VALUES(score), issue=VALUES(issue), body_temp=VALUES(body_temp), activity_level=VALUES(activity_level), area=VALUES(area), current_weight_kg=VALUES(current_weight_kg), current_month=VALUES(current_month);
-- 另一租户的猪只：用于验证租户过滤真的生效。若某个查询漏了 user_id 条件，
-- 它会连同这一行一起返回，测试即可发现。
INSERT INTO pig (id, user_id, score, issue, body_temp, activity_level, breed, area, current_weight_kg, current_month) VALUES ('PIG-900', 'tenant_other_farm', 99, '跨租户哨兵，不应出现在 demo_user_001 的结果里', 41.0, 10, '两头乌', '他人猪舍', 55.0, 6) ON DUPLICATE KEY UPDATE user_id=VALUES(user_id), score=VALUES(score), issue=VALUES(issue), body_temp=VALUES(body_temp), activity_level=VALUES(activity_level), area=VALUES(area), current_weight_kg=VALUES(current_weight_kg), current_month=VALUES(current_month);

INSERT INTO alert (id, tenant_id, pig_id, area, type, risk, timestamp) VALUES (1, 'demo_user_001', 'PIG-001', '猪舍A', '发热', 'High', '2023-10-27 10:00:00') ON DUPLICATE KEY UPDATE tenant_id=VALUES(tenant_id), pig_id=VALUES(pig_id), area=VALUES(area), type=VALUES(type), risk=VALUES(risk), timestamp=VALUES(timestamp);
INSERT INTO alert (id, tenant_id, pig_id, area, type, risk, timestamp) VALUES (2, 'demo_user_001', 'PIG-003', '猪舍A', '受伤', 'Medium', '2023-10-27 11:30:00') ON DUPLICATE KEY UPDATE tenant_id=VALUES(tenant_id), pig_id=VALUES(pig_id), area=VALUES(area), type=VALUES(type), risk=VALUES(risk), timestamp=VALUES(timestamp);
-- 另一租户的哨兵告警：验证 GET /alerts、GET /dashboard/stats 与删除接口的租户隔离。
INSERT INTO alert (id, tenant_id, pig_id, area, type, risk, timestamp, message) VALUES (900, 'tenant_other_farm', 'PIG-900', '他人猪舍', '跨租户告警哨兵', 'Critical', '2023-10-27 12:00:00', '跨租户哨兵告警，不应出现在 demo_user_001 的结果里') ON DUPLICATE KEY UPDATE tenant_id=VALUES(tenant_id), pig_id=VALUES(pig_id), area=VALUES(area), type=VALUES(type), risk=VALUES(risk), timestamp=VALUES(timestamp), message=VALUES(message);

-- ⚠️ 演示/测试种子账号（仅本地开发使用）
--    明文口令（勿泄露到日志或文档）：
--      admin: 7q5!XEn4M9O*mHwpbol#NfDR
--      user:  p)^c64@.t-eM%/y=l51Y-]4V
--    仅用于 H2 测试库 (application-test.yml 的 sql.init.mode=always)。
--    dev/prod Profile 不加载本文件；生产库中若存在沿用该口令的账号，一律视为已泄露。
-- 角色刻意分为 ADMIN 与 FARMER 两档，使 RBAC 规则在测试中真正被走到，
-- 而不是所有账号都是管理员、于是任何越权都测不出来。
INSERT INTO sys_user (username, password, nickname, status, role, tenant_id) VALUES ('admin', '$2a$10$xWLN3cLoEWdXgjzSdAqFLOpbl0hCOgjfFm2obp8bW0oFzDCDZ75K.', '管理员', '0', 'ADMIN', 'demo_user_001') ON DUPLICATE KEY UPDATE password=VALUES(password), nickname=VALUES(nickname), status=VALUES(status), role=VALUES(role), tenant_id=VALUES(tenant_id);
INSERT INTO sys_user (username, password, nickname, status, role, tenant_id) VALUES ('user', '$2a$10$AvZan5jzQLOP7DNqf.Y.7eu1pbpOXFfmkWKFCe05xUoD5Kt.T7gS6', '普通用户', '0', 'FARMER', 'demo_user_001') ON DUPLICATE KEY UPDATE password=VALUES(password), nickname=VALUES(nickname), status=VALUES(status), role=VALUES(role), tenant_id=VALUES(tenant_id);

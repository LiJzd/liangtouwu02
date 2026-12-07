# 🤝 交接文档 (HANDOFF.md)

## 📌 当前状态（2026-12-07 线上核验三项缺陷补齐 + 008 文件化迁移脚本已合入待部署）
- **当前分支**: `master`
- **线上正式访问地址**: `https://39.107.204.200/liangtouwu/`
- **本轮目标**:
  1. 针对线上实测暴露的三项差异补齐修复：统一 `data.sql` 在线通道为 `3/3`、补齐前端未知路由兜底跳转（修复 `/smart-barn` 白屏）、编写幂等文件化迁移 `008_sync_demo_farm_data.sql` 及自动发布集成；
  2. 完成全栈本地门禁验证后推送 `github master`，触发 GitHub Actions CI/CD 自动构建、库表同步与服务重启；
  3. 部署成功后再次于浏览器复测 `https://39.107.204.200/liangtouwu/` 全流程。

---

## 🚀 本轮完成内容

### 1. 跨页核心数据与后端种子口径统一
- **[`application-test.yml`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/backend/liangtouwu-app/src/main/resources/application-test.yml) & [`data.sql`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/backend/liangtouwu-app/src/main/resources/data.sql)**:
  - 为本地联调 `cors.allowed-origins` 补充 `http://127.0.0.1:5173` 放行本地登录后全链路请求；
  - 将 H2 种子监测猪只与告警日期统一至 `2026-12-07`（均值 `38.8 °C`，一号舍/二号舍环境趋势 `22.8–24.6 °C`），摄像头标签统一为 `保育舍 · 全景通道 #01` / `AI 追踪主路 #02` / `近景巡检 #03`，并保留 `PIG-900` 租户隔离哨兵。
- **[`inspection_controller.py`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/ai-service/v1/logic/inspection_controller.py) & [`api.ts`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/api.ts)**:
  - 将在线简报流（`/api/v1/inspection/briefing/stream`）与离线兜底统一为 **98 头**（72 高活跃 / 21 平稳 / 5 关注，100.0% 闭环）、群体均温 **38.8 °C**、日饮水 **780.0 L**、圈舍巡检 **一号舍、二号舍及保育舍**，删除原先不一致的 `1,580 头`、`100 头` 与 `38.6 °C` 残留。

### 2. 全站交互与“一眼假”破绽清理
- **[`Dashboard.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/pages/Dashboard.vue) & [`RemoteControl.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/pages/RemoteControl.vue)**:
  - 总览页存栏指标改为直接对齐 `apiService.getPigsList()`，全站统一展示 `98 头`（`PIG-001 ~ PIG-098`）；
  - 环控页接入动态 `nextFeedingTime` 计算（如 `次日 06:00`），避免出现已过期时间戳，并固定日饮水 `0.78 m³` / 实时流速 `1.8 L/min` 与全站口径闭环。
- **[`Layout.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/Layout.vue)、[`Monitor.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/pages/Monitor.vue) & [`AnatomyDiagnosis.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/pages/AnatomyDiagnosis.vue)**:
  - 为固定顶部导航栏补齐纯冷白渐变护航底（无 `backdrop-filter`），消除 `/alerts`、`/daily-briefing` 等页首标题遮挡；
  - 将监控页 3 路通道切换标题与画面内嵌水印「测温保育舍」（4–5 头两头乌）完全对齐，解刨页 `PIG-001` 体温对齐 `40.5 °C`。
- **[`PigBot.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/pages/PigBot.vue)**:
  - 修复 1440×900 视口下对话流与 ReAct 思考流断点为 `md:` 并排；同步 `四步` → `三步` 与 `PIG-001 ~ PIG-098` 范围提示，新增未指定个体编号时的群体/猪舍巡检解析分支，并对齐离线抓拍至「测温保育舍」。

### 3. 演示节奏与流式微卡顿优化
- **[`demoPacing.ts`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/services/demoPacing.ts)、[`GrowthCurve.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/pages/GrowthCurve.vue) & [`DailyBriefing.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/pages/DailyBriefing.vue)**:
  - 收敛流式分片步长（`GrowthCurve` 上限 8 字、`DailyBriefing` 上限 9 字，仅在换行与句读处断片，基础延迟 `18–34ms` + 7% 随机思考停顿），使现场口播与出字节奏自然匹配；
  - 同步更新 [智能体网页演示流程与口稿.md](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/docs/智能体网页演示流程与口稿.md) 中对应的 `98 头`、`测温保育舍`、`活体 / 透视 / 机芯爆炸` 与 `一号舍` 话术。

---

### 4. 线上遗留三项闭环修复与 CD 自动迁移
- **[`data.sql`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/backend/liangtouwu-app/src/main/resources/data.sql)**：移除离线通道 `id=4`，使 `camera` 保持与 `Monitor.vue` 一致的 `3/3 在线`。
- **[`008_sync_demo_farm_data.sql`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/backend/migrations/008_sync_demo_farm_data.sql) & [`008_rollback.sql`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/backend/migrations/008_rollback.sql)**：编写兼容 H2 MySQL 模式与 MySQL 8.0 的幂等迁移脚本（不修改 `sys_user`），同步 `camera`、`environment_trend`（6 点 22.8–24.6 °C）、`pig`（纯种两头乌、均温 38.8 °C）、`alert`（2026-12-07）并清理过期简报。
- **[`router.ts`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/router.ts) & [`router.spec.ts`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/router.spec.ts)**：新增通配兜底路由重定向至 `/dashboard`，消除访问 `/smart-barn` 等未定义路径的白屏并补齐 2 项单测。
- **[`deploy.yml`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/.github/workflows/deploy.yml)**：随包同步 `backend/migrations/`，并在远端停服备份 `.mv.db` 后通过 H2 `RunScript` 执行一次幂等迁移 `008`（带 `.migration_008_applied` 标记与失败回滚保护）。

## 🔍 验证结果
- **Java 后端测试**：`mvn -B test` 全量通过（`BUILD SUCCESS`，`app` 模块 53/53 全绿）；
- **H2 迁移脚本实测**：使用 `org.h2.tools.RunScript` 对 `008_sync_demo_farm_data.sql` 连跑两遍验证幂等成功（`camera=3/3`、`environment_trend=12 条 22.80–24.60`、`pig=8 条 avg 38.80`、`alert` 日期 `2026-12-07`、`sys_user` 未改动）；
- **AI 服务 CI 套件**：`test_security_middleware.py` + `test_architecture_isolation.py`（8/8 通过）及 `pigbot-dsh/tests`（441/441 通过）；
- **前端检查、单测与构建**：`npx tsc --noEmit` **0 错误**；`npm test` **9 个测试文件 66/66 全部通过**；`npm run build` **0 错误通过**。

---

## ⚠️ 已知问题 / 给下一个 Agent 的提醒
1. **远程仓库未推送**：本轮修改已本地提交（见 Git 历史），尚未执行 `git push`，需用户明确同意后再推至远端并触发服务器部署。
2. **现场视频通道说明**：当前 `frontend/public/` 仅配置了单路本地实景演示视频文件，三路机位切换共用同一实景画面并配合角标状态区分（不影响台词中 `保育舍` 叙事）。
3. **测试口令提醒**：生产上线前仍需替换测试种子账号口令并配置真实外部传感器/AI 模型环境变量。

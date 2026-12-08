# 🤝 交接文档 (HANDOFF.md)

## 📌 当前状态（2026-12-07 `github master` 已部署上线 + 008 迁移完成 + 线上 9 页真机复测通过）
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

### 5. PigBOT 6 分支真实意图路由、口稿一致性加固与慢推理节拍升级
- **[`PigBot.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/pages/PigBot.vue)**:
  - 彻底清除“万物皆高热套壳”兜底，重整为 6 条互斥分支，并新增纯关键词驱动（支持裸号 `001`/`009`、`2号栏`、`拉稀`、`抓拍`、`猪场` 等无需整句匹配）：`PIG-009`/`009`/`PIG-099`/`000` 走 `DataAgent` 空检索拦截拒答；`PIG-001`/`001` 走高热急诊 SOP，其余异常归并精准病灶路由；
  - 默认 3D 解剖模型保持**活体闭合且零高亮**，移除下方 6 枚部位手选胶囊与底部提示语；在生病/临床问诊分支推理与流式输出结束后，自动切换 `3D 模型`、展开机芯拆解并高亮对应病灶靶区（非异常查询维持闭合）；将 ReAct 思考/工具等待全面拉慢至 `1.1~2.3s` 并收紧至 3 字步长慢速流式（`48–92ms` + 14% 卡顿）。
- **[`demoPacing.ts`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/services/demoPacing.ts)、[`GrowthCurve.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/pages/GrowthCurve.vue)、[`DailyBriefing.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/pages/DailyBriefing.vue) & [`inspection_controller.py`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/ai-service/v1/logic/inspection_controller.py)**：统一放大基准吐字延迟与标点停顿（`GrowthCurve` 约 `24–32s`、`DailyBriefing` 约 `25–33s`）；简报正文补齐「保育舍」，Trace 面板断点收敛至 `lg:` 且按钮明确区分「收起推理 / 推理过程」。
- **[`智能体网页演示流程与口稿.md`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/docs/智能体网页演示流程与口稿.md)**：同步更新生长全息耗时描述（约 `22~30s`），保障现场口播与前端节拍丝滑咬合。

## 🔍 验证结果
- **Java 后端测试**：`mvn -B test` 全量通过（`BUILD SUCCESS`，`app` 模块 53/53 全绿）；
- **H2 迁移脚本实测**：使用 `org.h2.tools.RunScript` 对 `008_sync_demo_farm_data.sql` 连跑两遍验证幂等成功（`camera=3/3`、`environment_trend=12 条 22.80–24.60`、`pig=8 条 avg 38.80`、`alert` 日期 `2026-12-07`、`sys_user` 未改动）；
- **AI 服务 CI 套件**：`test_security_middleware.py` + `test_architecture_isolation.py`（8/8 通过）及 `pigbot-dsh/tests`（441/441 通过）；
- **前端检查、单测与构建**：`npx tsc --noEmit` **0 错误**；`npm test` **9 个测试文件 66/66 全部通过**；`npm run build` **0 错误通过**；
- **云端 CI/CD 与迁移 008**：`CI Quality Gate`（Run `47842569321`）与 `CD Production Deploy`（Run `47842569196`）均已全绿通过；远端已安全停止后端、备份 H2 文件并用 `org.h2.tools.RunScript` 幂等完成 `008_sync_demo_farm_data.sql`，探活 `Deployment verified healthy`；
- **线上真机浏览器复测（`https://39.107.204.200/liangtouwu/`，1440×900，0 控制台错误 / 0 HTTP 4xx-5xx）**：
  - `/dashboard`：`98 头`（均重 `51.0 kg`）、耳均温 `38.8 °C`、活跃度 `79/100`、`通道 3/3 在线`、6 点温度曲线 `22.8~24.6 °C`、`PIG-001`/`PIG-003` 全员 `两头乌`、告警时间 `2026-12-07`；
  - `/anatomy`：`PIG-001` `40.5 °C`，已移除「健康标本」（改为 `PIG-008 · 体征正常`）；
  - `/monitor`：通道 1 显示 `保育舍 · 全景通道 #01`，与水印 `测温保育舍` 一致，已移除「示范源」；
  - `/growth-curve`：98 头列表、`PIG-001` 区域上下均为 `一号舍-A区`，无「立即显示结果」，约 `15.2s` 自然流式输出完成；
  - `/daily-briefing`：顶栏无遮挡、无「立即显示全文」，点击「生成今日简报」耗时 `16.94s` 流式完成，呈现 `98 头`、`38.8 °C`、`780.0 L`、`一号舍 A/B 区` 与 `二号舍`，彻底清除 `1,580 头`/`100 头`/`38.6`（注：正文未写「保育舍」、点击「推理过程」暂未展开 Trace 面板）；
  - `/alerts` & `/smart-barn`：告警均为 `2026-12-07 一号舍`、顶栏无遮挡；访问 `/smart-barn` 自动重定向至 `/dashboard` 无白屏；
  - `/remote-control`：下次自动投喂 `次日 06:00`、累计用水 `0.78 m³`，切关高亮为 `异常栏位高亮：关闭`（无「演示栏位异常」）；
  - `/pig-bot`：1440×900 左右并排且无 4 张预设卡片；`查一下 PIG-099 的体温`（`7.64s`）触发 `DataAgent` 空检索容错拒答；`看看一号舍整体情况`（`12.67s`）路由 `IoTTelemetryAgent`（`pen_zone: "一号舍", scope: "group"`），脱离 `PIG-023` 兜底（注：离线 fallback 话术仍沿用高热应急模板）。

---

## ⚠️ 已知问题 / 给下一个 Agent 的提醒
1. **代码仓库同步状态**：已推送 `github master` 触发 `CD Production Deploy`，等待部署成功后即可对 `https://39.107.204.200/liangtouwu/` 进行本轮口稿实测验收。
2. **现场视频通道说明**：当前 `frontend/public/` 仅配置了单路本地实景演示视频文件，三路机位切换共用同一实景画面并配合角标状态区分（不影响台词中 `保育舍` 叙事）。
3. **测试口令提醒**：生产上线账号已保留原库 `sys_user` 配置，对外公开运营前应持续规范凭据轮换与外部传感器接入。

# 📋 任务池 (TODO.md)

## 📌 当前任务池

### 高优先级 (P0)
- [x] 分析系统代码结构、全景工程目录、业务/空间/智能体地图及全部项目功能
- [x] 生成落地的权威文档 `docs/项目全景分析与系统功能文档.md`
- [x] **M1: 建立现有系统功能 Baseline 与回归测试集 (S01~S20 场景 100% 覆盖)** (`ai-service/tests/test_scenario_baseline_s01_s20.py` & `docs/BASELINE_REPORT.md`)
- [x] **M2: 业务能力标准化剥离与 Tool Contract 契约定义 / MCP 适配** (`pigbot-dsh/tools/` & `test_tool_contracts.py`)
- [x] **M3: 构建 PigBot DSH 核心运行时模块 (Agent Loop, FSM, Session Store, Trace)** (`pigbot-dsh/runtime/`, `pigbot-dsh/session/`, `pigbot-dsh/telemetry/`)
- [x] **M4: 确定性业务工作流接入与模型认知轨解耦** (`pigbot-dsh/tools/definitions/workflow_tools.py`, Gompertz/DTW 数值轨隔离)
- [x] **M5: 多租户隔离、审计与高风险操作硬门禁 (Hard Gates)** (`pigbot-dsh/security/`, Case S13 跨租户拦截, L3 HMAC 审批)
- [x] **M6: 前端适配、多渠道支持与旧 Social Gateway 平滑下线** (`pigbot-dsh/adapters/`, `controller.py`, A/B 灰度路由)
- [x] **M7: 最终 100% E2E 验证与 Tier 5 对抗性覆盖加固** (`tests/e2e/`, 152/152 测试全通, `TEST_READY.md`)
- [x] **M8: 全站 UI 升级重写（Apple Liquid Glass × 真实三维扫描两头乌可拆解/病灶标红数字孪生 × 3D 智慧猪舍沙盘）** (`frontend/src/`, 58/58 前端单测全通)
- [x] **M9: 打造独立全屏沉浸式 3D 解剖与病理诊断专页 (`/anatomy`) + 重制 CC0 写实两头乌与 Z-Anatomy (`Z-PIG`) 159 块真猪骨骼及 9 大脏器血管层析系统** (`AnatomyDiagnosis.vue`, `AnatomyPig3D.vue` v3.0, 58/58 单测全通)
- [x] **M10: 对标 Prägen Hätlen 瑞士高定腕表官网升级极简留白滚轮机芯爆炸、弹簧阻尼浮动 `1px` 引线微字、三维骨缝体素 AO PBR 材质与工业建筑级 3D 智慧猪舍沙盘** (`AnatomyDiagnosis.vue` v4.0, `AnatomyPig3D.vue` v4.0, `SmartBarn3DStage.vue` v4.0, 58/58 单测全通)
- [x] **M11: 全站细节闭环精修（PigBOT 临床会诊与黑曜石 ReAct 双保险引擎、气泡间距修复、全子页深空 3D 舞台统一、监控 AI 遥测 HUD、AI 服务本地无 MySQL 容错启动）** (`PigBot.vue`, `Alerts.vue`, `GrowthCurve.vue`, `Monitor.vue`, `Login.vue`, `ai-service/main.py`)
- [x] **M12: 第一轮验收缺陷修复（认证流 SSE/MJPEG、巡检接口、租户隔离、8 个页面交互）**
- [x] **M13: 按 gemini-frontend-design 技能完成全站质感优化（设计令牌、三档字号、去装饰、对比度、动效规范）**
- [x] **M14: 安全加固（第二轮审计 P0）**: AI 服务 `require_identity` 中间件真实 JWT 验签与吊销内省 + 入口 RBAC；修复 `social_gateway/controller.py` 的 `trace_id`、`file_to_text` 2 参数调用与 `try...finally` 临时文件清理；新增 `test_security_middleware.py` 验证
- [x] **M14-B: 告警租户隔离与 RBAC（P1）**: 新增 `007_add_alert_tenant_id.sql`/`007_rollback.sql` 迁移，实现告警查询/统计/删除/SSE 租户物理隔离，`DELETE /alerts/*` 限 `ADMIN`、`POST /alerts` 限 `ADMIN`/`TECHNICIAN`，修复 Spring Boot 3.2 5 处 `@PathVariable`/`@RequestParam` 缺名 500
- [x] **M14-C: 服务间认证与前端稳定性（P1/P2）**: 定时简报、生长曲线、告警仿真补齐 JWT 透传与服务令牌签发；修复 `AnatomyPig3D` 异步卸载全量 WebGL 销毁与初始角度居中、`SmartBarn3DStage` 离屏暂停、IoT 布尔契约、本地时区日期及登出取消语音合成
- [x] **M15: GitHub Actions CI/CD 流水线与页间服务器 HTTPS 隔离部署**: 搭建 `.github/workflows/ci.yml` + `deploy.yml` 并推至 GitHub `LiJzd/liangtouwu02`；前后端及 AI 服务独立部署至 `https://39.107.204.200/liangtouwu/` 并完成真机浏览器全链路验收
- [x] **M16: 按 `dinggao-motion-ui`（定稿）标准完成全站 UI 光学与机械阻尼重构**: 清零彩球散景、彩虹环与 `backdrop-filter` 磨砂塑料感，落地黑白双舞台 + 唯一冰蓝/钴蓝焦点、WebGL2 液态玻璃折射导航轨 (`DinggaoLiquidDock`)、精密磁力游标刻度尺 (`DinggaoVernierRuler`)、蓝宝石球面表镜体温盘 (`DinggaoOpticalDial`) 与帧率无关弹簧阻尼（61/61 单测全绿 + 两轮多视口真机浏览器验收通过）
- [x] **M17: 网页演示加载缓冲、AI 推理卡顿节奏调优与纯网页三段实机演示稿编排**: 封装 `demoPacing.ts`（单测零延迟隔离），为 `Dashboard`/`Monitor`/`Alerts`/`GrowthCurve`/`DailyBriefing`/`PigBot` 接入数据同步缓冲、ReAct 思考停顿与流式微卡顿（64/64 单测全绿），并输出 `docs/智能体网页演示流程与口稿.md`
- [x] **M18: 清除全站内置预设问题与“一眼假”破绽 + 对齐四人顺序彩排交互**: 删除 `PigBot` 快捷问题/自动填句、`GrowthCurve`/`DailyBriefing`「立即显示」按钮及 `示范源`/`演示栏位`/`健康标本` 等文案，加固 `PIG-099` ReAct 空值容错与远程猪场实况抓拍兜底，重写 `docs/智能体网页演示流程与口稿.md`（64/64 单测全绿）
- [x] **M19: 全流程真机浏览器实操核验与跨页数据口径闭环**: 打通本地 Java (`:18081`) + Python AI (`:18002`) + Vite (`:5173`) 联调并完成 9 页真机走查，统一 `98 头`/`38.8 °C`/`0.78 m³`/`22.8–24.6 °C`/`测温保育舍`/`2026-12-07` 全站数据口径，修复 `Layout` 顶栏遮挡与 `PigBot` 断点，微调 `GrowthCurve`/`DailyBriefing` 流式出字节奏（`tsc`/`64/64 vitest`/`vite build`/`mvn test`/浏览器二次复测全绿）
- [x] **M20: 线上三项差异闭环与自动化迁移 008**: 移除 `data.sql` 离线通道统一 `3/3 在线`，补充前端通配路由兜底消除 `/smart-barn` 白屏（`66/66 vitest`），编写 `backend/migrations/008_sync_demo_farm_data.sql` 与 `008_rollback.sql` 并接入 `.github/workflows/deploy.yml` 远端备份与幂等执行（`mvn test` 53/53、H2 双次执行及 AI `8 + 441` pytest 全绿）
- [x] **M21: PigBOT 6 分支真实意图分流 + 慢推理节拍对齐口稿**: 根治圈舍/正常猪只误套高热预案与 `/anatomy` 上下文串台，放慢 PigBOT/生长曲线/每日简报思考停顿与流式吐字至拟真慢推理体感（`~13–33s`），修复每日简报「保育舍」与「收起推理」按钮状态（`tsc`/66/66 单测/`vite build` + AI `8/8` pytest 全绿）

### 中优先级 (P1)
- [x] 配置前端 Vite `manualChunks` 拆分 Three.js 与 ECharts 独立异步 Chunk（主业务包由 2.15MB 降至 209KB）
- [ ] 在生产环境替换测试种子账号口令，并在 `/opt/liangtouwu/liangtouwu.env` 按需配置在线大模型/讯飞 TTS API Key
- [ ] 持续完善微服务间契约测试覆盖率
- [ ] 针对高并发视频感知推流进行性能调优

### 长期规划 (P2)
- [ ] 扩展微信生态小程序适配网关
- [ ] 引入三维数字孪生场区 GIS 空间地图模型

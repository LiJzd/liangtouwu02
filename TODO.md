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
- [ ] **安全加固（第二轮审计 P0）**: AI 服务 `require_identity` 中间件真实验签；修复 `social_gateway/controller.py` 的 `trace_id` 先用后赋与 `file_to_text` 参数；临时文件清理
  - 验收：伪造 Bearer 访问 `/api/v1/iot/device/control` 返回 401；语音问诊可正常转写
- [ ] **告警租户隔离与 RBAC（P1）**: `alert` 表加 `tenant_id`（迁移脚本留档）、SSE 按租户分发、`DELETE /alerts/{id}` 与 `POST /alerts` 限管理员
- [ ] **服务间认证（P1）**: 定时简报、生长曲线、告警仿真调用 AI 服务时携带服务账号 JWT
- [ ] **前端（P2）**: AnatomyPig3D 加载期间卸载的 WebGL 资源释放；3D 入场动画起始偏左

### 中优先级 (P1)
- [x] 配置前端 Vite `manualChunks` 拆分 Three.js 与 ECharts 独立异步 Chunk（主业务包由 2.15MB 降至 209KB）
- [ ] 持续完善微服务间契约测试覆盖率
- [ ] 针对高并发视频感知推流进行性能调优

### 长期规划 (P2)
- [ ] 扩展微信生态小程序适配网关
- [ ] 引入三维数字孪生场区 GIS 空间地图模型

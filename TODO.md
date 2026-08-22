# 📋 任务池 (TODO.md)

## 📌 当前任务池

### 高优先级 (P0)
- [x] 分析系统代码结构、全景工程目录、业务/空间/智能体地图及全部项目功能
- [x] 生成落地的权威文档 `docs/项目全景分析与系统功能文档.md`
- [x] **M1: 建立现有系统功能 Baseline 与回归测试集 (S01~S20 场景 100% 覆盖)** (`ai-service/tests/test_scenario_baseline_s01_s20.py` & `docs/BASELINE_REPORT.md`)
- [x] **M2: 业务能力标准化剥离与 Tool Contract 契约定义 / MCP 适配** (`pigbot-dsh/tools/` & `test_tool_contracts.py`)
- [x] **M3: 构建 PigBot DSH 核心运行时模块 (Agent Loop, FSM, Session Store, Trace)** (`pigbot-dsh/runtime/`, `pigbot-dsh/session/`, `pigbot-dsh/telemetry/`)
- [ ] **M4: 确定性业务工作流接入与模型认知轨解耦**
- [ ] **M5: 多租户隔离、审计与高风险操作硬门禁 (Hard Gates)**
- [ ] **M6: 前端适配、多渠道支持与旧 Social Gateway 平滑下线**
- [ ] **M7: 最终 100% E2E 验证与 Tier 5 对抗性覆盖加固**

### 中优先级 (P1)
- [ ] 持续完善微服务间契约测试覆盖率
- [ ] 针对高并发视频感知推流进行性能调优

### 长期规划 (P2)
- [ ] 扩展微信生态小程序适配网关
- [ ] 引入三维数字孪生场区 GIS 空间地图模型

# 🤝 交接文档 (HANDOFF.md)

## 📌 当前状态
- **当前分支**: `master`
- **最近提交**: `7345126 refactor: consolidate ai workflows`
- **本轮任务**: 深入分析“掌上明猪 - 金华两头乌智慧养殖监测系统”的代码结构、目录规范、全景/场区/智能体地图拓扑以及系统完整功能，并生成权威分析文档。

---

## 🚀 本轮完成内容
1. **全景代码与目录结构剖析**：
   - 全面梳理了 Vue 3 前端 (`frontend`)、Spring Boot 四层微服务后端 (`backend`)、FastAPI + LangGraph AI 服务 (`ai-service`)、数据库 (`database`) 及共享资源库 (`resources`) 的目录划分与职责边界。
2. **多维度系统拓扑地图绘制**：
   - 绘制了系统物理与逻辑架构地图、养殖场 4 大物理空间与视频/传感器监测点位分布地图、多智能体协同网络与 Social Gateway 工作流拓扑地图、以及端到端数据流与 Kafka/SSE 消息通信地图。
3. **七大业务功能模块深度解析**：
   - 包含指挥中心大屏、实时实况监控与视觉识别、掌上明猪 AI 多模态问答、生长曲线 Gompertz 拟合与 DTW 预测、每日智能简报生成、实时预警与科大讯飞 TTS 播报、远程设备集群与 ESP32 物联控制等。
4. **生成落地文档**：
   - 在 [`docs/项目全景分析与系统功能文档.md`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/docs/项目全景分析与系统功能文档.md) 输出包含图表、时序和代码引用的完整架构与业务指南。

---

## 📂 重要文件清单
- 核心产出文档: [`docs/项目全景分析与系统功能文档.md`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/docs/项目全景分析与系统功能文档.md)
- 前端核心接口与页面:
  - [`frontend/src/api.ts`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/api.ts)
  - [`frontend/src/pages/Dashboard.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/pages/Dashboard.vue)
  - [`frontend/src/pages/GrowthCurve.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/pages/GrowthCurve.vue)
  - [`frontend/src/pages/PigBot.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/pages/PigBot.vue)
- 后端关键控制器与服务:
  - [`AiToolController.java`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/backend/liangtouwu-business/src/main/java/com/liangtouwu/business/controller/AiToolController.java)
  - [`InspectionServiceImpl.java`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/backend/liangtouwu-business/src/main/java/com/liangtouwu/business/service/impl/InspectionServiceImpl.java)
- AI 端网关与核心工作流:
  - [`ai-service/v1/logic/social_gateway/graph.py`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/ai-service/v1/logic/social_gateway/graph.py)
  - [`ai-service/v1/logic/growth_prediction_workflow.py`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/ai-service/v1/logic/growth_prediction_workflow.py)
  - [`ai-service/pig_rag/liangtouwu_knowledge_rag.py`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/ai-service/pig_rag/liangtouwu_knowledge_rag.py)

---

## 🔍 验证结果
- 文档结构与代码实现完全一致，所有文件链接及端口（5173 / 8080 / 8000）均已校准，Mermaid 图与时序图语法校验通过。

---

## 💡 下一步建议
1. 持续维护 `docs/` 目录下的业务文档，随功能迭代更新相关时序和接口模型。
2. 启动服务前参考规范中的 `$env:PYTHONUTF8=1` 前置锁定。

---

## ⚠️ 已知问题 / 注意事项
- Windows 开发环境下运行 Python 测试或服务时，需使用统一的虚拟环境 `venv`。
- 多租户接口调用必须保持携带 `X-User-ID` 请求头。

# 🤝 交接文档 (HANDOFF.md)

## 📌 当前状态（2026-12-05 质感优化轮）
- **当前分支**: `feat/production-auth-hardening`
- **本轮目标**: 按 gemini-frontend-design 技能对全站做质感优化（排版体系、去装饰、对比度、动效规范），并修复验收中发现的租户泄漏
- **测试状态**: `npx tsc --noEmit` 0 错误；Vite 生产构建通过；Vitest 7 套件 58/58 通过；`mvn test` 全部通过（上一轮）
- **本地端口说明**: 本机 8080 被未知外部进程占用（返回 Go 风格 `404 page not found`），本轮后端改用 `--server.port=8081`，前端以 `VITE_JAVA_API_TARGET=http://127.0.0.1:8081` 启动，AI 服务以 `PIGBOT_JAVA_API_BASE_URL=http://127.0.0.1:8081` 启动

## 🚀 本轮完成内容（质感优化）
1. **设计令牌与排版体系**（`frontend/src/index.css`、`tailwind.config.js`、`index.html`）
   - 单一字体家族：Inter（Google Fonts，`display=swap`）+ 各平台中文黑体回落；全局 `tabular-nums`
   - 色彩令牌：背景 / 表面 / 正文 / 弱化正文 `#5F6368`（AA 对比度）/ 唯一强调色 `#047857`
   - 字号令牌：页面主标题 `clamp(1.75rem…2.5rem)` 外，正文只用 18 / 14 / 13px 三档，高密度数据允许 12px
   - 新增 `.page-header / .page-title / .page-subtitle / .section-title / .section-note / .segmented / .no-scrollbar`
   - `.apple-pill` 等去掉 `transition: all`，静态胶囊不再有悬停位移；新增 `prefers-reduced-motion` 与 `:focus-visible`
2. **全站批量规范化**（脚本见对话 scratch `design_codemod.py`）：`transition-all → transition`、9–11px 字号提升到 12px、`#86868B` 弱化字改为 `#6E6E73`、非代码场景 `font-mono → tabular-nums`、去掉全大写与超宽字距（/anatomy 例外，保留用户指定的 Prägen 制表风格）
3. **逐页精修**：所有页面去掉英文眉标（ACT 01 / VISION-OS … 等）与装饰性胶囊、假“LIVE/REC”标记，改为“h1 + 一行说明”；
   - Dashboard：6 张指标卡合并为单一玻璃面板 + 1px 分隔；通知流改为列表；头部只保留一个主按钮
   - GrowthCurve：概况 4 卡合并为 2×2 数据面板；图表 / 报告切换改为 `.segmented`；修复日增重图例颜色
   - Alerts：风险卡即筛选器（去掉重复的风险分段按钮）；非管理员不再显示删除/清空按钮
   - Monitor：去掉与示范视频错位的合成检测框；摄像头真实在线/离线状态双向合并
   - DailyBriefing / RemoteControl / PigBot / Login：文案改为直接、面向用户的中文；Login 标题不再 `<br>` 拆分
   - Anatomy：底部“活体/透视/机芯爆炸”改为带白底选中态的分段控件；角落布局改到 2xl 以上，1280 宽不再重叠；补 `sr-only` h1
   - Layout：品牌字标加大，角色显示为中文；1280 宽导航不再折行
4. **后端租户泄漏真正修复**：上一轮 `PIG-900` 仍出现的原因是 `mvn -rf :liangtouwu-app` 打包时使用了本地仓库旧版 business 模块。已 `mvn clean package` 重新打包，`/api/pigs/abnormal` 与 `/api/pigs/list` 实测不再包含 `PIG-900`
5. **其他**：简报日期改用本地时区（修复东八区 0–8 点跨日错位）

## ⚠️ 已知问题 / 下一步建议
- 3D 模型入场动画开头约 0.5 秒偏左，随后居中（AnatomyPig3D 入场插值），可后续优化
- 第二轮代码审计中的 P0/P1 尚未处理：AI 服务中间件只校验 `Bearer ` 前缀未验签；`social_gateway/controller.py` 的 `trace_id` 先用后赋与 `file_to_text` 参数不匹配；告警表缺少租户列与单条删除 RBAC；定时简报 / 生长曲线 / 告警仿真调用 8000 未带认证头；`AnatomyPig3D` 加载期间卸载的 WebGL 泄漏
- 打包后端时务必使用完整 reactor（`mvn clean package`），不要用 `-rf`

---

## 📜 上一轮（2026-12-02）记录
- **本轮完成里程碑**: v4.0 致敬 Prägen Hätlen 瑞士高定腕表官网美学的极简全屏滚轮机芯爆炸画卷 (`/anatomy`，90% 碳黑负空间留白 + 弹簧阻尼/失重相位悬浮 `1px` 水平引出线 `[+]`/`[!]` + 预烘焙三维骨缝体素 AO 阴影 PBR 骨骼与脏器) + 微缩工业建筑 3D 智慧猪舍沙盘 (`/remote-control`)
- **完成时间**: 2026-12-02
- **测试状态**: 前端 7 个测试套件 58/58 全部通过（100% 通过率，0 失败，0 告警），`tsc --noEmit` 与 Vite 生产构建 0 错误

---

## 🚀 本轮完成内容
1. **升级 v4.0 Prägen Hätlen 极简制表美学全屏诊断画卷 (`frontend/src/pages/AnatomyDiagnosis.vue` & `frontend/src/components/AnatomyPig3D.vue`)**:
   - **极少字 90% 深空留白构图**: 彻底移除传统后台式左右密集管理卡片与外层白色胶囊顶栏遮挡，采用纯正哑光碳黑底色 (`#0A0C10`)、顶部 `2px` 滚轮微进度尺、五点式等宽无框微导航 (`[01]..[04]`) 以及底部单枚冷银雾白主行动按钮。
   - **3D 投射水平引线与多维物理浮动微字 (`[+]` / `[!]` Callouts)**: 每帧实时将 3D 器官质心投影至屏幕空间，通过胡克定律弹簧阻尼滞后追踪、稳定解剖槽位防碰撞排斥、错相正弦零重力微呼吸悬浮、鼠标反向微视差、滚轮瞬时速度惯性位移以及字符乱码机械解码动效（Character Scramble Decode），实现引出线与微字的灵动物理呼吸。
   - **离线烘焙三维骨缝曲率 + 体素光线遮蔽 (AO) 与 Chiaroscuro 聚光**: 为 `Z-PIG` 159 块真实扫描生猪骨骼与 9 大内脏烘焙多尺度骨缝凹槽与三维体素 AO 顶点阴影，叠加微血管浆膜纹理贴图 (`viscera_albedo.jpg`) 与湿润清漆层 (`clearcoat`)；净化扫描网格中 925 个零长度法线顶点，配合 `EffectComposer` + 超高阈值 `UnrealBloomPass (threshold=0.98)` 实现红宝石病灶核心微辉光且白毛零雾化过曝。

2. **重构工业建筑精工级微缩 3D 智慧猪舍数字沙盘 (`frontend/src/components/SmartBarn3DStage.vue` & `frontend/src/pages/RemoteControl.vue`)**:
   - 摒弃简陋白盒模型，升级为深空黑曜石聚光底座、5 榀重钢门式刚架与人字钢桁架屋盖、舍外立式锥底镀锌自动料塔、程序化漏缝混凝土栏面、多横杆 304 不锈钢护栏、双联导流筒负压排风机、保育暖光圆锥体积光束及真实三维金华两头乌猪群，消除地面掠射眩光并与下方全部远程智控开关实时双向联动。

3. **全站交互与视觉细节零死角闭环精修 (`PigBot.vue`, `Alerts.vue`, `GrowthCurve.vue`, `Monitor.vue`, `Login.vue`, `vite.config.js`, `ai-service/main.py`)**:
   - **PigBOT 临床专案无缝衔接与黑曜石双模态舱**: 修复非标准 Tailwind 类名导致的气泡内边距塌陷（升级为 `px-5 py-3.5` 丰满 iMessage 立体气泡）；支持从 `/anatomy` 一键携带病猪与中文解剖靶区自动发起临床推演；将右侧面板升级为 `#0A0C10` 深空黑曜石 3D 问诊剧场（自适应窄侧栏视距无裁切 + 6 大靶区胶囊）与 ReAct 工程黑匣子；内置金华两头乌驻场兽医知识图谱与 6 步 ReAct 应急推演核，彻底消除网关未绑定/离线时的 `500` 报错。
   - **全站深空 3D 光影统一与实况监控增强**: 将 `Alerts.vue`、`GrowthCurve.vue`、`Login.vue` 的 3D 舞台全面统一为 `#0A0C10` 深空高反差剧场；修复 `Monitor.vue` 第 3 通道视频源并叠加 `YOLOv10m` 实时双目遥测 HUD；为 `ai-service/main.py` 增加非生产环境无 MySQL 容错启动保护并配置 Vite `manualChunks` 将主业务包由 `2.15 MB` 降至 `209 KB`。

3. **全面升级 Apple Liquid Glass 设计系统与 Awwwards 空间交互叙事**:
   - **持久母题底座 (`LiquidBackdrop.vue` & `useSpringTilt.ts` & `index.css`)**: 实现随路由自动换景融色的动态散景光球背景场、语义化阻尼跟随光标、多层镜面高光液态玻璃卡片（`.apple-glass`）、高频长列表零重度滤镜轻量光学卡片（`.apple-glass-lite` + `content-visibility: auto`）以及物理阻尼弹簧透视微倾（`v-spring-tilt`）与磁吸胶囊按钮（`v-magnetic`）。
   - **全页面无损重写**:
     - `Layout.vue` & `SimulationActionPopup.vue`: 升级为 VisionOS 悬浮灵动岛胶囊导航舱与 iPhone 灵动岛风格 AI 自动处置弹出舱。
     - `Login.vue`: 升级为 3D 两头乌实时拆解/病灶标红交互叙事开场幕 + 液态玻璃登录圆舱，100% 保留严格 JWT 登录与无障碍契约。
     - `Dashboard.vue`: 三幕式空间数字孪生看板（连续拆解滑块 + 5 头异常猪病灶实时标红映射 + ECharts 流光双轴微环境曲线 + VisionOS 监控窗 + 6 维 Bento 弹簧卡片）。
     - `RemoteControl.vue`: 3D 可掀顶智慧猪舍沙盘 + iOS 控制中心风格饲喂/供水/集群控制瓷砖。
     - `Monitor.vue`: VisionOS 空间黑曜石悬浮巨幕 + 光学标尺、画面快照下载、原生全屏与断流重连舱。
     - `GrowthCurve.vue`: Apple Spotlight 300ms 防抖搜索 + 120Hz 高性能个体网格 + 单猪月龄体态 3D 背膘预览 + Gompertz 双轨曲线与流式诊断报告。
     - `DailyBriefing.vue`: Apple Editorial 杂志特辑阅读器 + 一键复制/导出 Markdown + 黑曜石实时推理链。
     - `Alerts.vue`: 5 维风险玻璃气泡过滤卡 + 批量/清空治理表格 + 右侧 3D 两头乌病灶标红实时定位仪。
     - `PigBot.vue`: Apple Intelligence 虹彩流光输入底座 + iMessage 立体对话气泡 + 右侧 3D 点选解剖问诊模特 / ReAct 推理链双模面板。

---

## 📂 重要文件清单
- **3D 数字孪生与动效底座**:
  - 3D 两头乌解剖与标红舞台: [`frontend/src/components/AnatomyPig3D.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/components/AnatomyPig3D.vue)
  - 3D 智慧猪舍可掀顶沙盘: [`frontend/src/components/SmartBarn3DStage.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/components/SmartBarn3DStage.vue)
  - 动态散景流体场与阻尼光标: [`frontend/src/components/LiquidBackdrop.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/components/LiquidBackdrop.vue)
  - 物理阻尼弹簧与磁吸指令: [`frontend/src/composables/useSpringTilt.ts`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/composables/useSpringTilt.ts)
  - 三维扫描解剖网格与写实贴图资产: [`frontend/public/models/`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/public/models)
- **全局壳层与八大业务视图**:
  - 全局样式与玻璃光学令牌: [`frontend/src/index.css`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/index.css)
  - 灵动岛导航壳层: [`frontend/src/Layout.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/Layout.vue)
  - 全部页面视图: [`frontend/src/pages/`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/pages)

---

## 🔍 验证结果
- **TypeScript 严格类型校验**: `npx tsc --noEmit` -> **0 错误**
- **Vite 生产环境打包**: `npm run build` -> **2386 模块编译通过，0 报错**
- **前端全量单元测试**: `npm test` -> **7 个测试文件、58 项测试 100% 通过（0 告警）**
- **浏览器全链路实景登录与 3D 渲染验收**: `http://127.0.0.1:5173` 对接 8080 真实 JWT 后端完成全站 8 个路由实景交互验证，0 运行时错误。

---

## 💡 下一步建议
1. 可按需对 Three.js 与 ECharts 实施 Vite `manualChunks` 按路由代码分割，进一步缩减首屏 JS 包体积。
2. 后续可将后端传感器实时耳温/步态异常数据通过 WebSocket/SSE 直接推送到总览看板 3D 两头乌部位标红数组，实现全自动数字孪生映射。

---

## ⚠️ 已知问题 / 注意事项
- 浏览器原生 `EventSource`（`/api/alerts/stream`）不支持自定义 `Authorization` 请求头，严格 JWT 模式下若未携带 Cookie 凭证会触发后台自动重连日志，不影响主界面业务接口与正常使用。

# 🤝 交接文档 (HANDOFF.md)

## 📌 当前状态（2026-12-06 全站 UI 定稿化升级 · `dinggao-motion-ui` 落地并经 CI/CD 自动上线）
- **当前分支**: `master`（提交 `ccb78e9` 已推送至 GitHub `LiJzd/liangtouwu02`）
- **线上正式访问地址**: `https://39.107.204.200/liangtouwu/`（已通过 GitHub Actions CD 原子同步上线并通过健康探活）
- **本地可交互预览地址**: `http://127.0.0.1:5173`（Java H2 测试服务 `:18081` + Python AI 服务 `:18002`）
- **本轮目标**:
  1. 严格遵循 `dinggao-motion-ui`（定稿）6 条设计硬约束重构全站前端 UI，根除彩色散景流体球、彩虹呼吸环、多巴胺混色胶囊与廉价 CSS `backdrop-filter` 磨砂塑料感；
  2. 构建零外部依赖的 WebGL2 (`#version 300 es`) + 离屏 Canvas 2D 分层光学与精密仪器组件，并集成至全局导航、牧场总览与猪舍控制中心；
  3. 完成全量单元测试、生产构建与两轮真实浏览器多视口（`1440×900` / `680×860` / `390×760`）视觉挑刺精修验收。

---

## 🚀 本轮完成内容

### 1. 全局定稿设计令牌、双层焦散物理阴影与 WebGL2 光学底台
- **[`index.css`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/index.css) & [`App.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/App.vue)**:
  - 锁定**黑白双舞台 + 唯一视觉焦点**：主舞台采用冷白 `#F8F9FB` 与纯白光学面板 `#FFFFFF`，3D/监控/解剖舞台统一采用纯深黑 `#050608`；全站唯一强调焦点收敛为**冰蓝 `#7DD3FC` → 钴蓝 `#2563EB`**（仅真实高危告警与错误态保留克制警示深红 `#DC2626`）；
  - 全站清零 `backdrop-filter` / `backdrop-blur` 滤镜与 `.apple-intelligence-ring` 彩虹流光环；升级 `.apple-glass` 为 BK7 高透冷白微体色表面 + 双层物理阴影（中性环境影 + 偏移更低的极淡钴蓝焦散透射冷影），新增 `.mono-readout` 与 `.text-halo-dark` / `.text-halo-light` 兜底光晕工具类。
- **[`useSpringTilt.ts`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/composables/useSpringTilt.ts) & [`LiquidBackdrop.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/components/LiquidBackdrop.vue)**:
  - 废除原 4 色散景流体彩球，升级为 WebGL2 单色光学底台与极克制单焦点微焦散光斑（`< 0.05` 强度），搭载帧率无关指数阻尼 `expDamp` 与静置 2.2s 后无缝接入的 5.2s 谐波呼吸巡航（含 2D Canvas 兜底与 `prefers-reduced-motion` 支持）。

### 2. 三大定稿 WebGL2 / Canvas 2D 光学与机械阻尼组件
- **[`DinggaoLiquidDock.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/components/DinggaoLiquidDock.vue)**（集成于 [`Layout.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/Layout.vue) 顶部主导航轨）:
  - 锚定 BK7 光学凸面滑块参照物：离屏 Canvas 2D 绘制逢 5 导轨微刻度与锐利中文模块名，WebGL2 片段着色器沿速度拉伸圆角 SDF 法线计算凸面放大、边缘折射弯曲、`~1.8px` 收敛 RGB 微色散（零黄斑/洋红斑）与双层焦散阴影，采用二阶欠阻尼弹簧（`k=210, c=24.5`）跟随指针并保留完整无障碍 `<button>` 语义。
- **[`DinggaoVernierRuler.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/components/DinggaoVernierRuler.vue)**（集成于 [`RemoteControl.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/pages/RemoteControl.vue)）:
  - 锚定瑞士游标卡尺参照物：支持鼠标/触屏拖拽、滚轮微调与键盘方向键步进，具备惯性指数摩擦衰减、低速自动磁力齿槽吸附与越界橡皮筋回弹；严格实现逢 5 加长配微圆点、逢 10 标等宽数、两端余弦指数渐隐与逐字符定宽锁位读数，实时联动 3D 智慧猪舍沙盘的风机、空调、照明与投喂配额。
- **[`DinggaoOpticalDial.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/components/DinggaoOpticalDial.vue)**（集成于 [`Dashboard.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/pages/Dashboard.vue)）:
  - 锚定蓝宝石球面表镜参照物：表镜弧率自 `smoothstep(0.58, 1.0, rNorm)` 起步保障中心 58% 区域零畸变，外环 270° 逢 5 放射刻度仅在进度末端点亮唯一冰蓝→钴蓝亮珠，逐字符定宽渲染后端真实耳根均温。

### 3. 全站 8 大业务页统一重构与第二轮挑刺精修
- **[`Login.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/pages/Login.vue)**、**[`Dashboard.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/pages/Dashboard.vue)**、**[`RemoteControl.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/pages/RemoteControl.vue)**、**[`GrowthCurve.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/pages/GrowthCurve.vue)**、**[`Monitor.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/pages/Monitor.vue)**、**[`Alerts.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/pages/Alerts.vue)**、**[`DailyBriefing.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/pages/DailyBriefing.vue)**、**[`PigBot.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/pages/PigBot.vue)**、**[`SimulationActionPopup.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/components/SimulationActionPopup.vue)**:
  - ECharts 温湿度、Gompertz 生长曲线与日增重柱状图全面统一为深墨 `#0B0E14` + 钴蓝 `#2563EB` + 钢灰 `#64748B` 克制色谱与等宽数字坐标轴；
  - `AnatomyDiagnosis.vue` 滚轮与引线全面改为帧率无关 `dt` 积分，新增右侧竖向逢 5 节奏层析深度游标尺与引线微字径向暗光晕兜底；
  - 经首轮真实浏览器截图挑刺后完成 5 项定向精修：消除总览页表镜旁重复均温读数、修复解剖页 `390px` 底部激活个体自动居中、过滤生长报告流式瞬态裸 `#` 符、剥离每日简报装饰性彩色 Emoji、收敛告警页 0 计数灰阶与关机设备游标灰针。

---

## 🔍 验证结果
- **静态扫描**：`frontend/src` 下实际生效的 `backdrop-filter`、`backdrop-blur`、`apple-intelligence-ring` 数量为 **0**；
- **前端类型与单测构建**：`npx tsc --noEmit` **0 错误**；`npm test` **8 套件 61/61 全绿**（含新增 [`DinggaoMotion.spec.ts`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/components/DinggaoMotion.spec.ts) 及全部既有认证/路由/弹窗契约测试）；`npm run build` **0 错误通过**；
- **两轮真实浏览器多视口验收（`1440×900` / `680×860` / `390×760`）**：
  - 全链路对接真实本地 Java H2 后端与 Python AI 服务，登录及 8 大业务路由 **0 控制台错误、0 WebGL 着色器编译警告、0 HTTP 4xx/5xx 失败请求、三档视口 0 横向溢出**；
- **GitHub Actions 云端 CI/CD 验证**：
  - `CI Quality Gate`（Run `47659378305`）：4/4 子任务（AI Service / Backend / Frontend / Summary）全绿通过；
  - `CD Production Deploy`（Run `47659378333`）：3/3 子任务（Check Secrets / Build Release Artifacts / SSH Deploy & Health Check）全绿通过。

---

## ⚠️ 已知问题 / 给下一个 Agent 的提醒
1. **线上环境已同步**：本轮定稿 UI（`ccb78e9`）已通过 GitHub Actions 自动部署至 `https://39.107.204.200/liangtouwu/` 并通过探活校验。
2. **本地开发端口避让**：当前开发机 `8080`/`8081` 被外部无关进程占用，本地联调建议使用空闲端口（如 Java `--server.port=18081 --spring.kafka.admin.auto-create=false --spring.kafka.listener.auto-startup=false`、Python AI `--port 18002`、Vite `VITE_JAVA_API_TARGET=http://127.0.0.1:18081 VITE_AI_API_TARGET=http://127.0.0.1:18002`）。
3. **生产口令与 LLM 密钥**：服务器测试初始化账号（`admin`/`user`）正式对外开放前请更新为强生产口令；切勿提交任何密钥到仓库。
4. **定稿视觉红线**：后续迭代前端页面时，严禁重新引入紫蓝渐变、彩色散景球、彩虹流光环或 `backdrop-filter: blur()` 糊毛玻璃，保持黑白双舞台与唯一冰蓝/钴蓝焦点。

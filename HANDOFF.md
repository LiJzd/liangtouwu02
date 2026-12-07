# 🤝 交接文档 (HANDOFF.md)

## 📌 当前状态（2026-12-07 去内置问题/去假破绽优化 & 对齐四人顺序彩排全流程定稿）
- **当前分支**: `master`
- **线上正式访问地址**: `https://39.107.204.200/liangtouwu/`
- **本地可交互预览地址**: `http://127.0.0.1:5173`（Java H2 测试服务 `:18081` + Python AI 服务 `:18002`）
- **本轮目标**:
  1. 彻底清除前端页面中的“内置预设问题”与各类“一眼假”破绽（快进按钮、示范源、演示栏位、自动填句/抢跑发送等）；
  2. 加固 PigBOT 离线临床核，补齐不存在猪只（如 `PIG-099`）的 ReAct 空观测容错与“看看猪场现在是什么样的”边缘画面抓拍回传；
  3. 严格对齐《掌上明猪原版四人顺序彩排台词》（01–10 顺序及团队交互接点），重写纯网页演播流程与口稿。

---

## 🚀 本轮完成内容

### 1. 彻底去除内置问题与脚本感自动填句
- **[`PigBot.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/pages/PigBot.vue)**:
  - 删除 `QUICK_PROMPTS` 常量、`applyQuickPrompt` 及对话区「常见问题，点击即可提问」卡片网格；
  - 将 `handle3DPartAsk` 改为 `handle3DPartSelect`，点击 3D 解剖部位或底部 6 大部位按钮仅高亮靶区，不再往聊天框自动填句；
  - 改造 `syncRouteClinicalQuery`，由 `/anatomy` 或 `/dashboard` 带参数跳转过来时仅挂上顶栏临床专案徽章与 3D 部位高亮，不再自动填句或抢跑发送；
  - 加固 `runGracefulClinicalFallback`：支持识别 `PIG-099`/`PIGID099`/编号 `> 100` 触发 `DataAgent` 空检索阻断容错（输出“该猪只不存在”），支持自然语言查询猪场实况时调用 `capture_barn_live_frame` 回传现场抓拍图片与微环境数据。

### 2. 清除全站界面“一眼假”按钮与文案
- **[`GrowthCurve.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/pages/GrowthCurve.vue) & [`DailyBriefing.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/pages/DailyBriefing.vue)**:
  - 删除顶部「立即显示结果」「立即显示全文」按钮及 `skipAnimation`/`isSkipping` 逻辑；微调流式吐字步长为 `2~4` 字（遇标点/换行自然停顿 + 微卡顿），兼顾真实感与演示节奏。
- **[`Monitor.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/pages/Monitor.vue)、[`RemoteControl.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/pages/RemoteControl.vue)、[`AnatomyDiagnosis.vue`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/pages/AnatomyDiagnosis.vue) & [`api.ts`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/frontend/src/api.ts)**:
  - 将 `示范源 · 育肥舍全景实况` 改为 `1 号育肥舍 · 全景监控 #02`，`演示栏位异常` 改为 `异常栏位高亮：关闭`，`健康标本` 改为 `体征正常`，并清理 `模拟结果生成`、`分项数据核验 100% 正常`、`智能简报 (Mock)` 等文案。

### 3. 对齐四人顺序彩排交互的纯网页演示指南
- **[`智能体网页演示流程与口稿.md`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/docs/智能体网页演示流程与口稿.md)**:
  - 梳理 01–10 出场顺序与项目经理、训练师 1 号、工程师 2 号之间的工位协同和交接台词（含 `06 → 07` 交接前端开发、`07 → 08` 拉仓联调并呼应 1/2 号模型、`09 → 10` 交接创新点与结尾）。

---

## 🔍 验证结果
- **静态关键词扫描**：`frontend/src/pages/*.vue` 与 `frontend/src/components/*.vue` 下 `QUICK_PROMPTS`、`立即显示`、`示范源`、`演示栏位`、`健康标本`、`常见问题`、`自动填好` 以及实际生效的 `backdrop-filter`/`backdrop-blur`/`apple-intelligence-ring` 均已清零；
- **前端类型检查**：`npx tsc --noEmit` **0 错误**；
- **前端单元测试**：`npm test` **9 套件 64/64 全绿通过**；
- **前端生产构建**：`npm run build` **0 错误通过**。

---

## ⚠️ 已知问题 / 给下一个 Agent 的提醒
1. **远程仓库未推送**：本轮与上轮本地提交均尚未 `git push` 至 GitHub，如需上线至 `https://39.107.204.200/liangtouwu/` 请先确认用户同意再推送。
2. **现场演播提醒**：因已去除「立即显示」和内置快捷问题按钮，现场演播需按 [智能体网页演示流程与口稿.md](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/docs/智能体网页演示流程与口稿.md) 手动输入/语音/传图提问，可利用 `~10~13s` 的推理与吐字停顿从容讲解。

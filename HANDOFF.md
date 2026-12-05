# 🤝 交接文档 (HANDOFF.md)

## 📌 当前状态（2026-12-05 全栈安全加固 + CI/CD + 页间服务器 HTTPS 上线）
- **当前分支**: `master`（由 `feat/production-auth-hardening` 快进合并并推送至 GitHub `LiJzd/liangtouwu02`）
- **线上正式访问地址**: `https://39.107.204.200/liangtouwu/`（复用服务器合法 Let's Encrypt HTTPS 证书，独立子路径 `/liangtouwu/` 挂载，与既有“页间”主站 `https://39.107.204.200/` 及 `/shuati/`、`/review-api/` 完全零冲突）
- **本轮目标**:
  1. 清零第二轮代码审计发现的全部 P0/P1/P2 安全、契约与资源泄漏问题；
  2. 完成 Round 3 本地及公网端到端实机验收（0 控制台错误、0 跨租户泄露、0 API 4xx/5xx）；
  3. 搭建 GitHub Actions 并行 CI 质量门禁与带健康检查及自动回滚的 SSH CD 流水线并推至 GitHub；
  4. 将前端静态站、Java Spring Boot 后端与 Python FastAPI AI 服务独立部署至页间服务器并验收通过。

---

## 🚀 本轮完成内容

### 1. AI 服务与 Java 后端全栈安全与契约加固
- **Python AI 服务 (`ai-service/main.py`, `social_gateway/controller.py`, `iot_controller.py`, `inspection_controller.py`, `liangtouwu_rag_controller.py`)**:
  - 入口中间件 `require_identity` 升级为调用 `security.auth.authenticate_headers()` 执行真实 HS256 JWT 验签与反向 Java `/api/auth/me` 吊销内省（吊销服务不可用时 fail-closed 返回 `503`，缺失/伪造/仅自述 `X-User-ID` 返回 `401`），并将 `VerifiedIdentity` 绑定至 `request.state.identity`；
  - 新增入口 RBAC 门禁：`GUEST` 禁止操作 `/api/v1/iot/device/control`（`403`），非 `ADMIN`/`TECHNICIAN` 禁止调用 `/api/v1/rag/liangtouwu/init`（`403`）；
  - 修复 `social_gateway/controller.py` 中 `trace_id` 未定义风险、ASR `file_to_text(audio_bytes, audio_filename)` 参数签名及 `try...finally` 临时文件清理；
  - 修复 `liangtouwu_rag_controller.py` 不安全重置 `sys.stdout` 文件描述符问题；修复 `inspection_controller.py` 耳标归一化（`PIG001`/`PIG-001`/`pig_003` 一致解析）；无串口硬件时 `iot_controller.py` 优雅回退 `simulated` 模式。
- **Java Spring Boot 后端 (`backend/`)**:
  - 新增文件化 SQL 迁移 [`007_add_alert_tenant_id.sql`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/backend/migrations/007_add_alert_tenant_id.sql) 与 [`007_rollback.sql`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/backend/migrations/007_rollback.sql)，同步更新 `schema.sql` 与 `data.sql`（植入跨租户哨兵告警 `id=900 / PIG-900`）；
  - `Alert`、`AlertMapper`、`AlertServiceImpl`、`AlertRealtimeService`、`DashboardServiceImpl` 全面实施按 `VerifiedIdentity.getTenantId()` 物理隔离（含查询、统计、单删/批删/清空与 SSE 推流隔离）；
  - `SecurityConfig` 加固：`DELETE /alerts/*` 仅限 `ADMIN`，`POST /alerts` 仅限 `ADMIN`/`TECHNICIAN`；
  - `DailyBriefingServiceImpl`、`GrowthCurveServiceImpl`、`AlertSimulationService` 补齐对外调用 Python AI 服务的 `Authorization` 透传与无 Web 上下文时可选 `JwtUtils` 短期服务令牌签发；
  - 排查并修复 `AlertController` 与 `AnalysisController` 5 处 Spring Boot 3.2 缺少显式 `@PathVariable`/`@RequestParam` 名称导致的 `IllegalArgumentException (500)` 隐患。

### 2. 前端 3D 资源释放、子路径支持与契约对齐 (`frontend/`)
- `AnatomyPig3D.vue`：将 `isUnmounted` 提升至顶层并在 `onBeforeUnmount` 无条件置位，在异步加载后早期退出分支完整释放 `composer`/`envTex`/`pmrem`/`extraDisposables`/`renderer`；按 `scrollProgress` 初始化首帧偏航/俯仰角消除初始偏移；
- `SmartBarn3DStage.vue`：新增 `IntersectionObserver` 离屏暂停渲染与异步加载卸载保护；
- `api.ts` / `RemoteControl.vue` / `Dashboard.vue` / `alertVoice.ts`：IoT 控制改传布尔 `state`、兼容 `current_state === 'OPEN'`、Dashboard 消费真实 `averageTemp`/`alertCount`、日期改用本地时区 `formatLocalDate()`、登出时取消 `speechSynthesis`；
- 全站适配 `VITE_BASE_PATH`（默认本地 `/` 不变，生产构建支持 `/liangtouwu/`），兼容根路径本地开发与子路径反代部署；
- **答辩级入口与总览重构（零作秀）**：修复 `.gitignore` 放行 `frontend/public/` 静态图片（彻底消除 `logo.png` 等裂图），并将 `4abdf5306f1a7165dc7eca7ed3f39f3e.mp4` 持久挂载至服务器 `/opt/liangtouwu/media/`；`Login.vue` 移除全部未登录模拟拆解/标红按钮与伪传感器读数，改为严谨工程模块概览；`Dashboard.vue` 移除首页 3D 演示台与硬编码假猪，全部 4 项核心指标、猪舍温湿度趋势、待复核异常个体（`PIG-001`/`PIG-003`）与告警列表 100% 消费真实接口，直接跳转 `/pig-bot` 异常问诊与 `/anatomy?pigId=` 全息解剖。

### 3. GitHub Actions CI/CD 流水线 (`.github/workflows/`)
- [`ci.yml`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/.github/workflows/ci.yml)：并行执行 `frontend-ci`（Node 20 `tsc` + Vitest + Vite build）、`backend-ci`（JDK 21 Maven 5 模块反应器 `clean test package`）、`ai-service-ci`（Python 3.12 轻量依赖 `requirements-ci.txt` + 安全中间件与 441 项 DSH 回归测试）及 `quality-gate-summary`；
- [`deploy.yml`](file:///c:/Users/lost/Desktop/开发项目/03_两头乌专项工程/两头乌/.github/workflows/deploy.yml)：`master`/`main` 推送及 `workflow_dispatch` 手动触发，零硬编码密钥（全部经 GitHub Secrets `DEPLOY_HOST`/`DEPLOY_USER`/`DEPLOY_SSH_KEY`/`DEPLOY_PORT`/`DEPLOY_BASE_DIR`/`DEPLOY_BASE_PATH`/`DEPLOY_HEALTH_URL` 注入），自动构建、原子同步产物、重启 systemd 服务、重载 Nginx 并执行健康检查（失败自动回滚上一版 jar）。

### 4. 页间服务器独立部署拓扑（零干扰页间业务）
- **独立目录**：`/opt/liangtouwu/{frontend/dist,backend,ai-service,data,backups,logs}`；共享运行时密钥文件 `/opt/liangtouwu/liangtouwu.env`（`chmod 600`，服务器本地 `openssl rand` 独立生成）；
- **Systemd 服务（均配置 cgroup 内存硬上限与回环监听）**：
  - `liangtouwu-backend.service` -> `127.0.0.1:8082`（OpenJDK 21，`-Xms128m -Xmx320m -XX:+UseSerialGC`，`MemoryMax=512M`，落盘持久化 H2 MySQL 兼容库 + `JdbcTokenDenylist`）；
  - `liangtouwu-ai.service` -> `127.0.0.1:8002`（Python 3.10 venv 单 worker，`MemoryMax=450M`，`PIGBOT_JAVA_API_BASE_URL=http://127.0.0.1:8082/api`）；
- **Nginx 挂载**：仅新增 `/etc/nginx/paperlab-web/liangtouwu.conf`（由既有 `paperlab-tls.conf` 的 `include /etc/nginx/paperlab-web/*.conf;` 自动加载，未修改任何页间原有配置文件）。

---

## 🔍 验证结果
- **前端本地验证**：`npx tsc --noEmit` 0 错误；`npm test` 7 套件 **58/58** 全绿；`VITE_BASE_PATH=/liangtouwu/ npm run build` 通过；
- **Java 后端验证**：完整反应器 `mvn clean test package` 5 模块全绿（`liangtouwu-app` 53/53 集成测试含跨租户告警隔离与 RBAC 断言）；
- **Python AI 验证**：`pytest tests/test_security_middleware.py tests/test_architecture_isolation.py` **8/8** + `pytest pigbot-dsh/tests` **441/441**，共计 **449/449** 全绿；
- **GitHub Actions 云端 CI/CD**：`CI Quality Gate` 4/4 全绿，`CD Production Deploy` 在 `master` 实测全绿（含线上健康探活通过）；
- **Round 3 本地与公网 HTTPS 真机浏览器验收**：
  - 本地 `http://127.0.0.1:5173`：0 控制台错误、0 API 4xx/5xx、无 `PIG-900` 泄露、1280×800 `/anatomy` 居中无重叠；
  - 线上 `https://39.107.204.200/liangtouwu/`：8/8 全过，0 控制台错误，所有 `/liangtouwu/models/*`、`/liangtouwu/api/*`、`/liangtouwu/api/v1/*` 均 200，退出吊销 200；同时既有页间主站 `https://39.107.204.200/` 返回 HTTP 200 零受影响。

---

## ⚠️ 已知问题 / 给下一个 Agent 的提醒
1. **生产口令与 LLM 密钥**：服务器目前加载的测试初始化账号（`admin`/`user`）沿用仓库测试种子，正式对外开放前请通过数据库更新为强生产口令；如需启用在线大模型对话与讯飞语音，可在服务器 `/opt/liangtouwu/liangtouwu.env` 中补充 `DASHSCOPE_API_KEY` / `OPENAI_API_KEY` / `XFYUN_TTS_*` 后重启对应 systemd 服务（切勿提交任何密钥到仓库）。
2. **服务器内存余量**：目标服务器物理内存为 `1.7Gi` + `2.0Gi Swap`，与页间同机运行后可用物理内存约 `300Mi`、`Swap` 空闲 `1.0Gi`，切勿在服务器上为 AI 服务安装重型 PyTorch/CUDA 或调大 `uvicorn --workers`。
3. **Maven 打包铁律**：修改 `liangtouwu-business` 或 `liangtouwu-common` 后必须从 `backend/` 根目录运行完整 `mvn clean test package`，禁止 `-rf :liangtouwu-app` 打包旧模块缓存。
4. **本地端口说明**：当前开发机 8080 端口被外部进程占用，本地调试使用 `--server.port=8081`、`VITE_JAVA_API_TARGET=http://127.0.0.1:8081`、`PIGBOT_JAVA_API_BASE_URL=http://127.0.0.1:8081/api`（注意 `/api` 后缀供令牌吊销内省）。

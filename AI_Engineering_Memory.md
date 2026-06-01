# AI 工程记忆 (AI Engineering Memory)

## 【AI 自我复盘】
- **错误复盘 (2026-06-01)**：
  - **环境/依赖**：在执行 Pytest 时，遇到了 `hypothesis` 库缺失的 `ModuleNotFoundError`。根因是环境内未正确安装所有的测试依赖。**对策**：在测试前必须检查 `requirements.txt` 或测试需要的依赖，并且使用当前 `venv` 下的 pip 执行安装。
  - **配置/测试同步**：AI 服务的 Gateway 和 RAG 等路由最近增加了基于中间件的租户隔离校验（强制验证 `X-User-ID` 头部），但遗留的 Pytest 测试客户端 (FastAPI TestClient / httpx AsyncClient) 未同步增加相应的 headers，导致 401 失败。**对策**：凡是增加全局中间件拦截或权限校验，必须第一优先级审视并更新整个 `/tests` 目录下的相关请求配置。
  - **函数未定义**：在 `test_endpoints.py` 中有错写 `test_endpoint` 的调用，已修正为 `run_endpoint_test`。


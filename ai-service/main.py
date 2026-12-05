# -*- coding: utf-8 -*-
import logging
import numpy as np  # 🚀 强制在任何其他逻辑前锁定 numpy 状态，解决 Py3.13 冲突
"""
Liangtouwu AI Service - FastAPI Application Entry Point

负责服务生命周期管理、全局异常处理、中间件配置及业务路由分发。
"""

import starlette.requests
import starlette.formparsers

# 解决 "Part exceeded maximum size of 1024KB" 错误
# 提升单个 multipart 分块的最大内存限制（默认 1MB，改为 10MB）
try:
    if hasattr(starlette.requests.Request.form, "__kwdefaults__") and starlette.requests.Request.form.__kwdefaults__:
        starlette.requests.Request.form.__kwdefaults__["max_part_size"] = 10 * 1024 * 1024
    if hasattr(starlette.formparsers.MultiPartParser.__init__, "__kwdefaults__") and starlette.formparsers.MultiPartParser.__init__.__kwdefaults__:
        starlette.formparsers.MultiPartParser.__init__.__kwdefaults__["max_part_size"] = 10 * 1024 * 1024
except Exception as e:
    logging.getLogger(__name__).warning(f"Failed to apply multipart monkey patch: {e}")

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import importlib
import os
import sys
from datetime import datetime
from typing import Any, Dict, List, Optional
import asyncio

from v1.common.config import get_settings
from v1.objects.perception_dto import ErrorResponse
from v1.common.db import init_db
from v1.logic.bot_scheduler import scheduler_loop

# --- 日志配置 ---
os.makedirs("./logs", exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("./logs/algorithm.log", encoding="utf-8")
    ]
)
logger = logging.getLogger(__name__)


# --- 生命周期管理 ---

def _validate_revocation_config() -> None:
    """
    Resolve the token denylist during startup rather than on first request.

    `get_token_denylist()` refuses a production configuration that cannot check
    revocation. Left to resolve lazily, that refusal would surface as a 5xx on
    whichever user happened to send the first authenticated request -- long after
    deployment, and looking like an application bug rather than a config error.

    Non-production builds only log a warning here, so local development without
    a Java backend still starts.
    """
    _dsh = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pigbot-dsh")
    if _dsh not in sys.path:
        sys.path.insert(0, _dsh)

    from security.token_denylist import get_token_denylist

    denylist = get_token_denylist()
    logger.info("[AUTH] Token revocation: %s", type(denylist).__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    管理服务初始化与资源释放逻辑。
    
    启动阶段：加载配置、初始化数据库、启动后台任务。
    停止阶段：终止后台任务、释放相关资源。
    """
    logger.info("Liangtouwu AI Service initializing...")
    
    settings = get_settings()
    logger.info(f"App Name: {settings.app_name}")
    logger.info(f"App Version: {settings.app_version}")
    logger.info(f"Config: Host={settings.host}, Port={settings.port}, Debug={settings.debug}")
    logger.info(f"YOLO Model: {settings.yolo_model_path}")

    _validate_revocation_config()
    
    # 待优化：模型单例加载逻辑
    
    db_ready = False
    try:
        await init_db()
        db_ready = True
    except Exception as e:
        if _is_production():
            raise
        logger.warning(f"本地开发模式未检测到可用 MySQL，已跳过 QQ 订阅数据库初始化（核心 AI 与 RAG 路由正常服务）: {e}")
    
    # 启动时自动检测/热重构两头乌 RAG 向量数据库
    try:
        from pig_rag.liangtouwu_knowledge_rag import init_liangtouwu_knowledge_db
        logger.info("正在系统 lifespan 阶段自动检测/构建两头乌 RAG 向量数据库...")
        await asyncio.to_thread(init_liangtouwu_knowledge_db, False)
        logger.info("两头乌 RAG 向量数据库初始化完毕。")
    except Exception as e:
        logger.error(f"lifespan 阶段初始化两头乌 RAG 向量数据库发生异常: {e}", exc_info=True)

    if db_ready:
        app.state.bot_stop_event = asyncio.Event()
        app.state.bot_task = asyncio.create_task(scheduler_loop(app.state.bot_stop_event))
    
    logger.info("Service initialized, ready for requests.")
    yield
    
    # 停止阶段逻辑
    stop_event = getattr(app.state, "bot_stop_event", None)
    if stop_event:
        stop_event.set()
    task = getattr(app.state, "bot_task", None)
    if task:
        await task

    # TODO: 释放显存等后续清理工作


# --- 应用实例初始化 ---


def _is_production() -> bool:
    return (os.getenv("PIGBOT_ENV") or "development").strip().lower() in {
        "prod", "production",
    }


# The interactive docs enumerate every endpoint and schema, including the IoT
# control surface. Served openly in development, withheld in production unless
# explicitly re-enabled.
_expose_docs = not _is_production() or (
    (os.getenv("PIGBOT_EXPOSE_DOCS") or "").strip().lower() in {"1", "true", "yes", "on"}
)

app = FastAPI(
    title="Liangtouwu AI Service",
    description="后端核心 AI 服务：集成目标检测、轨迹分析及 RAG 智能预测功能。",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs" if _expose_docs else None,
    redoc_url="/redoc" if _expose_docs else None,
    openapi_url="/openapi.json" if _expose_docs else None,
)


# --- CORS 配置 ---

settings = get_settings()


# A `CORSPreflightMiddleware` used to sit here, outermost, answering *every*
# OPTIONS request with `access-control-allow-origin: <the caller's own Origin>`
# plus `allow-credentials: true` and `allow-headers: *`.
#
# That reflected any origin — the localhost regex below never applied to
# preflight — so any website a logged-in user visited could have their browser
# send credentialed cross-origin requests to this API. It was deleted rather
# than fixed: `CORSMiddleware` already answers genuine preflights, and a plain
# OPTIONS request without `Access-Control-Request-Method` is not a CORS preflight
# and needs no CORS headers at all.


def _resolve_cors_origins() -> "tuple[list[str], Optional[str]]":
    """
    Resolve allowed browser origins.

    Returns `(explicit_origins, origin_regex)`.

    `PIGBOT_CORS_ORIGINS` is a comma-separated allow-list. When it is unset the
    dev default permits localhost only; in production an unset value is fatal,
    because the alternative is a live API that trusts developer machines.
    """
    raw = (os.getenv("PIGBOT_CORS_ORIGINS") or "").strip()
    if raw:
        origins = [o.strip() for o in raw.split(",") if o.strip()]
        if "*" in origins:
            raise RuntimeError(
                "PIGBOT_CORS_ORIGINS='*' cannot be combined with credentialed "
                "requests. List the exact front-end origins instead."
            )
        return origins, None

    if _is_production():
        raise RuntimeError(
            "PIGBOT_CORS_ORIGINS is not set. Refusing to fall back to the "
            "localhost development allow-list in production. "
            "Example: PIGBOT_CORS_ORIGINS=https://farm.example.com"
        )

    return [], r"https?://(localhost|127\.0\.0\.1)(:\d+)?"


_cors_origins, _cors_origin_regex = _resolve_cors_origins()
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_origin_regex=_cors_origin_regex,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    # Enumerated rather than "*": with `allow_credentials=True` a wildcard is
    # ignored by browsers anyway, and listing them documents the contract.
    allow_headers=[
        "Authorization", "Content-Type", "Accept", "Origin",
        "X-User-ID", "X-Tenant-ID", "X-Role", "X-Request-ID",
    ],
)
logger.info(
    "[CORS] allow_origins=%s allow_origin_regex=%s",
    _cors_origins or "(none)", _cors_origin_regex or "(none)",
)

_PUBLIC_PATHS = frozenset({
    "/health", "/ready", "/api/v1/inspection/health", "/docs", "/redoc", "/openapi.json", "/favicon.ico",
})


@app.middleware("http")
async def require_identity(request: Request, call_next):
    """
    Edge authentication & authorization middleware.

    Verifies JWT signature, expiry, claims and revocation denylist via
    `security.auth.authenticate_headers` (or accepts `X-User-ID` strictly in
    non-production `dev_insecure_headers` mode), attaches the resulting
    `VerifiedIdentity` to `request.state.identity`, and enforces role gates
    for sensitive hardware / vector-store mutation routes.
    """
    path = request.url.path
    if path in _PUBLIC_PATHS or path.startswith("/static"):
        return await call_next(request)

    if request.method == "OPTIONS":
        # Preflight carries no credentials by design; CORSMiddleware answers it.
        return await call_next(request)

    _dsh = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pigbot-dsh")
    if _dsh not in sys.path:
        sys.path.insert(0, _dsh)

    from security.auth import (
        AuthConfigurationError,
        AuthenticationError,
        authenticate_headers,
    )

    try:
        identity = authenticate_headers(dict(request.headers))
    except AuthConfigurationError as exc:
        logger.critical("[AUTH] Auth configuration error on %s: %s", path, exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "code": 500,
                "message": "Server authentication misconfigured",
                "timestamp": datetime.now().isoformat(),
            },
        )
    except AuthenticationError as exc:
        if exc.reason == "denylist_unavailable":
            logger.error("[AUTH] Denylist unavailable for %s: %s", path, exc)
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={
                    "code": 503,
                    "message": str(exc),
                    "retryable": True,
                    "timestamp": datetime.now().isoformat(),
                },
            )
        logger.warning("[AUTH] Rejected request to %s (%s): %s", path, exc.reason, exc)
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={
                "code": 401,
                "message": str(exc),
                "reason": exc.reason,
                "timestamp": datetime.now().isoformat(),
            },
            headers={"WWW-Authenticate": "Bearer"},
        )

    request.state.identity = identity

    # 硬件控制与向量库重建端点角色门禁
    role = (identity.role or "").upper()
    if path == "/api/v1/iot/device/control" and role == "GUEST":
        logger.warning("[AUTH] Forbidden IoT control by GUEST user=%s", identity.user_id)
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={
                "code": 403,
                "message": "访客角色无权控制物理猪舍设备",
                "timestamp": datetime.now().isoformat(),
            },
        )
    if path == "/api/v1/rag/liangtouwu/init" and role not in {"ADMIN", "TECHNICIAN"}:
        logger.warning("[AUTH] Forbidden RAG rebuild by role=%s user=%s", role, identity.user_id)
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={
                "code": 403,
                "message": "仅管理员或技术员可执行知识库重建",
                "timestamp": datetime.now().isoformat(),
            },
        )

    return await call_next(request)



# --- 全局异常处理 ---

@app.exception_handler(ValueError)
async def value_error_handler(request: Request, exc: ValueError):
    """捕获并处理业务逻辑中的参数校验错误。"""
    logger.error(f"Parameter validation failed: {str(exc)}", exc_info=True)
    error_response = ErrorResponse(
        code=status.HTTP_400_BAD_REQUEST,
        message="Request parameter error",
        detail=str(exc) if settings.debug else None,
        timestamp=datetime.now()
    )
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content=error_response.model_dump(mode='json')
    )

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """兜底异常处理逻辑。"""
    logger.error(f"Unhandled system exception: {type(exc).__name__} - {str(exc)}", exc_info=True)
    error_response = ErrorResponse(
        code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        message="Internal server error",
        detail=str(exc) if settings.debug else "Internal error recorded in logs",
        timestamp=datetime.now()
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=error_response.model_dump(mode='json')
    )


# --- 系统监控端点 ---

#: Populated by the router-mounting block below. A module that failed to mount is
#: recorded here so readiness can report it instead of the service claiming health.
MODULE_STATUS: Dict[str, Dict[str, Any]] = {}


@app.get("/health", tags=["System"])
async def health_check():
    """
    Liveness: is this process running and able to serve?

    Kept unconditional and cheap — a liveness probe that depends on downstream
    services causes a restart loop when a dependency blips. Dependency state
    belongs on /ready.
    """
    return {
        "status": "UP",
        "service": "Liangtouwu-AI-Service",
        "timestamp": datetime.now(),
    }


@app.get("/ready", tags=["System"])
async def readiness_check():
    """
    Readiness: is this process fit to receive traffic?

    `/health` previously returned `{"status": "UP"}` unconditionally, including
    when every router had failed to mount — so a load balancer would happily send
    farm traffic to a process serving nothing but 404s. This reports what actually
    came up and answers 503 when a required module is missing.
    """
    failed = {
        name: info for name, info in MODULE_STATUS.items()
        if not info.get("mounted") and info.get("required")
    }
    degraded = {
        name: info for name, info in MODULE_STATUS.items()
        if not info.get("mounted") and not info.get("required")
    }

    body: Dict[str, Any] = {
        "status": "DOWN" if failed else ("DEGRADED" if degraded else "READY"),
        "service": "Liangtouwu-AI-Service",
        "modules": {
            name: ("up" if info.get("mounted") else f"failed: {info.get('error')}")
            for name, info in sorted(MODULE_STATUS.items())
        },
        "timestamp": datetime.now(),
    }

    if failed:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=jsonable_encoder(body),
        )
    return body


# --- 业务路由集成 ---
#
# Every module used to be mounted inside `try/except ImportError: logger.warning`.
# A typo, a missing dependency or a syntax error in any controller therefore
# produced a service that started cleanly, reported healthy, and answered 404 for
# that whole feature. `PIGBOT_STRICT_STARTUP` (default on in production) turns a
# failed required module into a refusal to start; either way the outcome is
# recorded in MODULE_STATUS and surfaced on /ready.

_STRICT_STARTUP = (
    (os.getenv("PIGBOT_STRICT_STARTUP") or ("1" if _is_production() else "0"))
    .strip().lower() in {"1", "true", "yes", "on"}
)


def mount_module(
    name: str,
    import_path: str,
    prefix: str,
    tags: List[str],
    required: bool = False,
    attr: str = "router",
) -> bool:
    """
    Import and mount one feature router.

    Args:
        required: Whether the service is meaningfully functional without it.
            A required module that fails to mount raises under strict startup and
            makes /ready answer 503 otherwise.

    Returns:
        True when mounted.
    """
    try:
        module = importlib.import_module(import_path)
        router = getattr(module, attr)
        app.include_router(router, prefix=prefix, tags=tags)
    except Exception as exc:
        detail = f"{type(exc).__name__}: {exc}"
        MODULE_STATUS[name] = {"mounted": False, "required": required, "error": detail}
        if required and _STRICT_STARTUP:
            logger.critical("[STARTUP] Required module '%s' failed to mount: %s", name, detail)
            raise RuntimeError(
                f"Required module '{name}' ({import_path}) failed to mount: {detail}. "
                f"Set PIGBOT_STRICT_STARTUP=0 to start in a degraded state anyway."
            ) from exc
        log = logger.error if required else logger.warning
        log("[STARTUP] Module '%s' not mounted (%s): %s",
            name, "REQUIRED" if required else "optional", detail)
        return False

    MODULE_STATUS[name] = {"mounted": True, "required": required, "error": None}
    logger.info("[STARTUP] Mounted '%s' at %s", name, prefix)
    return True


# The DSH runtime lives in a hyphenated directory, so it is imported by path
# rather than as a package.
_dsh_dir = os.path.join(os.path.dirname(__file__), "pigbot-dsh")
if _dsh_dir not in sys.path:
    sys.path.insert(0, _dsh_dir)

mount_module("perception", "v1.logic.perception_controller",
             "/api/v1/perception", ["Perception"])
mount_module("bot", "v1.logic.bot_controller", "/api/v1/bot", ["QQ Bot"])
mount_module("social_gateway", "v1.logic.social_gateway.controller",
             "/api/v1/gateway", ["Social Gateway"])
# The conversational core: without it the product has no assistant.
mount_module("pigbot_dsh", "controller", "/api/v1/dsh", ["PigBot DSH"], required=True)


# Central Agent 模块 (V1)


# Multi Agent 模块 (V2)


# Debug and simulation surfaces: withheld in production, where they would expose
# internal agent state and let callers drive the planner directly.
if not _is_production():
    mount_module("agent_debug", "v1.logic.agent_debug_controller",
                 "/api/v1/agent", ["Agent Debug"])
    mount_module("agent_simulation", "v1.logic.agent_simulation_controller",
                 "/api/v1/agent", ["Agent Simulation"])
else:
    logger.info("[STARTUP] Agent debug/simulation routes withheld in production")

# Physical device control: a core capability, so a silent failure here would mean
# an operator's commands vanish.
mount_module("iot_control", "v1.logic.iot_controller",
             "/api/v1/iot", ["IOT Control"], required=True)
mount_module("inspection", "v1.logic.inspection_controller",
             "/api/v1/inspection", ["Inspection & Briefing"], required=True)
mount_module("liangtouwu_rag", "v1.logic.liangtouwu_rag_controller",
             "/api/v1/rag/liangtouwu", ["Liangtouwu RAG"])

# [静态文件服务 - 调试网页]
try:
    from fastapi.staticfiles import StaticFiles
    import os
    static_dir = os.path.join(os.path.dirname(__file__), "static")
    if os.path.exists(static_dir):
        app.mount("/static", StaticFiles(directory=static_dir), name="static")
        logger.info(f"静态文件服务已挂载: /static -> {static_dir}")
except Exception as e:
    logger.warning(f"静态文件服务挂载失败: {e}")

if __name__ == "__main__":
    import uvicorn
    from v1.common.config import get_settings

    settings = get_settings()
    
    # 确保项目根目录在 sys.path 中 (增强稳定性)
    project_root = os.path.dirname(os.path.abspath(__file__))
    if project_root not in sys.path:
        sys.path.insert(0, project_root)

    # 移除日志噪音
    class EndpointFilter(logging.Filter):
        def filter(self, record: logging.LogRecord) -> bool:
            return record.getMessage().find("/api/v1/bot/outbox/pending") == -1

    logging.getLogger("uvicorn.access").addFilter(EndpointFilter())

    print(f"--- 正在使用原生入口启动 AI 服务 (Python {sys.version.split()[0]}) ---")
    uvicorn.run(
        "main:app", 
        host=settings.host,
        port=settings.port,
        reload=False, 
        log_level=settings.log_level.lower()
    )

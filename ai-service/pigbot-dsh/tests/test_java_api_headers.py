# -*- coding: utf-8 -*-
"""
AI 服务调用 Java 后端时的认证请求头
=====================================
Java 侧切换到严格 JWT 模式后，只带 ``X-User-ID`` 的调用会一律 401。
本模块的工具此前正是这么调的，因此这里锁定新的行为：

1. 配置了签名密钥时，签发服务账号令牌，且该令牌能被同一套契约验证通过；
2. 未配置密钥时退回自述请求头，使本地开发（Java dev Profile 跑在
   ``dev_insecure_headers``）不必先配密钥；
3. 令牌里的租户与调用方传入的租户一致——否则 Java 侧按 ``tid`` 过滤会取到
   另一个猪场的数据。
"""
from __future__ import annotations

import importlib
import os
import sys

import pytest

_DSH_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
_AI_SERVICE_DIR = os.path.abspath(os.path.join(_DSH_DIR, ".."))
for _path in (_DSH_DIR, _AI_SERVICE_DIR):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from security.auth import verify_token  # noqa: E402

SHARED_SECRET = "liangtouwu_unit_test_signing_secret_key_v1"


@pytest.fixture()
def bot_tools(monkeypatch):
    """
    导入被测模块。

    ``bot_tools`` 在导入期会拉起 cv2 与 RAG 依赖，较重，因此只在需要时导入，
    并复用已加载的实例。
    """
    monkeypatch.setenv("PIGBOT_JWT_SECRET", SHARED_SECRET)
    module = importlib.import_module("v1.logic.bot_tools")
    return module


def test_headers_carry_service_account_bearer_token(bot_tools):
    """配好密钥时应签发可验证的服务账号令牌，而非自述身份请求头。"""
    headers = bot_tools._java_api_headers("tenant_jinhua_07")

    assert "X-User-ID" not in headers, "严格模式下自述请求头会被 Java 侧忽略并返回 401"
    assert headers["Content-Type"] == "application/json"

    authorization = headers["Authorization"]
    assert authorization.startswith("Bearer ")

    identity = verify_token(authorization.split(" ", 1)[1])
    # 租户必须与传入值一致：不一致意味着会去查另一个猪场的数据。
    assert identity.tenant_id == "tenant_jinhua_07"
    # 以服务账号自己的名义调用，审计才能区分"人在界面上查"与"智能体自动查"。
    assert identity.user_id == "svc_ai_service"
    assert identity.role == "TECHNICIAN"
    assert identity.channel == "ai_service"
    assert identity.verified is True


def test_token_is_short_lived(bot_tools):
    """单次调用即用即弃，不需要长有效期。"""
    import time

    headers = bot_tools._java_api_headers("tenant_a")
    identity = verify_token(headers["Authorization"].split(" ", 1)[1])

    remaining = identity.expires_at - int(time.time())
    assert 0 < remaining <= 300, f"服务账号令牌有效期应不超过 5 分钟，实际剩余 {remaining}s"


def test_falls_back_to_self_asserted_header_without_secret(bot_tools, monkeypatch):
    """
    未配置密钥时退回自述请求头。

    这不是安全降级：Java 的生产 Profile 缺密钥时会直接拒绝启动，
    因此这条退路只可能在本地开发（dev_insecure_headers）下被走到。
    """
    monkeypatch.delenv("PIGBOT_JWT_SECRET", raising=False)

    headers = bot_tools._java_api_headers("tenant_local")

    assert headers.get("X-User-ID") == "tenant_local"
    assert "Authorization" not in headers


def test_service_account_identity_is_configurable(bot_tools, monkeypatch):
    """服务账号标识可通过环境变量调整，便于多套环境区分调用来源。"""
    monkeypatch.setattr(bot_tools, "_SERVICE_ACCOUNT_ID", "svc_ai_staging")
    monkeypatch.setattr(bot_tools, "_SERVICE_ACCOUNT_ROLE", "FARMER")

    identity = verify_token(
        bot_tools._java_api_headers("tenant_b")["Authorization"].split(" ", 1)[1])

    assert identity.user_id == "svc_ai_staging"
    assert identity.role == "FARMER"


def test_default_tenant_is_used_when_caller_omits_one(bot_tools):
    """默认租户存在，但它是兜底值而非"无租户"——不应为空。"""
    assert bot_tools.DEFAULT_TENANT_ID, "默认租户为空会让 Java 侧按空 tid 过滤"

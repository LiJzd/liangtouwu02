# -*- coding: utf-8 -*-
"""
AI Service 入口安全中间件、RBAC 与核心接口回归测试
覆盖：
  1. 严格 JWT 鉴权：缺失/伪造/仅自述 X-User-ID 一律 401；
  2. 角色权限控制：GUEST 不可操控 IoT 设备 (403)，非 ADMIN/TECHNICIAN 不可重建 RAG 索引 (403)；
  3. 公开探针路径 (/health, /api/v1/inspection/health) 无需令牌放行；
  4. IoT 布尔 state 控制与状态查询契约对齐；
  5. Inspection 猪只耳标归一化 (PIG001 与 PIG-001 均能生成报告)。
"""
import os
import sys
import pytest
from fastapi.testclient import TestClient

AI_SERVICE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DSH_ROOT = os.path.join(AI_SERVICE_ROOT, "pigbot-dsh")
for p in (AI_SERVICE_ROOT, DSH_ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

from main import app
from security.auth import mint_token
from security.token_denylist import NullTokenDenylist, reset_token_denylist, set_token_denylist

TEST_SECRET = "liangtouwu_unit_test_signing_secret_key_v1"
client = TestClient(app)


@pytest.fixture(autouse=True)
def strict_jwt_env(monkeypatch):
    monkeypatch.setenv("PIGBOT_AUTH_MODE", "jwt")
    monkeypatch.setenv("PIGBOT_JWT_SECRET", TEST_SECRET)
    monkeypatch.setenv("PIGBOT_JWT_ISSUER", "liangtouwu-auth")
    set_token_denylist(NullTokenDenylist())
    yield
    reset_token_denylist()


def _bearer(user_id: str = "admin", tenant_id: str = "demo_user_001", role: str = "ADMIN") -> dict:
    return {"Authorization": f"Bearer {mint_token(user_id, tenant_id, role)}"}


def test_health_endpoints_are_public():
    r1 = client.get("/health")
    assert r1.status_code == 200
    r2 = client.get("/api/v1/inspection/health")
    assert r2.status_code == 200
    assert r2.json().get("status") == "ok"


def test_missing_and_forged_jwt_rejected_with_401():
    # 1. 无任何认证头
    assert client.get("/api/v1/iot/device/status").status_code == 401
    # 2. 仅伪造 X-User-ID，不提供 Bearer JWT
    assert client.get(
        "/api/v1/iot/device/status",
        headers={"X-User-ID": "demo_user_001", "X-Role": "ADMIN"},
    ).status_code == 401
    # 3. 伪造签名 JWT
    assert client.get(
        "/api/v1/iot/device/status",
        headers={"Authorization": "Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJhZG1pbiJ9.forged_sig"},
    ).status_code == 401


def test_iot_control_rbac_and_boolean_contract():
    # GUEST 禁止操控硬件设备
    r_guest = client.post(
        "/api/v1/iot/device/control",
        json={"state": True, "device_id": "ESP32_Fan_Gateway"},
        headers=_bearer(user_id="guest_1", role="GUEST"),
    )
    assert r_guest.status_code == 403

    # FARMER 可以正常控制风机开关，且 status 返回 current_state=OPEN/CLOSED
    r_on = client.post(
        "/api/v1/iot/device/control",
        json={"state": True, "device_id": "ESP32_Fan_Gateway"},
        headers=_bearer(user_id="farmer_1", role="FARMER"),
    )
    assert r_on.status_code == 200
    assert r_on.json()["action"] == "OPEN"

    r_status = client.get(
        "/api/v1/iot/device/status",
        headers=_bearer(user_id="farmer_1", role="FARMER"),
    )
    assert r_status.status_code == 200
    assert r_status.json()["current_state"] == "OPEN"

    r_off = client.post(
        "/api/v1/iot/device/control",
        json={"state": False, "device_id": "ESP32_Fan_Gateway"},
        headers=_bearer(user_id="farmer_1", role="FARMER"),
    )
    assert r_off.status_code == 200
    assert r_off.json()["action"] == "CLOSE"


def test_rag_init_restricted_to_admin_and_technician():
    r_farmer = client.post(
        "/api/v1/rag/liangtouwu/init",
        headers=_bearer(user_id="farmer_1", role="FARMER"),
    )
    assert r_farmer.status_code == 403


def test_inspection_pig_id_normalization():
    for pid in ("PIG-001", "PIG001", "pig_003"):
        resp = client.post(
            "/api/v1/inspection/generate",
            json={"pig_id": pid},
            headers=_bearer(user_id="admin", role="ADMIN"),
        )
        assert resp.status_code == 200
        payload = resp.json()
        assert payload["code"] == 200
        assert "预测生长曲线" in payload["report"]

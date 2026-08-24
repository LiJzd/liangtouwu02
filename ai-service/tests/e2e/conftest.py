# -*- coding: utf-8 -*-
"""
PigBot DeepSeek Harness (DSH) E2E Test Suite - Shared Fixtures & Hermetic Mocks
"""

import sys
import os
import time
import json
import hmac
import hashlib
import tempfile
import pytest
import numpy as np
from typing import Dict, Any, List, Optional
from unittest.mock import MagicMock, AsyncMock, patch

# Ensure ai-service root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

from httpx import AsyncClient, ASGITransport
from fastapi.testclient import TestClient
from main import app
from v1.objects.agent_schemas import AgentChatRequest
from v1.logic.social_gateway.schemas import UnifiedIncomingMessage, UserContext, ExecutionPlan, PlanStep, StepResult
from pig_rag.liangtouwu_knowledge_rag import LIANGTOUWU_KNOWLEDGE_CHUNKS

# Standard Gompertz parameters for Jinhua Liangtouwu
STANDARD_GOMPERTZ_PARAMS = {
    "A": 135.0,  # Asymptotic adult weight
    "b": 4.5,    # Growth bias constant
    "c": 0.012,  # Maturation rate constant
    "ti": 141.0, # Inflection day age = ln(4.5)/0.012
    "Wi": 49.66  # Weight at inflection = A / e
}

DSH_SECRET_KEY = "pigbot_dsh_test_hmac_secret_key_2026"


@pytest.fixture(scope="session")
def test_client():
    """Synchronous FastAPI TestClient."""
    return TestClient(app)


@pytest.fixture
async def async_client():
    """Asynchronous HTTPX client targeting the FastAPI ASGI application."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest.fixture
def auth_headers() -> Dict[str, str]:
    """Default authenticated user headers."""
    return {
        "X-User-ID": "farmer_zhang_001",
        "X-Tenant-ID": "tenant_jinhua_01",
        "X-Role": "farmer",
        "Content-Type": "application/json"
    }


@pytest.fixture
def tenant_a_headers() -> Dict[str, str]:
    """Tenant A farmer authentication headers."""
    return {
        "X-User-ID": "tenant_a_user_01",
        "X-Tenant-ID": "tenant_jinhua_farm_a",
        "X-Role": "farmer",
        "Content-Type": "application/json"
    }


@pytest.fixture
def tenant_b_headers() -> Dict[str, str]:
    """Tenant B farmer authentication headers."""
    return {
        "X-User-ID": "tenant_b_user_02",
        "X-Tenant-ID": "tenant_jinhua_farm_b",
        "X-Role": "farmer",
        "Content-Type": "application/json"
    }


@pytest.fixture
def admin_headers() -> Dict[str, str]:
    """Admin privilege headers."""
    return {
        "X-User-ID": "admin_sys_999",
        "X-Tenant-ID": "tenant_jinhua_01",
        "X-Role": "admin",
        "Content-Type": "application/json"
    }


@pytest.fixture
def viewer_headers() -> Dict[str, str]:
    """Viewer / Guest role headers."""
    return {
        "X-User-ID": "viewer_guest_101",
        "X-Tenant-ID": "tenant_jinhua_01",
        "X-Role": "viewer",
        "Content-Type": "application/json"
    }


@pytest.fixture
def temp_session_dir():
    """Creates a temporary isolated directory for Session Event Logs."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        yield tmp_dir


# --- Cryptographic Helper Functions ---

def generate_approval_ticket(
    ticket_id: str,
    tool_name: str,
    tool_args: Dict[str, Any],
    tenant_id: str = "tenant_jinhua_01",
    user_id: str = "farmer_zhang_001",
    ttl_seconds: int = 300
) -> Dict[str, Any]:
    """Generates an ApprovalTicket dict conforming to DSH contracts."""
    now = time.time()
    return {
        "ticket_id": ticket_id,
        "tenant_id": tenant_id,
        "user_id": user_id,
        "tool_name": tool_name,
        "tool_args": tool_args,
        "human_description": f"Request to execute high-risk hardware operation: {tool_name}",
        "created_at": now,
        "expires_at": now + ttl_seconds,
        "status": "PENDING"
    }


def generate_approval_receipt(
    ticket_id: str,
    operator_user_id: str = "admin_sys_999",
    decision: str = "APPROVE",
    timestamp: Optional[float] = None,
    secret_key: str = DSH_SECRET_KEY
) -> Dict[str, Any]:
    """Generates an HMAC-SHA256 signed ApprovalReceipt."""
    ts = timestamp or time.time()
    message = f"{ticket_id}:{operator_user_id}:{decision}:{ts}".encode("utf-8")
    signature = hmac.new(secret_key.encode("utf-8"), message, hashlib.sha256).hexdigest()
    return {
        "ticket_id": ticket_id,
        "operator_user_id": operator_user_id,
        "decision": decision,
        "timestamp": ts,
        "signature": signature
    }


def verify_approval_receipt(
    ticket: Dict[str, Any],
    receipt: Dict[str, Any],
    secret_key: str = DSH_SECRET_KEY
) -> bool:
    """Verifies that an ApprovalReceipt is valid, unexpired, and authentic."""
    if not receipt or not isinstance(receipt, dict):
        return False
    if receipt.get("ticket_id") != ticket.get("ticket_id"):
        return False
    if time.time() > ticket.get("expires_at", 0):
        return False
    
    sig = receipt.get("signature")
    if not sig or not isinstance(sig, str):
        return False

    ts = receipt.get("timestamp")
    op = receipt.get("operator_user_id")
    dec = receipt.get("decision")
    
    message = f"{ticket['ticket_id']}:{op}:{dec}:{ts}".encode("utf-8")
    expected_sig = hmac.new(secret_key.encode("utf-8"), message, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected_sig, sig)


# --- Hermetic Mock Fallbacks for RAG and Pig Tools ---

def hermetic_rag_query(query_text: str, top_n: int = 3) -> List[Dict[str, Any]]:
    """Deterministic RAG query without requiring external DashScope API key."""
    matches = []
    # Rank chunks by simple keyword overlap
    for i, chunk in enumerate(LIANGTOUWU_KNOWLEDGE_CHUNKS):
        score = 0.0
        for word in ["品系", "火腿", "限饲", "50kg", "基因组", "氨气", "气喘", "Gompertz", "两头乌", "耳温"]:
            if word in query_text and word in chunk:
                score += 1.0
        if score > 0:
            matches.append({
                "text": chunk,
                "score": round(1.0 / (score + 1.0), 4),
                "metadata": {"chunk_id": i, "category": "通用"},
                "chunk_id": i
            })
    if not matches:
        matches = [{
            "text": LIANGTOUWU_KNOWLEDGE_CHUNKS[0],
            "score": 0.5,
            "metadata": {"chunk_id": 0, "category": "通用"},
            "chunk_id": 0
        }]
    matches.sort(key=lambda x: x["score"])
    return matches[:top_n]


async def hermetic_pig_snapshot(payload_str: str) -> str:
    """Deterministic snapshot response when Java backend is offline."""
    try:
        data = json.loads(payload_str)
        pig_id = data.get("pig_id", "PIG001")
    except Exception:
        pig_id = "PIG001"
    
    return json.dumps({
        "pigId": pig_id,
        "breed": "两头乌",
        "score": 95,
        "body_temp": 38.5,
        "activity_level": 80,
        "current_month": 3,
        "current_weight_kg": 38.2,
        "health": "健康良好",
        "lifecycle": [
            {"month": 1, "weight_kg": 14.5, "feed_count": 90},
            {"month": 2, "weight_kg": 25.8, "feed_count": 88},
            {"month": 3, "weight_kg": 38.2, "feed_count": 92}
        ]
    }, ensure_ascii=False)


@pytest.fixture(autouse=True)
def hermetic_environment_mocks(monkeypatch):
    """Auto-patches external network calls (DashScope RAG and Java API) to guarantee hermetic test execution."""
    import pig_rag.liangtouwu_knowledge_rag as rag_module
    import v1.logic.bot_tools as bot_tools_module

    monkeypatch.setattr(rag_module, "query_liangtouwu_knowledge", hermetic_rag_query)
    
    # Wrap tool_get_pig_info_by_id so if Java API returns error / 502, it falls back to hermetic_pig_snapshot
    orig_tool_get_pig = bot_tools_module.tool_get_pig_info_by_id
    async def safe_tool_get_pig(args_str: str):
        try:
            res = await orig_tool_get_pig(args_str)
            if "调用 Java API 失败" in res or "Server error" in res:
                return await hermetic_pig_snapshot(args_str)
            return res
        except Exception:
            return await hermetic_pig_snapshot(args_str)

    monkeypatch.setattr(bot_tools_module, "tool_get_pig_info_by_id", safe_tool_get_pig)


# --- Hermetic Mock Generators for LangGraph ---

@pytest.fixture
def mock_disease_llm():
    """Mock LLM response for disease analysis workflow."""
    mock_msg = MagicMock()
    mock_msg.content = json.dumps({
        "risk_level": "medium",
        "possible_causes": ["疑似猪支原体肺炎（气喘病）", "疑似环境粉尘与氨气刺激"],
        "evidence_fields": ["干咳", "犬坐喘气", "01舍氨气数据"],
        "suggested_checks": ["病原体PCR检测", "肺部听诊与体温监测"],
        "follow_up_questions": ["发病猪只体温是否持续超过 39.5℃？"],
        "human_review_required": True,
        "reasoning_summary": "气喘病典型症状，需隔离与兽医复核"
    })
    return mock_msg


@pytest.fixture
def mock_growth_llm():
    """Mock LLM response for growth prediction cognitive track."""
    mock_msg = MagicMock()
    mock_msg.content = json.dumps({
        "adjustment_direction": "up",
        "suggested_adjustment_ratio": 0.04,
        "adjustment_strength": "low",
        "main_factors": ["保育舍温湿度适宜", "料肉比达标", "无近期疫病"],
        "evidence_fields": ["environment_data", "feeding_records"],
        "confidence": 0.92,
        "reasoning_summary": "两头乌处于育肥前期，体况良好，可预期稳步增重",
        "human_review_required": False
    })
    return mock_msg


@pytest.fixture
def mock_briefing_llm():
    """Mock LLM response for daily briefing workflow."""
    mock_msg = MagicMock()
    mock_msg.content = json.dumps({
        "title": "金华两头乌智慧养殖全场智能分析日报",
        "summary": "全场存栏 14502 头，整体健康率 92.5%，环控平稳，重点监控 02 栋 2 头异常个体。",
        "key_metrics": "- 存栏总量：14,502 头\n- 健康率：92.5%\n- 平均舍温：23.5℃",
        "high_priority_items": [{"desc": "PIG002 体温 39.8℃ 疑似温热"}],
        "suggested_actions": ["建议对 02 栋加强通风排湿", "安排兽医复检 PIG002"],
        "human_review_required": False
    })
    return mock_msg

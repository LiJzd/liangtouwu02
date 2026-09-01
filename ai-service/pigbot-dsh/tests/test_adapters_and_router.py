# -*- coding: utf-8 -*-
"""
Unit Tests for SSE Streaming Protocol Adapter & A/B Dynamic Router (M6 / F12 / F13 / F14)
"""

import pytest
import json
from adapters.sse_adapter import (
    SSEEvent,
    SSEStreamEncoder,
    format_sse_chunk,
    build_sse_response_stream,
)
from adapters.router import (
    AgentEngineType,
    determine_engine_route,
    normalize_incoming_request,
)
from security.auth import mint_token


def test_format_sse_chunk_preserves_chinese():
    chunk = format_sse_chunk(
        SSEEvent.THOUGHT,
        {"content": "正在查询金华两头乌 PIG001 档案", "step": 1},
    )
    assert chunk.startswith("event: thought\n")
    assert "正在查询金华两头乌 PIG001 档案" in chunk
    assert "\\u" not in chunk  # UTF-8 text, no Unicode escaping


def test_sse_encoder_lifecycle():
    encoder = SSEStreamEncoder(session_id="sess_01", trace_id="tr_01")
    
    thought_chunk = encoder.encode_thought("分析意图")
    assert "event: thought" in thought_chunk
    assert "分析意图" in thought_chunk

    action_chunk = encoder.encode_action("get_single_pig_snapshot", {"pig_id": "PIG001"})
    assert "event: action" in action_chunk
    assert "get_single_pig_snapshot" in action_chunk

    obs_chunk = encoder.encode_observation("get_single_pig_snapshot", {"weight": 38.2})
    assert "event: observation" in obs_chunk

    approval_chunk = encoder.encode_approval_required({"ticket_id": "tkt_123", "action": "fan_start"})
    assert "event: approval_required" in approval_chunk

    final_chunk = encoder.encode_final_answer("生猪 PIG001 生长状态正常。")
    assert "event: final_answer" in final_chunk


@pytest.mark.asyncio
async def test_build_sse_response_stream():
    async def mock_agent_events():
        yield {"type": "thought", "data": {"content": "步骤1：识别猪只耳标"}}
        yield {"type": "action", "data": {"tool_name": "get_single_pig_snapshot", "arguments": {"pig_id": "PIG001"}}}
        yield {"type": "observation", "data": {"tool_name": "get_single_pig_snapshot", "result": {"weight": 38.5}}}
        yield {"type": "final_answer", "data": {"content": "查询成功，生猪体征优良。"}}

    stream = build_sse_response_stream(mock_agent_events(), session_id="sess_test", trace_id="tr_test")
    chunks = []
    async for chunk in stream:
        chunks.append(chunk)

    assert len(chunks) == 5  # 4 events + 1 end
    assert "event: thought" in chunks[0]
    assert "event: action" in chunks[1]
    assert "event: observation" in chunks[2]
    assert "event: final_answer" in chunks[3]
    assert "event: end" in chunks[4]


def test_determine_engine_route():
    # Explicit DSH
    assert determine_engine_route({"X-PigBot-Engine": "dsh"}) == AgentEngineType.DSH
    # Explicit Legacy
    assert determine_engine_route({"X-PigBot-Engine": "legacy"}) == AgentEngineType.LEGACY
    # Default without header
    assert determine_engine_route({}) == AgentEngineType.DSH


def test_normalize_incoming_request_web_and_qq(dev_header_auth_mode):
    """Payload canonicalization across channels (dev-header identity mode)."""
    # Web JSON payload
    req_web = normalize_incoming_request(
        {"message": "预测 PIG001 接下来 30 天体重"},
        {"X-User-ID": "farmer_li", "X-Tenant-ID": "tenant_jinhua", "X-Role": "FARMER"},
    )
    assert req_web.prompt == "预测 PIG001 接下来 30 天体重"
    assert req_web.security_context.user_id == "farmer_li"
    assert req_web.security_context.tenant_id == "tenant_jinhua"

    # QQ payload
    req_qq = normalize_incoming_request(
        {"query": "看看金华两头乌环境指标", "channel": "qq"},
        {"X-User-ID": "qq_user_888", "X-Channel": "qq"},
    )
    assert req_qq.prompt == "看看金华两头乌环境指标"
    assert req_qq.security_context.channel == "qq"


def test_normalize_incoming_request_jwt_channel_binding(jwt_auth_mode):
    """
    In strict mode the channel comes from the signed claim; an X-Channel header
    may refine presentation but identity fields must stay token-derived.
    """
    token = mint_token(
        user_id="qq_user_888",
        tenant_id="tenant_jinhua",
        role="FARMER",
        channel="qq",
        secret=jwt_auth_mode,
    )
    req = normalize_incoming_request(
        {"query": "看看金华两头乌环境指标"},
        {"Authorization": f"Bearer {token}", "X-User-ID": "spoofed_admin", "X-Role": "ADMIN"},
    )
    assert req.security_context.user_id == "qq_user_888", "header must not override token identity"
    assert req.security_context.role == "FARMER", "header must not escalate role"
    assert req.security_context.channel == "qq"
    assert req.security_context.is_verified is True

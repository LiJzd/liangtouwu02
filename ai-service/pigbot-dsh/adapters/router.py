# -*- coding: utf-8 -*-
"""
PigBot DSH - Multi-Channel Normalizer & A/B Routing Controller
==============================================================
Normalizes diverse channel inputs (Web, QQ, Voice, API) into a unified request format,
and manages dynamic A/B engine routing (DSH vs Legacy Social Gateway) via `X-PigBot-Engine`.
"""

from __future__ import annotations

import logging
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field

try:
    from ..security.tenant_context import TenantSecurityContext, extract_tenant_context_from_headers
except (ImportError, ValueError):
    from security.tenant_context import TenantSecurityContext, extract_tenant_context_from_headers

logger = logging.getLogger("pigbot_dsh.adapters.router")


class AgentEngineType(str, Enum):
    DSH = "dsh"
    LEGACY = "legacy"


class ChannelRequest(BaseModel):
    """Raw incoming channel request payload."""
    channel: str = Field(default="web", description="渠道类型: web, qq, voice, api")
    user_id: str = Field(..., description="外部用户 ID")
    message: str = Field(default="", description="用户文本输入")
    image_urls: List[str] = Field(default_factory=list, description="图片链接列表")
    audio_path: Optional[str] = Field(default=None, description="语音临时音频文件路径")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="透传元数据")

    model_config = ConfigDict(extra="ignore")


class NormalizedAgentRequest(BaseModel):
    """Unified normalized agent request."""
    session_id: str = Field(..., description="统一会话 ID")
    prompt: str = Field(..., description="规范化后的提示词文本")
    security_context: TenantSecurityContext = Field(..., description="安全上下文")
    image_urls: List[str] = Field(default_factory=list)
    audio_path: Optional[str] = Field(default=None)
    metadata: Dict[str, Any] = Field(default_factory=dict)

    model_config = ConfigDict(extra="ignore")


def determine_engine_route(
    headers: Dict[str, str],
    default_engine: AgentEngineType = AgentEngineType.DSH,
) -> AgentEngineType:
    """
    Inspects `X-PigBot-Engine` header for A/B testing and progressive rollout.
    Allowed values: 'dsh' or 'legacy'. Defaults to 'dsh'.
    """
    h = {k.lower(): v.lower() for k, v in headers.items()}
    engine_val = h.get("x-pigbot-engine", "").strip()

    if engine_val == "legacy":
        return AgentEngineType.LEGACY
    if engine_val == "dsh":
        return AgentEngineType.DSH

    return default_engine


def normalize_incoming_request(
    request_data: Dict[str, Any],
    headers: Dict[str, str],
) -> NormalizedAgentRequest:
    """
    Extracts security context from headers and canonicalizes payload into NormalizedAgentRequest.
    """
    sec_context = extract_tenant_context_from_headers(headers)
    user_id = sec_context.user_id
    session_id = headers.get("X-Session-ID") or request_data.get("session_id") or f"sess_{user_id}"

    # Extract text from various field naming conventions
    prompt_text = (
        request_data.get("message")
        or request_data.get("prompt")
        or request_data.get("query")
        or request_data.get("text")
        or ""
    ).strip()

    # Handle structured message array if present
    if not prompt_text and "messages" in request_data:
        messages_list = request_data.get("messages", [])
        if isinstance(messages_list, list) and messages_list:
            last_msg = messages_list[-1]
            if isinstance(last_msg, dict):
                prompt_text = str(last_msg.get("content", "")).strip()

    image_urls = request_data.get("image_urls", [])
    if not isinstance(image_urls, list):
        image_urls = [str(image_urls)]

    audio_path = request_data.get("audio_path")
    metadata = request_data.get("metadata", {})

    return NormalizedAgentRequest(
        session_id=session_id,
        prompt=prompt_text,
        security_context=sec_context,
        image_urls=image_urls,
        audio_path=audio_path,
        metadata=metadata,
    )


class UnifiedAgentRouter:
    """
    High-level router dispatching requests to DSH Runtime or Legacy Social Gateway.
    """
    def __init__(self, dsh_engine: Any = None, legacy_gateway_app: Any = None):
        self.dsh_engine = dsh_engine
        self.legacy_gateway_app = legacy_gateway_app

    async def handle_turn(
        self,
        request_data: Dict[str, Any],
        headers: Dict[str, str],
    ) -> Dict[str, Any]:
        """
        Routes the single turn request to appropriate engine.
        """
        engine_type = determine_engine_route(headers)
        normalized = normalize_incoming_request(request_data, headers)

        if engine_type == AgentEngineType.LEGACY and self.legacy_gateway_app:
            logger.info(f"[ROUTER] Routing session {normalized.session_id} to LEGACY Social Gateway")
            from v1.logic.social_gateway.schemas import UnifiedIncomingMessage, GatewayState
            msg = UnifiedIncomingMessage(
                channel=normalized.security_context.channel,
                external_user_id=normalized.security_context.user_id,
                raw_text=normalized.prompt,
                image_urls=normalized.image_urls,
                metadata=normalized.metadata,
            )
            state = GatewayState(
                trace_id=f"leg_{normalized.session_id}",
                message=msg,
                user_id=normalized.security_context.user_id,
                tenant_id=normalized.security_context.tenant_id,
            )
            result = await self.legacy_gateway_app.ainvoke(state)
            return {
                "engine": "legacy",
                "success": result.get("execution_success", True),
                "reply": result.get("final_reply", ""),
                "data": result.get("execution_result"),
                "trace_id": result.get("trace_id"),
            }

        # Default: DSH Runtime
        logger.info(f"[ROUTER] Routing session {normalized.session_id} to DSH Runtime")
        if self.dsh_engine:
            return await self.dsh_engine.run_turn(
                session_id=normalized.session_id,
                prompt=normalized.prompt,
                user_id=normalized.security_context.user_id,
                tenant_id=normalized.security_context.tenant_id,
                role=normalized.security_context.role,
                channel=normalized.security_context.channel,
            )

        return {
            "engine": "dsh",
            "success": True,
            "reply": f"DSH Runtime processed: {normalized.prompt}",
            "session_id": normalized.session_id,
        }

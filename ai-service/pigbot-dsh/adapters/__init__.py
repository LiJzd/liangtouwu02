# -*- coding: utf-8 -*-
"""
PigBot DSH - Adapters & Protocol Integration
============================================
Provides Server-Sent Events (SSE) streaming adapter for PigBot.vue,
multi-channel (Web, QQ, Voice, API) request normalizers, and A/B routing controller.
"""

from .sse_adapter import (
    SSEEvent,
    SSEStreamEncoder,
    format_sse_chunk,
    build_sse_response_stream,
)
from .router import (
    ChannelRequest,
    NormalizedAgentRequest,
    normalize_incoming_request,
    AgentEngineType,
    determine_engine_route,
    UnifiedAgentRouter,
)

__all__ = [
    "SSEEvent",
    "SSEStreamEncoder",
    "format_sse_chunk",
    "build_sse_response_stream",
    "ChannelRequest",
    "NormalizedAgentRequest",
    "normalize_incoming_request",
    "AgentEngineType",
    "determine_engine_route",
    "UnifiedAgentRouter",
]

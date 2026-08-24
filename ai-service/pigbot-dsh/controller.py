# -*- coding: utf-8 -*-
"""
PigBot DSH - FastAPI Controller & Endpoints
===========================================
Mounts REST and Server-Sent Events (SSE) streaming endpoints for DSH Runtime:
1. POST /api/v1/dsh/handle: Standard REST turn handler (compatible with PigBot UI)
2. GET /api/v1/dsh/stream: Real-time SSE event stream for thinking chain and trace visualization
3. POST /api/v1/dsh/approval/confirm: IoT L3 hardware action confirmation endpoint
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Header, Query, Request, status
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

try:
    from .runtime.agent_loop import DSHAgentLoop, global_agent_loop
    from .runtime.context import ExecutionContext
    from .security.tenant_context import (
        TenantSecurityContext,
        extract_tenant_context_from_headers,
        CrossTenantAccessAttemptError,
        TenantAccessDeniedError,
    )
    from .security.approval_gate import (
        global_approval_gate,
        ApprovalReceipt,
        InvalidTicketError,
        TicketExpiredError,
        InvalidReceiptError,
        ApprovalGateError,
    )
    from .adapters.sse_adapter import SSEStreamEncoder, build_sse_response_stream, format_sse_chunk, SSEEvent
    from .adapters.router import normalize_incoming_request
except (ImportError, ValueError):
    from runtime.agent_loop import DSHAgentLoop, global_agent_loop
    from runtime.context import ExecutionContext
    from security.tenant_context import (
        TenantSecurityContext,
        extract_tenant_context_from_headers,
        CrossTenantAccessAttemptError,
        TenantAccessDeniedError,
    )
    from security.approval_gate import (
        global_approval_gate,
        ApprovalReceipt,
        InvalidTicketError,
        TicketExpiredError,
        InvalidReceiptError,
        ApprovalGateError,
    )
    from adapters.sse_adapter import SSEStreamEncoder, build_sse_response_stream, format_sse_chunk, SSEEvent
    from adapters.router import normalize_incoming_request

logger = logging.getLogger("pigbot_dsh.controller")
router = APIRouter()


class DSHHandleRequest(BaseModel):
    message: str = Field(default="", description="用户文本输入")
    channel: str = Field(default="web", description="调用渠道: web, qq, voice, api")
    session_id: Optional[str] = Field(default=None, description="会话标识")
    image_urls: List[str] = Field(default_factory=list, description="图片链接")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="元数据")

    model_config = ConfigDict(extra="ignore")


class DSHHandleResponse(BaseModel):
    success: bool = Field(default=True)
    reply: str = Field(..., description="系统最终答复")
    data: Optional[Any] = Field(default=None)
    cards: List[Dict[str, Any]] = Field(default_factory=list)
    curve_data: Optional[Dict[str, Any]] = Field(default=None)
    error_code: Optional[str] = Field(default=None)
    trace_id: Optional[str] = Field(default=None)
    session_id: Optional[str] = Field(default=None)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ApprovalConfirmRequest(BaseModel):
    ticket_id: str = Field(..., description="挂起的工单 ID")
    granted: bool = Field(default=True, description="是否确认批准")
    reason: Optional[str] = Field(default=None, description="审批附言")

    model_config = ConfigDict(extra="ignore")


@router.post("/handle", response_model=DSHHandleResponse)
async def dsh_handle_endpoint(request: Request):
    """
    Standard REST turn endpoint for PigBot DSH.
    """
    headers = dict(request.headers)
    try:
        sec_context = extract_tenant_context_from_headers(headers)
    except TenantAccessDeniedError as e:
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"code": 401, "message": str(e)},
        )

    content_type = headers.get("content-type", "")
    request_data = {}
    if "multipart/form-data" in content_type:
        form = await request.form()
        request_data = dict(form)
        if "message" in form:
            request_data["message"] = str(form.get("message"))
    else:
        try:
            request_data = await request.json()
        except Exception:
            request_data = {}

    normalized = normalize_incoming_request(request_data, headers)

    try:
        # Run turn in DSH Agent Loop
        result = await global_agent_loop.run_turn(
            session_id=normalized.session_id,
            prompt=normalized.prompt,
            user_id=sec_context.user_id,
            tenant_id=sec_context.tenant_id,
            role=sec_context.role,
            channel=sec_context.channel,
        )

        return DSHHandleResponse(
            success=result.get("success", True),
            reply=result.get("reply", "处理完成"),
            data=result.get("data"),
            cards=result.get("cards", []),
            curve_data=result.get("curve_data"),
            error_code=result.get("error_code"),
            trace_id=result.get("trace_id"),
            session_id=normalized.session_id,
            metadata=result.get("metadata", {}),
        )
    except CrossTenantAccessAttemptError as e:
        logger.warning(f"[DSH SECURITY BLOCKED] {e}")
        return DSHHandleResponse(
            success=False,
            reply=f"安全阻断：无权跨租户访问资源 ({str(e)})",
            error_code="CROSS_TENANT_FORBIDDEN",
            session_id=normalized.session_id,
        )
    except Exception as e:
        logger.exception("Error executing DSH agent loop turn")
        return DSHHandleResponse(
            success=False,
            reply=f"智能体执行异常: {str(e)}",
            error_code="INTERNAL_AGENT_ERROR",
            session_id=normalized.session_id,
        )


@router.get("/stream")
async def dsh_stream_endpoint(
    request: Request,
    message: str = Query(..., description="提问内容"),
    session_id: Optional[str] = Query(default=None, description="会话ID"),
):
    """
    Server-Sent Events (SSE) real-time streaming endpoint for PigBot.vue.
    Emits thought, action, observation, approval_required, and final_answer events.
    """
    headers = dict(request.headers)
    try:
        sec_context = extract_tenant_context_from_headers(headers)
    except TenantAccessDeniedError as e:
        return JSONResponse(status_code=401, content={"message": str(e)})

    sess_id = session_id or f"sess_{sec_context.user_id}"

    async def event_generator():
        # Stream events from global agent loop
        async for event in global_agent_loop.stream_turn(
            session_id=sess_id,
            prompt=message,
            user_id=sec_context.user_id,
            tenant_id=sec_context.tenant_id,
            role=sec_context.role,
            channel=sec_context.channel,
        ):
            yield event

    stream = build_sse_response_stream(event_generator(), session_id=sess_id, trace_id=f"tr_{sess_id}")
    return StreamingResponse(stream, media_type="text/event-stream")


@router.post("/approval/confirm")
async def dsh_confirm_approval(request: Request, body: ApprovalConfirmRequest):
    """
    Validates cryptographic receipt and authorizes execution of pending L3 IoT device control.
    """
    headers = dict(request.headers)
    try:
        sec_context = extract_tenant_context_from_headers(headers)
    except TenantAccessDeniedError as e:
        return JSONResponse(status_code=401, content={"message": str(e)})

    try:
        receipt = global_approval_gate.generate_receipt(
            ticket_id=body.ticket_id,
            approver_user_id=sec_context.user_id,
            granted=body.granted,
            reason=body.reason,
        )
        consumed_ticket = global_approval_gate.validate_and_consume(receipt)
        
        # Execute actual IoT hardware action if granted
        return {
            "success": True,
            "message": "Approval verified and action authorized.",
            "ticket_id": consumed_ticket.ticket_id,
            "status": consumed_ticket.status.value,
        }
    except (InvalidTicketError, TicketExpiredError, InvalidReceiptError, ApprovalGateError) as e:
        logger.warning(f"[APPROVAL FAILED] {e}")
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"success": False, "error": str(e)},
        )

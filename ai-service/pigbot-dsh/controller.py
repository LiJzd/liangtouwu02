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
        ApprovalStatus,
        InvalidTicketError,
        TicketExpiredError,
        InvalidReceiptError,
        ApprovalGateError,
        UnauthorizedApproverError,
    )
    from .tools.contracts import SecurityContext
    from .tools.registry import global_tool_registry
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
        ApprovalStatus,
        InvalidTicketError,
        TicketExpiredError,
        InvalidReceiptError,
        ApprovalGateError,
        UnauthorizedApproverError,
    )
    from tools.contracts import SecurityContext
    from tools.registry import global_tool_registry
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


def _auth_failure_response(error: TenantAccessDeniedError) -> JSONResponse:
    """
    Turn an authentication failure into a response the client can act on.

    401 tells the frontend interceptor to drop the stored token and send the
    user to the login page. That is right when the credential is bad, and wrong
    when we merely could not check it: a few seconds of backend unavailability
    would log every active user out, and the re-login they are pushed into needs
    that same backend to succeed.

    So an infrastructure fault answers 503 instead. The request is still
    refused -- the token is not honoured while its status is unknown -- but the
    session survives and a retry works once the backend is back.
    """
    if error.retryable:
        logger.error("[AUTH] Refusing request, credential status unknown: %s", error)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "code": 503,
                "message": "暂时无法确认登录状态，请稍后重试",
                "retryable": True,
            },
            headers={"Retry-After": "5"},
        )
    return JSONResponse(
        status_code=status.HTTP_401_UNAUTHORIZED,
        content={"code": 401, "message": str(error)},
    )


@router.post("/handle", response_model=DSHHandleResponse)
async def dsh_handle_endpoint(request: Request):
    """
    Standard REST turn endpoint for PigBot DSH.
    """
    headers = dict(request.headers)
    try:
        sec_context = extract_tenant_context_from_headers(headers)
    except TenantAccessDeniedError as e:
        return _auth_failure_response(e)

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
        return _auth_failure_response(e)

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
        return _auth_failure_response(e)

    try:
        # 1. Record the human decision. The gate checks that this approver is
        #    entitled to decide this ticket: right role, same tenant, and (when
        #    the two-person rule is on) not the requester themselves.
        receipt = global_approval_gate.generate_receipt(
            ticket_id=body.ticket_id,
            approver_user_id=sec_context.user_id,
            granted=body.granted,
            reason=body.reason,
            approver_role=sec_context.role,
            approver_tenant_id=sec_context.tenant_id,
        )
    except UnauthorizedApproverError as e:
        logger.warning(
            "[APPROVAL DENIED] approver=%s tenant=%s ticket=%s: %s",
            sec_context.user_id, sec_context.tenant_id, body.ticket_id, e,
        )
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"success": False, "error": str(e)},
        )
    except (InvalidTicketError, TicketExpiredError, InvalidReceiptError, ApprovalGateError) as e:
        logger.warning(f"[APPROVAL FAILED] {e}")
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"success": False, "error": str(e)},
        )

    ticket = global_approval_gate.store.get(body.ticket_id)

    if not body.granted:
        return {
            "success": True,
            "message": "Approval rejected. No action was executed.",
            "ticket_id": body.ticket_id,
            "status": ApprovalStatus.REJECTED.value,
            "executed": False,
        }

    # 2. Execute the approved action.
    #
    # This endpoint previously called `validate_and_consume()` and returned
    # "action authorized" without running anything — which both spent the
    # ticket's single use and left the operator believing the hardware had
    # moved. The approval is only meaningful if it actuates.
    approval_token = global_approval_gate.issue_token(receipt)
    try:
        result = await global_tool_registry.execute(
            tool_name=ticket.action,
            arguments={**ticket.parameters, "approval_token": approval_token},
            context=SecurityContext(
                tenant_id=ticket.tenant_id,
                # Acts as the original requester, not the approver: the action was
                # requested by them and the audit trail must show that, while the
                # approver is recorded on the receipt.
                user_id=ticket.user_id,
                # The approver's role carries the authority for this execution.
                # `TenantSecurityContext` exposes only the canonical `role`; the
                # legacy `roles` list is derived from it.
                role=sec_context.role,
                permissions=list(sec_context.permissions or []),
                channel=sec_context.channel,
                is_verified=sec_context.is_verified,
            ),
        )
    except Exception as exc:  # pragma: no cover - defensive
        logger.exception("[APPROVAL EXECUTE] Unhandled error for ticket %s", body.ticket_id)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "success": False,
                "error": f"Approved action failed to execute: {exc}",
                "ticket_id": body.ticket_id,
                "executed": False,
            },
        )

    if not result.success:
        logger.warning(
            "[APPROVAL EXECUTE] ticket=%s tool=%s failed: %s (%s)",
            body.ticket_id, ticket.action, result.error_message, result.error_code,
        )
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content={
                "success": False,
                "error": result.error_message,
                "error_code": result.error_code,
                "ticket_id": body.ticket_id,
                "executed": False,
            },
        )

    logger.info(
        "[APPROVAL EXECUTE] ticket=%s tool=%s executed by approver=%s",
        body.ticket_id, ticket.action, sec_context.user_id,
    )
    return {
        "success": True,
        "message": "Approval verified and action executed.",
        "ticket_id": body.ticket_id,
        "status": ApprovalStatus.CONSUMED.value,
        "executed": True,
        "result": result.data,
    }

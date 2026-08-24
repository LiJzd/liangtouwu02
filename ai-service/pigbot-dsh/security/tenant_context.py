# -*- coding: utf-8 -*-
"""
PigBot DSH - Multi-Tenant Zero-Trust Context Manager
===================================================
Provides immutable tenant context, ContextVar thread-local/coroutine isolation,
FastAPI header extraction, and strict cross-tenant access violation guards (Case S13).
"""

from __future__ import annotations

import contextvars
import logging
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field

logger = logging.getLogger("pigbot_dsh.security.tenant_context")

# ContextVar storing current coroutine's TenantSecurityContext
_CURRENT_TENANT_CONTEXT: contextvars.ContextVar[Optional[TenantSecurityContext]] = contextvars.ContextVar(
    "current_tenant_context", default=None
)


class TenantAccessDeniedError(Exception):
    """Raised when request lacks valid authentication or tenant credentials."""
    def __init__(self, message: str = "Tenant access denied: missing or invalid credentials"):
        super().__init__(message)


class CrossTenantAccessAttemptError(Exception):
    """Raised when a user attempts to access or mutate resources belonging to another tenant (Case S13)."""
    def __init__(self, user_tenant: str, target_tenant: str, resource_id: Optional[str] = None):
        msg = f"SECURITY ALERT: Cross-tenant access violation blocked! User tenant '{user_tenant}' attempted to access target tenant '{target_tenant}'"
        if resource_id:
            msg += f" on resource '{resource_id}'"
        super().__init__(msg)
        self.user_tenant = user_tenant
        self.target_tenant = target_tenant
        self.resource_id = resource_id


class TenantSecurityContext(BaseModel):
    """
    Immutable Security Context injected by Gateway/FastAPI middleware.
    LLM and Tools are strictly forbidden from fabricating or overriding these values.
    """
    user_id: str = Field(..., description="统一认证用户 ID (如 'user_admin', 'farmer_001')")
    tenant_id: str = Field(..., description="隔离租户标识符 (如 'tenant_jinhua_01')")
    role: str = Field(default="FARMER", description="用户角色: ADMIN, VET, TECHNICIAN, FARMER, GUEST")
    channel: str = Field(default="web", description="请求来源渠道: web, qq, voice, api")
    permissions: List[str] = Field(default_factory=list, description="细粒度权限列表")
    is_authenticated: bool = Field(default=True, description="是否已通过身份认证")
    client_ip: Optional[str] = Field(default=None, description="请求客户端 IP")
    session_id: Optional[str] = Field(default=None, description="关联会话 ID")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="安全上下文扩展元数据")

    model_config = ConfigDict(extra="forbid", frozen=True)

    def validate_target_tenant(self, target_tenant_id: str, resource_id: Optional[str] = None) -> None:
        """
        Hard gate: Validates that target resource belongs to current user's tenant.
        Raises CrossTenantAccessAttemptError if mismatch occurs (unless user is ADMIN).
        """
        if not target_tenant_id:
            return
        if self.role.upper() == "ADMIN":
            return
        if self.tenant_id != target_tenant_id:
            logger.warning(
                f"[SECURITY BLOCKED] Cross-tenant violation: user={self.user_id} (tenant={self.tenant_id}) "
                f"attempted to access target_tenant={target_tenant_id} (resource={resource_id})"
            )
            raise CrossTenantAccessAttemptError(
                user_tenant=self.tenant_id,
                target_tenant=target_tenant_id,
                resource_id=resource_id,
            )


def get_current_tenant_context() -> Optional[TenantSecurityContext]:
    """Retrieve the TenantSecurityContext bound to the current async execution context."""
    return _CURRENT_TENANT_CONTEXT.get()


def set_current_tenant_context(context: Optional[TenantSecurityContext]) -> contextvars.Token:
    """Set the TenantSecurityContext for the current async execution context."""
    return _CURRENT_TENANT_CONTEXT.set(context)


def extract_tenant_context_from_headers(headers: Dict[str, str]) -> TenantSecurityContext:
    """
    Extracts and validates TenantSecurityContext from incoming HTTP/SSE headers.
    Enforces presence of X-User-ID.
    """
    # Normalize header keys to lowercase
    h = {k.lower(): v for k, v in headers.items()}
    user_id = h.get("x-user-id")
    if not user_id:
        raise TenantAccessDeniedError("Missing mandatory 'X-User-ID' security header")

    tenant_id = h.get("x-tenant-id")
    if not tenant_id:
        # Default fallback convention or derive from user_id
        if user_id.startswith("tenant_"):
            tenant_id = user_id
        elif "_" in user_id:
            tenant_id = f"tenant_{user_id.split('_')[0]}"
        else:
            tenant_id = "tenant_default"

    role = h.get("x-role", "FARMER").upper()
    channel = h.get("x-channel", "web").lower()
    client_ip = h.get("x-forwarded-for") or h.get("x-real-ip")
    session_id = h.get("x-session-id")

    return TenantSecurityContext(
        user_id=user_id,
        tenant_id=tenant_id,
        role=role,
        channel=channel,
        is_authenticated=True,
        client_ip=client_ip,
        session_id=session_id,
    )

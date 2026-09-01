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

try:
    from .auth import (
        AuthenticationError,
        AuthConfigurationError,
        VerifiedIdentity,
        authenticate_headers,
    )
except ImportError:  # pragma: no cover - direct-module import fallback
    from auth import (  # type: ignore[no-redef]
        AuthenticationError,
        AuthConfigurationError,
        VerifiedIdentity,
        authenticate_headers,
    )

logger = logging.getLogger("pigbot_dsh.security.tenant_context")

# ContextVar storing current coroutine's TenantSecurityContext
_CURRENT_TENANT_CONTEXT: contextvars.ContextVar[Optional[TenantSecurityContext]] = contextvars.ContextVar(
    "current_tenant_context", default=None
)


class TenantAccessDeniedError(Exception):
    """
    Raised when request lacks valid authentication or tenant credentials.

    Carries the underlying `reason` so callers can separate "this credential is
    bad" from "we could not check it". Both refuse the request, but only the
    first means the client should log in again: clearing the token on a
    transient backend outage logs the user out of a session that was fine, and
    the re-login cannot succeed while that same backend is down.
    """

    #: Reasons that indicate an infrastructure fault rather than a bad credential.
    RETRYABLE_REASONS = frozenset({"denylist_unavailable"})

    def __init__(
        self,
        message: str = "Tenant access denied: missing or invalid credentials",
        reason: Optional[str] = None,
    ):
        super().__init__(message)
        self.reason = reason

    @property
    def retryable(self) -> bool:
        """Whether the caller should retry with the same credential."""
        return self.reason in self.RETRYABLE_REASONS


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
    is_verified: bool = Field(
        default=False,
        description="身份是否经由签名 Token 密码学验证（dev_insecure_headers 模式下为 False）",
    )
    auth_mode: str = Field(default="jwt", description="认证模式: jwt | dev_insecure_headers")
    client_ip: Optional[str] = Field(default=None, description="请求客户端 IP")
    session_id: Optional[str] = Field(default=None, description="关联会话 ID")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="安全上下文扩展元数据")

    model_config = ConfigDict(extra="forbid", frozen=True)

    def validate_target_tenant(self, target_tenant_id: str, resource_id: Optional[str] = None) -> None:
        """
        Hard gate: Validates that target resource belongs to current user's tenant.

        ADMIN retains a deliberate cross-tenant read path for platform operators.
        That is only safe because `role` now originates from a signed token claim
        rather than a client-supplied header; every use is audit-logged.
        """
        if not target_tenant_id:
            return
        if self.role.upper() == "ADMIN":
            if self.tenant_id != target_tenant_id:
                logger.warning(
                    "[AUDIT][CROSS-TENANT] ADMIN override: user=%s home_tenant=%s "
                    "target_tenant=%s resource=%s verified=%s",
                    self.user_id,
                    self.tenant_id,
                    target_tenant_id,
                    resource_id,
                    self.is_verified,
                )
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


def context_from_identity(
    identity: VerifiedIdentity,
    headers: Optional[Dict[str, str]] = None,
) -> TenantSecurityContext:
    """
    Project a cryptographically verified identity into a TenantSecurityContext.

    Only transport metadata (client IP, session id) is read from headers here.
    Identity and privilege fields come exclusively from the verified token.
    """
    h = {str(k).lower(): v for k, v in (headers or {}).items()}
    return TenantSecurityContext(
        user_id=identity.user_id,
        tenant_id=identity.tenant_id,
        role=identity.role,
        channel=identity.channel,
        permissions=list(identity.permissions),
        is_authenticated=True,
        is_verified=identity.verified,
        auth_mode=identity.auth_mode,
        client_ip=h.get("x-forwarded-for") or h.get("x-real-ip"),
        session_id=h.get("x-session-id"),
    )


def extract_tenant_context_from_headers(headers: Dict[str, str]) -> TenantSecurityContext:
    """
    Build a TenantSecurityContext from inbound headers by *verifying* credentials.

    In the default `jwt` auth mode this requires a valid `Authorization: Bearer`
    token; user_id / tenant_id / role are read from signed claims and can no
    longer be asserted by the caller. Raises TenantAccessDeniedError when no
    valid identity can be established, preserving the previous error contract.
    """
    try:
        identity = authenticate_headers(headers or {})
    except AuthenticationError as exc:
        raise TenantAccessDeniedError(
            str(exc), reason=getattr(exc, "reason", None)
        ) from exc
    except AuthConfigurationError as exc:
        # Misconfiguration must never degrade into "allow"; surface it loudly.
        logger.error("[AUTH] Authentication is misconfigured: %s", exc)
        raise TenantAccessDeniedError(f"Authentication misconfigured: {exc}") from exc

    return context_from_identity(identity, headers)

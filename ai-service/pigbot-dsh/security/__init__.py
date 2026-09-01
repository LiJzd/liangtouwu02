# -*- coding: utf-8 -*-
"""
PigBot DSH - Security & Governance Module
=========================================
Implements multi-tenant zero-trust isolation, role-based access control (RBAC),
and high-risk (L3) IoT hardware action approval hard gates with HMAC verification.
"""

from .auth import (
    AUTH_MODE_DEV_HEADERS,
    AUTH_MODE_JWT,
    AuthConfigurationError,
    AuthenticationError,
    VerifiedIdentity,
    authenticate_headers,
    get_auth_mode,
    is_production,
    mint_token,
    normalize_role,
    verify_token,
)
from .tenant_context import (
    TenantSecurityContext,
    context_from_identity,
    get_current_tenant_context,
    set_current_tenant_context,
    TenantAccessDeniedError,
    CrossTenantAccessAttemptError,
)
from .token_denylist import (
    HttpIntrospectionDenylist,
    NullTokenDenylist,
    TokenDenylist,
    TokenDenylistUnavailableError,
    get_token_denylist,
    reset_token_denylist,
    set_token_denylist,
)
from .rbac import (
    UserRole,
    PermissionMatrix,
    check_tool_permission,
    InsufficientPermissionError,
)
from .approval_gate import (
    IoTApprovalGate,
    ApprovalTicket,
    ApprovalReceipt,
    ApprovalGateError,
    InvalidTicketError,
    TicketExpiredError,
    InvalidReceiptError,
)

__all__ = [
    "AUTH_MODE_JWT",
    "AUTH_MODE_DEV_HEADERS",
    "AuthConfigurationError",
    "AuthenticationError",
    "VerifiedIdentity",
    "authenticate_headers",
    "get_auth_mode",
    "is_production",
    "mint_token",
    "normalize_role",
    "verify_token",
    "HttpIntrospectionDenylist",
    "NullTokenDenylist",
    "TokenDenylist",
    "TokenDenylistUnavailableError",
    "get_token_denylist",
    "reset_token_denylist",
    "set_token_denylist",
    "TenantSecurityContext",
    "context_from_identity",
    "get_current_tenant_context",
    "set_current_tenant_context",
    "TenantAccessDeniedError",
    "CrossTenantAccessAttemptError",
    "UserRole",
    "PermissionMatrix",
    "check_tool_permission",
    "InsufficientPermissionError",
    "IoTApprovalGate",
    "ApprovalTicket",
    "ApprovalReceipt",
    "ApprovalGateError",
    "InvalidTicketError",
    "TicketExpiredError",
    "InvalidReceiptError",
]

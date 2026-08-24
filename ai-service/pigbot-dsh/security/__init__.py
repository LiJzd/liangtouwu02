# -*- coding: utf-8 -*-
"""
PigBot DSH - Security & Governance Module
=========================================
Implements multi-tenant zero-trust isolation, role-based access control (RBAC),
and high-risk (L3) IoT hardware action approval hard gates with HMAC verification.
"""

from .tenant_context import (
    TenantSecurityContext,
    get_current_tenant_context,
    set_current_tenant_context,
    TenantAccessDeniedError,
    CrossTenantAccessAttemptError,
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
    "TenantSecurityContext",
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

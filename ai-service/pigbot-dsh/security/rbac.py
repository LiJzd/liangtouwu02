# -*- coding: utf-8 -*-
"""
PigBot DSH - Role-Based Access Control (RBAC)
==============================================
Enforces fine-grained tool authorization matrix based on user roles and risk tiers.
"""

from __future__ import annotations

import logging
from enum import Enum
from typing import Dict, List, Optional, Set
from pydantic import BaseModel

logger = logging.getLogger("pigbot_dsh.security.rbac")


class UserRole(str, Enum):
    ADMIN = "ADMIN"
    VET = "VET"
    TECHNICIAN = "TECHNICIAN"
    FARMER = "FARMER"
    GUEST = "GUEST"


class InsufficientPermissionError(Exception):
    """Raised when user role lacks authorization to execute the requested tool."""
    def __init__(self, user_role: str, tool_name: str, required_tier: str):
        super().__init__(
            f"Permission Denied: User role '{user_role}' is not authorized to invoke tool '{tool_name}' (Tier: {required_tier})"
        )
        self.user_role = user_role
        self.tool_name = tool_name
        self.required_tier = required_tier


class PermissionMatrix:
    """
    Authorization rule matrix mapping Roles to allowed Tool Risk Levels and specific capabilities.
    """
    # Allowed risk levels by role
    ROLE_TIER_PERMISSIONS: Dict[UserRole, Set[str]] = {
        UserRole.ADMIN: {"L0", "L1", "L2", "L3"},
        UserRole.VET: {"L0", "L1"},
        UserRole.TECHNICIAN: {"L0", "L1", "L2", "L3"},
        UserRole.FARMER: {"L0", "L1"},
        UserRole.GUEST: {"L0"},
    }

    # Tool-specific role overrides
    TOOL_ROLE_WHITELIST: Dict[str, Set[UserRole]] = {
        "get_single_pig_snapshot": {UserRole.ADMIN, UserRole.VET, UserRole.TECHNICIAN, UserRole.FARMER, UserRole.GUEST},
        "query_today_environment": {UserRole.ADMIN, UserRole.VET, UserRole.TECHNICIAN, UserRole.FARMER, UserRole.GUEST},
        "query_liangtouwu_knowledge": {UserRole.ADMIN, UserRole.VET, UserRole.TECHNICIAN, UserRole.FARMER, UserRole.GUEST},
        "analyze_pig_disease": {UserRole.ADMIN, UserRole.VET, UserRole.TECHNICIAN, UserRole.FARMER},
        "predict_pig_growth": {UserRole.ADMIN, UserRole.VET, UserRole.TECHNICIAN, UserRole.FARMER},
        "run_farm_inspection": {UserRole.ADMIN, UserRole.VET, UserRole.TECHNICIAN, UserRole.FARMER},
        "generate_daily_briefing": {UserRole.ADMIN, UserRole.VET, UserRole.TECHNICIAN, UserRole.FARMER},
        "control_iot_device": {UserRole.ADMIN, UserRole.TECHNICIAN},
    }

    @classmethod
    def is_authorized(
        cls,
        tool_name: str,
        risk_level: str = "L0",
        user_role: str = "FARMER",
        custom_permissions: Optional[List[str]] = None,
    ) -> bool:
        """
        Check if user is authorized to execute the specified tool.
        """
        try:
            role_enum = UserRole(user_role.upper())
        except ValueError:
            role_enum = UserRole.GUEST

        # 1. Check tool-specific whitelist if present
        if tool_name in cls.TOOL_ROLE_WHITELIST:
            if role_enum in cls.TOOL_ROLE_WHITELIST[tool_name]:
                return True
            # Check explicit custom permission bypass (e.g. "tool:control_iot_device")
            if custom_permissions and f"tool:{tool_name}" in custom_permissions:
                return True
            return False

        # 2. Check risk tier capability
        allowed_tiers = cls.ROLE_TIER_PERMISSIONS.get(role_enum, {"L0"})
        return risk_level.upper() in allowed_tiers


def check_tool_permission(
    tool_name: str,
    risk_level: str = "L0",
    user_role: str = "FARMER",
    custom_permissions: Optional[List[str]] = None,
) -> None:
    """
    Guard function raising InsufficientPermissionError if check fails.
    """
    if not PermissionMatrix.is_authorized(
        tool_name=tool_name,
        risk_level=risk_level,
        user_role=user_role,
        custom_permissions=custom_permissions,
    ):
        raise InsufficientPermissionError(
            user_role=user_role,
            tool_name=tool_name,
            required_tier=risk_level,
        )

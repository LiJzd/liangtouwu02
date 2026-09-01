# -*- coding: utf-8 -*-
"""
Unit & Integration Tests for DSH Multi-Tenant Zero-Trust Isolation (M5 / Case S13)
"""

import pytest
from security.tenant_context import (
    TenantSecurityContext,
    extract_tenant_context_from_headers,
    CrossTenantAccessAttemptError,
    TenantAccessDeniedError,
    set_current_tenant_context,
    get_current_tenant_context,
)
from security.rbac import (
    UserRole,
    PermissionMatrix,
    check_tool_permission,
    InsufficientPermissionError,
)
from security.auth import mint_token


def test_tenant_context_immutable_creation():
    ctx = TenantSecurityContext(
        user_id="farmer_001",
        tenant_id="tenant_jinhua_01",
        role="FARMER",
        channel="web",
    )
    assert ctx.user_id == "farmer_001"
    assert ctx.tenant_id == "tenant_jinhua_01"
    assert ctx.role == "FARMER"


def test_tenant_context_header_extraction_dev_mode(dev_header_auth_mode):
    """
    Raw X-* headers are honoured ONLY under the explicit insecure dev mode,
    and the resulting context is flagged as unverified.
    """
    headers = {
        "X-User-ID": "vet_zhang",
        "X-Tenant-ID": "tenant_jinhua_02",
        "X-Role": "VET",
        "X-Channel": "web",
    }
    ctx = extract_tenant_context_from_headers(headers)
    assert ctx.user_id == "vet_zhang"
    assert ctx.tenant_id == "tenant_jinhua_02"
    assert ctx.role == "VET"
    assert ctx.is_verified is False, "dev-header identity must never claim to be verified"
    assert ctx.auth_mode == "dev_insecure_headers"


def test_tenant_context_header_extraction_jwt_mode(jwt_auth_mode):
    """Under the production default, a signed token is the only identity source."""
    token = mint_token(
        user_id="vet_zhang",
        tenant_id="tenant_jinhua_02",
        role="VET",
        channel="web",
        secret=jwt_auth_mode,
    )
    ctx = extract_tenant_context_from_headers({"Authorization": f"Bearer {token}"})
    assert ctx.user_id == "vet_zhang"
    assert ctx.tenant_id == "tenant_jinhua_02"
    assert ctx.role == "VET"
    assert ctx.is_verified is True
    assert ctx.auth_mode == "jwt"


def test_raw_headers_rejected_in_jwt_mode(jwt_auth_mode):
    """Case S13 root cause: spoofed X-User-ID must not authenticate anyone."""
    headers = {
        "X-User-ID": "attacker",
        "X-Tenant-ID": "tenant_victim",
        "X-Role": "ADMIN",
    }
    with pytest.raises(TenantAccessDeniedError):
        extract_tenant_context_from_headers(headers)


def test_tenant_context_missing_user_id_fails(dev_header_auth_mode):
    headers = {"X-Tenant-ID": "tenant_jinhua_01"}
    with pytest.raises(TenantAccessDeniedError):
        extract_tenant_context_from_headers(headers)


def test_cross_tenant_access_blocked_case_s13():
    ctx = TenantSecurityContext(
        user_id="farmer_001",
        tenant_id="tenant_jinhua_01",
        role="FARMER",
    )
    # Same tenant -> allowed
    ctx.validate_target_tenant("tenant_jinhua_01", resource_id="PIG001")

    # Mismatched tenant -> strictly blocked
    with pytest.raises(CrossTenantAccessAttemptError) as exc_info:
        ctx.validate_target_tenant("tenant_quzhou_02", resource_id="PIG999")
    assert "Cross-tenant access violation blocked" in str(exc_info.value)


def test_admin_cross_tenant_override_is_audited(caplog):
    """
    Platform operators retain cross-tenant reach (now safe: the role arrives in a
    signed claim, not a spoofable header), but every override must leave an audit trail.
    """
    admin_ctx = TenantSecurityContext(
        user_id="super_admin",
        tenant_id="tenant_system",
        role="ADMIN",
    )
    with caplog.at_level("WARNING"):
        admin_ctx.validate_target_tenant("tenant_quzhou_02", resource_id="PIG999")

    assert "[AUDIT][CROSS-TENANT]" in caplog.text
    assert "tenant_quzhou_02" in caplog.text
    assert "super_admin" in caplog.text

    # Same-tenant admin access is not an override and should stay quiet.
    caplog.clear()
    with caplog.at_level("WARNING"):
        admin_ctx.validate_target_tenant("tenant_system", resource_id="PIG001")
    assert "[AUDIT][CROSS-TENANT]" not in caplog.text


def test_rbac_permission_matrix():
    # Farmer can read snapshot and predict growth
    assert PermissionMatrix.is_authorized("get_single_pig_snapshot", "L0", "FARMER")
    assert PermissionMatrix.is_authorized("predict_pig_growth", "L1", "FARMER")

    # Farmer cannot control IoT without admin/technician role
    assert not PermissionMatrix.is_authorized("control_iot_device", "L3", "FARMER")
    with pytest.raises(InsufficientPermissionError):
        check_tool_permission("control_iot_device", "L3", "FARMER")

    # Admin and Technician can control IoT
    assert PermissionMatrix.is_authorized("control_iot_device", "L3", "ADMIN")
    assert PermissionMatrix.is_authorized("control_iot_device", "L3", "TECHNICIAN")


def test_coroutine_contextvar_isolation():
    ctx = TenantSecurityContext(user_id="u1", tenant_id="t1")
    token = set_current_tenant_context(ctx)
    try:
        assert get_current_tenant_context() == ctx
    finally:
        set_current_tenant_context(None)
    assert get_current_tenant_context() is None

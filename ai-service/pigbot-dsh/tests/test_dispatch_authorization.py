# -*- coding: utf-8 -*-
"""
PigBot DSH - Tool dispatch authorization gate
=============================================

Pins the fail-closed guarantees that `ToolRegistry.execute()` enforces before a
handler is ever invoked:

1. No identity supplied at all               -> SECURITY_CONTEXT_REQUIRED
2. Identity present but anonymous sentinels  -> SECURITY_CONTEXT_REQUIRED
3. An opt-in default principal (test/batch harness) is honoured
4. An explicit per-call context overrides the default principal
5. Role resolution fails closed to GUEST when nothing credible was declared
6. A role below the tool's risk tier         -> PERMISSION_DENIED

These are regression tests for the demo-era behaviour where a tool call with no
identity was silently authorized as a permissive anonymous user.
"""

import pytest

from tools.contracts import (
    ANONYMOUS_USER_ID,
    UNSCOPED_TENANT_ID,
    RiskLevel,
    SecurityContext,
    ToolContract,
)
from tools.registry import ToolRegistry


@pytest.fixture
def probe_calls():
    """Records every handler invocation so tests can assert non-execution."""
    return []


@pytest.fixture
def registry_factory(probe_calls):
    """
    Builds a registry holding one L0 probe tool and one L2 probe tool.

    The handler appends to `probe_calls`, so a test can distinguish "refused at
    the gate" from "executed and then failed", which is the exact confusion that
    made an earlier version of these guarantees untestable.
    """

    def _build(default_security_context=None) -> ToolRegistry:
        registry = ToolRegistry(default_security_context=default_security_context)

        async def probe_handler(args, ctx):
            probe_calls.append({"args": args, "ctx": ctx})
            return {"ok": True}

        registry.register_tool(
            ToolContract(
                name="probe_l0",
                description="Read-only probe tool used by authorization tests",
                risk_level=RiskLevel.L0,
            ),
            probe_handler,
        )
        registry.register_tool(
            ToolContract(
                name="probe_l2",
                description="Mutating probe tool used by authorization tests",
                risk_level=RiskLevel.L2,
                side_effects=True,
            ),
            probe_handler,
        )
        return registry

    return _build


class TestIdentityRequired:
    """A tool call must be attributable to a named principal in a named tenant."""

    async def test_identity_less_call_refused(self, registry_factory, probe_calls):
        """A production registry has no default principal, so a bare call is refused."""
        registry = registry_factory()

        result = await registry.execute(tool_name="probe_l0", arguments={})

        assert result.success is False
        assert result.error_code == "SECURITY_CONTEXT_REQUIRED"
        assert probe_calls == [], "handler must not run for an identity-less call"

    async def test_anonymous_sentinel_context_refused(self, registry_factory, probe_calls):
        """
        A bare `SecurityContext()` is *present* but carries the anonymous
        sentinels. It must be refused too: it cannot be tenant-scoped or audited.
        """
        registry = registry_factory()

        result = await registry.execute(
            tool_name="probe_l0", arguments={}, context=SecurityContext()
        )

        assert result.success is False
        assert result.error_code == "SECURITY_CONTEXT_REQUIRED"
        assert probe_calls == []

    @pytest.mark.parametrize(
        "tenant_id,user_id",
        [
            (UNSCOPED_TENANT_ID, "farmer_zhang"),
            ("tenant_jinhua", ANONYMOUS_USER_ID),
            ("", "farmer_zhang"),
            ("tenant_jinhua", ""),
        ],
    )
    async def test_half_identified_context_refused(
        self, registry_factory, probe_calls, tenant_id, user_id
    ):
        """Both halves of (tenant, user) are required; neither alone is enough."""
        registry = registry_factory()
        ctx = SecurityContext(
            tenant_id=tenant_id, user_id=user_id, roles=["admin"]
        )

        result = await registry.execute(tool_name="probe_l0", arguments={}, context=ctx)

        assert result.success is False
        assert result.error_code == "SECURITY_CONTEXT_REQUIRED"
        assert probe_calls == []

    async def test_sentinels_are_not_plausible_tenant_names(self):
        """
        The sentinels must not collide with a real tenant. If they ever become
        ordinary-looking names, an unidentified call could alias real data.
        """
        assert not SecurityContext().is_attributable
        assert SecurityContext(
            tenant_id="tenant_jinhua", user_id="farmer_zhang"
        ).is_attributable
        for sentinel in (UNSCOPED_TENANT_ID, ANONYMOUS_USER_ID):
            assert sentinel.startswith("__") and sentinel.endswith("__")


class TestDefaultPrincipalOptIn:
    """
    Harnesses may act as a fixed principal, but only by saying so explicitly at
    construction time. There is no implicit fallback.
    """

    async def test_default_principal_is_honoured(
        self, registry_factory, probe_calls, admin_principal
    ):
        registry = registry_factory(default_security_context=admin_principal)

        result = await registry.execute(tool_name="probe_l0", arguments={})

        assert result.success is True
        assert len(probe_calls) == 1
        assert probe_calls[0]["ctx"].user_id == admin_principal.user_id

    async def test_explicit_context_overrides_default_principal(
        self, registry_factory, probe_calls, admin_principal
    ):
        """
        Tests that probe authorization pass their own lower-privilege context;
        it must win over the harness default rather than be merged with it.
        """
        registry = registry_factory(default_security_context=admin_principal)
        caller = SecurityContext(
            tenant_id="tenant_jinhua", user_id="farmer_zhang", roles=["farmer"]
        )

        result = await registry.execute(
            tool_name="probe_l0", arguments={}, context=caller
        )

        assert result.success is True
        assert probe_calls[0]["ctx"].user_id == "farmer_zhang"
        assert probe_calls[0]["ctx"].tenant_id == "tenant_jinhua"


class TestRoleResolutionFailsClosed:
    """
    `SecurityContext` normalises a legacy lowercase `roles` list onto a canonical
    `role`. Anything not credibly declared must land on GUEST.
    """

    @pytest.mark.parametrize(
        "kwargs,expected_role",
        [
            ({}, "GUEST"),
            ({"roles": ["user"]}, "FARMER"),
            ({"roles": ["farmer"]}, "FARMER"),
            ({"roles": ["operator"]}, "TECHNICIAN"),
            ({"roles": ["vet"]}, "VET"),
            ({"roles": ["admin"]}, "ADMIN"),
            ({"roles": ["super_admin"]}, "ADMIN"),
            ({"roles": ["viewer"]}, "GUEST"),
            ({"roles": ["not_a_real_role"]}, "GUEST"),
            ({"role": "ADMIN"}, "ADMIN"),
            ({"role": "admin"}, "ADMIN"),
        ],
    )
    def test_role_resolution(self, kwargs, expected_role):
        ctx = SecurityContext(
            tenant_id="tenant_jinhua", user_id="somebody", **kwargs
        )
        assert ctx.role == expected_role

    async def test_guest_denied_mutating_tool(self, registry_factory, probe_calls):
        """GUEST is L0-only: an L2 mutation must be refused before the handler."""
        registry = registry_factory()
        guest = SecurityContext(
            tenant_id="tenant_jinhua", user_id="curious_visitor", roles=["viewer"]
        )

        result = await registry.execute(
            tool_name="probe_l2", arguments={}, context=guest
        )

        assert result.success is False
        assert result.error_code == "PERMISSION_DENIED"
        assert probe_calls == [], "handler must not run for an unauthorized role"

    async def test_guest_allowed_read_only_tool(self, registry_factory, probe_calls):
        registry = registry_factory()
        guest = SecurityContext(
            tenant_id="tenant_jinhua", user_id="curious_visitor", roles=["viewer"]
        )

        result = await registry.execute(
            tool_name="probe_l0", arguments={}, context=guest
        )

        assert result.success is True
        assert len(probe_calls) == 1

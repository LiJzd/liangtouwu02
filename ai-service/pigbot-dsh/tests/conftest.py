# -*- coding: utf-8 -*-
"""
Shared pytest configuration for the PigBot DSH test suite.

Auth defaults for tests
-----------------------
Production default is strict JWT (`PIGBOT_AUTH_MODE=jwt`): identity may only come
from a signed `Authorization: Bearer` token. Most legacy tests in this suite
predate that and still hand-build `X-User-ID` / `X-Tenant-ID` / `X-Role` headers.

Rather than weaken the production default, this conftest opts the suite into the
explicit insecure dev mode, and pins a deterministic test signing secret so the
tests that *do* exercise real JWTs (`test_auth_jwt.py`) can mint and verify.

Individual tests that need to assert strict-mode behaviour flip
`PIGBOT_AUTH_MODE` back to `jwt` via monkeypatch — see the `jwt_auth_mode`
fixture below.
"""

import os
from typing import Any

import pytest

# 32+ chars: security.auth enforces a minimum secret length.
TEST_JWT_SECRET = "pigbot_dsh_unit_test_signing_secret_key_v1"

# Set before any module-level import in the suite reads them.
os.environ.setdefault("PIGBOT_ENV", "test")
os.environ.setdefault("PIGBOT_AUTH_MODE", "dev_insecure_headers")
os.environ.setdefault("PIGBOT_JWT_SECRET", TEST_JWT_SECRET)

# There is no livestock backend in the test environment, and read tools now refuse
# to invent data rather than fabricating a plausible record (see
# tools/data_source.py). Most of this suite exercises tool *mechanics* — schema
# validation, MCP framing, circuit breakers, concurrency — so it runs on the
# labelled demo fixtures. Tests that assert the live-mode refusal itself flip this
# back via the `live_data_mode` fixture.
os.environ.setdefault("PIGBOT_DATA_MODE", "demo")


_OFFLINE_MARKER = "offline test environment: remote call disabled by conftest"


def _refuse_offline(*_args, **_kwargs):
    raise RuntimeError(_OFFLINE_MARKER)


@pytest.fixture(autouse=True)
def offline_remote_calls():
    """
    Keep the tool layer off the network for the whole suite.

    Two read tools reach for a remote source of truth before falling back to the
    labelled demo fixtures this suite runs on, and both were making real network
    calls whose results were then discarded:

    * `query_liangtouwu_knowledge` -> DashScope vector retrieval. No valid
      embedding key here, so every knowledge call paid for an HTTPS round-trip
      that ended in `401` before dropping to keyword matching.
    * `get_single_pig_snapshot` -> `v1.logic.bot_tools.tool_get_pig_info_by_id`,
      an HTTP POST to `JAVA_API_BASE_URL` (localhost:8080). With no backend under
      test that should fail instantly, but anything else bound to that port
      answers slowly: a local proxy returning 502 in ~1.2s, times the contract's
      `max_retries=2`, is ~3.6s against a 5s tool timeout.

    Together those made `test_concurrent_tool_executions_stability` (50
    concurrent calls) pass or fail purely on network latency, and left the suite
    dependent on whatever happens to occupy port 8080 on the dev machine.

    Failing both paths *immediately* preserves the behaviour the suite already
    exercises -- every one of these tests runs in `PIGBOT_DATA_MODE=demo` and
    already answers from the fallback path -- while removing the network from the
    equation. Tests that want the live path assert the refusal itself via
    `live_data_mode`; tests that want real vector retrieval should patch
    `DashScopeEmbeddings` with deterministic vectors, as
    `tests/test_scenario_baseline_s01_s20.py` does.
    """
    import contextlib

    patched: "list[tuple[Any, str, Any]]" = []

    def _patch(module_name: str, attr: str) -> None:
        try:
            module = __import__(module_name, fromlist=[attr])
        except Exception:
            # Module unavailable: the handler's own ImportError path already
            # avoids the network, so there is nothing to isolate.
            return
        if not hasattr(module, attr):
            return
        patched.append((module, attr, getattr(module, attr)))
        setattr(module, attr, _refuse_offline)

    _patch("pig_rag.liangtouwu_knowledge_rag", "query_liangtouwu_knowledge")
    _patch("v1.logic.bot_tools", "tool_get_pig_info_by_id")

    # A vector store built by an earlier test would otherwise leak across tests.
    with contextlib.suppress(Exception):
        import pig_rag.liangtouwu_knowledge_rag as _rag

        _rag._vectorstore = None

    try:
        yield
    finally:
        for module, attr, original in patched:
            setattr(module, attr, original)
        with contextlib.suppress(Exception):
            import pig_rag.liangtouwu_knowledge_rag as _rag

            _rag._vectorstore = None


@pytest.fixture
def jwt_auth_mode(monkeypatch):
    """Force strict JWT auth for a single test."""
    monkeypatch.setenv("PIGBOT_AUTH_MODE", "jwt")
    monkeypatch.setenv("PIGBOT_JWT_SECRET", TEST_JWT_SECRET)
    return TEST_JWT_SECRET


@pytest.fixture
def dev_header_auth_mode(monkeypatch):
    """Force the explicit insecure dev-header mode for a single test."""
    monkeypatch.setenv("PIGBOT_AUTH_MODE", "dev_insecure_headers")
    monkeypatch.setenv("PIGBOT_JWT_SECRET", TEST_JWT_SECRET)
    return TEST_JWT_SECRET


@pytest.fixture
def live_data_mode(monkeypatch):
    """
    Force production data behaviour: no demo fixtures, so a tool that cannot
    reach its source of truth must fail loudly instead of inventing a record.
    """
    monkeypatch.setenv("PIGBOT_DATA_MODE", "live")


# ---------------------------------------------------------------------------
# Test principals
# ---------------------------------------------------------------------------
# `ToolRegistry.execute()` refuses identity-less calls (SECURITY_CONTEXT_REQUIRED),
# so a registry built for tests must be given the principal it acts as. Most of
# this suite exercises tool mechanics (schema validation, Gompertz math, circuit
# breakers, MCP framing) rather than authorization, and therefore runs as an
# ADMIN so every risk tier is reachable.
#
# Tests that specifically assert authorization behaviour pass their own,
# lower-privilege SecurityContext to execute(), which overrides this default.

def _principal(user_id: str, role: str) -> "SecurityContext":
    from tools.contracts import SecurityContext

    return SecurityContext(
        tenant_id="test_tenant",
        user_id=user_id,
        roles=[role],
        is_verified=True,
    )


def make_admin_principal() -> "SecurityContext":
    """ADMIN principal: all risk tiers L0-L3 permitted."""
    return _principal("test_admin", "admin")


def make_farmer_principal() -> "SecurityContext":
    """FARMER principal: L0/L1 plus the farmer-whitelisted tools."""
    return _principal("test_farmer", "farmer")


@pytest.fixture
def approve_ticket():
    """
    Grant human approval for a ticket the registry already minted, returning a
    redeemable `approval_token`.

    L3 tokens used to be accepted on shape alone, so tests could hardcode
    `"AUTH_APPROVED_TICKET_001"`. They are now HMAC receipt signatures bound to a
    specific ticket, action, parameter set and tenant, so reaching past the
    approval gate means following the real three-step flow:

        res = await registry.execute(tool, args, context=ctx)      # suspends
        token = approve_ticket(res.approval_ticket["ticket_id"],
                               tenant_id=ctx.tenant_id)
        res = await registry.execute(tool, {**args, "approval_token": token},
                                     context=ctx)                  # executes

    Approving the registry's own ticket (rather than minting a parallel one) is
    what keeps the parameter binding correct: the registry binds the ticket to
    *validated* arguments, which may carry schema defaults the caller never sent.
    """
    from security.approval_gate import global_approval_gate

    def _approve(
        ticket_id: str,
        tenant_id: str,
        approver_user_id: str = "test_approver_admin",
        approver_role: str = "ADMIN",
        granted: bool = True,
    ) -> str:
        receipt = global_approval_gate.generate_receipt(
            ticket_id=ticket_id,
            approver_user_id=approver_user_id,
            granted=granted,
            approver_role=approver_role,
            approver_tenant_id=tenant_id,
        )
        return global_approval_gate.issue_token(receipt)

    return _approve


@pytest.fixture
def execute_with_approval(approve_ticket):
    """
    Run an L3 tool call through the full request -> approve -> redeem sequence
    and return the final ToolResult.

    Convenience wrapper for the many tests that only care about the post-approval
    outcome, not about the suspension step.
    """

    async def _run(registry, tool_name: str, args: "dict", context=None, **approve_kwargs):
        suspended = await registry.execute(tool_name, args, context=context)
        assert suspended.requires_approval, (
            f"expected '{tool_name}' to suspend for approval, got: {suspended!r}"
        )
        ticket = suspended.approval_ticket
        token = approve_ticket(
            ticket["ticket_id"], tenant_id=ticket["tenant_id"], **approve_kwargs
        )
        return await registry.execute(
            tool_name, {**args, "approval_token": token}, context=context
        )

    return _run


@pytest.fixture
def admin_principal():
    return make_admin_principal()


@pytest.fixture
def farmer_principal():
    return make_farmer_principal()

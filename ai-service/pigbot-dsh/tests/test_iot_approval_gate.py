# -*- coding: utf-8 -*-
"""
Unit & Adversarial Tests for IoT L3 High-Risk Approval Hard Gate (M5 / F11)
"""

import pytest
import time
from security.approval_gate import (
    ApprovalConfigurationError,
    ApprovalGateError,
    ApprovalStatus,
    InMemoryTicketStore,
    InvalidReceiptError,
    InvalidTicketError,
    IoTApprovalGate,
    TicketExpiredError,
    UnauthorizedApproverError,
    get_approval_secret,
)


@pytest.fixture
def gate():
    return IoTApprovalGate(secret_key="test_secret_key_123", ttl_seconds=2)


def test_ticket_creation_and_signing(gate):
    ticket = gate.create_ticket(
        action="control_iot_device",
        parameters={"device_type": "fan", "action": "start", "pen_id": "PEN_01"},
        user_id="tech_001",
        tenant_id="tenant_01",
    )
    # `TICKET_` is the single wire-visible convention. The gate previously used
    # `tkt_` while the registry minted `TICKET_` for the same concept, so a ticket
    # from one path could not be redeemed on the other.
    assert ticket.ticket_id.startswith("TICKET_")
    assert ticket.action == "control_iot_device"
    assert ticket.status == ApprovalStatus.PENDING
    assert len(ticket.signature) == 64  # SHA256 hex


def test_valid_receipt_generation_and_consumption(gate):
    ticket = gate.create_ticket(
        action="control_iot_device",
        parameters={"device_type": "water_valve", "action": "open"},
        user_id="tech_001",
        tenant_id="tenant_01",
    )
    receipt = gate.generate_receipt(
        ticket_id=ticket.ticket_id,
        approver_user_id="manager_wang",
        granted=True,
    )
    assert receipt.granted is True
    assert receipt.ticket_id == ticket.ticket_id

    consumed_ticket = gate.validate_and_consume(receipt)
    assert consumed_ticket.status == ApprovalStatus.CONSUMED


def test_replay_attack_blocked(gate):
    ticket = gate.create_ticket(
        action="control_iot_device",
        parameters={"device_type": "feeder", "action": "feed"},
        user_id="tech_001",
        tenant_id="tenant_01",
    )
    receipt = gate.generate_receipt(
        ticket_id=ticket.ticket_id,
        approver_user_id="manager_wang",
        granted=True,
    )

    # First consumption -> Success
    gate.validate_and_consume(receipt)

    # Second consumption (Replay Attack) -> Must be blocked
    with pytest.raises(InvalidReceiptError) as exc_info:
        gate.validate_and_consume(receipt)
    assert "Replay attack detected" in str(exc_info.value)


def test_tampered_signature_blocked(gate):
    ticket = gate.create_ticket(
        action="control_iot_device",
        parameters={"device_type": "fan", "action": "start"},
        user_id="tech_001",
        tenant_id="tenant_01",
    )
    receipt = gate.generate_receipt(
        ticket_id=ticket.ticket_id,
        approver_user_id="manager_wang",
        granted=True,
    )

    # Forge receipt signature
    receipt.signature = "a" * 64
    with pytest.raises(InvalidReceiptError):
        gate.validate_and_consume(receipt)


def test_rejection_blocked(gate):
    ticket = gate.create_ticket(
        action="control_iot_device",
        parameters={"device_type": "fan", "action": "stop"},
        user_id="tech_001",
        tenant_id="tenant_01",
    )
    receipt = gate.generate_receipt(
        ticket_id=ticket.ticket_id,
        approver_user_id="manager_wang",
        granted=False,
        reason="Current temperature too high to stop fan",
    )
    with pytest.raises(ApprovalGateError) as exc_info:
        gate.validate_and_consume(receipt)
    assert "explicitly rejected" in str(exc_info.value)


def test_expired_ticket_blocked(gate):
    ticket = gate.create_ticket(
        action="control_iot_device",
        parameters={"device_type": "fan", "action": "start"},
        user_id="tech_001",
        tenant_id="tenant_01",
        ttl_seconds=0.1,
    )
    time.sleep(0.25)  # Wait for TTL expiry
    with pytest.raises(TicketExpiredError):
        gate.generate_receipt(
            ticket_id=ticket.ticket_id,
            approver_user_id="manager_wang",
            granted=True,
        )


# ---------------------------------------------------------------------------
# Signing secret configuration
# ---------------------------------------------------------------------------

def test_production_without_secret_refuses_to_sign(monkeypatch):
    """
    The module used to carry `DEFAULT_SECRET_KEY = "liangtouwu_iot_approval_secret_2026"`.
    Anyone reading the repository could forge a receipt and actuate hardware, so
    production must now fail loudly rather than sign with an implicit key.
    """
    monkeypatch.setenv("PIGBOT_ENV", "production")
    monkeypatch.delenv("PIGBOT_APPROVAL_SECRET", raising=False)
    monkeypatch.delenv("DSH_APPROVAL_SECRET", raising=False)

    with pytest.raises(ApprovalConfigurationError):
        IoTApprovalGate().create_ticket(
            action="control_iot_device",
            parameters={"device_id": "FAN_01"},
            user_id="tech_001",
            tenant_id="tenant_01",
        )


def test_short_secret_is_configuration_error(monkeypatch):
    monkeypatch.setenv("PIGBOT_APPROVAL_SECRET", "too_short")
    with pytest.raises(ApprovalConfigurationError):
        IoTApprovalGate().create_ticket(
            action="control_iot_device",
            parameters={},
            user_id="u",
            tenant_id="t",
        )


def test_development_without_secret_uses_ephemeral_key(monkeypatch):
    """Local development must work without setup, but warn."""
    monkeypatch.setenv("PIGBOT_ENV", "development")
    monkeypatch.delenv("PIGBOT_APPROVAL_SECRET", raising=False)
    monkeypatch.delenv("DSH_APPROVAL_SECRET", raising=False)

    secret = get_approval_secret()
    assert len(secret) >= 32
    # Stable within the process, so a ticket minted now verifies moments later.
    assert secret == get_approval_secret()


# ---------------------------------------------------------------------------
# Opaque token binding
# ---------------------------------------------------------------------------

@pytest.fixture
def approved_token(gate):
    """A ticket carried through to a redeemable token."""
    ticket = gate.create_ticket(
        action="control_iot_device",
        parameters={"device_id": "FAN_01", "action": "SWITCH_ON"},
        user_id="tech_001",
        tenant_id="tenant_01",
    )
    receipt = gate.generate_receipt(
        ticket_id=ticket.ticket_id,
        approver_user_id="manager_wang",
        granted=True,
        approver_role="ADMIN",
        approver_tenant_id="tenant_01",
    )
    return ticket, gate.issue_token(receipt)


@pytest.mark.parametrize("legacy_token", [
    "AUTH_APPROVED_TICKET_001",
    "AUTH_APPROVED_ADMIN_SEC_2026",
    "TICKET_APPROVAL_9999",
    "MOCK_VALID_APPROVAL_TOKEN_ADMIN",
    "AUTH_APPROVED_0123456789abcdef0123456789abcdef",
    "",
    "   ",
    None,
    12345,
])
def test_legacy_and_malformed_tokens_rejected(gate, legacy_token):
    """Shape is not proof. Only an HMAC receipt signature is."""
    with pytest.raises(InvalidReceiptError):
        gate.parse_token(legacy_token)


def test_token_bound_to_action(gate, approved_token):
    _ticket, token = approved_token
    with pytest.raises(InvalidReceiptError):
        gate.redeem_token(token, expected_action="dispense_feed")


def test_token_bound_to_parameters(gate, approved_token):
    """An approval to switch on a fan must not actuate a different device."""
    _ticket, token = approved_token
    with pytest.raises(InvalidReceiptError):
        gate.redeem_token(
            token,
            expected_action="control_iot_device",
            expected_parameters={"device_id": "FEEDER_09", "action": "SWITCH_ON"},
        )


def test_token_bound_to_tenant(gate, approved_token):
    _ticket, token = approved_token
    with pytest.raises(InvalidReceiptError):
        gate.redeem_token(token, expected_tenant_id="tenant_other")


def test_token_redeemable_exactly_once(gate, approved_token):
    ticket, token = approved_token
    consumed = gate.redeem_token(
        token,
        expected_action="control_iot_device",
        expected_parameters={"device_id": "FAN_01", "action": "SWITCH_ON"},
        expected_tenant_id="tenant_01",
    )
    assert consumed.ticket_id == ticket.ticket_id
    assert consumed.status == ApprovalStatus.CONSUMED

    with pytest.raises(InvalidReceiptError):
        gate.redeem_token(token, expected_action="control_iot_device")


def test_forged_receipt_signature_in_token_rejected(gate, approved_token):
    ticket, _token = approved_token
    forged = f"DSHAPv1.{ticket.ticket_id}.{'ab' * 32}"
    with pytest.raises(InvalidReceiptError):
        gate.redeem_token(forged, expected_action="control_iot_device")


def test_approval_token_excluded_from_parameter_binding(gate):
    """
    The redeemed call carries the token while the approved ticket did not, so the
    token itself must not participate in the parameter comparison.
    """
    args = {"device_id": "FAN_01", "action": "SWITCH_ON"}
    ticket = gate.create_ticket(
        action="control_iot_device", parameters=args,
        user_id="tech_001", tenant_id="tenant_01",
    )
    receipt = gate.generate_receipt(
        ticket_id=ticket.ticket_id, approver_user_id="manager_wang",
        granted=True, approver_role="ADMIN", approver_tenant_id="tenant_01",
    )
    token = gate.issue_token(receipt)

    consumed = gate.redeem_token(
        token,
        expected_action="control_iot_device",
        expected_parameters={**args, "approval_token": token},
    )
    assert consumed.status == ApprovalStatus.CONSUMED


# ---------------------------------------------------------------------------
# Approver authorization
# ---------------------------------------------------------------------------

@pytest.fixture
def open_ticket(gate):
    return gate.create_ticket(
        action="control_iot_device",
        parameters={"device_id": "FAN_01"},
        user_id="tech_001",
        tenant_id="tenant_01",
    )


@pytest.mark.parametrize("role", ["FARMER", "VET", "GUEST", "not_a_role"])
def test_role_below_threshold_cannot_approve(gate, open_ticket, role):
    with pytest.raises(UnauthorizedApproverError):
        gate.generate_receipt(
            ticket_id=open_ticket.ticket_id,
            approver_user_id="somebody",
            approver_role=role,
            approver_tenant_id="tenant_01",
        )


def test_cross_tenant_approver_refused(gate, open_ticket):
    with pytest.raises(UnauthorizedApproverError):
        gate.generate_receipt(
            ticket_id=open_ticket.ticket_id,
            approver_user_id="admin_elsewhere",
            approver_role="ADMIN",
            approver_tenant_id="tenant_other",
        )


def test_empty_approver_identity_refused(gate, open_ticket):
    with pytest.raises(UnauthorizedApproverError):
        gate.generate_receipt(
            ticket_id=open_ticket.ticket_id,
            approver_user_id="   ",
            approver_role="ADMIN",
            approver_tenant_id="tenant_01",
        )


def test_self_approval_allowed_by_default(gate, open_ticket, monkeypatch):
    """
    Default off: a single-operator farm must still be able to run its own
    equipment. Documented default, not an oversight.
    """
    monkeypatch.delenv("DSH_APPROVAL_REQUIRE_SECOND_PERSON", raising=False)
    receipt = gate.generate_receipt(
        ticket_id=open_ticket.ticket_id,
        approver_user_id="tech_001",  # same as requester
        approver_role="TECHNICIAN",
        approver_tenant_id="tenant_01",
    )
    assert receipt.granted is True


def test_self_approval_refused_under_two_person_rule(gate, open_ticket, monkeypatch):
    monkeypatch.setenv("DSH_APPROVAL_REQUIRE_SECOND_PERSON", "1")
    with pytest.raises(UnauthorizedApproverError):
        gate.generate_receipt(
            ticket_id=open_ticket.ticket_id,
            approver_user_id="tech_001",  # same as requester
            approver_role="TECHNICIAN",
            approver_tenant_id="tenant_01",
        )


# ---------------------------------------------------------------------------
# Ticket store hygiene
# ---------------------------------------------------------------------------

def test_expired_tickets_are_purged(gate):
    """
    Tickets used to accumulate for the process lifetime with no cleanup, so a
    long-running service leaked memory on every denied L3 request.
    """
    for i in range(5):
        gate.create_ticket(
            action="control_iot_device", parameters={"device_id": f"FAN_{i}"},
            user_id="tech_001", tenant_id="tenant_01", ttl_seconds=0.05,
        )
    time.sleep(0.1)

    purged = gate.store.purge_expired(time.time())
    assert purged == 5
    assert gate.store.purge_expired(time.time()) == 0


def test_store_is_bounded(monkeypatch):
    """A client looping on a denied action must not grow the store forever."""
    gate = IoTApprovalGate(secret_key="k" * 40, store=InMemoryTicketStore(max_tickets=8))
    for i in range(30):
        gate.create_ticket(
            action="control_iot_device", parameters={"device_id": f"FAN_{i}"},
            user_id="tech_001", tenant_id="tenant_01",
        )
    assert len(gate.store._tickets) <= 8

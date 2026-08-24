# -*- coding: utf-8 -*-
"""
Unit & Adversarial Tests for IoT L3 High-Risk Approval Hard Gate (M5 / F11)
"""

import pytest
import time
from security.approval_gate import (
    IoTApprovalGate,
    ApprovalStatus,
    InvalidTicketError,
    TicketExpiredError,
    InvalidReceiptError,
    ApprovalGateError,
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
    assert ticket.ticket_id.startswith("tkt_")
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

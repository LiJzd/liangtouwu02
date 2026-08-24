# -*- coding: utf-8 -*-
"""
PigBot DSH - High-Risk IoT Action Approval Hard Gate
===================================================
Enforces two-man rule / human-in-the-loop verification for L3 physical device control.
Generates cryptographically signed ApprovalTicket (HMAC-SHA256, 300s TTL) and validates
tamper-proof ApprovalReceipt with replay attack defense before hardware actuation.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import time
import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, Optional, Set
from pydantic import BaseModel, ConfigDict, Field

logger = logging.getLogger("pigbot_dsh.security.approval_gate")

DEFAULT_SECRET_KEY = "liangtouwu_iot_approval_secret_2026"
DEFAULT_TTL_SECONDS = 300


class ApprovalStatus(str, Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"
    CONSUMED = "CONSUMED"


class ApprovalGateError(Exception):
    """Base exception for approval gate errors."""
    pass


class InvalidTicketError(ApprovalGateError):
    """Raised when an approval ticket signature is invalid or tampered with."""
    pass


class TicketExpiredError(ApprovalGateError):
    """Raised when an approval ticket has expired past its TTL."""
    pass


class InvalidReceiptError(ApprovalGateError):
    """Raised when an approval receipt is invalid, tampered with, or replayed."""
    pass


class ApprovalTicket(BaseModel):
    """
    Immutable signed ticket generated when an L3 tool invocation is attempted.
    """
    ticket_id: str = Field(
        default_factory=lambda: f"tkt_{int(time.time() * 1000)}_{uuid.uuid4().hex[:8]}",
        description="工单唯一标识符",
    )
    action: str = Field(..., description="请求执行的操作 (如 'control_iot_device')")
    parameters: Dict[str, Any] = Field(..., description="操作绑定的入参")
    user_id: str = Field(..., description="申请用户 ID")
    tenant_id: str = Field(..., description="申请租户 ID")
    created_at: float = Field(default_factory=lambda: time.time(), description="创建时间戳 (秒)")
    expires_at: float = Field(..., description="过期时间戳 (秒)")
    signature: str = Field(..., description="HMAC-SHA256 防篡改签名")
    status: ApprovalStatus = Field(default=ApprovalStatus.PENDING, description="工单当前状态")

    model_config = ConfigDict(extra="ignore")


class ApprovalReceipt(BaseModel):
    """
    Cryptographic receipt issued upon explicit human approval confirmation.
    """
    ticket_id: str = Field(..., description="对应的工单 ID")
    approver_user_id: str = Field(..., description="审批人用户 ID")
    granted: bool = Field(..., description="是否批准执行")
    reason: Optional[str] = Field(default=None, description="审批附言")
    timestamp: float = Field(default_factory=lambda: time.time(), description="审批时间戳 (秒)")
    signature: str = Field(..., description="HMAC-SHA256 审批确认签名")

    model_config = ConfigDict(extra="ignore")


class IoTApprovalGate:
    """
    Stateful approval gate managing ticket lifecycles, signature validation,
    and single-use replay protection.
    """
    def __init__(self, secret_key: str = DEFAULT_SECRET_KEY, ttl_seconds: float = DEFAULT_TTL_SECONDS):
        self.secret_key = secret_key
        self.ttl_seconds = float(ttl_seconds)
        self._tickets: Dict[str, ApprovalTicket] = {}
        self._consumed_tickets: Set[str] = set()

    def _sign(self, payload_str: str) -> str:
        """Compute HMAC-SHA256 hex digest for payload string."""
        return hmac.new(
            self.secret_key.encode("utf-8"),
            payload_str.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    def create_ticket(
        self,
        action: str,
        parameters: Dict[str, Any],
        user_id: str,
        tenant_id: str,
        ttl_seconds: Optional[float] = None,
    ) -> ApprovalTicket:
        """
        Generate and register a signed ApprovalTicket for an L3 operation.
        """
        now = time.time()
        ttl = float(ttl_seconds) if ttl_seconds is not None else self.ttl_seconds
        expires_at = now + ttl

        # Canonical string for signature
        param_canonical = json.dumps(parameters, sort_keys=True, ensure_ascii=False)
        ticket_id = f"tkt_{int(now * 1000)}_{uuid.uuid4().hex[:8]}"
        payload = f"{ticket_id}|{action}|{param_canonical}|{user_id}|{tenant_id}|{round(now, 3)}|{round(expires_at, 3)}"
        sig = self._sign(payload)

        ticket = ApprovalTicket(
            ticket_id=ticket_id,
            action=action,
            parameters=parameters,
            user_id=user_id,
            tenant_id=tenant_id,
            created_at=now,
            expires_at=expires_at,
            signature=sig,
            status=ApprovalStatus.PENDING,
        )

        self._tickets[ticket_id] = ticket
        logger.info(f"[APPROVAL GATE] Generated L3 ApprovalTicket: {ticket_id} for action '{action}' (user={user_id})")
        return ticket

    def generate_receipt(
        self,
        ticket_id: str,
        approver_user_id: str,
        granted: bool = True,
        reason: Optional[str] = None,
    ) -> ApprovalReceipt:
        """
        Generate an ApprovalReceipt for a pending ticket.
        """
        ticket = self._tickets.get(ticket_id)
        if not ticket:
            raise InvalidTicketError(f"Ticket '{ticket_id}' not found in registry")

        now = time.time()
        if now > ticket.expires_at:
            ticket.status = ApprovalStatus.EXPIRED
            raise TicketExpiredError(f"Ticket '{ticket_id}' has expired (TTL: {self.ttl_seconds}s)")

        receipt_payload = f"{ticket_id}|{approver_user_id}|{granted}|{round(now, 3)}"
        receipt_sig = self._sign(receipt_payload)

        receipt = ApprovalReceipt(
            ticket_id=ticket_id,
            approver_user_id=approver_user_id,
            granted=granted,
            reason=reason,
            timestamp=now,
            signature=receipt_sig,
        )
        return receipt

    def validate_and_consume(
        self,
        receipt: ApprovalReceipt,
    ) -> ApprovalTicket:
        """
        Validates the receipt and ticket, enforces single-use consumption,
        and transitions the ticket to CONSUMED.
        """
        ticket_id = receipt.ticket_id
        if ticket_id in self._consumed_tickets:
            raise InvalidReceiptError(f"Replay attack detected: Ticket '{ticket_id}' has already been consumed")

        ticket = self._tickets.get(ticket_id)
        if not ticket:
            raise InvalidTicketError(f"Referenced ticket '{ticket_id}' does not exist")

        now = time.time()
        if now > ticket.expires_at:
            ticket.status = ApprovalStatus.EXPIRED
            raise TicketExpiredError(f"Ticket '{ticket_id}' has expired")

        # 1. Verify Ticket Signature
        param_canonical = json.dumps(ticket.parameters, sort_keys=True, ensure_ascii=False)
        expected_ticket_payload = (
            f"{ticket.ticket_id}|{ticket.action}|{param_canonical}|"
            f"{ticket.user_id}|{ticket.tenant_id}|{round(ticket.created_at, 3)}|{round(ticket.expires_at, 3)}"
        )
        expected_ticket_sig = self._sign(expected_ticket_payload)
        if not hmac.compare_digest(ticket.signature, expected_ticket_sig):
            raise InvalidTicketError("Ticket signature verification failed: corrupted or forged ticket")

        # 2. Verify Receipt Signature
        expected_receipt_payload = f"{receipt.ticket_id}|{receipt.approver_user_id}|{receipt.granted}|{round(receipt.timestamp, 3)}"
        expected_receipt_sig = self._sign(expected_receipt_payload)
        if not hmac.compare_digest(receipt.signature, expected_receipt_sig):
            raise InvalidReceiptError("Receipt signature verification failed: corrupted or forged receipt")

        # 3. Verify Granted Flag
        if not receipt.granted:
            ticket.status = ApprovalStatus.REJECTED
            raise ApprovalGateError(f"Approval was explicitly rejected by approver '{receipt.approver_user_id}'")

        # 4. Mark as consumed (Single-use)
        ticket.status = ApprovalStatus.CONSUMED
        self._consumed_tickets.add(ticket_id)
        logger.info(f"[APPROVAL GATE] Ticket '{ticket_id}' verified & consumed. Hardware actuation authorized.")
        return ticket


# Global singleton gate instance
global_approval_gate = IoTApprovalGate()

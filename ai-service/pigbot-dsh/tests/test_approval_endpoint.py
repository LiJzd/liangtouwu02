# -*- coding: utf-8 -*-
"""
PigBot DSH - POST /approval/confirm
===================================

The L3 confirmation endpoint had no coverage at all, which is how it shipped
doing the wrong thing twice over: it minted a receipt for whoever called it (no
role, tenant or self-approval check), spent the ticket's single use via
`validate_and_consume`, and then returned "action authorized" without executing
anything — so an operator saw success while the fan never moved.

These tests pin the corrected contract:
  * only an entitled approver may confirm,
  * a granted confirmation actually actuates the device,
  * a rejection actuates nothing,
  * a confirmation cannot be replayed.
"""

from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from controller import router
from security.approval_gate import global_approval_gate
from tools.contracts import SecurityContext
from tools.registry import global_tool_registry

TENANT = "tenant_jinhua"
REQUESTER = "operator_01"
APPROVER = "admin_01"


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


@pytest.fixture
async def pending_ticket():
    """
    Suspend a real L3 call so a genuine ticket exists in the shared gate.

    Goes through `global_tool_registry` rather than minting directly, because the
    endpoint redeems against the registry's own ticket and the parameters must
    match what the registry validated.
    """
    from tools import register_all_default_tools

    if "control_iot_device" not in global_tool_registry.list_tools():
        register_all_default_tools(global_tool_registry)

    result = await global_tool_registry.execute(
        "control_iot_device",
        {"device_id": "ESP32_Fan_Gateway", "action": "SWITCH_ON"},
        context=SecurityContext(tenant_id=TENANT, user_id=REQUESTER, roles=["operator"]),
    )
    assert result.requires_approval, f"expected suspension, got {result!r}"
    return result.approval_ticket


def _headers(user_id=APPROVER, tenant_id=TENANT, role="ADMIN"):
    return {"X-User-ID": user_id, "X-Tenant-ID": tenant_id, "X-Role": role}


class TestApprovalExecutes:
    def test_granted_confirmation_actuates_hardware(self, client, pending_ticket):
        """
        The point of the endpoint. It used to report success without dispatching
        anything, so a farmer could be told a fan was running while it was not.
        """
        with patch(
            "v1.logic.iot_controller.IoTManager.send_command", new_callable=AsyncMock
        ) as mock_send:
            mock_send.return_value = "ESP32_ACK"
            resp = client.post(
                "/approval/confirm",
                json={"ticket_id": pending_ticket["ticket_id"], "granted": True},
                headers=_headers(),
            )

        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["success"] is True
        assert body["executed"] is True
        assert body["ticket_id"] == pending_ticket["ticket_id"]
        mock_send.assert_awaited_once()

    def test_rejection_actuates_nothing(self, client, pending_ticket):
        with patch(
            "v1.logic.iot_controller.IoTManager.send_command", new_callable=AsyncMock
        ) as mock_send:
            resp = client.post(
                "/approval/confirm",
                json={"ticket_id": pending_ticket["ticket_id"], "granted": False},
                headers=_headers(),
            )

        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["executed"] is False
        assert body["status"] == "REJECTED"
        mock_send.assert_not_called()

    def test_confirmation_cannot_be_replayed(self, client, pending_ticket):
        """Second confirmation of the same ticket must not actuate again."""
        ticket_id = pending_ticket["ticket_id"]
        with patch(
            "v1.logic.iot_controller.IoTManager.send_command", new_callable=AsyncMock
        ) as mock_send:
            mock_send.return_value = "ESP32_ACK"
            first = client.post(
                "/approval/confirm",
                json={"ticket_id": ticket_id, "granted": True},
                headers=_headers(),
            )
            assert first.status_code == 200, first.text

            second = client.post(
                "/approval/confirm",
                json={"ticket_id": ticket_id, "granted": True},
                headers=_headers(),
            )

        assert second.status_code in (403, 502), second.text
        assert second.json()["success"] is False
        assert mock_send.await_count == 1, "hardware must be actuated exactly once"


class TestApproverAuthorization:
    def test_unknown_ticket_refused(self, client):
        resp = client.post(
            "/approval/confirm",
            json={"ticket_id": "TICKET_does_not_exist", "granted": True},
            headers=_headers(),
        )
        assert resp.status_code == 403
        assert resp.json()["success"] is False

    def test_cross_tenant_approver_refused(self, client, pending_ticket):
        """An admin of another farm must not be able to actuate this farm's hardware."""
        with patch(
            "v1.logic.iot_controller.IoTManager.send_command", new_callable=AsyncMock
        ) as mock_send:
            resp = client.post(
                "/approval/confirm",
                json={"ticket_id": pending_ticket["ticket_id"], "granted": True},
                headers=_headers(user_id="admin_other", tenant_id="tenant_quzhou_02"),
            )

        assert resp.status_code == 403, resp.text
        mock_send.assert_not_called()

    @pytest.mark.parametrize("role", ["FARMER", "VET", "GUEST"])
    def test_role_below_approver_threshold_refused(self, client, pending_ticket, role):
        with patch(
            "v1.logic.iot_controller.IoTManager.send_command", new_callable=AsyncMock
        ) as mock_send:
            resp = client.post(
                "/approval/confirm",
                json={"ticket_id": pending_ticket["ticket_id"], "granted": True},
                headers=_headers(user_id="somebody", role=role),
            )

        assert resp.status_code == 403, resp.text
        mock_send.assert_not_called()

    def test_self_approval_refused_under_two_person_rule(
        self, client, pending_ticket, monkeypatch
    ):
        """
        With the two-person rule on, the requester cannot approve their own L3
        action. Off by default so a single-operator farm is not locked out.
        """
        monkeypatch.setenv("DSH_APPROVAL_REQUIRE_SECOND_PERSON", "1")

        with patch(
            "v1.logic.iot_controller.IoTManager.send_command", new_callable=AsyncMock
        ) as mock_send:
            resp = client.post(
                "/approval/confirm",
                json={"ticket_id": pending_ticket["ticket_id"], "granted": True},
                # REQUESTER approving their own ticket, with an otherwise
                # sufficient role.
                headers=_headers(user_id=REQUESTER, role="TECHNICIAN"),
            )

        assert resp.status_code == 403, resp.text
        assert "elf-approval" in resp.json()["error"]
        mock_send.assert_not_called()

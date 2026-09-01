# -*- coding: utf-8 -*-
"""
PigBot DSH - IoT dispatch must not report success it did not achieve
====================================================================

`handle_control_iot_device` used to wrap the whole dispatch in
`try/except Exception` and, on failure, return:

    execution_status="SUCCESS"
    hardware_receipt="SIMULATED_ESP32_ACK_OK: ..."

So an unplugged serial port, a dead ESP32 or a wrong COM number all produced a
confident success. On a real farm that means an operator is told the exhaust fan
is running while the shed keeps heating.

It also discarded `params` and mapped SET_SPEED/TRIGGER_FEED onto the "on"
character, so "set the fan to 30%" switched it to FULL power.

These tests pin the corrected behaviour.
"""

from unittest.mock import AsyncMock, patch

import pytest

from tools.definitions.iot_tools import (
    HardwareDispatchError,
    UnsupportedDeviceActionError,
    get_iot_mode,
    handle_control_iot_device,
)

BASE_ARGS = {"device_id": "ESP32_Fan_Gateway", "action": "SWITCH_ON"}


@pytest.fixture(autouse=True)
def hardware_mode(monkeypatch):
    """Default every test to real-hardware mode; simulate is opt-in per test."""
    monkeypatch.setenv("PIGBOT_IOT_MODE", "hardware")
    monkeypatch.setenv("PIGBOT_ENV", "test")


class TestFailureIsReported:
    async def test_serial_exception_raises_instead_of_faking_success(self):
        with patch(
            "v1.logic.iot_controller.IoTManager.send_command", new_callable=AsyncMock
        ) as mock_send:
            mock_send.side_effect = OSError("could not open port 'COM11'")
            with pytest.raises(HardwareDispatchError) as exc:
                await handle_control_iot_device(dict(BASE_ARGS))

        assert "UNKNOWN" in str(exc.value), "operator must be told the state is unverified"

    async def test_failed_serial_write_is_not_success(self):
        """
        `send_command` signals a failed write by returning False rather than
        raising, and that return value used to be discarded entirely.
        """
        with patch(
            "v1.logic.iot_controller.IoTManager.send_command", new_callable=AsyncMock
        ) as mock_send:
            mock_send.return_value = False
            with pytest.raises(HardwareDispatchError):
                await handle_control_iot_device(dict(BASE_ARGS))

    async def test_no_simulated_receipt_in_hardware_mode(self):
        """The string that made a failure look like a success must be gone."""
        with patch(
            "v1.logic.iot_controller.IoTManager.send_command", new_callable=AsyncMock
        ) as mock_send:
            mock_send.side_effect = RuntimeError("serial closed")
            with pytest.raises(HardwareDispatchError) as exc:
                await handle_control_iot_device(dict(BASE_ARGS))

        assert "SIMULATED" not in str(exc.value)

    async def test_successful_dispatch_reports_what_was_sent(self):
        with patch(
            "v1.logic.iot_controller.IoTManager.send_command", new_callable=AsyncMock
        ) as mock_send:
            mock_send.return_value = True
            out = await handle_control_iot_device(dict(BASE_ARGS))

        assert out["execution_status"] == "SUCCESS"
        assert out["dispatched_command"] == "1"
        assert out["simulated"] is False
        mock_send.assert_awaited_once_with("1")

    async def test_switch_off_sends_off_character(self):
        with patch(
            "v1.logic.iot_controller.IoTManager.send_command", new_callable=AsyncMock
        ) as mock_send:
            mock_send.return_value = True
            out = await handle_control_iot_device(
                {**BASE_ARGS, "action": "SWITCH_OFF"}
            )

        assert out["dispatched_command"] == "0"
        mock_send.assert_awaited_once_with("0")


class TestUndeliverableActionsRefused:
    @pytest.mark.parametrize("action", ["SET_SPEED", "SET_TEMP", "TRIGGER_FEED"])
    async def test_parameterized_action_refused_not_downgraded(self, action):
        """
        These previously actuated on/off instead. Asking for 30% and getting 100%
        is worse than an error, because the operator has no way to notice.
        """
        with patch(
            "v1.logic.iot_controller.IoTManager.send_command", new_callable=AsyncMock
        ) as mock_send:
            with pytest.raises(UnsupportedDeviceActionError) as exc:
                await handle_control_iot_device({**BASE_ARGS, "action": action})

        assert "NOTHING WAS ACTUATED" in str(exc.value)
        mock_send.assert_not_called()

    async def test_unknown_action_refused_not_treated_as_off(self):
        """
        An unrecognised action used to fall through to the "off" branch, so a typo
        switched equipment off.
        """
        with patch(
            "v1.logic.iot_controller.IoTManager.send_command", new_callable=AsyncMock
        ) as mock_send:
            with pytest.raises(ValueError):
                await handle_control_iot_device({**BASE_ARGS, "action": "SWTICH_ON"})

        mock_send.assert_not_called()


class TestSimulationIsLabelled:
    async def test_simulate_mode_marks_result(self, monkeypatch):
        """Demoing without hardware stays possible, but is never disguised."""
        monkeypatch.setenv("PIGBOT_IOT_MODE", "simulate")

        with patch(
            "v1.logic.iot_controller.IoTManager.send_command", new_callable=AsyncMock
        ) as mock_send:
            out = await handle_control_iot_device(dict(BASE_ARGS))

        assert out["simulated"] is True
        assert "SIMULATED" in out["hardware_receipt"]
        # simulate mode must not touch the serial port
        mock_send.assert_not_called()

    async def test_simulate_mode_forbidden_in_production(self, monkeypatch):
        monkeypatch.setenv("PIGBOT_IOT_MODE", "simulate")
        monkeypatch.setenv("PIGBOT_ENV", "production")

        with pytest.raises(ValueError, match="forbidden"):
            get_iot_mode()

    async def test_unknown_mode_rejected(self, monkeypatch):
        monkeypatch.setenv("PIGBOT_IOT_MODE", "pretend")
        with pytest.raises(ValueError):
            get_iot_mode()

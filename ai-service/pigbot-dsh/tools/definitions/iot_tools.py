# -*- coding: utf-8 -*-
"""
PigBot DSH - High-Risk IoT Device Control Atomic Tool (L3 Hard Gate)
===================================================================
Tool: control_iot_device (L3 Hardware Mutation / Approval Required)
Controls pig farm exhaust fans, automated water valves, HVAC climate control,
and feeding motors via ESP32 serial relay with strict approval token gate.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, Optional
from pydantic import BaseModel, ConfigDict, Field

from ..contracts import RiskLevel, SecurityContext, ToolContract

logger = logging.getLogger("pigbot_dsh.iot_tools")


class DeviceAction(str, Enum):
    SWITCH_ON = "SWITCH_ON"
    SWITCH_OFF = "SWITCH_OFF"
    SET_SPEED = "SET_SPEED"
    SET_TEMP = "SET_TEMP"
    TRIGGER_FEED = "TRIGGER_FEED"


# What the ESP32 relay firmware physically accepts: a single ASCII character
# over serial (see v1/logic/iot_controller.IoTManager.send_command).
_SERIAL_COMMANDS: Dict[DeviceAction, str] = {
    DeviceAction.SWITCH_ON: "1",
    DeviceAction.SWITCH_OFF: "0",
}

# Actions the UI/planner can express but the current firmware cannot carry.
#
# These used to be mapped onto the on/off characters, so "把风速调到 30%"
# switched the fan to FULL power and reported success. Refusing is the only
# honest option until the downlink protocol carries a payload.
_UNSUPPORTED_ACTIONS = {
    DeviceAction.SET_SPEED: "speed_percent",
    DeviceAction.SET_TEMP: "target_temp_c",
    DeviceAction.TRIGGER_FEED: "feed_weight_kg",
}

IOT_MODE_HARDWARE = "hardware"
IOT_MODE_SIMULATE = "simulate"


class HardwareDispatchError(RuntimeError):
    """
    Raised when a command could not be delivered to the device.

    Raising (rather than returning a FAILED payload) is deliberate: the registry
    turns an exception into `success=False` and feeds the tool's circuit breaker,
    whereas a returned dict is reported as a successful tool call whatever the
    status field says.
    """


class UnsupportedDeviceActionError(ValueError):
    """Raised when the action cannot be represented in the device protocol."""


def get_iot_mode() -> str:
    """
    Resolve the IoT dispatch mode.

    `simulate` exists so the system can be demonstrated without a wired ESP32,
    but it is refused in production and every simulated result is labelled, so a
    simulated acknowledgement can never be mistaken for a real one.
    """
    mode = (os.getenv("PIGBOT_IOT_MODE") or IOT_MODE_HARDWARE).strip().lower()
    if mode not in {IOT_MODE_HARDWARE, IOT_MODE_SIMULATE}:
        raise ValueError(
            f"PIGBOT_IOT_MODE must be '{IOT_MODE_HARDWARE}' or '{IOT_MODE_SIMULATE}', got '{mode}'"
        )
    if mode == IOT_MODE_SIMULATE and (
        os.getenv("PIGBOT_ENV", "development").strip().lower() in {"prod", "production"}
    ):
        raise ValueError(
            "PIGBOT_IOT_MODE=simulate is forbidden when PIGBOT_ENV=production: "
            "an operator would be told hardware moved when it did not"
        )
    return mode


class IotDeviceParams(BaseModel):
    """Optional parameters for IoT hardware command"""
    speed_percent: Optional[int] = Field(default=None, ge=0, le=100, description="风机转速百分比 0-100")
    target_temp_c: Optional[float] = Field(default=None, ge=15.0, le=35.0, description="目标设定温度 (℃)")
    feed_weight_kg: Optional[float] = Field(default=None, ge=0.5, le=10.0, description="投喂饲料重量 (kg)")
    duration_seconds: Optional[int] = Field(default=None, ge=1, le=3600, description="动作持续时长 (秒)")

    model_config = ConfigDict(extra="ignore")


class ControlIotDeviceInput(BaseModel):
    """Input schema for control_iot_device"""
    device_id: str = Field(
        ...,
        min_length=1,
        description="设备唯一标识，例如 'ESP32_Fan_Gateway', 'Water_Valve_01'",
    )
    # Constrained rather than merely documented. A free-form string previously
    # fell through to the "off" branch, so a typo or an unknown action silently
    # switched a device OFF instead of being rejected.
    action: DeviceAction = Field(
        ...,
        description="操作动作类型: SWITCH_ON, SWITCH_OFF, SET_SPEED, SET_TEMP, TRIGGER_FEED",
    )
    params: Optional[IotDeviceParams] = Field(default=None, description="设备控制参数对象")
    approval_token: Optional[str] = Field(
        default=None,
        description=(
            "审批网关签发的一次性凭证，格式 'DSHAPv1.<ticket_id>.<签名>'。"
            "由 ToolRegistry 的 L3 硬门禁校验并消费，本工具不自行解析。"
        ),
    )

    model_config = ConfigDict(extra="forbid")


class ControlIotDeviceOutput(BaseModel):
    """Output schema for control_iot_device"""
    device_id: str = Field(..., description="目标设备 ID")
    action: str = Field(..., description="下发的控制动作")
    execution_status: str = Field(
        ...,
        description="执行状态: SUCCESS (成功下发), FAILED (下发失败), PENDING_APPROVAL (挂起审批)",
    )
    hardware_receipt: Optional[str] = Field(default=None, description="ESP32 串口或硬件返回的物理回执")
    timestamp: str = Field(..., description="操作时间戳 (ISO 8601)")
    dispatched_command: Optional[str] = Field(
        default=None, description="实际下发到设备的串口指令字符"
    )
    simulated: bool = Field(
        default=False,
        description="是否为模拟下发（PIGBOT_IOT_MODE=simulate）。为 True 时硬件并未真实动作。",
    )

    model_config = ConfigDict(extra="ignore")


async def handle_control_iot_device(
    args: Dict[str, Any],
    context: Optional[SecurityContext] = None,
) -> Dict[str, Any]:
    """
    Handler for control_iot_device.
    Dispatches hardware command to ESP32 / IoTManager after passing through L3 approval validation.
    """
    device_id = str(args["device_id"]).strip()
    raw_action = args["action"]
    action = DeviceAction(
        raw_action.value if isinstance(raw_action, DeviceAction) else str(raw_action).strip().upper()
    )

    # Approval is verified and consumed by the registry's L3 gate before the
    # handler runs; re-checking it here would double-spend the ticket.

    if action in _UNSUPPORTED_ACTIONS:
        needed = _UNSUPPORTED_ACTIONS[action]
        raise UnsupportedDeviceActionError(
            f"Action '{action.value}' cannot be delivered: the ESP32 relay firmware "
            f"accepts only on/off ('1'/'0') and carries no '{needed}' payload. "
            f"NOTHING WAS ACTUATED. Use SWITCH_ON/SWITCH_OFF, or extend the device "
            f"downlink protocol to carry parameters."
        )

    cmd_char = _SERIAL_COMMANDS[action]
    mode = get_iot_mode()
    timestamp = datetime.now(timezone.utc).isoformat()

    if mode == IOT_MODE_SIMULATE:
        logger.warning(
            "[IOT][SIMULATE] Pretending to dispatch '%s' (%s) to %s. Hardware NOT actuated.",
            cmd_char, action.value, device_id,
        )
        return ControlIotDeviceOutput(
            device_id=device_id,
            action=action.value,
            execution_status="SUCCESS",
            hardware_receipt=f"SIMULATED (no hardware): cmd '{cmd_char}' ({action.value}) for {device_id}",
            timestamp=timestamp,
            dispatched_command=cmd_char,
            simulated=True,
        ).model_dump()

    from v1.logic.iot_controller import IoTManager

    iot_manager = IoTManager()
    try:
        ack = await iot_manager.send_command(cmd_char)
    except Exception as exc:
        # Previously swallowed and reported as SUCCESS with a fabricated
        # `SIMULATED_ESP32_ACK_OK` receipt, so an unreachable fan looked healthy.
        logger.error(
            "[IOT][DISPATCH-FAILED] cmd='%s' action=%s device=%s: %s",
            cmd_char, action.value, device_id, exc,
        )
        raise HardwareDispatchError(
            f"Failed to dispatch '{action.value}' to '{device_id}': {exc}. "
            f"The device state is UNKNOWN — verify it physically before retrying."
        ) from exc

    # `send_command` reports a failed serial write by returning False rather than
    # raising, and that return value used to be discarded entirely.
    if ack is False:
        logger.error(
            "[IOT][DISPATCH-REJECTED] cmd='%s' action=%s device=%s: serial write reported failure",
            cmd_char, action.value, device_id,
        )
        raise HardwareDispatchError(
            f"Device '{device_id}' did not accept '{action.value}': the serial write "
            f"failed. The device state is UNKNOWN — verify it physically before retrying."
        )

    return ControlIotDeviceOutput(
        device_id=device_id,
        action=action.value,
        execution_status="SUCCESS",
        hardware_receipt=(
            f"ESP32_SERIAL_ACK_OK: cmd '{cmd_char}' ({action.value}) dispatched to {device_id}"
        ),
        timestamp=timestamp,
        dispatched_command=cmd_char,
        simulated=False,
    ).model_dump()


control_iot_device_contract = ToolContract(
    name="control_iot_device",
    description="控制猪舍通风主风机、自动水阀、恒温空调、自动投喂电机等硬件设备。属于 L3 高危操作，必须通过人工确认凭证 (Approval Required) 后方可下发。",
    risk_level=RiskLevel.L3,
    input_model=ControlIotDeviceInput,
    output_model=ControlIotDeviceOutput,
    timeout_seconds=10.0,
    max_retries=0,
    side_effects=True,
    is_deterministic=True,
    requires_approval=True,
)

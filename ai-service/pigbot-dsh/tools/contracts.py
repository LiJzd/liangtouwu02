# -*- coding: utf-8 -*-
"""
PigBot DSH - Atomic Tool Contracts & Schema Definitions
======================================================
Defines strict Pydantic models, RiskLevel hierarchy (L0/L1/L2/L3),
SecurityContext, ToolResult, ToolContract, and JSON Schema Draft-07 generators.
"""

from __future__ import annotations

import copy
import json
import logging
import time
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Type, Union
from pydantic import BaseModel, ConfigDict, Field, ValidationError
import jsonschema
from jsonschema import Draft7Validator

logger = logging.getLogger("pigbot_dsh.contracts")

DRAFT07_SCHEMA_URL = "http://json-schema.org/draft-07/schema#"


class RiskLevel(str, Enum):
    """
    Tool Security Risk Level Hierarchy:
    - L0: Safe Read-Only, Fully Idempotent (e.g. pig snapshot, env status, knowledge RAG)
    - L1: Standard Algorithmic / Deterministic Workflow (e.g. disease analysis, growth prediction)
    - L2: Mutation / Alert / High-Impact Write Operation (e.g. publish alert, farm config)
    - L3: Hardware Control / Critical IoT / Human Approval Required (e.g. ESP32 fans, water valves)
    """
    L0 = "L0"
    L1 = "L1"
    L2 = "L2"
    L3 = "L3"


# Sentinels for "no identity was supplied". They are deliberately not plausible
# tenant/user names: a bare SecurityContext() must never alias a real tenant's
# data, so these values are recognisable and are refused at the tool-dispatch
# gate rather than silently scoping a query to some default tenant.
UNSCOPED_TENANT_ID = "__unscoped__"
ANONYMOUS_USER_ID = "__anonymous__"


class SecurityContext(BaseModel):
    """
    Gateway-injected immutable security context.
    Strictly isolated from LLM prompt hallucination to prevent tenant tampering.
    """
    tenant_id: str = Field(default=UNSCOPED_TENANT_ID, description="租户标识符")
    user_id: str = Field(default=ANONYMOUS_USER_ID, description="操作用户 ID")
    roles: List[str] = Field(default_factory=lambda: ["user"], description="用户角色列表")
    role: str = Field(
        default="GUEST",
        description="规范化主角色 (ADMIN/VET/TECHNICIAN/FARMER/GUEST)，RBAC 授权以此为准",
    )
    channel: str = Field(default="web", description="请求来源渠道: web, qq, voice, api")
    permissions: List[str] = Field(default_factory=list, description="细粒度权限列表")
    is_verified: bool = Field(
        default=False,
        description="身份是否经签名 Token 验证（dev_insecure_headers 模式下为 False）",
    )
    request_id: Optional[str] = Field(default=None, description="全局调用链路请求 ID")
    client_ip: Optional[str] = Field(default=None, description="客户端源 IP")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="额外上下文元数据")

    model_config = ConfigDict(extra="ignore")

    def model_post_init(self, __context: Any) -> None:
        """
        Keep the legacy lowercase `roles` list and the canonical uppercase `role`
        consistent, whichever one the caller supplied.

        Previously `run_turn(role=...)` was silently discarded because no `role`
        field existed, so every tool call was authorized as the default role.
        """
        canonical = (self.role or "").strip().upper()
        # Distinguish "caller explicitly declared roles" from "field defaulted".
        # Both leave roles == ["user"], but only the former is a declaration of
        # identity; an undeclared context must fail closed to GUEST.
        roles_declared = "roles" in self.model_fields_set

        if canonical and canonical != "GUEST":
            if not roles_declared:
                object.__setattr__(self, "roles", [canonical.lower()])
            object.__setattr__(self, "role", canonical)
            return

        if not roles_declared:
            # Nothing declared at all: least privilege.
            object.__setattr__(self, "role", "GUEST")
            return

        # Map the legacy lowercase vocabulary onto canonical RBAC roles.
        alias = {
            "admin": "ADMIN", "super_admin": "ADMIN", "farm_manager": "ADMIN",
            "vet": "VET", "veterinarian": "VET",
            "technician": "TECHNICIAN", "operator": "TECHNICIAN",
            "farmer": "FARMER", "user": "FARMER",
            "viewer": "GUEST", "guest": "GUEST",
        }
        for entry in self.roles:
            mapped = alias.get(str(entry).strip().lower())
            if mapped:
                object.__setattr__(self, "role", mapped)
                return
        # Declared, but an unrecognized role name: do not trust it.
        object.__setattr__(self, "role", "GUEST")

    @property
    def is_attributable(self) -> bool:
        """
        True when this context names a real principal in a real tenant.

        Every tool call must be attributable: audit logs, tenant scoping and
        approval tickets are all keyed on (tenant_id, user_id), so a call
        carrying the anonymous sentinels cannot be safely executed or later
        reconstructed. Checked at the dispatch gate in `ToolRegistry.execute()`.
        """
        return bool(
            self.tenant_id
            and self.user_id
            and self.tenant_id != UNSCOPED_TENANT_ID
            and self.user_id != ANONYMOUS_USER_ID
        )

    def has_role(self, required_role: str) -> bool:
        """Check if user has a required role"""
        if required_role in self.roles or "admin" in self.roles or "super_admin" in self.roles:
            return True
        return self.role.upper() in {str(required_role).upper(), "ADMIN"}

    def is_admin(self) -> bool:
        """Check if context belongs to an admin"""
        if self.role.upper() == "ADMIN":
            return True
        return any(r in ["admin", "super_admin", "farm_manager"] for r in self.roles)


class ToolResult(BaseModel):
    """
    Unified Tool Execution Result Contract.
    Conforms to DSH ReAct loop and MCP standard JSON-RPC protocol.
    """
    success: bool = Field(..., description="工具执行是否成功")
    data: Any = Field(default=None, description="结构化返回数据")
    error_message: Optional[str] = Field(default=None, description="错误信息（当 success=False 时）")
    error_code: Optional[str] = Field(default=None, description="错误代码")
    execution_time_ms: float = Field(default=0.0, description="执行耗时（毫秒）")
    trace_events: List[Dict[str, Any]] = Field(default_factory=list, description="遥测跟踪事件")
    requires_approval: bool = Field(default=False, description="是否触发 L3 人工审批硬门禁")
    approval_ticket: Optional[Dict[str, Any]] = Field(default=None, description="挂起的审批工单详情")

    model_config = ConfigDict(extra="allow")

    @classmethod
    def ok(
        cls,
        data: Any,
        execution_time_ms: float = 0.0,
        trace_events: Optional[List[Dict[str, Any]]] = None,
    ) -> "ToolResult":
        """Create a successful ToolResult"""
        return cls(
            success=True,
            data=data,
            execution_time_ms=execution_time_ms,
            trace_events=trace_events or [],
            requires_approval=False,
        )

    @classmethod
    def fail(
        cls,
        error_message: str,
        error_code: Optional[str] = "EXECUTION_ERROR",
        execution_time_ms: float = 0.0,
        trace_events: Optional[List[Dict[str, Any]]] = None,
    ) -> "ToolResult":
        """Create a failed ToolResult"""
        return cls(
            success=False,
            error_message=error_message,
            error_code=error_code,
            execution_time_ms=execution_time_ms,
            trace_events=trace_events or [],
            requires_approval=False,
        )

    @classmethod
    def approval_suspended(
        cls,
        ticket: Dict[str, Any],
        message: str = "Operation suspended pending human approval",
        execution_time_ms: float = 0.0,
    ) -> "ToolResult":
        """Create an Approval Suspended ToolResult for L3 Hard Gate"""
        return cls(
            success=False,
            data=None,
            error_message=message,
            error_code="APPROVAL_REQUIRED",
            execution_time_ms=execution_time_ms,
            requires_approval=True,
            approval_ticket=ticket,
        )


class ToolParameter(BaseModel):
    """
    Individual parameter descriptor for atomic tool contract.
    """
    name: str = Field(..., description="参数名称")
    type: str = Field(..., description="参数类型 (string, integer, number, boolean, array, object)")
    description: str = Field(..., description="参数语义描述")
    required: bool = Field(default=True, description="是否必填")
    default: Any = Field(default=None, description="默认值")
    enum_values: Optional[List[Any]] = Field(default=None, description="枚举取值列表")
    pattern: Optional[str] = Field(default=None, description="正则表达式约束")
    minimum: Optional[Union[int, float]] = Field(default=None, description="最小值")
    maximum: Optional[Union[int, float]] = Field(default=None, description="最大值")


def convert_pydantic_to_draft07(
    model_cls: Type[BaseModel],
    title: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Convert Pydantic model into a 100% compliant JSON Schema Draft-07 dictionary.
    """
    raw_schema = model_cls.model_json_schema()
    draft07_schema = copy.deepcopy(raw_schema)
    
    draft07_schema["$schema"] = DRAFT07_SCHEMA_URL
    if title:
        draft07_schema["title"] = title

    # Clean up Pydantic v2 specific properties if needed
    def _clean_node(node: Any) -> None:
        if isinstance(node, dict):
            # If $defs exists, ensure it's compatible
            for key, val in list(node.items()):
                _clean_node(val)
        elif isinstance(node, list):
            for item in node:
                _clean_node(item)

    _clean_node(draft07_schema)

    # Validate against Draft-07 meta-schema
    Draft7Validator.check_schema(draft07_schema)
    return draft07_schema


class ToolContract(BaseModel):
    """
    Strict Atomic Tool Contract.
    Encapsulates metadata, JSON Schema Draft-07 definitions, risk tiering,
    timeouts, retries, and side-effect annotations.
    """
    name: str = Field(..., description="工具唯一标识名称，如 'get_single_pig_snapshot'")
    description: str = Field(..., description="工具功能与调用时机描述")
    risk_level: RiskLevel = Field(default=RiskLevel.L0, description="安全风险等级 (L0/L1/L2/L3)")
    input_model: Optional[Type[BaseModel]] = Field(default=None, description="输入参数 Pydantic 类型")
    output_model: Optional[Type[BaseModel]] = Field(default=None, description="输出结果 Pydantic 类型")
    input_schema: Optional[Dict[str, Any]] = Field(default=None, description="输入 JSON Schema Draft-07")
    output_schema: Optional[Dict[str, Any]] = Field(default=None, description="输出 JSON Schema Draft-07")
    timeout_seconds: float = Field(default=30.0, gt=0, description="执行超时时间（秒）")
    max_retries: int = Field(default=0, ge=0, description="失败最大重试次数")
    retry_backoff_base: float = Field(default=0.5, ge=0.01, description="重试指数退避基数（秒）")
    side_effects: bool = Field(default=False, description="是否具有写数据库或硬件状态等副作用")
    is_deterministic: bool = Field(default=True, description="是否为确定性算法/数值计算（大模型严禁篡改数值）")
    requires_approval: bool = Field(default=False, description="是否强制需要人工审批凭证 (L3 IoT门禁)")

    model_config = ConfigDict(arbitrary_types_allowed=True, extra="allow")

    def __init__(self, **data: Any):
        super().__init__(**data)
        # Automatically generate and validate schemas if models are provided
        if self.input_model and not self.input_schema:
            self.input_schema = convert_pydantic_to_draft07(
                self.input_model,
                title=f"{self.name.title().replace('_', '')}Input"
            )
        elif self.input_schema and "$schema" not in self.input_schema:
            self.input_schema["$schema"] = DRAFT07_SCHEMA_URL
            Draft7Validator.check_schema(self.input_schema)

        if self.output_model and not self.output_schema:
            self.output_schema = convert_pydantic_to_draft07(
                self.output_model,
                title=f"{self.name.title().replace('_', '')}Output"
            )
        elif self.output_schema and "$schema" not in self.output_schema:
            self.output_schema["$schema"] = DRAFT07_SCHEMA_URL
            Draft7Validator.check_schema(self.output_schema)

        # L3 risk level automatically requires approval
        if self.risk_level == RiskLevel.L3:
            self.requires_approval = True

    def get_input_schema(self) -> Dict[str, Any]:
        """Return Draft-07 compliant input JSON schema"""
        if self.input_schema:
            return self.input_schema
        if self.input_model:
            return convert_pydantic_to_draft07(self.input_model)
        return {
            "$schema": DRAFT07_SCHEMA_URL,
            "type": "object",
            "properties": {},
            "additionalProperties": True,
        }

    def get_output_schema(self) -> Dict[str, Any]:
        """Return Draft-07 compliant output JSON schema"""
        if self.output_schema:
            return self.output_schema
        if self.output_model:
            return convert_pydantic_to_draft07(self.output_model)
        return {
            "$schema": DRAFT07_SCHEMA_URL,
            "type": "object",
            "properties": {},
            "additionalProperties": True,
        }

    def to_mcp_tool_schema(self) -> Dict[str, Any]:
        """Convert to Model Context Protocol (MCP) tool format"""
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.get_input_schema(),
        }

    def validate_input(self, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate input arguments against Pydantic model and/or Draft-07 JSON Schema.
        Returns cleaned dictionary or raises ValueError.
        """
        if not isinstance(arguments, dict):
            raise ValueError(f"Arguments must be a dictionary, got {type(arguments).__name__}")

        # If Pydantic input_model is defined, validate with Pydantic
        if self.input_model:
            try:
                validated_model = self.input_model.model_validate(arguments)
                return validated_model.model_dump()
            except ValidationError as e:
                raise ValueError(f"Input validation error for tool '{self.name}': {e.errors()}") from e

        # If input_schema is defined, validate with jsonschema
        schema = self.get_input_schema()
        validator = Draft7Validator(schema)
        errors = list(validator.iter_errors(arguments))
        if errors:
            error_msgs = [f"{e.json_path or 'root'}: {e.message}" for e in errors]
            raise ValueError(f"JSON Schema validation error for tool '{self.name}': {'; '.join(error_msgs)}")

        return arguments

    def validate_output(self, result_data: Any) -> Any:
        """
        Validate output result data against Pydantic output_model if defined.
        """
        if self.output_model and isinstance(result_data, dict):
            try:
                validated = self.output_model.model_validate(result_data)
                return validated.model_dump()
            except ValidationError as e:
                logger.warning(f"Output schema warning for tool '{self.name}': {e}")
                return result_data
        return result_data

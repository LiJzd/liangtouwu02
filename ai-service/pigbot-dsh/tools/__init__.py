# -*- coding: utf-8 -*-
"""
PigBot DSH - Tools Subsystem
============================
Exports ToolContract, SecurityContext, ToolResult, RiskLevel, ToolRegistry,
McpProtocolAdapter, and registers the 8 standard atomic tools.
"""

from .contracts import (
    DRAFT07_SCHEMA_URL,
    RiskLevel,
    SecurityContext,
    ToolContract,
    ToolParameter,
    ToolResult,
    convert_pydantic_to_draft07,
)
from .registry import (
    CircuitBreaker,
    ToolRegistry,
    global_tool_registry,
)
from .mcp_adapter import (
    McpProtocolAdapter,
    MCP_PROTOCOL_VERSION,
    MCP_SERVER_NAME,
    MCP_SERVER_VERSION,
)
from .definitions import (
    # Pig Tools
    GetSinglePigSnapshotInput,
    GetSinglePigSnapshotOutput,
    get_single_pig_snapshot_contract,
    handle_get_single_pig_snapshot,
    # Env Tools
    QueryTodayEnvironmentInput,
    QueryTodayEnvironmentOutput,
    query_today_environment_contract,
    handle_query_today_environment,
    # Knowledge Tools
    QueryLiangtouwuKnowledgeInput,
    QueryLiangtouwuKnowledgeOutput,
    query_liangtouwu_knowledge_contract,
    handle_query_liangtouwu_knowledge,
    # Workflow Tools
    AnalyzePigDiseaseInput,
    AnalyzePigDiseaseOutput,
    analyze_pig_disease_contract,
    handle_analyze_pig_disease,
    PredictPigGrowthInput,
    PredictPigGrowthOutput,
    predict_pig_growth_contract,
    handle_predict_pig_growth,
    RunFarmInspectionInput,
    RunFarmInspectionOutput,
    run_farm_inspection_contract,
    handle_run_farm_inspection,
    GenerateDailyBriefingInput,
    GenerateDailyBriefingOutput,
    generate_daily_briefing_contract,
    handle_generate_daily_briefing,
    # IoT Tools
    ControlIotDeviceInput,
    ControlIotDeviceOutput,
    control_iot_device_contract,
    handle_control_iot_device,
)


def register_all_default_tools(registry: ToolRegistry = global_tool_registry) -> ToolRegistry:
    """
    Register all 8 standard domain tools into the specified registry.
    """
    # 1. Pig snapshot (L0)
    registry.register_tool(get_single_pig_snapshot_contract, handle_get_single_pig_snapshot)
    # 2. Environment query (L0)
    registry.register_tool(query_today_environment_contract, handle_query_today_environment)
    # 3. Knowledge query (L0)
    registry.register_tool(query_liangtouwu_knowledge_contract, handle_query_liangtouwu_knowledge)
    # 4. Disease analysis (L1)
    registry.register_tool(analyze_pig_disease_contract, handle_analyze_pig_disease)
    # 5. Growth prediction (L1)
    registry.register_tool(predict_pig_growth_contract, handle_predict_pig_growth)
    # 6. Farm inspection (L1)
    registry.register_tool(run_farm_inspection_contract, handle_run_farm_inspection)
    # 7. Daily briefing (L1)
    registry.register_tool(generate_daily_briefing_contract, handle_generate_daily_briefing)
    # 8. IoT device control (L3)
    registry.register_tool(control_iot_device_contract, handle_control_iot_device)

    return registry


# Auto-register standard tools on module load into default global registry
register_all_default_tools(global_tool_registry)

__all__ = [
    "DRAFT07_SCHEMA_URL",
    "RiskLevel",
    "SecurityContext",
    "ToolContract",
    "ToolParameter",
    "ToolResult",
    "convert_pydantic_to_draft07",
    "CircuitBreaker",
    "ToolRegistry",
    "global_tool_registry",
    "McpProtocolAdapter",
    "MCP_PROTOCOL_VERSION",
    "MCP_SERVER_NAME",
    "MCP_SERVER_VERSION",
    "register_all_default_tools",
    # Tools & handlers
    "get_single_pig_snapshot_contract",
    "handle_get_single_pig_snapshot",
    "query_today_environment_contract",
    "handle_query_today_environment",
    "query_liangtouwu_knowledge_contract",
    "handle_query_liangtouwu_knowledge",
    "analyze_pig_disease_contract",
    "handle_analyze_pig_disease",
    "predict_pig_growth_contract",
    "handle_predict_pig_growth",
    "run_farm_inspection_contract",
    "handle_run_farm_inspection",
    "generate_daily_briefing_contract",
    "handle_generate_daily_briefing",
    "control_iot_device_contract",
    "handle_control_iot_device",
]

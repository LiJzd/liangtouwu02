# -*- coding: utf-8 -*-
"""
PigBot DSH - Atomic Tool Definitions Module
==========================================
Contains definitions for the 8 standard domain tools:
- pig_tools.py: get_single_pig_snapshot (L0)
- env_tools.py: query_today_environment (L0)
- knowledge_tools.py: query_liangtouwu_knowledge (L0)
- workflow_tools.py: analyze_pig_disease (L1), predict_pig_growth (L1), run_farm_inspection (L1), generate_daily_briefing (L1)
- iot_tools.py: control_iot_device (L3)
"""

from .pig_tools import (
    GetSinglePigSnapshotInput,
    GetSinglePigSnapshotOutput,
    get_single_pig_snapshot_contract,
    handle_get_single_pig_snapshot,
)
from .env_tools import (
    QueryTodayEnvironmentInput,
    QueryTodayEnvironmentOutput,
    query_today_environment_contract,
    handle_query_today_environment,
)
from .knowledge_tools import (
    QueryLiangtouwuKnowledgeInput,
    QueryLiangtouwuKnowledgeOutput,
    query_liangtouwu_knowledge_contract,
    handle_query_liangtouwu_knowledge,
)
from .workflow_tools import (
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
)
from .iot_tools import (
    ControlIotDeviceInput,
    ControlIotDeviceOutput,
    control_iot_device_contract,
    handle_control_iot_device,
)

__all__ = [
    "GetSinglePigSnapshotInput",
    "GetSinglePigSnapshotOutput",
    "get_single_pig_snapshot_contract",
    "handle_get_single_pig_snapshot",
    "QueryTodayEnvironmentInput",
    "QueryTodayEnvironmentOutput",
    "query_today_environment_contract",
    "handle_query_today_environment",
    "QueryLiangtouwuKnowledgeInput",
    "QueryLiangtouwuKnowledgeOutput",
    "query_liangtouwu_knowledge_contract",
    "handle_query_liangtouwu_knowledge",
    "AnalyzePigDiseaseInput",
    "AnalyzePigDiseaseOutput",
    "analyze_pig_disease_contract",
    "handle_analyze_pig_disease",
    "PredictPigGrowthInput",
    "PredictPigGrowthOutput",
    "predict_pig_growth_contract",
    "handle_predict_pig_growth",
    "RunFarmInspectionInput",
    "RunFarmInspectionOutput",
    "run_farm_inspection_contract",
    "handle_run_farm_inspection",
    "GenerateDailyBriefingInput",
    "GenerateDailyBriefingOutput",
    "generate_daily_briefing_contract",
    "handle_generate_daily_briefing",
    "ControlIotDeviceInput",
    "ControlIotDeviceOutput",
    "control_iot_device_contract",
    "handle_control_iot_device",
]

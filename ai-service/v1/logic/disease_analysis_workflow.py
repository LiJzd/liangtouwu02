# -*- coding: utf-8 -*-
"""
基于 LangGraph 的固定疾病分析与兽医诊断工作流
"""
import json
import logging
from typing import TypedDict, Annotated, Sequence, List, Dict, Optional, Any
from langchain_core.messages import BaseMessage, SystemMessage, HumanMessage, AIMessage
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field
import re

from v1.common.llm_client import DashScopeNativeChat
from v1.logic.bot_tools import (
    tool_get_pig_info_by_id,
    tool_query_pig_disease_rag,
    tool_query_env_status,
    tool_query_pig_health_records,
)

logger = logging.getLogger("disease_workflow")

# ============================================================
# 1. 状态定义 (State Definition)
# ============================================================
class DiseaseAnalysisState(TypedDict):
    messages: Annotated[Sequence[BaseMessage], add_messages]

    user_query: str
    pig_id: Optional[str]
    tenant_id: Optional[str]
    user_id: Optional[str]

    pig_profile: Dict
    health_records: List[Dict]
    feeding_records: List[Dict]
    weight_records: List[Dict]
    environment_data: Dict
    recent_alerts: List[Dict]

    diagnosis_context: Dict
    data_quality_issues: List[Dict]

    disease_analysis_result: Dict
    follow_up_questions: List[str]

    safety_review_result: Dict
    human_review_required: bool
    errors: List[Dict]
    fallback_triggered: bool

    final_answer: str

# ============================================================
# 2. 强类型结构定义 (Pydantic Schema)
# ============================================================
class AIAnalysisOutput(BaseModel):
    risk_level: str = Field(description="low | medium | high | unknown")
    possible_causes: List[str] = Field(description="可能引发疾病的原因列表")
    evidence_fields: List[str] = Field(description="做出判断的依据字段名称")
    suggested_checks: List[str] = Field(description="建议人工进行的检查项")
    follow_up_questions: List[str] = Field(description="由于信息缺失需要追问的问题")
    uncertainty_reason: str = Field(description="如果无法确诊，说明不确定的原因")
    human_review_required: bool = Field(description="是否属于高风险或无法判断，需要人工审核")

# ============================================================
# 3. 辅助函数
# ============================================================
def get_llm():
    import os
    from v1.common.config import get_settings
    settings = get_settings()
    api_key = os.environ.get("DASHSCOPE_API_KEY") or getattr(settings, "dashscope_api_key", "dummy_key")
    model = os.environ.get("DASHSCOPE_MODEL") or getattr(settings, "dashscope_model", "qwen3.5-flash")
    return DashScopeNativeChat(model=model, api_key=api_key, streaming=False)

def _safe_json_parse(text: str) -> dict:
    try:
        # 尝试剥离 markdown 的 json 代码块
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0].strip()
        elif "```" in text:
            text = text.split("```")[1].split("```")[0].strip()
        return json.loads(text)
    except Exception as e:
        logger.error(f"JSON parsing failed: {e}")
        raise ValueError(f"JSON Parsing failed: {e}")

# ============================================================
# 4. 图节点定义 (Nodes)
# ============================================================
async def extract_disease_request_node(state: DiseaseAnalysisState) -> dict:
    """提取猪 ID 和症状描述"""
    logger.info("Node: extract_disease_request_node")
    user_query = state.get("user_query", "")
    pig_id = state.get("pig_id")
    
    if not pig_id:
        pig_id_match = re.search(r"(PIG|LTW|LTW-)[-\s]*(\d+)", user_query, re.I)
        if pig_id_match:
            # 标准化格式
            prefix = pig_id_match.group(1).upper()
            if not prefix.endswith("-"):
                prefix += "-"
            pig_id = f"{prefix}{pig_id_match.group(2)}"
    
    return {"pig_id": pig_id}

async def clarification_node(state: DiseaseAnalysisState) -> dict:
    """如果缺少关键信息，提示用户补充"""
    logger.info("Node: clarification_node")
    ans = "请问您要咨询哪只猪的健康状况？请提供它的耳标号（如 PIG-001）或者更详细的症状描述。"
    return {"final_answer": ans}

async def load_pig_profile_node(state: DiseaseAnalysisState) -> dict:
    logger.info("Node: load_pig_profile_node")
    pig_id = state.get("pig_id")
    errors = list(state.get("errors", []))
    try:
        if pig_id:
            res = await tool_get_pig_info_by_id(json.dumps({"pig_id": pig_id}))
            parsed = _safe_json_parse(res) if "{" in res else {"raw": res}
            return {"pig_profile": parsed if isinstance(parsed, dict) else {}}
    except Exception as e:
        errors.append({"node": "load_pig_profile_node", "error_type": type(e).__name__, "message": str(e)})
        return {"errors": errors}
    return {}

async def load_recent_health_context_node(state: DiseaseAnalysisState) -> dict:
    logger.info("Node: load_recent_health_context_node")
    pig_id = state.get("pig_id")
    errors = list(state.get("errors", []))
    try:
        res = await tool_query_pig_health_records(json.dumps({"pig_id": pig_id}))
        parsed = _safe_json_parse(res) if "{" in res else {"raw": res}
        return {"health_records": [parsed] if isinstance(parsed, dict) else []}
    except Exception as e:
        errors.append({"node": "load_recent_health_context_node", "error_type": type(e).__name__, "message": str(e)})
        return {"errors": errors}

async def load_feeding_weight_environment_node(state: DiseaseAnalysisState) -> dict:
    logger.info("Node: load_feeding_weight_environment_node")
    errors = list(state.get("errors", []))
    try:
        # Load environment
        env_res = await tool_query_env_status(json.dumps({"area": "全场"}))
        env_parsed = _safe_json_parse(env_res) if "{" in env_res else {"raw": env_res}
        
        # Load Rag (knowledge)
        rag_res = await tool_query_pig_disease_rag(json.dumps({"symptoms": state.get("user_query")}))
        rag_parsed = _safe_json_parse(rag_res) if "{" in rag_res else {"raw": rag_res}
        
        return {
            "environment_data": env_parsed if isinstance(env_parsed, dict) else {},
            "diagnosis_context": {"rag_knowledge": rag_parsed}
        }
    except Exception as e:
        errors.append({"node": "load_feeding_weight_environment_node", "error_type": type(e).__name__, "message": str(e)})
        return {"errors": errors}

async def build_diagnosis_context_node(state: DiseaseAnalysisState) -> dict:
    logger.info("Node: build_diagnosis_context_node")
    ctx = state.get("diagnosis_context", {})
    ctx["pig_profile"] = state.get("pig_profile", {})
    ctx["health_records"] = state.get("health_records", [])
    ctx["environment_data"] = state.get("environment_data", {})
    ctx["user_query"] = state.get("user_query", "")
    return {"diagnosis_context": ctx}

async def ai_disease_analysis_node(state: DiseaseAnalysisState) -> dict:
    logger.info("Node: ai_disease_analysis_node")
    errors = list(state.get("errors", []))
    ctx = state.get("diagnosis_context", {})
    
    prompt = (
        "作为兽医专家，请根据以下诊断上下文分析病症风险。\n"
        "你必须且只能输出合法的 JSON 格式，严格按照以下字段返回，不要有任何多余的说明：\n"
        "{\n"
        '  "risk_level": "low | medium | high | unknown",\n'
        '  "possible_causes": ["原因1", "原因2"],\n'
        '  "evidence_fields": ["依据字段"],\n'
        '  "suggested_checks": ["建议检查1"],\n'
        '  "follow_up_questions": ["追问1"],\n'
        '  "uncertainty_reason": "说明",\n'
        '  "human_review_required": true/false\n'
        "}\n\n"
        f"【诊断上下文】：\n{json.dumps(ctx, ensure_ascii=False, indent=2)}"
    )
    
    llm = get_llm()
    try:
        res = await llm.ainvoke([SystemMessage(content=prompt)])
        content = res.content
        parsed = _safe_json_parse(content)
        return {"disease_analysis_result": parsed}
    except Exception as e:
        errors.append({"node": "ai_disease_analysis_node", "error_type": type(e).__name__, "message": str(e)})
        return {"errors": errors}

async def repair_node(state: DiseaseAnalysisState) -> dict:
    """尝试修复 JSON 解析错误"""
    logger.info("Node: repair_node")
    # 为了简化，在此重试逻辑可以通过将错误计入状态进行有限次重跑
    # 这里直接设置进入 fallback 标志
    return {"fallback_triggered": True}

async def medical_safety_guard_node(state: DiseaseAnalysisState) -> dict:
    logger.info("Node: medical_safety_guard_node")
    ai_result = state.get("disease_analysis_result", {})
    safe_result = dict(ai_result)
    human_review = ai_result.get("human_review_required", False)
    
    risk_level = ai_result.get("risk_level", "unknown").lower()
    if risk_level == "high":
        human_review = True
        
    # 安全策略：拦截明确诊断与剂量
    causes = safe_result.get("possible_causes", [])
    safe_causes = []
    for c in causes:
        if "一定" in c:
            safe_causes.append("疑似" + c.replace("一定", ""))
        elif "确诊" in c:
            safe_causes.append("疑似" + c.replace("确诊", ""))
        elif not c.startswith("疑似") and risk_level == "high":
            safe_causes.append("疑似" + c)
        else:
            safe_causes.append(c)
    safe_result["possible_causes"] = safe_causes
    safe_result["human_review_required"] = human_review
    
    return {
        "safety_review_result": safe_result,
        "human_review_required": human_review
    }

async def disease_response_writer_node(state: DiseaseAnalysisState) -> dict:
    logger.info("Node: disease_response_writer_node")
    safe_result = state.get("safety_review_result", {})
    
    risk_level = safe_result.get("risk_level", "unknown")
    causes = "、".join(safe_result.get("possible_causes", []))
    checks = "\n- ".join(safe_result.get("suggested_checks", []))
    f_qs = "\n- ".join(safe_result.get("follow_up_questions", []))
    
    risk_md = {"low": "🟢 低风险", "medium": "🟡 中风险", "high": "🔴 高风险", "unknown": "⚪ 风险未知"}.get(risk_level, risk_level)
    
    ans = f"### 兽医健康分析报告\n\n**风险评估等级**：{risk_md}\n\n"
    if causes:
        ans += f"**可能原因**：{causes}\n\n"
    if checks:
        ans += f"**建议进行以下检查**：\n- {checks}\n\n"
        
    if safe_result.get("human_review_required"):
        ans += "> ⚠️ **警告**：系统检测到较高风险，当前建议仅供参考。强烈建议尽快联系专业兽医进行现场诊断，切勿擅自用药。\n\n"
        
    if f_qs:
        ans += f"**为了更准确地分析，请补充以下信息**：\n- {f_qs}\n"
        
    return {"final_answer": ans}

async def fallback_node(state: DiseaseAnalysisState) -> dict:
    logger.info("Node: fallback_node")
    errors = state.get("errors", [])
    error_msg = errors[-1].get("message", "未知错误") if errors else "解析失败"
    ans = f"抱歉，在尝试处理疾病分析请求时系统遇到了一些困难（错误：{error_msg}）。为了您的财产安全，建议您直接查验现场设备状态并联系人工兽医协助。"
    return {"final_answer": ans, "fallback_triggered": True}

# ============================================================
# 5. 图结构定义 (Graph Edges & Compilation)
# ============================================================
def extract_router(state: DiseaseAnalysisState):
    if not state.get("pig_id"):
        return "clarification_node"
    return "load_pig_profile_node"

def error_router_pig_profile(state: DiseaseAnalysisState):
    if state.get("errors"): return "fallback_node"
    return "load_recent_health_context_node"

def error_router_health(state: DiseaseAnalysisState):
    if state.get("errors"): return "fallback_node"
    return "load_feeding_weight_environment_node"

def error_router_env(state: DiseaseAnalysisState):
    if state.get("errors"): return "fallback_node"
    return "build_diagnosis_context_node"

def error_router_ai(state: DiseaseAnalysisState):
    if state.get("errors"): return "repair_node"
    return "medical_safety_guard_node"

def repair_router(state: DiseaseAnalysisState):
    if state.get("fallback_triggered"):
        return "fallback_node"
    return "ai_disease_analysis_node"

def build_disease_workflow() -> StateGraph:
    workflow = StateGraph(DiseaseAnalysisState)
    
    # 注册节点
    workflow.add_node("extract_disease_request_node", extract_disease_request_node)
    workflow.add_node("clarification_node", clarification_node)
    workflow.add_node("load_pig_profile_node", load_pig_profile_node)
    workflow.add_node("load_recent_health_context_node", load_recent_health_context_node)
    workflow.add_node("load_feeding_weight_environment_node", load_feeding_weight_environment_node)
    workflow.add_node("build_diagnosis_context_node", build_diagnosis_context_node)
    workflow.add_node("ai_disease_analysis_node", ai_disease_analysis_node)
    workflow.add_node("repair_node", repair_node)
    workflow.add_node("medical_safety_guard_node", medical_safety_guard_node)
    workflow.add_node("disease_response_writer_node", disease_response_writer_node)
    workflow.add_node("fallback_node", fallback_node)
    
    # 定义执行流
    workflow.set_entry_point("extract_disease_request_node")
    
    workflow.add_conditional_edges(
        "extract_disease_request_node",
        extract_router,
        {"clarification_node": "clarification_node", "load_pig_profile_node": "load_pig_profile_node"}
    )
    
    workflow.add_edge("clarification_node", END)
    
    workflow.add_conditional_edges("load_pig_profile_node", error_router_pig_profile, {"fallback_node": "fallback_node", "load_recent_health_context_node": "load_recent_health_context_node"})
    workflow.add_conditional_edges("load_recent_health_context_node", error_router_health, {"fallback_node": "fallback_node", "load_feeding_weight_environment_node": "load_feeding_weight_environment_node"})
    workflow.add_conditional_edges("load_feeding_weight_environment_node", error_router_env, {"fallback_node": "fallback_node", "build_diagnosis_context_node": "build_diagnosis_context_node"})
    
    workflow.add_edge("build_diagnosis_context_node", "ai_disease_analysis_node")
    
    workflow.add_conditional_edges("ai_disease_analysis_node", error_router_ai, {"repair_node": "repair_node", "medical_safety_guard_node": "medical_safety_guard_node"})
    
    workflow.add_conditional_edges("repair_node", repair_router, {"fallback_node": "fallback_node", "ai_disease_analysis_node": "ai_disease_analysis_node"})
    
    workflow.add_edge("medical_safety_guard_node", "disease_response_writer_node")
    workflow.add_edge("disease_response_writer_node", END)
    workflow.add_edge("fallback_node", END)
    
    return workflow.compile()

# 全局单例编译工作流
disease_workflow_app = build_disease_workflow()

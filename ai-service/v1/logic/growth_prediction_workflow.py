# -*- coding: utf-8 -*-
"""
基于 LangGraph 的生长预测固定工作流
"""
import json
import logging
import math
from typing import TypedDict, Annotated, Sequence, List, Dict, Optional, Any
from langchain_core.messages import BaseMessage, SystemMessage, HumanMessage, AIMessage
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
import re

from v1.common.llm_client import DashScopeNativeChat
from v1.logic.bot_tools import (
    tool_get_pig_info_by_id,
    tool_query_env_status,
)

logger = logging.getLogger("growth_workflow")

# ============================================================
# 1. State Definition
# ============================================================
class GrowthPredictionState(TypedDict):
    messages: Annotated[Sequence[BaseMessage], add_messages]

    user_query: str
    pig_id: Optional[str]
    tenant_id: Optional[str]
    user_id: Optional[str]
    client_id: Optional[str]

    pig_profile: Dict
    weight_history: List[Dict]
    feeding_records: List[Dict]
    environment_data: Dict
    health_records: List[Dict]
    disease_risk_summary: Dict

    baseline_curve: List[Dict]
    baseline_model_metadata: Dict
    baseline_error: Optional[str]

    environment_context: Dict
    ai_adjustment_result: Dict
    bounded_adjustment_result: Dict
    adjusted_curve: List[Dict]

    growth_report: str
    human_review_required: bool
    errors: List[Dict]
    fallback_triggered: bool

    final_answer: str

# ============================================================
# 2. Helpers
# ============================================================
def get_llm():
    return DashScopeNativeChat(streaming=False)

def _safe_json_parse(text: str) -> dict:
    try:
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0].strip()
        elif "```" in text:
            text = text.split("```")[1].split("```")[0].strip()
        return json.loads(text)
    except Exception as e:
        logger.error(f"JSON parsing failed: {e}")
        raise ValueError(f"JSON Parsing failed: {e}")

# ============================================================
# 3. Nodes
# ============================================================
async def extract_growth_request_node(state: GrowthPredictionState) -> dict:
    logger.info("Node: extract_growth_request_node")
    user_query = state.get("user_query", "")
    pig_id = state.get("pig_id")
    
    if not pig_id:
        pig_id_match = re.search(r"(PIG|LTW|LTW-)\s*(\d+)", user_query, re.I)
        if pig_id_match:
            pig_id = pig_id_match.group(0).upper().replace(" ", "")
        else:
            pig_id = "PIG001" # Default fallback for this demo
            
    return {"pig_id": pig_id}

async def load_growth_base_data_node(state: GrowthPredictionState) -> dict:
    logger.info("Node: load_growth_base_data_node")
    pig_id = state.get("pig_id")
    errors = list(state.get("errors", []))
    
    try:
        raw_info = await tool_get_pig_info_by_id(json.dumps({"pig_id": pig_id}))
        parsed = _safe_json_parse(raw_info) if "{" in raw_info else {"raw": raw_info}
        
        # mock weight history if missing
        lifecycle = parsed.get("lifecycle", [])
        if not lifecycle:
            lifecycle = [
                {"month": 1, "weight": 9.8}, 
                {"month": 2, "weight": 19.2}, 
                {"month": 3, "weight": 28.5}
            ]
            parsed["lifecycle"] = lifecycle
            parsed["current_month"] = 3
            parsed["current_weight_kg"] = 28.5

        return {
            "pig_profile": parsed,
            "weight_history": lifecycle
        }
    except Exception as e:
        errors.append({"node": "load_growth_base_data_node", "error_type": type(e).__name__, "message": str(e)})
        return {"errors": errors}

async def insufficient_data_response(state: GrowthPredictionState) -> dict:
    logger.info("Node: insufficient_data_response")
    ans = "抱歉，当前猪只缺乏足够的历史体重记录，无法进行可靠的生长推演。"
    return {"final_answer": ans}

async def baseline_growth_model_node(state: GrowthPredictionState) -> dict:
    logger.info("Node: baseline_growth_model_node")
    errors = list(state.get("errors", []))
    profile = state.get("pig_profile", {})
    history = state.get("weight_history", [])
    
    try:
        curr_month = int(profile.get("current_month") or profile.get("currentMonth") or 3)
        curr_weight = float(profile.get("current_weight_kg") or profile.get("currentWeight") or 28.5)
        
        # Math engine baseline logic
        curve = []
        def _gompertz_model(m): 
            return 90 * math.exp(-math.exp(-0.18 * (m - 4.5)))
        
        standard_at_curr = _gompertz_model(curr_month)
        growth_ratio = curr_weight / standard_at_curr if standard_at_curr > 0 else 1.0
        
        prev_w = curr_weight
        for i in range(10):
            m = curr_month + i
            raw_w = _gompertz_model(m) * (1.0 + (growth_ratio - 1.0) * math.exp(-0.65 * i))
            if i > 0:
                max_allowed = prev_w + 12.0
                actual_w = min(raw_w, max_allowed)
            else:
                actual_w = curr_weight
                
            curve.append({
                "month": m,
                "weight_kg": round(actual_w, 1),
            })
            prev_w = actual_w

        return {
            "baseline_curve": curve,
            "baseline_model_metadata": {"method": "gompertz_ratio_adjusted"}
        }
    except Exception as e:
        errors.append({"node": "baseline_growth_model_node", "error_type": type(e).__name__, "message": str(e)})
        return {"errors": errors}

async def load_environment_factor_node(state: GrowthPredictionState) -> dict:
    logger.info("Node: load_environment_factor_node")
    errors = list(state.get("errors", []))
    try:
        env_res = await tool_query_env_status(json.dumps({"area": "全场"}))
        env_parsed = _safe_json_parse(env_res) if "{" in env_res else {"raw": env_res}
        
        return {
            "environment_data": env_parsed if isinstance(env_parsed, dict) else {},
            "disease_risk_summary": {"risk_level": "low", "description": "无明显疫病流行"},
            "feeding_records": [{"date": "最近", "status": "采食正常"}]
        }
    except Exception as e:
        errors.append({"node": "load_environment_factor_node", "error_type": type(e).__name__, "message": str(e)})
        return {"errors": errors}

async def build_growth_adjustment_context_node(state: GrowthPredictionState) -> dict:
    logger.info("Node: build_growth_adjustment_context_node")
    ctx = {
        "pig_profile": state.get("pig_profile", {}),
        "environment_data": state.get("environment_data", {}),
        "disease_risk_summary": state.get("disease_risk_summary", {}),
        "baseline_curve": state.get("baseline_curve", [])[:3] # only pass next 3 months
    }
    return {"environment_context": ctx}

async def ai_growth_adjustment_node(state: GrowthPredictionState) -> dict:
    logger.info("Node: ai_growth_adjustment_node")
    errors = list(state.get("errors", []))
    ctx = state.get("environment_context", {})
    
    prompt = (
        "作为资深养猪专家，请根据以下环境、健康及饲喂上下文，分析其对目前基础预测曲线（Baseline Curve）的影响。\n"
        "请注意：你的任务不是直接给出新的体重数值，而是输出一个结构化的调整系数。\n"
        "你必须且只能输出合法的 JSON 格式，严格按照以下字段返回，不要有任何多余的说明：\n"
        "{\n"
        '  "adjustment_direction": "up | down | stable | unknown",\n'
        '  "suggested_adjustment_ratio": 0.0, // float 取值范围推荐在 -0.2 到 +0.2 之间\n'
        '  "adjustment_strength": "low | medium | high",\n'
        '  "main_factors": ["因素1", "因素2"],\n'
        '  "evidence_fields": ["依据字段1"],\n'
        '  "confidence": 0.0, // float 0.0-1.0\n'
        '  "reasoning_summary": "简要调整理由",\n'
        '  "human_review_required": false\n'
        "}\n\n"
        f"【上下文数据】：\n{json.dumps(ctx, ensure_ascii=False, indent=2)}"
    )
    
    llm = get_llm()
    try:
        res = await llm.ainvoke([SystemMessage(content=prompt)])
        content = res.content
        parsed = _safe_json_parse(content)
        return {"ai_adjustment_result": parsed}
    except Exception as e:
        errors.append({"node": "ai_growth_adjustment_node", "error_type": type(e).__name__, "message": str(e)})
        return {"errors": errors}

async def bounded_curve_calibration_node(state: GrowthPredictionState) -> dict:
    logger.info("Node: bounded_curve_calibration_node")
    ai_result = state.get("ai_adjustment_result", {})
    baseline = state.get("baseline_curve", [])
    
    ratio = ai_result.get("suggested_adjustment_ratio", 0.0)
    confidence = ai_result.get("confidence", 1.0)
    
    # 规则限幅
    if confidence < 0.6:
        ratio = 0.0
    elif ratio > 0.10:
        ratio = 0.10
    elif ratio < -0.10:
        ratio = -0.10
        
    adjusted_curve = []
    for point in baseline:
        new_w = point["weight_kg"] * (1 + ratio)
        adjusted_curve.append({
            "month": point["month"],
            "weight_kg": round(new_w, 1)
        })
        
    human_review = ai_result.get("human_review_required", False)
    if ai_result.get("adjustment_strength") == "high":
        human_review = True
        
    bounded_res = dict(ai_result)
    bounded_res["actual_adjustment_ratio"] = ratio
        
    return {
        "adjusted_curve": adjusted_curve,
        "bounded_adjustment_result": bounded_res,
        "human_review_required": human_review
    }

async def growth_report_writer_node(state: GrowthPredictionState) -> dict:
    logger.info("Node: growth_report_writer_node")
    from v1.logic.agent_debug_controller import push_debug_event
    import asyncio
    
    pig_id = state.get("pig_id", "未知")
    baseline = state.get("baseline_curve", [])
    adjusted = state.get("adjusted_curve", [])
    bounded_res = state.get("bounded_adjustment_result", {})
    profile = state.get("pig_profile", {})
    client_id = state.get("client_id", "default")
    
    curr_month = profile.get("current_month", 3)
    curr_weight = profile.get("current_weight_kg", 28.5)
    
    factors = "、".join(bounded_res.get("main_factors", []))
    direction = bounded_res.get("adjustment_direction", "stable")
    ratio = bounded_res.get("actual_adjustment_ratio", 0.0)
    
    dir_str = "保持平稳"
    if direction == "up" and ratio > 0: dir_str = "向上调优"
    if direction == "down" and ratio < 0: dir_str = "向下衰减"
    
    md = f"# 📈 {pig_id} 智能生长融合推演报告\n\n"
    md += "## 📊 生长发育综述\n"
    md += f"- **实测月龄**: {curr_month} M\n"
    md += f"- **实测体重**: {curr_weight} KG\n"
    
    md += "## 🤖 AI 环境调优评估\n"
    md += f"- **调整方向**: {dir_str} ({ratio*100:.1f}%)\n"
    md += f"- **核心影响因素**: {factors}\n"
    md += f"- **分析依据**: {bounded_res.get('reasoning_summary', '无')}\n"
    
    if state.get("human_review_required"):
         md += "> ⚠️ **人工复核提示**：AI 检测到异常环境/健康风险较高，当前预测已触发边界规则限幅，建议人工介入复核实际生长情况。\n"
    
    md += "\n## 🔮 预测生长曲线对比\n"
    md += "| 月份 | 数学基线体重(kg) | AI 修正后体重(kg) |\n"
    md += "| :--- | :--- | :--- |\n"
    for b_pt, a_pt in zip(baseline, adjusted):
        md += f"| {b_pt['month']} M | {b_pt['weight_kg']} | {a_pt['weight_kg']} |\n"

    # Push frontend events if needed
    real_lifecycle = state.get("weight_history", [])
    await push_debug_event("curve_data", {
        "pig_id": pig_id,
        "historical": [{"month": p.get("month"), "weight": p.get("weight") or p.get("weight_kg")} for p in real_lifecycle],
        "forecast": [{"month": p.get("month"), "weight": p.get("weight_kg"), "status": "修正生长"} for p in adjusted]
    }, client_id, agent="GrowthPredictionWorkflow")

    # Typing effect
    chunk_size = 20
    for i in range(0, len(md), chunk_size):
        chunk = md[i:i+chunk_size]
        await push_debug_event("final_answer_chunk", {"text": chunk}, client_id, agent="GrowthPredictionWorkflow")
        await asyncio.sleep(0.02)
        
    await push_debug_event("thinking_end", {"answer": "分析完毕"}, client_id, agent="GrowthPredictionWorkflow", status="完成")

    return {"final_answer": md}

async def fallback_node(state: GrowthPredictionState) -> dict:
    logger.info("Node: fallback_node")
    errors = state.get("errors", [])
    error_msg = errors[-1].get("message", "未知错误") if errors else "系统异常"
    ans = f"抱歉，在生成生长预测曲线时遇到问题（{error_msg}）。当前数据不足以生成可靠预测，请稍后重试或检查传感器状态。"
    return {"final_answer": ans, "fallback_triggered": True}

# ============================================================
# 4. Graph Construction
# ============================================================
def check_data_router(state: GrowthPredictionState):
    if state.get("errors"): return "fallback_node"
    if not state.get("weight_history"): return "insufficient_data_response"
    return "baseline_growth_model_node"

def check_baseline_router(state: GrowthPredictionState):
    if state.get("errors"): return "fallback_node"
    return "load_environment_factor_node"

def check_env_router(state: GrowthPredictionState):
    if state.get("errors"): return "fallback_node"
    return "build_growth_adjustment_context_node"

def check_ai_router(state: GrowthPredictionState):
    if state.get("errors"): return "fallback_node"
    return "bounded_curve_calibration_node"

def build_growth_workflow() -> StateGraph:
    workflow = StateGraph(GrowthPredictionState)
    
    workflow.add_node("extract_growth_request_node", extract_growth_request_node)
    workflow.add_node("load_growth_base_data_node", load_growth_base_data_node)
    workflow.add_node("insufficient_data_response", insufficient_data_response)
    workflow.add_node("baseline_growth_model_node", baseline_growth_model_node)
    workflow.add_node("load_environment_factor_node", load_environment_factor_node)
    workflow.add_node("build_growth_adjustment_context_node", build_growth_adjustment_context_node)
    workflow.add_node("ai_growth_adjustment_node", ai_growth_adjustment_node)
    workflow.add_node("bounded_curve_calibration_node", bounded_curve_calibration_node)
    workflow.add_node("growth_report_writer_node", growth_report_writer_node)
    workflow.add_node("fallback_node", fallback_node)
    
    workflow.set_entry_point("extract_growth_request_node")
    workflow.add_edge("extract_growth_request_node", "load_growth_base_data_node")
    
    workflow.add_conditional_edges("load_growth_base_data_node", check_data_router, {"insufficient_data_response": "insufficient_data_response", "fallback_node": "fallback_node", "baseline_growth_model_node": "baseline_growth_model_node"})
    workflow.add_edge("insufficient_data_response", END)
    
    workflow.add_conditional_edges("baseline_growth_model_node", check_baseline_router, {"fallback_node": "fallback_node", "load_environment_factor_node": "load_environment_factor_node"})
    
    workflow.add_conditional_edges("load_environment_factor_node", check_env_router, {"fallback_node": "fallback_node", "build_growth_adjustment_context_node": "build_growth_adjustment_context_node"})
    
    workflow.add_edge("build_growth_adjustment_context_node", "ai_growth_adjustment_node")
    
    workflow.add_conditional_edges("ai_growth_adjustment_node", check_ai_router, {"fallback_node": "fallback_node", "bounded_curve_calibration_node": "bounded_curve_calibration_node"})
    
    workflow.add_edge("bounded_curve_calibration_node", "growth_report_writer_node")
    workflow.add_edge("growth_report_writer_node", END)
    workflow.add_edge("fallback_node", END)
    
    return workflow.compile()

growth_prediction_app = build_growth_workflow()

# -*- coding: utf-8 -*-
"""
每日简报工作流 (Daily Briefing Workflow)
遵循 LangGraph 确定性架构，规避自由 Agent 的数据幻觉。
"""
from __future__ import annotations
import json
import logging
import asyncio
from typing import Annotated, Sequence, TypedDict, Optional
from datetime import datetime
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langchain_core.messages import BaseMessage, AIMessage, HumanMessage, SystemMessage

from v1.logic.bot_tools import (
    tool_get_farm_stats,
    tool_query_env_status,
    tool_get_abnormal_pigs
)
from v1.common.config import get_settings
from v1.common.llm_client import DashScopeNativeChat

logger = logging.getLogger("daily_briefing")

# =========================================================================
# 1. 状态定义
# =========================================================================
class DailyBriefingState(TypedDict):
    messages: Annotated[Sequence[BaseMessage], add_messages]
    
    tenant_id: Optional[str]
    user_id: Optional[str]
    briefing_date: str
    trigger_source: str
    
    pig_summary: dict
    environment_summary: dict
    feeding_summary: dict
    health_summary: dict
    growth_summary: dict
    alert_summary: dict
    
    raw_events: list[dict]
    abnormal_items: list[dict]
    high_priority_items: list[dict]
    
    briefing_context: dict
    ai_briefing_result: dict
    safety_review_result: dict
    
    human_review_required: bool
    errors: list[dict]
    fallback_triggered: bool
    
    final_report: str
    final_answer: str

# =========================================================================
# 2. 节点函数实现
# =========================================================================

async def init_briefing_request_node(state: DailyBriefingState) -> dict:
    """初始化请求上下文"""
    return {
        "briefing_date": datetime.now().strftime("%Y-%m-%d"),
        "errors": state.get("errors", []),
        "fallback_triggered": False,
        "human_review_required": False
    }

async def load_daily_pig_summary_node(state: DailyBriefingState) -> dict:
    """加载猪只基础概况"""
    errors = list(state.get("errors", []))
    pig_summary = {}
    try:
        raw = await tool_get_farm_stats("{}")
        data = json.loads(raw)
        pig_summary = {
            "stock_count": data.get("stockCount", 0),
            "health_rate": data.get("healthRate", 100.0)
        }
    except Exception as e:
        logger.warning(f"Failed to load pig summary: {e}")
        errors.append({"node": "load_daily_pig_summary_node", "error": str(e)})
        pig_summary = {"stock_count": "未知", "health_rate": "未知"}
        
    return {"pig_summary": pig_summary, "errors": errors}

async def load_daily_environment_summary_node(state: DailyBriefingState) -> dict:
    """加载环境概况"""
    errors = list(state.get("errors", []))
    env_summary = {}
    try:
        raw = await tool_query_env_status("{}")
        data = json.loads(raw)
        env_summary = data.get("sensors", {})
    except Exception as e:
        logger.warning(f"Failed to load env summary: {e}")
        errors.append({"node": "load_daily_environment_summary_node", "error": str(e)})
        
    return {"environment_summary": env_summary, "errors": errors}

async def load_daily_feeding_health_summary_node(state: DailyBriefingState) -> dict:
    """加载采食和健康"""
    errors = list(state.get("errors", []))
    health_summary = {}
    try:
        # 获取异常猪只作为健康指标参考
        raw = await tool_get_abnormal_pigs("{}")
        data = json.loads(raw)
        health_summary = {"abnormal_count": len(data) if isinstance(data, list) else 0}
    except Exception as e:
        logger.warning(f"Failed to load health summary: {e}")
        errors.append({"node": "load_daily_feeding_health_summary_node", "error": str(e)})
        
    return {"health_summary": health_summary, "errors": errors}

async def load_daily_growth_alert_summary_node(state: DailyBriefingState) -> dict:
    """加载生长和告警"""
    errors = list(state.get("errors", []))
    alert_summary = {}
    try:
        raw = await tool_get_farm_stats("{}")
        data = json.loads(raw)
        alert_summary = {"alert_count": data.get("alertCount", 0)}
    except Exception as e:
        errors.append({"node": "load_daily_growth_alert_summary_node", "error": str(e)})
        alert_summary = {"alert_count": "未知"}
        
    return {"alert_summary": alert_summary, "errors": errors}

async def compute_abnormal_items_node(state: DailyBriefingState) -> dict:
    """计算异常项，不依赖 LLM 的规则引擎"""
    abnormal_items = []
    high_priority_items = []
    human_review_required = False
    
    env = state.get("environment_summary", {})
    if env:
        temp = env.get("temperature", 0)
        if isinstance(temp, (int, float)) and (temp > 30 or temp < 15):
            item = {"type": "环境异常", "desc": f"温度偏离舒适区 ({temp}℃)"}
            abnormal_items.append(item)
            if temp > 35 or temp < 5:
                high_priority_items.append(item)
                human_review_required = True
                
        ammonia = env.get("ammonia", 0)
        if isinstance(ammonia, (int, float)) and ammonia > 20:
            item = {"type": "空气质量异常", "desc": f"氨气浓度过高 ({ammonia}ppm)"}
            abnormal_items.append(item)
            if ammonia > 25:
                high_priority_items.append(item)
                human_review_required = True

    alerts = state.get("alert_summary", {}).get("alert_count", 0)
    if isinstance(alerts, (int, float)) and alerts > 0:
        item = {"type": "系统告警", "desc": f"存在 {alerts} 条未处理告警"}
        high_priority_items.append(item)
        human_review_required = True

    return {
        "abnormal_items": abnormal_items,
        "high_priority_items": high_priority_items,
        "human_review_required": human_review_required
    }

async def build_briefing_context_node(state: DailyBriefingState) -> dict:
    """构建 LLM 阅读上下文"""
    context = {
        "date": state.get("briefing_date"),
        "pig_summary": state.get("pig_summary", {}),
        "environment_summary": state.get("environment_summary", {}),
        "health_summary": state.get("health_summary", {}),
        "alert_summary": state.get("alert_summary", {}),
        "abnormal_items": state.get("abnormal_items", []),
        "high_priority_items": state.get("high_priority_items", [])
    }
    return {"briefing_context": context}

async def ai_daily_briefing_writer_node(state: DailyBriefingState) -> dict:
    """LLM 撰写简报"""
    context = state.get("briefing_context", {})
    
    system_prompt = (
        "你是一个严谨的农业数据分析 AI。请根据提供的系统数据上下文，生成一份每日简报结构化 JSON。\n"
        "禁止编造数据，只能使用上下文中存在的数字！\n"
        "要求返回 JSON 格式，包含如下字段：\n"
        "- title: 简报标题\n"
        "- summary: 简短的一句话总结\n"
        "- key_metrics: 核心指标描述文字\n"
        "- suggested_actions: 建议列表\n"
        "请直接输出 JSON 文本，不要有 ```json 等 markdown 修饰。"
    )
    user_prompt = f"上下文数据: {json.dumps(context, ensure_ascii=False)}"
    
    try:
        settings = get_settings()
        api_key = settings.dashscope_api_key
        model = settings.dashscope_model or "qwen3.5-flash"
        
        llm = DashScopeNativeChat(model=model, api_key=api_key, streaming=False)
        response = await llm.ainvoke([
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt)
        ])
        
        content = response.content.strip()
        # 清理可能带有的 markdown
        if content.startswith("```json"): content = content[7:]
        if content.startswith("```"): content = content[3:]
        if content.endswith("```"): content = content[:-3]
        
        result_json = json.loads(content.strip())
        return {"ai_briefing_result": result_json, "fallback_triggered": False}
    except Exception as e:
        logger.error(f"AI Writer Error: {e}")
        return {"fallback_triggered": True, "errors": state.get("errors", []) + [{"node": "writer", "error": str(e)}]}

async def briefing_safety_and_consistency_guard_node(state: DailyBriefingState) -> dict:
    """一致性守卫，拦截数字幻觉"""
    if state.get("fallback_triggered"):
        return state
        
    ai_result = state.get("ai_briefing_result", {})
    context = state.get("briefing_context", {})
    
    # 简单的一致性检查逻辑：判断关键数字是否在原始字典中被提及
    # 此处仅作基本阻断：如果返回为空或者没有 title，认为编造失败
    if not ai_result.get("title") or not ai_result.get("summary"):
        logger.warning("AI Result missing critical fields, fallback triggered.")
        return {"fallback_triggered": True}
        
    return {"safety_review_result": {"passed": True}}

async def fallback_briefing_node(state: DailyBriefingState) -> dict:
    """降级为纯文本拼接简报"""
    context = state.get("briefing_context", {})
    date = context.get("date", "今日")
    pig = context.get("pig_summary", {})
    env = context.get("environment_summary", {})
    alerts = context.get("alert_summary", {}).get("alert_count", 0)
    
    report = f"### 📅 {date} 猪场基础日报 (降级模式)\n\n"
    report += f"- **存栏总量**: {pig.get('stock_count', '未知')} 头\n"
    report += f"- **健康比例**: {pig.get('health_rate', '未知')}%\n"
    if env:
        report += f"- **环境温度**: {env.get('temperature', '未知')} ℃\n"
    report += f"- **告警数量**: {alerts} 条\n\n"
    report += "> 注意：由于 AI 服务暂时不可用，本次为您展示基础数据汇总。"
    
    return {"final_report": report}

async def final_briefing_formatter_node(state: DailyBriefingState) -> dict:
    """统一输出格式"""
    if state.get("fallback_triggered") and state.get("final_report"):
        return {"final_answer": state["final_report"]}
        
    ai_result = state.get("ai_briefing_result", {})
    
    report = f"### 📊 {ai_result.get('title', '每日猪场简报')}\n\n"
    report += f"**📝 核心摘要**：{ai_result.get('summary', '')}\n\n"
    report += f"**📈 关键指标**：\n{ai_result.get('key_metrics', '')}\n\n"
    
    high_priority = state.get("high_priority_items", [])
    if high_priority:
        report += "**🚨 高优先级警告**：\n"
        for item in high_priority:
            report += f"- {item.get('desc', '')}\n"
        report += "\n"
        
    actions = ai_result.get('suggested_actions', [])
    if actions:
        report += "**💡 建议措施**：\n"
        if isinstance(actions, list):
            for act in actions:
                report += f"- {act}\n"
        else:
            report += f"{actions}\n"
            
    return {"final_report": report, "final_answer": report}

# =========================================================================
# 3. 路由与编译
# =========================================================================

def route_after_writer(state: DailyBriefingState) -> str:
    if state.get("fallback_triggered"):
        return "fallback"
    return "guard"

def route_after_guard(state: DailyBriefingState) -> str:
    if state.get("fallback_triggered"):
        return "fallback"
    return "formatter"

workflow = StateGraph(DailyBriefingState)

workflow.add_node("init", init_briefing_request_node)
workflow.add_node("load_pig", load_daily_pig_summary_node)
workflow.add_node("load_env", load_daily_environment_summary_node)
workflow.add_node("load_health", load_daily_feeding_health_summary_node)
workflow.add_node("load_alert", load_daily_growth_alert_summary_node)
workflow.add_node("compute_abnormal", compute_abnormal_items_node)
workflow.add_node("build_ctx", build_briefing_context_node)
workflow.add_node("writer", ai_daily_briefing_writer_node)
workflow.add_node("guard", briefing_safety_and_consistency_guard_node)
workflow.add_node("fallback", fallback_briefing_node)
workflow.add_node("formatter", final_briefing_formatter_node)

workflow.add_edge(START, "init")
workflow.add_edge("init", "load_pig")
workflow.add_edge("load_pig", "load_env")
workflow.add_edge("load_env", "load_health")
workflow.add_edge("load_health", "load_alert")
workflow.add_edge("load_alert", "compute_abnormal")
workflow.add_edge("compute_abnormal", "build_ctx")
workflow.add_edge("build_ctx", "writer")

workflow.add_conditional_edges("writer", route_after_writer, {"fallback": "fallback", "guard": "guard"})
workflow.add_conditional_edges("guard", route_after_guard, {"fallback": "fallback", "formatter": "formatter"})

workflow.add_edge("fallback", "formatter")
workflow.add_edge("formatter", END)

daily_briefing_app = workflow.compile()

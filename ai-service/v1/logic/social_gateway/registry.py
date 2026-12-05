# -*- coding: utf-8 -*-
import json
import logging
from dataclasses import dataclass
from typing import Callable, Any, Awaitable, Optional

logger = logging.getLogger("tool_registry")

@dataclass
class ToolDef:
    name: str
    description: str
    level: str  # L0, L1, L2, L3
    func: Callable[[Any], Awaitable[Any]]

class ToolRegistry:
    def __init__(self):
        self._tools: dict[str, ToolDef] = {}

    def register(self, name: str, description: str, level: str, func: Callable[[Any], Awaitable[Any]]):
        self._tools[name] = ToolDef(name=name, description=description, level=level, func=func)
        logger.info(f"Registered Tool in Gateway Registry: {name} [{level}]")

    def get_tool(self, name: str) -> Optional[ToolDef]:
        return self._tools.get(name)

    def list_tools(self) -> dict[str, str]:
        return {name: t.description for name, t in self._tools.items()}

# 全局工具注册表单例
global_registry = ToolRegistry()

# -------------------------------------------------------------
# 对接底层工作流/工具 Wrapper（包装器）
# 这些封装器负责将原始 bot_tools.py 或 Workflow 的调用拉平
# -------------------------------------------------------------

async def wrapper_get_single_pig_snapshot(args: dict) -> str:
    """包装原始 bot_tools.py 中的 tool_get_pig_info_by_id"""
    from v1.logic.bot_tools import tool_get_pig_info_by_id
    pig_id = args.get("pig_id", "")
    if not pig_id:
        return "错误：缺少 pig_id"
    raw_res = await tool_get_pig_info_by_id(json.dumps({"pig_id": pig_id}))
    return raw_res

async def wrapper_run_disease_analysis(args: dict) -> str:
    """包装 disease_analysis_workflow"""
    from v1.logic.disease_analysis_workflow import disease_workflow_app
    from langchain_core.messages import HumanMessage
    
    pig_id = args.get("pig_id", "")
    symptom = args.get("symptom_description", "")
    
    query = f"猪只 {pig_id} 出现如下症状：{symptom}，请进行疾病分析。"
    initial_state = {
        "user_query": query,
        "messages": [HumanMessage(content=query)]
    }
    
    try:
        res = await disease_workflow_app.ainvoke(initial_state)
        return res.get("final_answer", "无法生成诊断结论")
    except Exception as e:
        return f"疾病分析流执行异常: {str(e)}"

async def wrapper_run_growth_prediction(args: dict) -> str:
    """包装 growth_prediction_workflow"""
    from v1.logic.growth_prediction_workflow import growth_prediction_app
    from langchain_core.messages import HumanMessage
    
    pig_id = args.get("pig_id", "")
    range_days = args.get("range_days", 7)
    
    query = f"请预测猪只 {pig_id} 未来 {range_days} 天的生长趋势和体重。"
    initial_state = {
        "user_query": query,
        "messages": [HumanMessage(content=query)]
    }
    
    try:
        res = await growth_prediction_app.ainvoke(initial_state)
        return res.get("final_answer", "无法生成生长预测")
    except Exception as e:
        return f"生长预测流执行异常: {str(e)}"

async def wrapper_run_farm_inspection(args: dict) -> str:
    """包装底层视觉监控和环境查询，模拟栏舍巡检"""
    from v1.logic.bot_tools import tool_capture_pig_farm_snapshot, tool_query_env_status
    pen_id = args.get("pen_id", "未知栏舍")
    
    # 模拟获取截图并附带环境
    env_info = await tool_query_env_status(json.dumps({"area": pen_id}))
    snap_info = await tool_capture_pig_farm_snapshot("{}")
    
    return f"【{pen_id} 现场巡检结果】\n环境状态: {env_info}\n视觉状态: {snap_info}"

async def wrapper_generate_daily_briefing(args: dict) -> str:
    """包装 daily_briefing_workflow"""
    from v1.logic.daily_briefing_workflow import daily_briefing_app as briefing_workflow_app
    from langchain_core.messages import HumanMessage
    
    date_str = args.get("date", "today")
    query = f"生成 {date_str} 的猪场每日简报。"
    
    initial_state = {
        "user_query": query,
        "messages": [HumanMessage(content=query)]
    }
    
    try:
        res = await briefing_workflow_app.ainvoke(initial_state)
        return res.get("final_answer", "无法生成今日简报")
    except Exception as e:
        return f"简报生成异常: {str(e)}"

async def wrapper_query_today_environment(args: dict) -> str:
    from v1.logic.bot_tools import tool_query_env_status
    return await tool_query_env_status(json.dumps({}))

async def wrapper_query_recent_alerts(args: dict) -> str:
    # 简单 mock，后续可对接真实的告警 DB
    return "最近 24 小时告警: 3号舍氨气偏高 (已自动处理), 5号猪活跃度偏低。"

# -------------------------------------------------------------
# 初始化注册表
# -------------------------------------------------------------
global_registry.register(
    "get_single_pig_snapshot", 
    "当用户询问某一头猪的当前状态、健康情况、生长情况、综合画像时调用。输入必须包含 pig_id。",
    "L0", wrapper_get_single_pig_snapshot
)
global_registry.register(
    "run_disease_analysis", 
    "当用户描述猪只异常症状（如不吃食、拉稀等）需要分析疾病风险时调用。输入必须包含 pig_id 和 symptom_description。",
    "L1", wrapper_run_disease_analysis
)
global_registry.register(
    "run_growth_prediction", 
    "当用户询问猪只长得慢、未来体重或生长趋势时调用。输入包含 pig_id 和 range_days。",
    "L1", wrapper_run_growth_prediction
)
global_registry.register(
    "run_farm_inspection", 
    "当用户要求查看猪场、特定栏舍、摄像头现场情况时调用。输入包含 pen_id。",
    "L1", wrapper_run_farm_inspection
)
global_registry.register(
    "generate_daily_briefing", 
    "生成今日猪场情况日报、异常汇总。输入包含 date (如 'today')。",
    "L1", wrapper_generate_daily_briefing
)
global_registry.register(
    "query_today_environment", 
    "查询今日温湿度等环境情况。无必填参数。",
    "L0", wrapper_query_today_environment
)
global_registry.register(
    "query_recent_alerts", 
    "查询最近异常、告警或待处理事项。无必填参数。",
    "L0", wrapper_query_recent_alerts
)

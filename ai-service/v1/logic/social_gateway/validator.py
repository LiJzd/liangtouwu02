# -*- coding: utf-8 -*-
import logging
from .schemas import GatewayState
from .registry import global_registry

logger = logging.getLogger("validator")

def validate_plan_node(state: GatewayState) -> dict:
    """
    校验 Planner 输出是否合法。
    拦截不存在的工具、错误的格式等。
    """
    logger.info("Executing validate_plan_node...")
    plan = state.plan
    
    if not plan:
        return {
            "interruption_reason": "safe_rejection",
            "interruption_message": "规划器未能生成有效计划，已安全阻断。"
        }
        
    # 如果明确需要追问，直接走追问分支
    if plan.required_clarification:
        return {
            "interruption_reason": "clarification",
            "interruption_message": plan.clarification_question or "我需要更多信息才能帮您。"
        }
        
    # 校验每个步骤的 tool_name 是否都在白名单中
    for step in plan.steps:
        tool_def = global_registry.get_tool(step.tool_name)
        if not tool_def:
            logger.warning(f"Validation failed: Unregistered tool '{step.tool_name}'")
            return {
                "interruption_reason": "safe_rejection",
                "interruption_message": f"系统安全策略拦截：试图调用未授权或未知的工具 '{step.tool_name}'。请换个方式提问。"
            }
            
        # 也可以在这里基于工具要求的 Schema 校验 params
        if step.tool_name in ["get_single_pig_snapshot", "run_disease_analysis", "run_growth_prediction"]:
            if "pig_id" not in step.args:
                return {
                    "interruption_reason": "clarification",
                    "interruption_message": "请问您要查询的具体是哪头猪？（请提供猪只编号，例如：3号猪、LTW005 等）"
                }
                
        if step.tool_name == "run_farm_inspection" and "pen_id" not in step.args:
            return {
                "interruption_reason": "clarification",
                "interruption_message": "请问您要查看的是哪个栏舍？（请提供栏号，例如：3号舍）"
            }

    if not plan.steps and not plan.required_clarification:
         return {
            "interruption_reason": "safe_rejection",
            "interruption_message": "我理解了您的意图，但暂时没有对应的工具可以执行操作。"
        }

    return {"validated_plan": plan}

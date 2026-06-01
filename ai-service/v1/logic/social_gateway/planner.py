# -*- coding: utf-8 -*-
import json
import logging
import os
from datetime import datetime

import dashscope
from dashscope import Generation

from v1.common.config import get_settings
from .schemas import GatewayState, ExecutionPlan
from .registry import global_registry
from v1.logic.agent_debug_controller import push_debug_event

logger = logging.getLogger("planner")

async def planner_node(state: GatewayState) -> dict:
    """
    负责将农户自然语言请求转换为结构化执行计划 ExecutionPlan。
    """
    logger.info("Executing planner_node...")
    msg = state.message
    
    if not msg.raw_text and not msg.voice_text:
        # 没有文本，直接返回需要追问
        return {
            "plan": ExecutionPlan(
                intent="unknown",
                goal="获取意图",
                required_clarification=True,
                clarification_question="请问您需要什么帮助？支持文字或语音输入。"
            ),
            "interruption_reason": "clarification",
            "interruption_message": "请问您需要什么帮助？支持文字或语音输入。"
        }
        
    user_input = msg.voice_text or msg.raw_text
    
    # 组装可用工具列表供大模型参考
    tools_desc = ""
    for name, desc in global_registry.list_tools().items():
        tools_desc += f"- **{name}**: {desc}\n"
    
    prompt = f"""你是一个面向猪场农户的“社交智能体网关规划器”。
你的唯一任务是：理解用户的自然语言输入，并输出一份且仅一份符合 JSON Schema 规范的执行计划。

【可用工具列表】
{tools_desc}

【规划规则】
1. 只能从【可用工具列表】中挑选工具（tool_name）。
2. 如果用户的意图明确，但缺少关键参数（如具体的猪只ID、栏舍号），则必须设置 required_clarification=true，并在 clarification_question 中生成友好的追问话术。
3. 如果意图无法与任何可用工具匹配，intent 设为 'unknown'，必须设置 required_clarification=true，说明你只能做的事情。
4. intent 枚举值必须是以下之一: ["single_pig_query", "disease_analysis", "growth_prediction", "farm_inspection", "daily_briefing", "environment_query", "alert_query", "composite_task", "unknown"]
5. 复合任务可以编排多个步骤。
6. 不允许编造或创造任何非列出的工具名称！

【用户输入上下文】
时间：{datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
请根据后面的 user_input 进行规划。

请直接输出符合以下格式的 JSON，不要包含任何额外的 Markdown 标记（例如 ```json）或解释文字：
{{
  "intent": "single_pig_query",
  "goal": "描述目标",
  "required_clarification": false,
  "clarification_question": null,
  "steps": [
    {{
      "step_id": "1",
      "tool_name": "get_single_pig_snapshot",
      "args": {{"pig_id": "xxx"}},
      "reason": "执行原因",
      "risk_level": "low",
      "requires_confirmation": false
    }}
  ],
  "final_response_style": "farmer_friendly_summary"
}}
"""

    settings = get_settings()
    api_key = os.environ.get("DASHSCOPE_API_KEY") or settings.dashscope_api_key
    model = os.environ.get("DASHSCOPE_MODEL") or settings.dashscope_model or "qwen3.5-flash"
    dashscope.api_key = api_key

    try:
        # 调用大模型生成 JSON
        response = Generation.call(
            model=model,
            messages=[
                {'role': 'system', 'content': prompt},
                {'role': 'user', 'content': user_input}
            ],
            result_format='message'
        )
        
        if response.status_code == 200:
            content = response.output.choices[0].message.content.strip()
            # 清理可能的 markdown 代码块
            if content.startswith("```json"):
                content = content[7:]
            if content.endswith("```"):
                content = content[:-3]
            
            plan_dict = json.loads(content)
            plan = ExecutionPlan(**plan_dict)
            
            # 推送规划结果到前端 Trace 面板
            await push_debug_event(
                "thought", 
                {"content": f"**意图识别**：`{plan.intent}`\n**任务目标**：{plan.goal}\n**步骤规划**：{len(plan.steps)} 步"}, 
                client_id=state.trace_id, 
                agent="SocialGateway", 
                status="规划完成"
            )
            
            result = {"plan": plan}
            if plan.required_clarification:
                result["interruption_reason"] = "clarification"
                result["interruption_message"] = plan.clarification_question
            return result
        else:
            logger.error(f"Planner LLM failed: {response.message}")
            raise Exception("LLM call failed")
    except Exception as e:
        logger.error(f"Error in planner_node: {e}")
        # 生成一个兜底的安全阻断计划
        fallback_plan = ExecutionPlan(
            intent="unknown",
            goal="系统繁忙兜底",
            required_clarification=True,
            clarification_question="我现在脑子有点转不过来，请换个简单的说法再试一次好吗？"
        )
        return {
            "plan": fallback_plan,
            "interruption_reason": "clarification",
            "interruption_message": fallback_plan.clarification_question
        }

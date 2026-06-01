# -*- coding: utf-8 -*-
import logging
from .schemas import GatewayState
from v1.logic.agent_debug_controller import push_debug_event

logger = logging.getLogger("aggregator")

async def aggregate_result_node(state: GatewayState) -> dict:
    """
    将多步工具调用的结果聚合成对农户友好的简短总结。
    （也可以调用轻量大模型做文本润色，此处先以直接拼装+简单模板为主）
    """
    logger.info("Executing aggregate_result_node...")
    
    # 如果前面发生了拦截，这里直接组装拦截话术
    if state.interruption_reason:
        await push_debug_event(
            "final_answer", 
            {"answer": state.interruption_message}, 
            client_id=state.trace_id, 
            agent="SocialGateway", 
            status="安全拦截"
        )
        return {"final_response": state.interruption_message}
        
    plan = state.validated_plan
    results = state.execution_results
    
    if not plan or not results:
        return {"final_response": "任务已接收，但没有可反馈的结果。"}
        
    # 如果只有一步，且成功，并且希望原样输出 (比如报告类的本身就是排版好的)
    if len(results) == 1 and results[0].success:
        if plan.final_response_style in ["brief_report", "detailed_report"]:
             return {"final_response": str(results[0].output)}
             
    # 组装多步或普通 summary
    out_lines = []
    
    # 检查是否有错误
    has_error = False
    for res in results:
        if not res.success:
            has_error = True
            out_lines.append(f"⚠️ 在执行【{res.tool_name}】时遇到问题，请稍后再试。")
        else:
            # 取截断的内容以防止太长
            output_str = str(res.output)
            # 简单的拼接
            out_lines.append(f"{output_str}")
            
    if not has_error and plan.final_response_style == "farmer_friendly_summary":
        # 可以前置一段总结话术
        summary = f"帮您查好了。以下是相关情况：\n\n" + "\n\n".join(out_lines)
        final_text = summary.strip()
    else:
        final_text = "\n\n".join(out_lines)
        
    await push_debug_event(
        "final_answer", 
        {"answer": final_text}, 
        client_id=state.trace_id, 
        agent="SocialGateway", 
        status="决策完成"
    )
        
    return {"final_response": final_text}

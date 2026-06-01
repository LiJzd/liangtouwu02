# -*- coding: utf-8 -*-
import logging
from .schemas import GatewayState, StepResult
from .registry import global_registry
from v1.logic.agent_debug_controller import push_debug_event

logger = logging.getLogger("executor")

async def execute_plan_node(state: GatewayState) -> dict:
    """
    负责安全地执行已经被授权和校验过的 Plan。
    """
    logger.info("Executing execute_plan_node...")
    plan = state.validated_plan
    
    # 如果此时 plan 仍为空，且没被拦截，说明是前面流程跳过了
    if not plan:
        return {}
        
    results = []
    
    # 按步顺序执行
    for step in plan.steps:
        tool_def = global_registry.get_tool(step.tool_name)
        if not tool_def:
            results.append(StepResult(
                step_id=step.step_id, 
                tool_name=step.tool_name, 
                success=False, 
                output=None, 
                error_msg="Tool not found in registry at execution time."
            ))
            continue
            
        try:
            # 注入可能需要的全局上下文给工具，如租户ID (视工具签名而定)
            # 为了简便，目前我们只把 args 传进去
            logger.info(f"Executor running tool: {step.tool_name} with args {step.args}")
            
            await push_debug_event(
                "action", 
                {"tool": step.tool_name, "input": str(step.args), "thought": step.reason}, 
                client_id=state.trace_id, 
                agent="GatewayExecutor", 
                status="执行工具"
            )
            
            res_output = await tool_def.func(step.args)
            
            await push_debug_event(
                "observation", 
                {"output": str(res_output)}, 
                client_id=state.trace_id, 
                agent="GatewayExecutor", 
                status="获得观察"
            )
            
            results.append(StepResult(
                step_id=step.step_id, 
                tool_name=step.tool_name, 
                success=True, 
                output=res_output
            ))
        except Exception as e:
            logger.error(f"Executor failed at step {step.tool_name}: {e}")
            results.append(StepResult(
                step_id=step.step_id, 
                tool_name=step.tool_name, 
                success=False, 
                output=None, 
                error_msg=str(e)
            ))
            # 执行失败时不暴露内部堆栈，可选择中断后续任务或继续
            break
            
    return {"execution_results": results}

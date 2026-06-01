# -*- coding: utf-8 -*-
import logging
from .schemas import GatewayState
from .registry import global_registry

from v1.logic.agent_debug_controller import push_debug_event

logger = logging.getLogger("permission")

async def permission_guard_node(state: GatewayState) -> dict:
    """
    执行细粒度的权限校验。
    依赖已校验的计划 (validated_plan) 和用户信息 (user_context)。
    """
    logger.info("Executing permission_guard_node...")
    plan = state.validated_plan
    user = state.user_context
    
    # 如果没有经过 validator 产出的计划，说明可能被阻断了
    if not plan:
        return {}

    # 用户是否绑定？未绑定原则上不允许执行任何业务工具
    if not user or not user.is_bound:
        msg = "⚠️ 安全提示：您当前的微信/QQ尚未绑定猪场农户账号，无法访问或操作业务数据。请先回复“绑定”完成身份验证。"
        await push_debug_event("error", {"message": msg}, client_id=state.trace_id, agent="PermissionGuard", status="鉴权阻断")
        return {
            "interruption_reason": "permission_denied",
            "interruption_message": msg
        }

    # 遍历检查每一步的权限等级
    for step in plan.steps:
        tool_def = global_registry.get_tool(step.tool_name)
        if not tool_def:
            continue
            
        level = tool_def.level
        
        # 简单 RBAC 策略示例
        if level == "L3":
            if user.role != "admin":
                msg = f"越权操作拦截：您当前的身份无权执行高级别修改工具 ({step.tool_name})。"
                await push_debug_event("error", {"message": msg}, client_id=state.trace_id, agent="PermissionGuard", status="越权拦截")
                return {
                    "interruption_reason": "permission_denied",
                    "interruption_message": msg
                }
        elif level == "L2":
            # 必须进行二次确认 (如果尚未确认的话。这里简化处理，直接要求确认)
            if not step.requires_confirmation:
                # 可以在此处标记拦截，返回询问
                pass # 暂略，目前 L0 L1 为主
        elif level == "L1" or level == "L0":
            # L1 L0 允许正常角色执行
            pass

    return {} # 通过

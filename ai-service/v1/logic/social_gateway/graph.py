# -*- coding: utf-8 -*-
from langgraph.graph import StateGraph, END

from .schemas import GatewayState
from .resolver import resolve_user_tenant_node
from .planner import planner_node
from .validator import validate_plan_node
from .permission import permission_guard_node
from .executor import execute_plan_node
from .aggregator import aggregate_result_node
from .audit import audit_log_node

# --- 辅助路由函数 ---

def route_after_resolver(state: GatewayState) -> str:
    if state.interruption_reason:
        # 如果已被标记拦截（如未绑定），直接跳到聚合器
        return "aggregate"
    return "planner"

def route_after_planner(state: GatewayState) -> str:
    # 规划器产生兜底或明确追问
    if state.plan and state.plan.required_clarification:
        return "aggregate" # 交给聚合器输出追问
    return "validator"

def route_after_validator(state: GatewayState) -> str:
    # 被阻断
    if state.interruption_reason:
        return "aggregate"
    return "permission"

def route_after_permission(state: GatewayState) -> str:
    # 被阻断
    if state.interruption_reason:
         return "aggregate"
    return "executor"

# --- 组建图 ---

workflow = StateGraph(GatewayState)

# 注册节点
workflow.add_node("resolve", resolve_user_tenant_node)
workflow.add_node("planner", planner_node)
workflow.add_node("validator", validate_plan_node)
workflow.add_node("permission", permission_guard_node)
workflow.add_node("executor", execute_plan_node)
workflow.add_node("aggregate", aggregate_result_node)
workflow.add_node("audit", audit_log_node)

# 注册边
workflow.set_entry_point("resolve")

workflow.add_conditional_edges("resolve", route_after_resolver, {
    "planner": "planner",
    "aggregate": "aggregate"
})

workflow.add_conditional_edges("planner", route_after_planner, {
    "validator": "validator",
    "aggregate": "aggregate"
})

workflow.add_conditional_edges("validator", route_after_validator, {
    "permission": "permission",
    "aggregate": "aggregate"
})

workflow.add_conditional_edges("permission", route_after_permission, {
    "executor": "executor",
    "aggregate": "aggregate"
})

workflow.add_edge("executor", "aggregate")
workflow.add_edge("aggregate", "audit")
workflow.add_edge("audit", END)

gateway_app = workflow.compile()

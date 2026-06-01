# -*- coding: utf-8 -*-
import logging
from datetime import datetime, timezone

from .schemas import GatewayState

logger = logging.getLogger("audit_log")

def audit_log_node(state: GatewayState) -> dict:
    """
    记录审计日志。
    在真实系统中，这里应该写入 DB 的审计表或输出到专用的日志流（如 ELK）。
    必须记录完整的 Trace 和上下文。
    """
    msg = state.message
    user = state.user_context
    plan = state.plan
    results = state.execution_results
    
    audit_data = {
        "trace_id": state.trace_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "channel": msg.channel,
        "external_user_id": msg.external_user_id,
        "internal_user_id": user.internal_user_id if user else None,
        "tenant_id": user.tenant_id if user else None,
        "role": user.role if user else None,
        "raw_text": msg.raw_text,
        "intent": plan.intent if plan else None,
        "interruption_reason": state.interruption_reason,
        "execution_steps": [
            {
                "step_id": r.step_id,
                "tool_name": r.tool_name,
                "success": r.success,
                "error": r.error_msg
            }
            for r in results
        ]
    }
    
    logger.info(f"=== AUDIT LOG [{state.trace_id}] ===\n{audit_data}")
    
    return {} # 审计节点不改变 State

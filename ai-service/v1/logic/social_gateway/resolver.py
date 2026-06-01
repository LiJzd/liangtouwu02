# -*- coding: utf-8 -*-
import logging
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .schemas import GatewayState, UserContext
from v1.objects.bot_models import BotUser
from v1.logic.agent_debug_controller import push_debug_event

logger = logging.getLogger("user_resolver")

async def fetch_user_from_db(external_user_id: str) -> dict:
    """提供一个可供测试 mock 的分离函数，避免直接 mock 数据库 session。"""
    from v1.common.db import AsyncSessionLocal
    from sqlalchemy import select
    from v1.objects.bot_models import BotUser
    
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(BotUser).where(BotUser.qq_user_id == external_user_id)
        )
        bot_user = result.scalar_one_or_none()
        if bot_user:
            return {
                "tenant_id": bot_user.dms_guild_id or "default_tenant",
                "role": "farmer",
                "permissions": ["read:own", "execute:l1"]
            }
        return None

async def resolve_user_tenant_node(state: GatewayState) -> dict:
    """
    负责将平台消息解析为内部的 UserContext。
    校验用户是否已绑定，提取租户信息。
    """
    logger.info("Executing resolve_user_tenant_node...")
    msg = state.message
    
    user_context = UserContext(
        internal_user_id=msg.external_user_id,
        is_bound=False
    )
    
    if msg.channel == "cron":
        user_context.is_bound = True
        user_context.tenant_id = "cron_tenant"
        user_context.role = "system_admin"
        user_context.permissions = ["read:all", "execute:all"]
        return {"user_context": user_context}
    
    try:
        db_user = await fetch_user_from_db(msg.external_user_id)
        if db_user:
            user_context.is_bound = True
            user_context.tenant_id = db_user["tenant_id"]
            user_context.role = db_user["role"]
            user_context.permissions = db_user["permissions"]
        else:
            user_context.is_bound = False
    except Exception as e:
        logger.error(f"Error resolving user: {e}")
        user_context.is_bound = False

    if not user_context.is_bound:
        msg = "⚠️ 安全提示：您当前的微信/QQ尚未绑定猪场农户账号，无法访问或操作业务数据。请先回复“绑定”完成身份验证。"
        await push_debug_event("error", {"message": msg}, client_id=state.trace_id, agent="UserResolver", status="未绑定账号")
        return {
            "user_context": user_context,
            "interruption_reason": "unbound_user",
            "interruption_message": msg
        }
        
    return {"user_context": user_context}

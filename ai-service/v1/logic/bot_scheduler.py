# -*- coding: utf-8 -*-
"""
智能助手任务调度模块。
负责处理周期性订阅任务，检查并下发每日简报等定时通知。
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select

from sqlalchemy.ext.asyncio import AsyncSession

from v1.common.config import get_settings
from v1.common.db import AsyncSessionLocal
from v1.objects.bot_models import BotSubscription, BotOutbox
from v1.logic.social_gateway.graph import gateway_app
from v1.logic.social_gateway.schemas import UnifiedIncomingMessage

async def enqueue_brief(session: AsyncSession, qq_user_id: str, content: str) -> None:
    outbox = BotOutbox(qq_user_id=qq_user_id, content=content, status="pending")
    session.add(outbox)
    await session.commit()

def is_due(sub: BotSubscription, now_date: datetime.date, now_time: str) -> bool:
    if not sub.enabled:
        return False
    if sub.daily_brief_time != now_time:
        return False
    if sub.last_sent_date == now_date:
        return False
    return True


async def process_due_subscriptions() -> int:
    """
    处理已到期的订阅汇报任务。
    
    执行逻辑：
    1. 时间检查：依据配置时区获取当前系统时间。
    2. 订阅检索：从数据库加载所有活跃的订阅配置。
    3. 任务分发：筛选到期任务，生成简报并载入待发队列。
    """
    settings = get_settings()
    tz = ZoneInfo(settings.bot_timezone)
    now = datetime.now(tz)
    now_time = now.strftime("%H:%M")
    now_date = now.date()

    async with AsyncSessionLocal() as session:
        result = await session.execute(select(BotSubscription))
        subs = result.scalars().all()
        due = [sub for sub in subs if is_due(sub, now_date, now_time)]

        sent_count = 0
        for sub in due:
            try:
                unified_msg = UnifiedIncomingMessage(
                    channel="cron",
                    external_user_id=sub.qq_user_id,
                    raw_text="生成今天日报",
                    metadata={"source": "internal_scheduler", "trigger": "cron"}
                )
                state = await gateway_app.ainvoke({"message": unified_msg})
                content = state.get("final_response", "简报生成失败。")
            except Exception as e:
                import logging
                logging.getLogger("bot_scheduler").error(f"Cron trigger failed for {sub.qq_user_id}: {e}")
                content = f"简报生成异常: {str(e)}"
            
            await enqueue_brief(session, sub.qq_user_id, content)
            sub.last_sent_date = now_date
            sent_count += 1

        if sent_count:
            await session.commit()

    return sent_count


async def scheduler_loop(stop_event: asyncio.Event) -> None:
    """
    调度器主循环，周期性触发订阅检查任务。
    """
    settings = get_settings()
    interval = max(10, int(settings.bot_scheduler_interval_seconds))

    while not stop_event.is_set():
        try:
            await process_due_subscriptions()
        except Exception:
            pass
        await asyncio.sleep(interval)

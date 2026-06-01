# -*- coding: utf-8 -*-
import logging
from typing import Dict, Any

from .base import ChannelAdapter, ChannelResponse
from ..schemas import UnifiedIncomingMessage

logger = logging.getLogger("qq_adapter")

class QQAdapter(ChannelAdapter):
    """QQ 平台通道适配器"""

    async def parse_incoming(self, raw_event: Dict[str, Any]) -> UnifiedIncomingMessage:
        """
        将 QQ 请求转换为 UnifiedIncomingMessage
        此处的 raw_event 预期是由旧的 bot_controller 提取出来的结构字典。
        """
        user_id = raw_event.get("qq_user_id")
        group_id = raw_event.get("guild_id")
        text = raw_event.get("message", "")
        images = raw_event.get("image_urls", [])
        
        return UnifiedIncomingMessage(
            channel="qq",
            external_user_id=str(user_id) if user_id else "unknown_qq",
            external_group_id=str(group_id) if group_id else None,
            raw_text=text,
            images=images,
            metadata={"source": "qq_adapter_inbound"}
        )

    async def send_response(self, response: ChannelResponse) -> None:
        """
        发送响应到 QQ 平台。
        由于在当前架构中，通常 Controller API 是同步返回响应的，
        此处的独立异步发送逻辑可以作为未来的主动推送（Outbox）支持。
        如果是 HTTP 请求响应模式，则主要在 Graph 结束时直接将 `final_response` 传给 Controller。
        """
        logger.info(f"[QQ Adapter] Ready to send response to {response.external_user_id}: {response.content[:50]}...")
        # 若需要支持 WebSocket 或 SseEmitter 回调，可在此处实现对接
        pass

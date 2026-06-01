# -*- coding: utf-8 -*-
from abc import ABC, abstractmethod
from typing import Dict, Any

from ..schemas import UnifiedIncomingMessage

class ChannelResponse:
    """渠道统一响应对象"""
    def __init__(self, external_user_id: str, external_group_id: str | None, content: str, images: list[str] | None = None):
        self.external_user_id = external_user_id
        self.external_group_id = external_group_id
        self.content = content
        self.images = images or []

class ChannelAdapter(ABC):
    """社交渠道适配器基类"""
    
    @abstractmethod
    async def parse_incoming(self, raw_event: Dict[str, Any]) -> UnifiedIncomingMessage:
        """
        将来自平台回调的原始事件，转换为内部统一消息对象。
        """
        pass

    @abstractmethod
    async def send_response(self, response: ChannelResponse) -> None:
        """
        将系统的最终处理结果，通过平台接口发送给用户。
        """
        pass

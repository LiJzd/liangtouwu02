# -*- coding: utf-8 -*-
import pytest
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from httpx import AsyncClient, ASGITransport
import logging
from main import app
from v1.objects.agent_schemas import AgentChatRequest

# 关闭多余日志输出
logging.getLogger("httpx").setLevel(logging.WARNING)

@pytest.mark.asyncio
async def test_qq_bot_endpoint():
    """
    测试 QQ 机器人入口 (/api/v1/bot/handle) 是否也能进入统一的 Gateway 拦截。
    """
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        from unittest.mock import patch
        
        async def mock_ainvoke(state):
            return {
                "final_response": "⚠️ 安全提示：您当前的微信/QQ尚未绑定猪场农户账号"
            }

        with patch("v1.logic.social_gateway.graph.gateway_app.ainvoke", new=mock_ainvoke):
            payload = {
                "qq_user_id": "unbound_qq_user",
                "guild_id": "test_guild",
                "message": "帮我看看3号栏的猪",
                "image_urls": []
            }
            response = await client.post("/api/v1/bot/handle", json=payload, headers={"x-user-id": "test_user"})
            assert response.status_code == 200
        
        data = response.json()
        assert "reply" in data
        reply_text = data["reply"]
        
        # 结果应与 Web 入口保持一致（因为同一套 Permission Guard 链路）
        assert "尚未绑定系统账号" in reply_text or "未绑定" in reply_text

@pytest.mark.asyncio
async def test_unified_gateway_endpoint():
    """
    测试全新规范的统一 API 网关 (/api/v1/gateway/handle)。
    """
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        from unittest.mock import patch
        
        async def mock_ainvoke(state):
            return {
                "final_response": "⚠️ 安全提示：您当前的微信/QQ尚未绑定猪场农户账号",
                "trace_id": "mock_api_trace"
            }

        with patch("v1.logic.social_gateway.graph.gateway_app.ainvoke", new=mock_ainvoke):
            payload = {
                "channel": "api",
                "user_id": "test_api_user",
                "message": "诊断一下",
                "image_urls": [],
                "metadata": {}
            }
            response = await client.post("/api/v1/gateway/handle", json=payload, headers={"x-user-id": "test_user"})
            assert response.status_code == 200
        
        data = response.json()
        assert "reply" in data
        assert "metadata" in data
        assert "trace_id" in data["metadata"]
        
        # 同样应该被 Permission Guard 的未绑定逻辑拦截
        reply_text = data["reply"]
        assert "尚未绑定系统账号" in reply_text or "未绑定" in reply_text

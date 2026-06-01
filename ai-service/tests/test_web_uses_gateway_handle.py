# -*- coding: utf-8 -*-
import pytest
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from fastapi.testclient import TestClient
from main import app
from unittest.mock import patch, AsyncMock

client = TestClient(app)

def test_web_uses_gateway_handle():
    """
    测试 Web 前端向 /api/v1/gateway/handle 发送 JSON 数据
    """
    payload = {
        "channel": "web",
        "user_id": "demo_user",
        "messages": [{"role": "user", "content": "我的猪不吃东西"}],
        "metadata": {"source": "frontend"}
    }
    
    with patch("v1.logic.social_gateway.controller.gateway_app.ainvoke", new_callable=AsyncMock) as mock_invoke:
        mock_invoke.return_value = {
            "final_response": "收到请求",
            "trace_id": "test-trace"
        }
        
        response = client.post("/api/v1/gateway/handle", json=payload, headers={"x-user-id": "demo_user"})
        assert response.status_code == 200
        data = response.json()
        assert data["reply"] == "收到请求"
        assert data["metadata"]["trace_id"] == "test-trace"
        
        mock_invoke.assert_called_once()
        args = mock_invoke.call_args[0][0]
        assert args["message"].raw_text == "我的猪不吃东西"
        assert args["message"].channel == "web"

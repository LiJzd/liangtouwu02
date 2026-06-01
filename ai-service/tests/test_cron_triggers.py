# -*- coding: utf-8 -*-
import pytest
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import asyncio
from unittest.mock import patch, AsyncMock
from v1.logic.bot_scheduler import process_due_subscriptions
from v1.objects.bot_models import BotSubscription

@pytest.mark.asyncio
async def test_cron_triggers_daily_briefing_workflow():
    """
    测试 bot_scheduler 的 process_due_subscriptions 是否正常调用 gateway_app
    并且传递 channel="cron" 和 raw_text="生成今天日报"
    """
    
    class MockSession:
        async def __aenter__(self):
            return self
        async def __aexit__(self, exc_type, exc_val, exc_tb):
            pass
        async def execute(self, stmt):
            class MockResult:
                def scalars(self):
                    class MockScalars:
                        def all(self):
                            sub = BotSubscription(qq_user_id="test_cron_user", daily_brief_time="08:00", enabled=True)
                            return [sub]
                    return MockScalars()
            return MockResult()
        async def commit(self):
            pass

    def mock_is_due(sub, now_date, now_time):
        return True
        
    async def mock_ainvoke(state):
        msg = state.get("message")
        assert msg.channel == "cron"
        assert msg.raw_text == "生成今天日报"
        assert msg.external_user_id == "test_cron_user"
        return {"final_response": "今天全场平稳 (From Mock Gateway)"}
        
    async def mock_enqueue_brief(session, user_id, content):
        assert user_id == "test_cron_user"
        assert content == "今天全场平稳 (From Mock Gateway)"

    with patch("v1.logic.bot_scheduler.AsyncSessionLocal", return_value=MockSession()), \
         patch("v1.logic.bot_scheduler.is_due", side_effect=mock_is_due), \
         patch("v1.logic.bot_scheduler.enqueue_brief", side_effect=mock_enqueue_brief), \
         patch("v1.logic.bot_scheduler.gateway_app.ainvoke", new=mock_ainvoke):
        
        count = await process_due_subscriptions()
        assert count == 1

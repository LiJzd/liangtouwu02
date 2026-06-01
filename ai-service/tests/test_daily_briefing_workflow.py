# -*- coding: utf-8 -*-
import pytest
import asyncio
from typing import Dict, Any

from v1.logic.daily_briefing_workflow import daily_briefing_app

# =========================================================================
# Mock 模拟相关数据
# =========================================================================

class MockTool:
    """Mock tools to simulate data layer"""
    def __init__(self, data_type="normal"):
        self.data_type = data_type

    async def tool_get_farm_stats(self, arg: str) -> str:
        if self.data_type == "missing":
            raise Exception("Network error")
        return '{"stockCount": 150, "healthRate": 98.5, "averageTemp": 23.5, "alertCount": 0}'

    async def tool_query_env_status(self, arg: str) -> str:
        if self.data_type == "missing":
            raise Exception("Network error")
        if self.data_type == "high_priority":
            return '{"sensors": {"temperature": 38.5, "ammonia": 30.0}}'
        return '{"sensors": {"temperature": 23.5, "humidity": 60, "ammonia": 12.0}}'

    async def tool_get_abnormal_pigs(self, arg: str) -> str:
        if self.data_type == "missing":
            raise Exception("Network error")
        return '[{"pig_id": "PIG001"}, {"pig_id": "PIG002"}]'

# 拦截真实工具调用
import v1.logic.daily_briefing_workflow as w

def patch_tools(monkeypatch, data_type="normal"):
    mock = MockTool(data_type)
    monkeypatch.setattr(w, "tool_get_farm_stats", mock.tool_get_farm_stats)
    monkeypatch.setattr(w, "tool_query_env_status", mock.tool_query_env_status)
    monkeypatch.setattr(w, "tool_get_abnormal_pigs", mock.tool_get_abnormal_pigs)

def patch_llm(monkeypatch, scenario="success"):
    class MockLLMResponse:
        def __init__(self, content):
            self.content = content
    
    class MockLLM:
        def __init__(self, **kwargs):
            pass
        async def ainvoke(self, messages):
            if scenario == "fail":
                raise Exception("API Timeout")
            if scenario == "inconsistent":
                return MockLLMResponse('{"key_metrics": "something"}') # 缺少 title 等
            return MockLLMResponse('{"title": "测试简报", "summary": "一切正常", "key_metrics": "在栏150头", "suggested_actions": ["无"]}')
            
    monkeypatch.setattr("v1.logic.daily_briefing_workflow.DashScopeNativeChat", MockLLM)

# =========================================================================
# Smoke Tests
# =========================================================================

@pytest.mark.asyncio
async def test_normal_briefing(monkeypatch):
    """1. 正常生成日报"""
    patch_tools(monkeypatch, "normal")
    patch_llm(monkeypatch, "success")
    
    initial_state = {"messages": []}
    res = await daily_briefing_app.ainvoke(initial_state)
    
    assert res["fallback_triggered"] is False
    assert "测试简报" in res["final_answer"]
    assert "一切正常" in res["final_answer"]

@pytest.mark.asyncio
async def test_missing_data_briefing(monkeypatch):
    """2. 部分数据缺失"""
    patch_tools(monkeypatch, "missing")
    patch_llm(monkeypatch, "success")
    
    initial_state = {"messages": []}
    res = await daily_briefing_app.ainvoke(initial_state)
    
    # 即使抛异常也不会崩溃，并且记录了 errors
    assert len(res["errors"]) >= 3
    assert res["fallback_triggered"] is False
    assert "测试简报" in res["final_answer"]

@pytest.mark.asyncio
async def test_high_priority_abnormal(monkeypatch):
    """3. 存在高优先级异常"""
    patch_tools(monkeypatch, "high_priority")
    patch_llm(monkeypatch, "success")
    
    initial_state = {"messages": []}
    res = await daily_briefing_app.ainvoke(initial_state)
    
    assert res["human_review_required"] is True
    assert len(res["high_priority_items"]) > 0
    assert "温度偏离舒适区 (38.5℃)" in str(res["high_priority_items"])

@pytest.mark.asyncio
async def test_ai_inconsistent_data(monkeypatch):
    """4. AI 生成数字不一致 (编造/缺失关键字段)"""
    patch_tools(monkeypatch, "normal")
    patch_llm(monkeypatch, "inconsistent")
    
    initial_state = {"messages": []}
    res = await daily_briefing_app.ainvoke(initial_state)
    
    assert res["fallback_triggered"] is True
    assert "降级模式" in res["final_answer"]

@pytest.mark.asyncio
async def test_llm_failure_fallback(monkeypatch):
    """5. LLM 失败走模板 fallback"""
    patch_tools(monkeypatch, "normal")
    patch_llm(monkeypatch, "fail")
    
    initial_state = {"messages": []}
    res = await daily_briefing_app.ainvoke(initial_state)
    
    assert res["fallback_triggered"] is True
    assert "降级模式" in res["final_answer"]
    # 检查降级文本中包含基础数据
    assert "150 头" in res["final_answer"]
    assert "98.5%" in res["final_answer"]

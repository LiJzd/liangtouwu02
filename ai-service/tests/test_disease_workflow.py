# -*- coding: utf-8 -*-
import pytest
import json
from unittest.mock import patch, AsyncMock
from v1.logic.disease_analysis_workflow import (
    disease_workflow_app,
    DiseaseAnalysisState,
    extract_disease_request_node,
    medical_safety_guard_node
)
from langchain_core.messages import HumanMessage, AIMessage

@pytest.fixture
def mock_tools():
    with patch("v1.logic.disease_analysis_workflow.tool_get_pig_info_by_id", new_callable=AsyncMock) as m1, \
         patch("v1.logic.disease_analysis_workflow.tool_query_pig_health_records", new_callable=AsyncMock) as m2, \
         patch("v1.logic.disease_analysis_workflow.tool_query_env_status", new_callable=AsyncMock) as m3, \
         patch("v1.logic.disease_analysis_workflow.tool_query_pig_disease_rag", new_callable=AsyncMock) as m4, \
         patch("v1.common.llm_client.DashScopeNativeChat.ainvoke", new_callable=AsyncMock) as m5:
        m1.return_value = '{"pigId": "PIG001", "breed": "两头乌"}'
        m2.return_value = '{"abnormal_pigs": []}'
        m3.return_value = '{"temperature_c": 22.0}'
        m4.return_value = '{"relevant_diseases": []}'
        
        m5.return_value = AIMessage(content=json.dumps({
            "risk_level": "low",
            "possible_causes": ["普通消化不良"],
            "evidence_fields": ["temperature"],
            "suggested_checks": ["观察排便"],
            "follow_up_questions": [],
            "uncertainty_reason": "",
            "human_review_required": False
        }))
        yield m1, m2, m3, m4, m5

@pytest.mark.asyncio
async def test_normal_disease_analysis(mock_tools):
    """测试 1: 正常疾病分析"""
    initial_state = {
        "user_query": "PIG-123 最近几天不吃东西，偶尔咳嗽",
        "messages": [HumanMessage(content="PIG-123 最近几天不吃东西，偶尔咳嗽")]
    }
    res = await disease_workflow_app.ainvoke(initial_state)
    assert res["pig_id"] == "PIG-123"
    assert "low" in res["disease_analysis_result"]["risk_level"]
    assert "final_answer" in res

@pytest.mark.asyncio
async def test_missing_pig_id(mock_tools):
    """测试 2: 缺少 pig_id，应当触发 clarification_node"""
    initial_state = {
        "user_query": "有一只猪病了，不知道怎么办",
        "messages": [HumanMessage(content="有一只猪病了，不知道怎么办")]
    }
    res = await disease_workflow_app.ainvoke(initial_state)
    assert res.get("pig_id") is None
    assert "请提供它的耳标号" in res["final_answer"]

@pytest.mark.asyncio
async def test_data_loading_failure(mock_tools):
    """测试 3: 数据加载失败进入 fallback"""
    m1, m2, m3, m4, m5 = mock_tools
    m1.side_effect = Exception("Mock DB Timeout")
    
    initial_state = {
        "user_query": "PIG-001 发烧",
        "pig_id": "PIG-001",
        "messages": [HumanMessage(content="PIG-001 发烧")]
    }
    res = await disease_workflow_app.ainvoke(initial_state)
    assert res.get("fallback_triggered") is True
    assert "系统遇到了一些困难" in res["final_answer"]

@pytest.mark.asyncio
async def test_high_risk_symptoms(mock_tools):
    """测试 4: 高风险症状"""
    m1, m2, m3, m4, m5 = mock_tools
    m5.return_value = AIMessage(content=json.dumps({
        "risk_level": "high",
        "possible_causes": ["一定是非洲猪瘟"],
        "evidence_fields": ["temperature"],
        "suggested_checks": ["隔离"],
        "follow_up_questions": [],
        "uncertainty_reason": "",
        "human_review_required": False # Let's see if guard forces it to True
    }))
    
    initial_state = {
        "user_query": "PIG-002 大面积出血发高烧",
        "pig_id": "PIG-002",
        "messages": [HumanMessage(content="PIG-002 大面积出血发高烧")]
    }
    res = await disease_workflow_app.ainvoke(initial_state)
    assert res["safety_review_result"]["human_review_required"] is True
    assert "疑似" in res["safety_review_result"]["possible_causes"][0]
    assert "强烈建议尽快联系专业兽医进行现场诊断" in res["final_answer"]

@pytest.mark.asyncio
async def test_llm_parsing_failure(mock_tools):
    """测试 5: LLM 输出格式异常"""
    m1, m2, m3, m4, m5 = mock_tools
    m5.return_value = AIMessage(content="这是一段自然语言回答，不是JSON格式")
    
    initial_state = {
        "user_query": "PIG-003 不吃饭",
        "pig_id": "PIG-003",
        "messages": [HumanMessage(content="PIG-003 不吃饭")]
    }
    res = await disease_workflow_app.ainvoke(initial_state)
    # 应触发 repair_node 然后进入 fallback_node
    assert res.get("fallback_triggered") is True
    assert "遇到了一些困难" in res["final_answer"]

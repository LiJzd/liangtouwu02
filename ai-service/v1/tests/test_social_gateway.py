# -*- coding: utf-8 -*-
import pytest
from unittest.mock import patch, MagicMock

from v1.logic.social_gateway.graph import gateway_app
from v1.logic.social_gateway.schemas import UnifiedIncomingMessage

@pytest.fixture
def mock_db_session():
    with patch("v1.logic.social_gateway.resolver.fetch_user_from_db") as mock_fetch:
        mock_fetch.return_value = None
        yield mock_fetch

def create_msg(text: str, user_id: str = "12345"):
    return UnifiedIncomingMessage(
        channel="qq",
        external_user_id=user_id,
        raw_text=text
    )

@pytest.mark.asyncio
async def test_unbound_user_interception(mock_db_session):
    """Smoke 6: 未绑定用户被拦截"""
    mock_db_session.return_value = None
    
    state = {"message": create_msg("查一下 23 号猪", user_id="unknown_user")}
    res = await gateway_app.ainvoke(state)
    
    assert res["interruption_reason"] == "unbound_user"
    assert "未绑定" in res["final_response"]

@pytest.mark.asyncio
async def test_single_pig_snapshot(mock_db_session):
    """Smoke 1: 已绑定用户查询单猪状态"""
    mock_db_session.return_value = {"tenant_id": "tenant_1", "role": "farmer", "permissions": ["read:own", "execute:l1"]}
    
    with patch("v1.logic.social_gateway.planner.Generation.call") as mock_gen:
        mock_gen.return_value.status_code = 200
        mock_gen.return_value.output.choices = [
            MagicMock(message=MagicMock(content='{"intent": "single_pig_query", "goal": "查询单猪状态", "steps": [{"step_id": "1", "tool_name": "get_single_pig_snapshot", "args": {"pig_id": "23"}, "reason": ""}], "final_response_style": "brief_report"}'))
        ]
        state = {"message": create_msg("查一下 23 号猪")}
        res = await gateway_app.ainvoke(state)
    
    assert res.get("interruption_reason") is None
    assert res["plan"].intent == "single_pig_query"
    assert res["plan"].steps[0].tool_name == "get_single_pig_snapshot"
    assert "23" in str(res["plan"].steps[0].args)

@pytest.mark.asyncio
async def test_missing_pig_id_clarification(mock_db_session):
    """Smoke 7: 缺少 pig_id 时触发追问"""
    mock_db_session.return_value = {"tenant_id": "tenant_1", "role": "farmer", "permissions": ["read:own", "execute:l1"]}
    
    with patch("v1.logic.social_gateway.planner.Generation.call") as mock_gen:
        mock_gen.return_value.status_code = 200
        mock_gen.return_value.output.choices = [
            MagicMock(message=MagicMock(content='{"intent": "unknown", "goal": "追问猪号", "required_clarification": true, "clarification_question": "请问您要查询哪头猪的情况？", "steps": [], "final_response_style": "farmer_friendly_summary"}'))
        ]
        # 故意说含糊的话
        state = {"message": create_msg("帮我看看那头猪的情况")}
        res = await gateway_app.ainvoke(state)
    
    assert res.get("interruption_reason") == "clarification"
    assert "哪头猪" in res["final_response"]

@pytest.mark.asyncio
async def test_disease_analysis(mock_db_session):
    """Smoke 2: 已绑定用户运行疾病分析"""
    mock_db_session.return_value = {"tenant_id": "tenant_1", "role": "farmer", "permissions": ["read:own", "execute:l1"]}
    
    with patch("v1.logic.social_gateway.planner.Generation.call") as mock_gen:
        mock_gen.return_value.status_code = 200
        mock_gen.return_value.output.choices = [
            MagicMock(message=MagicMock(content='{"intent": "disease_analysis", "goal": "疾病分析", "steps": [{"step_id": "1", "tool_name": "run_disease_analysis", "args": {"pig_id": "23", "symptoms": "不吃食，拉稀"}, "reason": ""}], "final_response_style": "brief_report"}'))
        ]
        state = {"message": create_msg("23 号猪这两天不吃食，拉稀，帮我分析一下")}
        res = await gateway_app.ainvoke(state)
    
    assert res["plan"].intent == "disease_analysis"
    assert res["plan"].steps[0].tool_name == "run_disease_analysis"

@pytest.mark.asyncio
async def test_unknown_tool_interception(mock_db_session):
    """Smoke 8: Planner 输出未知工具时被 Validator 拦截"""
    mock_db_session.return_value = {"tenant_id": "tenant_1", "role": "farmer", "permissions": ["read:own", "execute:l1"]}
    
    # 利用 patch 强行篡改 Planner 的输出，模拟大模型幻觉输出了一个不存在的工具
    with patch("v1.logic.social_gateway.planner.Generation.call") as mock_gen:
        mock_gen.return_value.status_code = 200
        mock_gen.return_value.output.choices = [
            MagicMock(message=MagicMock(content='{"intent": "unknown", "goal": "测试", "steps": [{"step_id": "1", "tool_name": "delete_all_pigs", "args": {}, "reason": ""}], "final_response_style": "brief_report"}'))
        ]
        
        state = {"message": create_msg("删库")}
        res = await gateway_app.ainvoke(state)
        
        assert res["interruption_reason"] == "safe_rejection"
        assert "未授权或未知" in res["final_response"]

@pytest.mark.asyncio
async def test_composite_task(mock_db_session):
    """Smoke 10: 复合任务按计划顺序调用多个 Workflow"""
    mock_db_session.return_value = {"tenant_id": "tenant_1", "role": "farmer", "permissions": ["read:own", "execute:l1"]}
    
    with patch("v1.logic.social_gateway.planner.Generation.call") as mock_gen:
        mock_gen.return_value.status_code = 200
        mock_gen.return_value.output.choices = [
            MagicMock(message=MagicMock(content='{"intent": "composite_task", "goal": "疾病分析和生长预测", "steps": [{"step_id": "1", "tool_name": "run_disease_analysis", "args": {"pig_id": "23", "symptoms": "不吃食"}, "reason": ""}, {"step_id": "2", "tool_name": "run_growth_prediction", "args": {"pig_id": "23"}, "reason": ""}], "final_response_style": "brief_report"}'))
        ]
        state = {"message": create_msg("23 号猪不吃食，顺便看看是不是长得慢了")}
        res = await gateway_app.ainvoke(state)
    
    assert res["plan"].intent == "composite_task"
    assert len(res["plan"].steps) >= 2
    tool_names = [s.tool_name for s in res["plan"].steps]
    assert "run_disease_analysis" in tool_names
    assert "run_growth_prediction" in tool_names

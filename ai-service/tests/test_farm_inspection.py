import pytest
import json
from unittest.mock import patch, AsyncMock
from v1.logic.social_gateway.registry import wrapper_get_single_pig_snapshot, wrapper_run_farm_inspection

@pytest.mark.asyncio
@patch('v1.logic.bot_tools.tool_get_pig_info_by_id', new_callable=AsyncMock)
async def test_wrapper_get_single_pig_snapshot_success(mock_tool):
    mock_tool.return_value = '{"pigId": "PIG-001", "weight": 50}'
    result = await wrapper_get_single_pig_snapshot({"pig_id": "PIG-001"})
    assert "PIG-001" in result
    mock_tool.assert_called_once_with(json.dumps({"pig_id": "PIG-001"}))

@pytest.mark.asyncio
async def test_wrapper_get_single_pig_snapshot_missing_id():
    result = await wrapper_get_single_pig_snapshot({})
    assert "错误：缺少 pig_id" in result

@pytest.mark.asyncio
@patch('v1.logic.bot_tools.tool_capture_pig_farm_snapshot', new_callable=AsyncMock)
@patch('v1.logic.bot_tools.tool_query_env_status', new_callable=AsyncMock)
async def test_wrapper_run_farm_inspection(mock_env, mock_snap):
    mock_env.return_value = '{"temperature": 25.5}'
    mock_snap.return_value = '{"image": "url", "status": "all good"}'
    
    result = await wrapper_run_farm_inspection({"pen_id": "A区1号"})
    assert "A区1号 现场巡检结果" in result
    assert '{"temperature": 25.5}' in result
    assert '{"image": "url", "status": "all good"}' in result
    
    mock_env.assert_called_once_with(json.dumps({"area": "A区1号"}))
    mock_snap.assert_called_once_with("{}")


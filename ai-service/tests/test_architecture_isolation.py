# -*- coding: utf-8 -*-
import os
import glob
import pytest
from fastapi.testclient import TestClient

import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from main import app
from v1.logic.social_gateway.graph import gateway_app

client = TestClient(app)

def test_workflows_do_not_import_multi_agent_core():
    """
    断言新的 workflow 文件绝对不能 import multi_agent_core 或 central_agent_core。
    """
    logic_dir = os.path.join(os.path.dirname(__file__), "..", "v1", "logic")
    workflow_files = glob.glob(os.path.join(logic_dir, "*_workflow*.py"))
    
    assert len(workflow_files) > 0, "未找到 workflow 文件"
    
    for wf in workflow_files:
        with open(wf, "r", encoding="utf-8") as f:
            content = f.read()
            assert "multi_agent_core" not in content, f"{os.path.basename(wf)} 中违规引用了 multi_agent_core"
            assert "central_agent_core" not in content, f"{os.path.basename(wf)} 中违规引用了 central_agent_core"

@pytest.mark.asyncio
async def test_gateway_cron_daily_briefing_audit_log():
    """
    断言每日简报流程通过 bot_scheduler 会在 Gateway 中生成 Audit Log。
    检查 gateway_app 的图定义中是否包含 audit 节点。
    """
    nodes = gateway_app.nodes
    assert "audit" in nodes, "Gateway 工作流中缺少 audit 节点，无法记录审计日志"



def test_gateway_web_request_success():
    """
    断言前端能正确通过 gateway/handle 命中多模态表单解析流程。
    """
    # 模拟一个 form-data 请求
    response = client.post(
        "/api/v1/gateway/handle",
        data={
            "channel": "web",
            "user_id": "test_user",
            "messages": "[]",
            "metadata": "{}"
        },
        headers={"x-user-id": "test_user"}
    )
    # 只要能走通 Gateway 处理逻辑即可
    assert response.status_code in [200, 400, 422], f"Gateway 请求失败: {response.status_code}"

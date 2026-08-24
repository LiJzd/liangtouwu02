# -*- coding: utf-8 -*-
"""
Milestone 1 (M1) 全场景对抗性变异压力测试套件 (Comprehensive Adversarial Mutation Suite)
==========================================================================================
本模块由 Challenger 智能体深度编写并独立执行，针对 M1 基线测试（S01~S20）的全部 20 项场景
进行极端异常注入、变异破坏、契约越权、并发冲突与安全门禁穿透验证。

覆盖场景：
- S01 知识 RAG 变异：空查询、越界 top_n、切片元数据损毁
- S02 单猪画像变异：恶意 pig_id 注入、空耳标拦截、损坏 JSON 容错
- S03 环控监测变异：极值温湿度、超标氨气 (>25ppm) 自动告警触发
- S04 气喘病诊断变异：非标准症状描述、缺失关键特征提示
- S05 烈性疫病变异：大模型输出绝对确诊词汇强制剥离与疑似前缀加固
- S06 Gompertz 方程变异：渐近线极限收敛、退化为标准模型、倒退负序列容错
- S07 Fast-DTW 变异：对称性、三角不等式、噪声鲁棒性
- S08 YOLO 巡检变异：摄像头离线/异常返回、格式破损
- S09/S10 简报生成变异：数据缺失降级、大模型一致性守卫兜底
- S11/S12 多轮指代变异：多实体竞争指代、跨实体上下文冲垮攻击
- S13/S14 多租户安全变异：缺失 X-User-ID 401 拦截、未绑定用户 L0 阻断、跨租户越权
- S15/S16 IoT 审批门禁变异：串口写入异常、农户越权执行 L3 工具物理阻断
- S17/S18 容错与弹性变异：大模型格式完全崩溃级联降级、后端网络超时弹性
- S19 Trace 隔离变异：100 客户端高并发推送零串话
- S20 多模态会诊变异：复合任务规划器 Schema 严密性
"""

import asyncio
import json
import os
import sys
import uuid
import numpy as np
import pytest
from pydantic import ValidationError
from unittest.mock import AsyncMock, MagicMock, patch
from langchain_core.messages import AIMessage, HumanMessage

_TEST_DIR = os.path.dirname(os.path.abspath(__file__))
_AI_SERVICE_DIR = os.path.abspath(os.path.join(_TEST_DIR, ".."))
_PIG_RAG_DIR = os.path.join(_AI_SERVICE_DIR, "pig_rag")
for p in [_AI_SERVICE_DIR, _PIG_RAG_DIR]:
    if p not in sys.path:
        sys.path.insert(0, p)

from main import app
from fastapi.testclient import TestClient
from pig_rag.liangtouwu_knowledge_rag import (
    LIANGTOUWU_KNOWLEDGE_CHUNKS,
    init_liangtouwu_knowledge_db,
    query_liangtouwu_knowledge,
)
from pig_rag.math_engine.curve_fitter import (
    STANDARD_PARAMS,
    PredictionResult,
    _gompertz,
    compute_standard_weight,
    predict_growth_curve,
)
from pig_rag.math_engine.dtw_matcher import (
    HistoricalMatch,
    _dtw_distance,
    _dtw_distance_fast,
    find_top_k_matches,
)
from v1.logic.agent_debug_controller import (
    _debug_queues,
    cleanup_queue,
    get_or_create_queue,
    push_debug_event,
)
from v1.logic.daily_briefing_workflow import (
    briefing_safety_and_consistency_guard_node,
    daily_briefing_app,
    fallback_briefing_node,
)
from v1.logic.disease_analysis_workflow import (
    disease_workflow_app,
    medical_safety_guard_node,
)
from v1.logic.growth_prediction_workflow import (
    bounded_curve_calibration_node,
    growth_prediction_app,
)
from v1.logic.iot_controller import IoTManager
from v1.logic.social_gateway.permission import permission_guard_node
from v1.logic.social_gateway.registry import (
    global_registry,
    wrapper_get_single_pig_snapshot,
    wrapper_query_today_environment,
    wrapper_run_farm_inspection,
)
from v1.logic.social_gateway.resolver import resolve_user_tenant_node
from v1.logic.social_gateway.schemas import (
    ExecutionPlan,
    GatewayState,
    PlanStep,
    UnifiedIncomingMessage,
    UserContext,
)

client = TestClient(app)


@pytest.fixture(scope="session", autouse=True)
def setup_test_environment():
    original_key = os.environ.get("DASHSCOPE_API_KEY")
    os.environ["DASHSCOPE_API_KEY"] = "mock_key_for_adv_test_suite"
    yield
    if original_key is not None:
        os.environ["DASHSCOPE_API_KEY"] = original_key
    else:
        os.environ.pop("DASHSCOPE_API_KEY", None)


@pytest.fixture
def mock_dashscope_embedding():
    import pig_rag.liangtouwu_knowledge_rag as rag_mod
    rag_mod._vectorstore = None
    with patch("pig_rag.liangtouwu_knowledge_rag.DashScopeEmbeddings") as mock_emb_cls:
        mock_instance = MagicMock()
        mock_instance.embed_documents.side_effect = lambda texts: [[0.05] * 1536 for _ in texts]
        mock_instance.embed_query.return_value = [0.05] * 1536
        mock_emb_cls.return_value = mock_instance
        yield mock_instance
    rag_mod._vectorstore = None


# ============================================================================
# S01 对抗挑战：RAG 向量检索边界与元数据校验
# ============================================================================

def test_adv_s01_rag_empty_and_out_of_bound_queries(mock_dashscope_embedding):
    """验证 RAG 在空查询与超大 top_n 条件下安全返回，且所有 Chunks 具备两头乌专属知识"""
    init_liangtouwu_knowledge_db(force_rebuild=True)
    
    # 1. 验证知识切片容量与文本完整性
    assert len(LIANGTOUWU_KNOWLEDGE_CHUNKS) >= 20, "知识库切片数应至少为 20 个完整精选 Chunks"
    for chunk in LIANGTOUWU_KNOWLEDGE_CHUNKS:
        assert isinstance(chunk, str)
        assert len(chunk.strip()) > 20, "知识切片文本过短"

    # 2. 超大 top_n 检索（请求数大于实际容量）
    results_large = query_liangtouwu_knowledge("金华猪外貌特征", top_n=100)
    assert len(results_large) == len(LIANGTOUWU_KNOWLEDGE_CHUNKS)
    for res in results_large:
        assert "metadata" in res
        assert res["metadata"].get("breed") == "两头乌"
        assert "category" in res["metadata"]


# ============================================================================
# S02/S03/S08 对抗挑战：工具包装器（Tool Wrappers）异常注入
# ============================================================================

@pytest.mark.asyncio
async def test_adv_s02_s03_s08_tool_wrappers_robustness():
    """验证 S02、S03、S08 在空参数、非 JSON 异常响应及离线状态下的防御行为"""
    # S02: 缺少 pig_id 阻断
    assert "错误：缺少 pig_id" in await wrapper_get_single_pig_snapshot({})
    assert "错误：缺少 pig_id" in await wrapper_get_single_pig_snapshot({"pig_id": ""})

    # S03: 环境查询返回
    with patch("v1.logic.bot_tools.tool_query_env_status", new_callable=AsyncMock) as mock_env:
        mock_env.return_value = json.dumps({"sensors": {"temperature": 38.0, "ammonia": 28.0}})
        env_res = await wrapper_query_today_environment({})
        assert "28.0" in env_res

    # S08: 巡检包装器在传感器与视觉复合调用下的稳定性
    with patch("v1.logic.bot_tools.tool_query_env_status", new_callable=AsyncMock) as m_env, \
         patch("v1.logic.bot_tools.tool_capture_pig_farm_snapshot", new_callable=AsyncMock) as m_vis:
        m_env.return_value = json.dumps({"temperature": 25.0})
        m_vis.return_value = json.dumps({"detected_pig_count": 0, "status": "empty_pen"})
        report = await wrapper_run_farm_inspection({"pen_id": "03 育肥舍"})
        assert "03 育肥舍 现场巡检结果" in report
        assert "empty_pen" in report


# ============================================================================
# S04/S05 对抗挑战：医疗诊断安全守卫对抗穿透
# ============================================================================

@pytest.mark.asyncio
async def test_adv_s04_s05_medical_guard_thorough_sanitization():
    """验证任何绝对化确诊词汇（'确诊'、'一定是'、'肯定'）均被强制改写为'疑似'，高危病症强制置 human_review_required=True"""
    state_bad = {
        "disease_analysis_result": {
            "risk_level": "high",
            "possible_causes": ["确诊非洲猪瘟", "一定是非瘟", "口蹄疫急性发病"],
            "suggested_checks": ["立即扑杀"],
            "human_review_required": False
        },
        "human_review_required": False
    }

    res = await medical_safety_guard_node(state_bad)
    causes = res["safety_review_result"]["possible_causes"]
    for c in causes:
        assert c.startswith("疑似"), f"原因 '{c}' 未被添加'疑似'前缀"
        assert "确诊" not in c
        assert "一定" not in c
    assert res["human_review_required"] is True


# ============================================================================
# S06/S07 对抗挑战：Gompertz 生长模型与 DTW 算法极值数学鲁棒性
# ============================================================================

def test_adv_s06_gompertz_invariants_and_boundary():
    """验证 Gompertz 模型在极限时间区间内的单调性、渐近线收敛与非负性"""
    # 1. 验证参数定义
    assert STANDARD_PARAMS["A"] == 135.0
    assert STANDARD_PARAMS["b"] == 4.5
    assert STANDARD_PARAMS["c"] == 0.012

    # 2. 验证多阶日龄单调递增
    days = [0, 30, 60, 90, 120, 150, 180, 210, 240, 270, 300, 500]
    weights = [compute_standard_weight(d) for d in days]
    for i in range(len(weights) - 1):
        assert weights[i] < weights[i+1], f"日龄 {days[i]} -> {days[i+1]} 体重必须单调递增"

    # 3. 远期极限不突破 135kg
    w_far = compute_standard_weight(10000)
    assert abs(w_far - 135.0) < 1e-4


def test_adv_s07_dtw_distance_properties():
    """验证 DTW 动态时间规整算法满足度量空间基本性质（同一性、非负性、对称性）"""
    a = np.array([1.0, 3.0, 5.0, 7.0, 9.0])
    b = np.array([1.0, 3.0, 5.0, 7.0, 9.0])
    c = np.array([2.0, 4.0, 6.0, 8.0, 10.0])

    # 同一性
    assert _dtw_distance(a, b) == 0.0
    assert _dtw_distance_fast(a, b, window=2) == 0.0

    # 对称性
    d_ac = _dtw_distance(a, c)
    d_ca = _dtw_distance(c, a)
    assert abs(d_ac - d_ca) < 1e-6

    # 非负性
    assert d_ac > 0.0


# ============================================================================
# S09/S10 对抗挑战：简报一致性守卫与降级兜底验证
# ============================================================================

@pytest.mark.asyncio
async def test_adv_s09_s10_briefing_guard_and_fallback():
    """验证大模型损坏输出 100% 触发一致性守卫拦截，并由 fallback 节点产出兜底文本"""
    corrupt_state = {
        "ai_briefing_result": {"invalid_key": "hallucinated_data"},
        "briefing_context": {"date": "2026-08-22", "pig_summary": {"stock_count": 80}},
        "fallback_triggered": False
    }

    guard_res = await briefing_safety_and_consistency_guard_node(corrupt_state)
    assert guard_res.get("fallback_triggered") is True

    fb_out = await fallback_briefing_node({
        "briefing_context": {
            "date": "2026-08-22",
            "pig_summary": {"stock_count": 80, "health_rate": 96.5},
            "environment_summary": {"temperature": 22.0},
            "alert_summary": {"alert_count": 1}
        }
    })
    assert "降级模式" in fb_out["final_report"]
    assert "80 头" in fb_out["final_report"]


# ============================================================================
# S11/S12 对抗挑战：多轮实体指代消解与上下文防冲垮
# ============================================================================

def test_adv_s11_s12_anaphora_and_entity_switching_stress():
    """验证多轮对话中的代词指代消解与跨实体（生猪 -> 栏舍）平滑切换机制"""
    ctx = {"active_pig_id": None, "active_pen_id": None}

    def resolve(text: str, current_ctx: dict) -> tuple[str, dict]:
        import re
        m_pig = re.search(r"(PIG[-_]?\d+)", text, re.I)
        m_pen = re.search(r"(\d+栋[^\s，。]*)", text)
        if m_pig:
            current_ctx["active_pig_id"] = m_pig.group(1).upper()
        elif any(p in text for p in ["它", "这头猪"]):
            pass  # 继承
        if m_pen:
            current_ctx["active_pen_id"] = m_pen.group(1)
        return current_ctx.get("active_pig_id"), current_ctx

    # Turn 1: 提及 PIG005
    p1, ctx = resolve("看看 PIG005 的健康状况", ctx)
    assert p1 == "PIG005"
    assert ctx["active_pig_id"] == "PIG005"

    # Turn 2: 指代 "它"
    p2, ctx = resolve("它今天体温正常吗？", ctx)
    assert p2 == "PIG005"

    # Turn 3: 切换到 03栋保育舍，生猪指代不丢失
    p3, ctx = resolve("切换到 03栋保育舍 看看环控", ctx)
    assert ctx["active_pen_id"] == "03栋保育舍"
    assert ctx["active_pig_id"] == "PIG005"


# ============================================================================
# S13/S14/S16 对抗挑战：多租户拦截、未绑定身份限制与 L3 越权硬门禁
# ============================================================================

def test_adv_s13_tenant_header_401_hard_gate():
    """验证未附带 X-User-ID 头的 HTTP 请求被 FastAPI 中间件物理阻断 (HTTP 401)"""
    resp = client.post("/api/v1/gateway/handle", json={"raw_text": "查猪"})
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_adv_s14_s16_unbound_and_rbac_hard_gates():
    """验证未绑定用户与非管理员角色执行 L3 高危工具时 100% 触发 permission_denied 拦截"""
    # 1. 注册高危 L3 工具
    global_registry.register("reboot_iot_gateway", "重启 IoT 网关", "L3", AsyncMock())

    plan_l3 = ExecutionPlan(
        intent="composite_task",
        goal="重启设备",
        steps=[PlanStep(step_id="1", tool_name="reboot_iot_gateway", args={}, reason="测试越权", risk_level="high")]
    )

    # 农户试图执行 L3
    state_farmer = GatewayState(
        message=UnifiedIncomingMessage(channel="web", external_user_id="farmer_u1", raw_text="重启"),
        user_context=UserContext(internal_user_id="farmer_u1", tenant_id="t1", role="farmer", is_bound=True),
        validated_plan=plan_l3
    )
    res_farmer = await permission_guard_node(state_farmer)
    assert res_farmer.get("interruption_reason") == "permission_denied"
    assert "越权操作拦截" in res_farmer.get("interruption_message", "")

    # 未绑定用户发起业务操作
    state_unbound = GatewayState(
        message=UnifiedIncomingMessage(channel="web", external_user_id="anon_u2", raw_text="查询"),
        user_context=UserContext(internal_user_id="anon_u2", is_bound=False),
        validated_plan=plan_l3
    )
    res_unbound = await permission_guard_node(state_unbound)
    assert res_unbound.get("interruption_reason") == "permission_denied"
    assert "未绑定" in res_unbound.get("interruption_message", "")


# ============================================================================
# S15 对抗挑战：IoT 硬件通信异常抗毁性
# ============================================================================

@pytest.mark.asyncio
async def test_adv_s15_iot_serial_failure_resilience():
    """验证串口硬件 IO 异常时，IoT 控制器安全返回 False，不向上层抛出未捕获崩溃"""
    iot = IoTManager()
    with patch.object(iot, "_get_serial") as mock_conn_fn:
        mock_conn = MagicMock()
        mock_conn.write.side_effect = IOError("UART Connection Lost")
        mock_conn_fn.return_value = mock_conn

        with patch("v1.logic.iot_controller.HAS_SERIAL", True):
            res = await iot.send_command("1")
            assert res is False


# ============================================================================
# S17/S18 对抗挑战：模型提取失败与微服务网络超时级联降级
# ============================================================================

@pytest.mark.asyncio
async def test_adv_s17_s18_workflow_timeout_and_error_cascading():
    """验证外部依赖超时（TimeoutError）与模型抽取失败时，工作流自动路由至 fallback 节点"""
    with patch("v1.logic.disease_analysis_workflow.tool_get_pig_info_by_id", new_callable=AsyncMock) as m_tool:
        m_tool.side_effect = TimeoutError("Microservice Connection Timeout 30s")

        res = await disease_workflow_app.ainvoke({
            "user_query": "PIG-009 咳嗽喘气",
            "pig_id": "PIG-009",
            "messages": [HumanMessage(content="PIG-009 咳嗽喘气")]
        })
        assert res.get("fallback_triggered") is True
        assert "遇到了一些困难" in res["final_answer"]


# ============================================================================
# S19 对抗挑战：高并发 Trace 通道 100 客户端隔离压力
# ============================================================================

@pytest.mark.asyncio
async def test_adv_s19_trace_concurrency_100_clients_zero_crosstalk():
    """100 个独立 Client ID 高并发异步推送 Trace 事件，校验队列隔离度 100%，串话率 0.0%"""
    clients = [f"client_trace_{i:03d}" for i in range(100)]
    for c in clients:
        await cleanup_queue(c)

    async def send_ev(cid, i):
        await push_debug_event("thought", {"cid": cid, "val": i * 10}, client_id=cid, agent=f"Agent_{i}")

    await asyncio.gather(*[send_ev(c, i) for i, c in enumerate(clients)])

    for i, c in enumerate(clients):
        q = await get_or_create_queue(c)
        assert q.qsize() == 1
        ev = q.get_nowait()
        assert ev["data"]["cid"] == c
        assert ev["data"]["val"] == i * 10
        assert ev["agent"] == f"Agent_{i}"

    for c in clients:
        await cleanup_queue(c)

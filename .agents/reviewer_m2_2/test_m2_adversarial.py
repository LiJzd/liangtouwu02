# -*- coding: utf-8 -*-
"""
Adversarial Stress Testing for M2 Tool Contracts & MCP Adapter
"""
import asyncio
import os
import sys

# Ensure root paths are in sys.path
_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
_AI_SERVICE_DIR = os.path.abspath(os.path.join(_CURRENT_DIR, "../../ai-service"))
_DSH_DIR = os.path.join(_AI_SERVICE_DIR, "pigbot-dsh")
_PIG_RAG_DIR = os.path.join(_AI_SERVICE_DIR, "pig_rag")

for p in [_AI_SERVICE_DIR, _DSH_DIR, _PIG_RAG_DIR]:
    if p not in sys.path:
        sys.path.insert(0, p)

from tools import global_tool_registry, SecurityContext, McpProtocolAdapter

async def main():
    print("=== Running M2 Adversarial Stress Test Suite ===")

    # Test 1: Concurrency stress (50 parallel runs)
    tasks = [
        global_tool_registry.execute(
            "predict_pig_growth",
            {"pig_id": "PIG001", "target_day_age": 300, "range_months": 6}
        )
        for _ in range(50)
    ]
    results = await asyncio.gather(*tasks)
    assert all(r.success for r in results), "Concurrency execution failed"
    avg_time = sum(r.execution_time_ms for r in results) / 50
    print(f"Test 1 Concurrency (50 parallel runs): PASS (avg: {avg_time:.2f}ms)")

    # Test 2: Edge target_day_age boundary (60 and 400)
    r_min = await global_tool_registry.execute(
        "predict_pig_growth",
        {"pig_id": "PIG001", "target_day_age": 60, "range_months": 1}
    )
    r_max = await global_tool_registry.execute(
        "predict_pig_growth",
        {"pig_id": "PIG001", "target_day_age": 400, "range_months": 12}
    )
    assert r_min.success and r_max.success
    print(f"Test 2 Boundary Day Age (60d={r_min.data['standard_final_weight']}kg, 400d={r_max.data['standard_final_weight']}kg): PASS")

    # Test 3: SQL / Script Injection string in pig_id
    r_inj = await global_tool_registry.execute(
        "get_single_pig_snapshot",
        {"pig_id": "' OR 1=1; DROP TABLE pigs;--"}
    )
    assert not r_inj.success and r_inj.error_code == "INVALID_ARGUMENTS"
    print(f"Test 3 Injection String Defense: PASS (blocked with {r_inj.error_code})")

    # Test 4: Approval bypass attempt with invalid token
    r_bypass = await global_tool_registry.execute(
        "control_iot_device",
        {"device_id": "fan_1", "action": "SWITCH_ON", "approval_token": "FAKE_TOKEN_HACK"}
    )
    assert not r_bypass.success and r_bypass.requires_approval
    assert r_bypass.error_code == "APPROVAL_REQUIRED"
    print("Test 4 Invalid Approval Token Defense: PASS (ApprovalTicket generated)")

    # Test 5: MCP JSON-RPC Stress with invalid JSON payloads
    adapter = McpProtocolAdapter(registry=global_tool_registry)
    res_bad_json = await adapter.handle_json_rpc("{malformed: true")
    assert res_bad_json["error"]["code"] == -32700
    print("Test 5 JSON-RPC Malformed JSON: PASS (Code -32700)")

    # Test 6: Extra forbidden field injection
    r_extra = await global_tool_registry.execute(
        "get_single_pig_snapshot",
        {"pig_id": "PIG001", "malicious_injected_extra_field": 123}
    )
    assert not r_extra.success and r_extra.error_code == "INVALID_ARGUMENTS"
    print("Test 6 Extra Forbidden Field Injection: PASS (Rejected by ConfigDict(extra='forbid'))")

    print("=== All 6 Adversarial Stress Tests Passed Successfully ===")

if __name__ == "__main__":
    asyncio.run(main())

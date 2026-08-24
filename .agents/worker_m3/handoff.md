# Handoff Report — Milestone 3 (M3: PigBot DSH Core Runtime & Agent Loop)

## 1. Observation
- Baseline test suite prior to M3: 220 passed across `test_adversarial_m2.py`, `test_m2_adversarial_challenge.py`, `test_tool_contracts.py`.
- Developed modules under ownership:
  - `ai-service/pigbot-dsh/runtime/`:
    - `fsm.py`: 10-State Deterministic FSM (`INIT`, `RECEIVE_PROMPT`, `RESOLVE_CONTEXT`, `PLAN_NEXT_STEP`, `DISPATCH_TOOL`, `AWAIT_TOOL_RESULT`, `EVALUATE_OBSERVATION`, `APPROVAL_SUSPENDED`, `AGGREGATE_ANSWER`, `COMPLETED`, plus `FAILED`). Supports transition rule enforcement, lifecycle callbacks (`on_enter`, `on_exit`, `on_transition`), and transition logs.
    - `context.py`: `ExecutionContext` tracking `SecurityContext`, entities (`active_pig_id`, `active_pen_id`, `active_camera_id`), scratchpad steps, token budgeting (`token_budget`, `tokens_used`), and max steps limit (`max_steps`).
    - `agent_loop.py`: `DSHAgentLoop` orchestrating ReAct iterations, domain intent planning (`RuleAndIntentPlanner`), `ToolRegistry` execution, L3 IoT approval suspension, answer aggregation with data cards and curve data, and SSE stream generation (`run_stream`).
    - `__init__.py`: Clean exports for runtime package.
  - `ai-service/pigbot-dsh/session/`:
    - `event_log.py`: `SessionEventLog` providing append-only immutable JSONL persistence with coroutine-safe per-session file locking (`asyncio.Lock`), serialization/deserialization of `SessionEvent`.
    - `state_recovery.py`: `SessionStateRecoveryEngine` replaying historical event logs to reconstruct state, normalizing Chinese numerals (e.g. "五号猪" -> "PIG005", "3号舍" -> "PEN_03"), resolving pronouns ("它", "这头猪", "那个舍") and handling entity switching.
    - `__init__.py`: Clean exports for session package.
  - `ai-service/pigbot-dsh/telemetry/`:
    - `trace.py`: `TraceManager` & `TraceSpan` providing hierarchical span trees (`AGENT_STEP`, `TOOL_CALL`, `WORKFLOW_EXEC`, `APPROVAL_GATE`, `FINAL_ANSWER`), duration calculation, multi-session isolation, and real-time SSE event queuing/broadcasting.
    - `__init__.py`: Clean exports for telemetry package.
  - `ai-service/pigbot-dsh/tests/`:
    - `test_session_recovery.py`: 13 test cases covering persistence, concurrency, state replay, pronoun resolution, entity switching, and corruption resilience.
    - `test_telemetry_trace.py`: 9 test cases covering span tree hierarchy, failure capture, SSE broadcasting, queue eviction, and multi-session isolation.
    - `test_agent_loop.py`: 17 test cases covering FSM state transitions, execution context limits, full agent loop execution across 8 domain tools, L3 IoT approval gate suspension/resumption, max iteration guard, and SSE streaming.
- Test execution output:
  - Command: `$env:PYTHONUTF8="1"; .\venv\Scripts\python.exe -m pytest pigbot-dsh/tests/ -v`
  - Result: `259 passed in 67.69s (100% pass rate)`.

## 2. Logic Chain
1. **Deterministic State Machine**: FSM strictly validates state transitions against `_VALID_TRANSITIONS` and `_EVENT_TRANSITION_MAP`. Any illegal transition throws `InvalidStateTransitionError`, preventing undefined execution flows or uncontrolled loops.
2. **Immutable Event Sourcing**: All state changes, user turns, and tool actions are persisted as append-only JSONL events via `SessionEventLog`. State reconstruction replays chronological events to recreate `SessionState`, ensuring zero-loss state recovery across restarts and multi-turn sessions.
3. **Anaphora Resolution**: `SessionStateRecoveryEngine` uses Chinese numeral parsers and regex extractors to identify explicit entities and standardizes them (`standardize_pig_id`, `standardize_pen_id`). When pronouns ("它", "这头猪", "那个舍") are detected without new explicit entities, they are mapped to the active entity in state.
4. **Hierarchical Trace Telemetry**: `TraceManager` builds nested span trees (`TraceSpan`) with parent-child links, tracks millisecond durations, and broadcasts formatted SSE messages (`thought`, `action`, `observation`, `final_answer`) to active subscriber queues.
5. **ReAct Decision Loop & Safety Hard Gates**: `DSHAgentLoop` executes the step-by-step FSM. High-risk L3 IoT operations automatically transition to `APPROVAL_SUSPENDED`, issuing an `approval_ticket` and pausing execution until an authorized `approval_receipt` / token is supplied. Maximum step and token budget guards prevent runaway loops.

## 3. Caveats
- Direct serial dispatch in `iot_controller.py` runs in simulated mode when no physical hardware serial port COM11 is connected.
- For SSE streaming in production web server, ensure keep-alive and chunked transfer encoding are configured on the gateway.

## 4. Conclusion
- Milestone 3 (M3: PigBot DSH Core Runtime & Agent Loop) is 100% implemented, rigorously tested, and fully functional.
- All 259 unit, integration, and adversarial tests pass with 0 failures and 0 warnings.
- The system is ready for Milestone 4 (M4: LangGraph Workflow & Math Guard).

## 5. Verification Method
Execute the complete test suite in PowerShell:
```powershell
cd "c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\ai-service"
$env:PYTHONUTF8="1"
.\venv\Scripts\python.exe -m pytest pigbot-dsh/tests/ -v
```
Specific M3 unit test execution:
```powershell
.\venv\Scripts\python.exe -m pytest pigbot-dsh/tests/test_session_recovery.py pigbot-dsh/tests/test_telemetry_trace.py pigbot-dsh/tests/test_agent_loop.py -v
```
All commands must output 100% pass (259 passed).

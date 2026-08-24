# 🎯 Adversarial Verification & Hard Handoff Report (M1)

- **Agent**: `challenger_m1_2` (EMPIRICAL CHALLENGER / Critic & Specialist)
- **Target**: Milestone 1 (M1: Baseline & Regression Test Suite S01~S20)
- **Verdict**: **`APPROVE`**
- **Date**: 2026-08-22

---

## 1. Observation

### 1.1 自动化测试执行结果 (Automated Test Execution)
1. **S01~S20 全场景基线测试套件**:
   - 命令: `$env:PYTHONUTF8="1"; cd ai-service; .\venv\Scripts\python.exe -m pytest tests/test_scenario_baseline_s01_s20.py -v`
   - 结果: **20 passed in 4.58s (通过率 100%)**
   - 覆盖场景: S01 (RAG 检索), S02 (单猪画像), S03 (环控监测), S04 (气喘病问诊), S05 (烈性疫病非瘟守卫), S06 (Gompertz 生长曲线), S07 (Fast-DTW 对齐预测), S08 (YOLO 巡检), S09 (四维运营日报), S10 (简报降级兜底), S11 (生猪实体指代消解), S12 (跨实体上下文切换), S13 (跨租户 401/403 拦截), S14 (未绑定用户拦截), S15 (IoT 风机控制), S16 (IoT 审批硬门禁), S17 (LLM 抽取失败级联修复), S18 (微服务超时容错), S19 (Trace 遥测隔离), S20 (全生命周期多模态会诊)。

2. **全栈回归测试套件 (包含既有工作流与隔离测试)**:
   - 命令: `$env:PYTHONUTF8="1"; cd ai-service; .\venv\Scripts\python.exe -m pytest tests/ v1/tests/ --ignore=tests/e2e -v`
   - 结果: **56 passed in 36.26s (通过率 100%)**

### 1.2 数学模型精确边界实测 (Mathematical Empirical Verification)
- **文件路径**: `ai-service/pig_rag/math_engine/curve_fitter.py` (Lines 65-98, 104-236)
- **Gompertz 方程**: $W(t) = A \cdot \exp(-b \cdot \exp(-c \cdot t))$
  - 基准参数: $A = 135.0, b = 4.5, c = 0.012$
  - 理论拐点日龄: $t_i = \frac{\ln(b)}{c} = \frac{\ln(4.5)}{0.012} = 125.339783\text{ 天}$
  - 理论拐点体重: $W(t_i) = \frac{A}{e} = \frac{135.0}{e} = 49.663725\text{ kg}$
  - 离散日龄实测: $W(125\text{d}) = 49.4612\text{ kg}$, $W(126\text{d}) = 50.0572\text{ kg}$
  - 141 日龄标准对照点: $W(141\text{d}) = 58.9445\text{ kg}$ (严格处于 `56.0 <= weight_141 <= 62.0` 物理窗口内)
  - 300 日龄出栏终重预测: $W(300\text{d}) = 119.3808\text{ kg}$ (严格低于极限体重 $135.0\text{ kg}$)
  - 单调性与凹凸性: $\forall t \ge 1, W'(t) > 0$; $t < t_i$ 时日增重处于加速期 ($W''(t) > 0$)，$t > t_i$ 时日增重处于减速期 ($W''(t) < 0$)。
  - 曲线输出点数严格不变量: 对于任意 `(current_day_age, target_day_age)`，预测点数精确为 `target_day_age - current_day_age`，首尾日龄严格对齐 $[current\_day\_age + 1, target\_day\_age]$。

### 1.3 Fast-DTW 序列对齐与 Top-K 融合验证 (Fast-DTW Verification)
- **文件路径**: `ai-service/pig_rag/math_engine/dtw_matcher.py`
  - 自身匹配距离: $\text{DTW}(s, s) = 0.0, \text{Fast-DTW}(s, s, \text{window}=2) = 0.0$
  - 对称性: $\text{DTW}(s_1, s_2) = \text{DTW}(s_2, s_1)$
  - 差异序列距离: $\text{DTW}(s_1, s_3) > 0.0$
  - 边界退化: 当 `top_k_matches=[]` 时，系统安全回退至品种标准模型，`deviation_percent` 精确为 `0.0`，无未捕获异常。

### 1.4 多轮会话状态与实体指代消解验证 (Multi-Turn State Retention)
- **测试用例**: `test_s11_multiturn_entity_anaphora_and_active_pig_restoration` & `test_s12_multiturn_cross_entity_switching_context_update`
  - 第 1 轮识别生猪实体 `PIG001` 并注入 `active_pig_id="PIG001"`。
  - 第 2~3 轮使用指代词（“它”、“这头猪”）能够准确消解并继承 `active_pig_id="PIG001"`。
  - 跨实体切换至栏舍 `02栋保育舍` 时，意图与 `active_pen_id` 更新，同时原 `active_pig_id="PIG001"` 严格保全未被冲垮，支持跨实体联动研判。

---

## 2. Logic Chain

1. **前提 1 (R1/F01 基线完整性)**: M1 的核心目标是固化 S01~S20 全场景基线测试，保障重构全周期具备可复现的回归保护网。实测 20 项基线测试 100% 通过（耗时 4.58s），全栈 56 项既有测试 100% 通过（耗时 36.26s）。
2. **前提 2 (数学定量轨严密性)**: Gompertz 方程与 DTW 算法构成了系统的定量计算轨，严禁模型幻觉篡改。实测证明其标准参数、拐点日龄 ($t_i \approx 125.34\text{d}, W_i \approx 49.66\text{kg}$)、141 日龄实测点 ($58.94\text{kg}$)、300 日龄出栏终重 ($119.38\text{kg}$) 以及曲线点数完全满足数学精确性与生物动力学约束。
3. **前提 3 (状态机与上下文连续性)**: S11/S12 针对多轮会话实体状态消解进行了严密验证，保证指代消解与跨实体切换时的状态机无漂移。
4. **结论推理**: 依据直接实测证据（见 Observation），M1 的所有验收标准均已 100% 达成，无代码破损、无回归破坏，系统具备进入 Milestone 2 的完备前置条件。

---

## 3. Caveats

- **ESP32 硬件串口**: 由于当前运行环境为软件测试容器，无 ESP32 物理硬件串口接入，S15/S16 中的串口通信基于 Mock 与模拟模式运行。在物理硬件接入时需确保波特率配置与串口权限正确。
- **DashScope API 离线隔离**: 测试均在离线 Mock 嵌入与虚拟 LLM 模式下运行，不消耗云端 Token 且避免了网络波动干扰。

---

## 4. Conclusion

- **Explicit Verdict**: **`APPROVE`**
- **Assessment**: S01~S20 基线测试集设计完备，断言严密，数学与状态机逻辑均经验证无误，全量 56 项测试 100% 通过，正式批准 Milestone 1 验收交付，建议启动 Milestone 2 (Atomic Tool Contracts & MCP Adapter)。

---

## 5. Verification Method

独立复现与验证命令：
```powershell
# 1. 运行 S01~S20 场景基线测试 (20 项)
$env:PYTHONUTF8="1"
cd "c:\Users\lost\Desktop\开发项目\03_两头乌专项工程\两头乌\ai-service"
.\venv\Scripts\python.exe -m pytest tests/test_scenario_baseline_s01_s20.py -v

# 2. 运行全量回归套件 (56 项)
.\venv\Scripts\python.exe -m pytest tests/ v1/tests/ --ignore=tests/e2e -v
```
- **失效条件**: 任意 1 项场景测试用例断言失败，或 Gompertz 曲线点数偏离 `(target - current)`，或跨租户拦截率低于 100%。

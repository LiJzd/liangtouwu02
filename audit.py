import os
import subprocess
import json

keywords = [
    "multi_agent_core",
    "central_agent_core",
    "AgentExecutor",
    "create_tool_calling_agent",
    "initialize_agent",
    "MultiAgentOrchestrator",
    "AgentContext",
    "base_graph",
    "vet_node",
    "data_node",
    "growth_curve_node",
    "hardware_node",
    "perception_node",
    "bot_agent",
    "/api/v1/agent/chat/v2"
]

report = {
    "static_analysis": {},
    "tests": {}
}

# 1. Static Analysis
print("Running static analysis...")
for kw in keywords:
    report["static_analysis"][kw] = []
    
for root, dirs, files in os.walk("."):
    dirs[:] = [d for d in dirs if d not in [".git", ".venv", "__pycache__", ".agent", "logs", "node_modules"]]
    for file in files:
        if file.endswith((".py", ".md", ".txt", ".json", ".yaml", ".yml", ".ts", ".tsx", ".js", ".jsx")):
            filepath = os.path.join(root, file)
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    for i, line in enumerate(f):
                        for kw in keywords:
                            if kw in line:
                                report["static_analysis"][kw].append({
                                    "file": filepath,
                                    "line": i + 1,
                                    "content": line.strip()
                                })
            except Exception as e:
                pass

# 2. Run Tests
def run_pytest(cmd):
    try:
        print(f"Running {cmd}...")
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        return {
            "stdout": result.stdout,
            "stderr": result.stderr,
            "returncode": result.returncode
        }
    except Exception as e:
        return {"error": str(e)}

test_cmds = [
    "pytest v1/tests/test_social_gateway.py",
    "pytest tests/test_unified_gateway.py",
    "pytest tests/test_growth_curve_crash_fix.py",
    "pytest tests/ -v",
    "pytest v1/tests/ -v"
]

for cmd in test_cmds:
    report["tests"][cmd] = run_pytest(cmd)

with open("audit_report.json", "w", encoding="utf-8") as f:
    json.dump(report, f, indent=2, ensure_ascii=False)

print("Audit completed. Results saved to audit_report.json")

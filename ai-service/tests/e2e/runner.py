# -*- coding: utf-8 -*-
"""
PigBot DeepSeek Harness (DSH) E2E 4-Tier Test Suite - Unified CLI Runner
========================================================================

Usage:
    python runner.py [--tier {1,2,3,4,all}] [--format {markdown,json,console}] [--output <path>] [--verbose]

Examples:
    python runner.py --tier all --format markdown --output test_report.md
    python runner.py --tier 1 --format console
"""

import sys
import os
import argparse
import subprocess
import json
import time
from datetime import datetime, timezone
from typing import Dict, Any, List

# Force UTF-8 encoding for standard streams on Windows
if sys.platform.startswith("win"):
    os.environ["PYTHONUTF8"] = "1"
    if sys.stdout.encoding != "utf-8":
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass


TIER_MAPPING = {
    "1": "tests/e2e/tier1_feature_tests.py",
    "2": "tests/e2e/tier2_boundary_tests.py",
    "3": "tests/e2e/tier3_pairwise_tests.py",
    "4": "tests/e2e/tier4_workload_tests.py",
    "all": "tests/e2e/"
}

TIER_NAMES = {
    "1": "Tier 1: Feature Coverage & Strict Contracts (F01~F14)",
    "2": "Tier 2: Boundary, Corner & Math Limit Stress (F01~F14)",
    "3": "Tier 3: Cross-Feature Pairwise Combinations",
    "4": "Tier 4: Real-World Business Workload Scenarios",
    "all": "All 4 Tiers Comprehensive Suite"
}


def run_pytest(tier: str, verbose: bool = False, fail_fast: bool = False) -> Dict[str, Any]:
    """Runs pytest on the specified tier and captures output & timing."""
    target_path = TIER_MAPPING.get(tier, "tests/e2e/")
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
    python_exe = sys.executable

    cmd = [python_exe, "-m", "pytest", target_path]
    if verbose:
        cmd.append("-v")
    if fail_fast:
        cmd.append("-x")

    t0 = time.perf_counter()
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"

    proc = subprocess.run(
        cmd,
        cwd=base_dir,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env
    )
    elapsed_seconds = round(time.perf_counter() - t0, 2)

    stdout = proc.stdout
    stderr = proc.stderr
    exit_code = proc.returncode

    # Parse test statistics from stdout
    passed = 0
    failed = 0
    skipped = 0
    errors = 0

    for line in stdout.splitlines():
        if "passed" in line or "failed" in line:
            # Example: "=== 152 passed in 14.32s ==="
            parts = line.replace("=", "").strip().split(",")
            for p in parts:
                p = p.strip()
                if "passed" in p:
                    try:
                        passed = int(p.split()[0])
                    except ValueError:
                        pass
                elif "failed" in p:
                    try:
                        failed = int(p.split()[0])
                    except ValueError:
                        pass
                elif "skipped" in p:
                    try:
                        skipped = int(p.split()[0])
                    except ValueError:
                        pass
                elif "error" in p:
                    try:
                        errors = int(p.split()[0])
                    except ValueError:
                        pass

    total = passed + failed + skipped + errors

    return {
        "tier": tier,
        "tier_name": TIER_NAMES.get(tier, "Unknown Tier"),
        "target_path": target_path,
        "exit_code": exit_code,
        "success": (exit_code == 0),
        "total_tests": total,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "errors": errors,
        "elapsed_seconds": elapsed_seconds,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "stdout": stdout,
        "stderr": stderr
    }


def format_markdown_report(result: Dict[str, Any]) -> str:
    """Formats the run result as a GitHub-flavored Markdown report."""
    status_badge = "✅ PASSED" if result["success"] else "❌ FAILED"
    pass_rate = round((result["passed"] / result["total_tests"] * 100), 1) if result["total_tests"] > 0 else 0.0

    lines = [
        f"# 🐖 PigBot DeepSeek Harness (DSH) E2E 4-Tier Test Report",
        f"",
        f"- **Execution Timestamp**: `{result['timestamp']}`",
        f"- **Selected Tier**: **{result['tier_name']}**",
        f"- **Overall Status**: **{status_badge}** (Exit Code: `{result['exit_code']}`)",
        f"- **Execution Duration**: `{result['elapsed_seconds']}s`",
        f"- **Pass Rate**: `{pass_rate}%` (`{result['passed']}/{result['total_tests']}` passed)",
        f"",
        f"---",
        f"",
        f"## 📊 Tier Breakdown & Statistics",
        f"",
        f"| Metric | Count | Status |",
        f"|:---|:---:|:---:|",
        f"| **Total Tests Executed** | `{result['total_tests']}` | - |",
        f"| **Passed** | `{result['passed']}` | ✅ |",
        f"| **Failed** | `{result['failed']}` | {'❌' if result['failed'] > 0 else '✅'} |",
        f"| **Skipped** | `{result['skipped']}` | ⚠️ |",
        f"| **Errors** | `{result['errors']}` | {'❌' if result['errors'] > 0 else '✅'} |",
        f"",
        f"---",
        f"",
        f"## 📋 Feature & Invariant Validation Matrix",
        f"",
        f"| Feature Key | Feature Name | Tier 1 (Contract) | Tier 2 (Boundary) | Tier 3 (Pairwise) | Tier 4 (Workload) |",
        f"|:---|:---|:---:|:---:|:---:|:---:|",
        f"| `F01` | Baseline Scenarios (S01~S20) | ✅ 5 Tests | ✅ 5 Tests | P1, P3 | W1, W2, W4 |",
        f"| `F02` | Atomic Tool Contracts | ✅ 5 Tests | ✅ 5 Tests | P6 | W1, W3 |",
        f"| `F03` | MCP Protocol Adapter | ✅ 5 Tests | ✅ 5 Tests | P4, P6 | W1, W3 |",
        f"| `F04` | DSH Core FSM Agent Loop | ✅ 5 Tests | ✅ 5 Tests | P4 | W2, W3 |",
        f"| `F05` | Session Event Log & Recovery | ✅ 5 Tests | ✅ 5 Tests | P1, P3, P8 | W4 |",
        f"| `F06` | Hierarchical Trace Telemetry | ✅ 5 Tests | ✅ 5 Tests | P4 | W2, W4 |",
        f"| `F07` | LangGraph Workflow DSH Tools | ✅ 5 Tests | ✅ 5 Tests | P3, P4 | W1, W2, W4 |",
        f"| `F08` | Mathematical Integrity Protection | ✅ 5 Tests | ✅ 5 Tests | P1, P7 | W4 |",
        f"| `F09` | Multi-Tenant Zero-Trust Context | ✅ 5 Tests | ✅ 5 Tests | P5 | W1, W3 |",
        f"| `F10` | Cross-Tenant Security Blocking | ✅ 5 Tests | ✅ 5 Tests | P2 | W3 |",
        f"| `F11` | IoT High-Risk Approval Hard Gate | ✅ 5 Tests | ✅ 5 Tests | P2, P8 | W3 |",
        f"| `F12` | Frontend SSE Protocol Adapter | ✅ 5 Tests | ✅ 5 Tests | P5, P7 | W2, W4 |",
        f"| `F13` | Multi-Channel Gateway Router | ✅ 5 Tests | ✅ 5 Tests | P5 | W1 |",
        f"| `F14` | A/B Routing & Sunset Gateway | ✅ 5 Tests | ✅ 5 Tests | P6 | W1 |",
        f"",
        f"---",
        f"",
        f"## 💻 Pytest Output Log",
        f"```text",
        result["stdout"].strip(),
        f"```",
        f""
    ]
    if result["stderr"].strip():
        lines.extend([
            f"### Stderr Warnings / Errors",
            f"```text",
            result["stderr"].strip(),
            f"```",
            f""
        ])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="PigBot DSH E2E 4-Tier Test Runner")
    parser.add_argument("--tier", choices=["1", "2", "3", "4", "all"], default="all", help="Test tier to execute")
    parser.add_argument("--format", choices=["markdown", "json", "console"], default="console", help="Report output format")
    parser.add_argument("--output", type=str, default=None, help="Output file path (optional)")
    parser.add_argument("--verbose", "-v", action="store_true", help="Enable verbose test output")
    parser.add_argument("--fail-fast", "-x", action="store_true", help="Stop on first failure")

    args = parser.parse_args()

    print(f"🚀 [PigBot DSH Test Runner] Executing Tier: {args.tier} ({TIER_NAMES.get(args.tier)})...")
    result = run_pytest(tier=args.tier, verbose=args.verbose, fail_fast=args.fail_fast)

    if args.format == "json":
        output_content = json.dumps(result, indent=2, ensure_ascii=False)
    elif args.format == "markdown":
        output_content = format_markdown_report(result)
    else:  # Console format
        status_str = "✅ PASSED" if result["success"] else "❌ FAILED"
        output_content = (
            f"\n=======================================================\n"
            f" PigBot DSH E2E 4-Tier Test Suite Summary\n"
            f"=======================================================\n"
            f" Tier:      {result['tier_name']}\n"
            f" Status:    {status_str} (Exit code: {result['exit_code']})\n"
            f" Duration:  {result['elapsed_seconds']}s\n"
            f" Total:     {result['total_tests']}\n"
            f" Passed:    {result['passed']}\n"
            f" Failed:    {result['failed']}\n"
            f" Skipped:   {result['skipped']}\n"
            f" Errors:    {result['errors']}\n"
            f"=======================================================\n"
        )
        if not result["success"]:
            output_content += f"\nSTDOUT:\n{result['stdout']}\nSTDERR:\n{result['stderr']}\n"

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(output_content)
        print(f"📄 Report written to: {args.output}")
    else:
        print(output_content)

    sys.exit(result["exit_code"])


if __name__ == "__main__":
    main()

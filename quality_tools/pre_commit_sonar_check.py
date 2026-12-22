"""
Pre-Commit / SonarQube-style Check — quick lint + security scan before committing.

Usage:
    python quality_tools/pre_commit_sonar_check.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).parents[1]


def _run(label: str, cmd: list[str]) -> bool:
    print(f"\n--- {label} ---")
    result = subprocess.run(cmd, cwd=PROJECT_ROOT)
    status = "PASS" if result.returncode == 0 else "FAIL"
    print(f"  [{status}] {label}")
    return result.returncode == 0


def main() -> int:
    ok = True

    # Ruff quick lint (errors only)
    ok &= _run("Ruff Lint (errors)", [
        sys.executable, "-m", "ruff", "check",
        "src/", "eval/", "cli.py", "app.py",
        "--select", "E,F",  # pyflakes + pycodestyle errors only
    ])

    # Bandit high-severity only
    ok &= _run("Bandit Security (high)", [
        sys.executable, "-m", "bandit", "-r", "src/",
        "-x", "./tests,./venv,./.venv",
        "-lll",  # high severity only
    ])

    # Check for debug prints / breakpoints
    print("\n--- Debug Artifacts ---")
    result = subprocess.run(
        ["git", "grep", "-n", "-E", r"(breakpoint\(\)|pdb\.set_trace|import pdb)"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
    )
    if result.stdout.strip():
        print("  [WARN] Found debug artifacts:")
        for line in result.stdout.strip().splitlines():
            print(f"    {line}")
        ok = False
    else:
        print("  [PASS] No debug artifacts found")

    print(f"\n{'=' * 50}")
    if ok:
        print("  Pre-commit checks passed — safe to commit!")
    else:
        print("  Pre-commit checks FAILED — review issues above")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""
Code Quality Checks — runs ruff (lint + format), mypy, and bandit.

Usage:
    python quality_tools/run_quality_checks.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).parents[1]
SRC_DIR = PROJECT_ROOT / "src"
EXCLUDE_DIRS = "tests,venv,.venv,__pycache__,db,data"


def _run(label: str, cmd: list[str]) -> bool:
    """Run a command and return True if it succeeded."""
    print(f"\n--- {label} ---")
    result = subprocess.run(cmd, cwd=PROJECT_ROOT)
    if result.returncode == 0:
        print(f"  [PASS] {label}")
    else:
        print(f"  [FAIL] {label} (exit {result.returncode})")
    return result.returncode == 0


def main() -> int:
    ok = True

    # Ruff lint
    ok &= _run("Ruff Linter", [sys.executable, "-m", "ruff", "check", "src/", "eval/", "cli.py", "app.py"])

    # Ruff format check
    ok &= _run("Ruff Formatter", [sys.executable, "-m", "ruff", "format", "--check", "src/", "eval/", "cli.py", "app.py"])

    # Mypy
    ok &= _run("Mypy Type Check", [sys.executable, "-m", "mypy", "src/", "--ignore-missing-imports"])

    # Bandit security scan
    ok &= _run("Bandit Security Scan", [
        sys.executable, "-m", "bandit", "-r", "src/", "-x",
        ",".join(f"./{d}" for d in EXCLUDE_DIRS.split(",")),
        "-ll",  # medium+ severity only
    ])

    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

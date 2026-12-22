"""
Quality Pipeline — runs all quality checks in sequence.

Usage:
    python quality_tools/quality_pipeline.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

TOOLS_DIR = Path(__file__).parent
STEPS = [
    "run_quality_checks.py",
    "analyze_project_structure.py",
    "repo_health_check.py",
    "pre_commit_sonar_check.py",
]


def main() -> int:
    failed: list[str] = []
    for script in STEPS:
        path = TOOLS_DIR / script
        if not path.exists():
            print(f"[SKIP] {script} not implemented yet")
            continue
        print(f"\n{'=' * 60}")
        print(f"  Running: {script}")
        print(f"{'=' * 60}")
        result = subprocess.run([sys.executable, str(path)], cwd=Path(__file__).parents[1])
        if result.returncode != 0:
            failed.append(script)

    print(f"\n{'=' * 60}")
    if failed:
        print(f"  FAILED steps: {', '.join(failed)}")
        return 1
    print("  All quality checks passed!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

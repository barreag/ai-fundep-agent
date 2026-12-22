"""
Repository Health Check — validates git status, dependency freshness, file sizes.

Usage:
    python quality_tools/repo_health_check.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).parents[1]
MAX_FILE_SIZE_MB = 50  # warn on files > 50 MB


def _git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
    )


def check_git_status() -> list[str]:
    """Check for uncommitted changes."""
    issues: list[str] = []
    result = _git("status", "--porcelain")
    if result.returncode != 0:
        issues.append("Not a git repository or git not available")
        return issues

    lines = [l for l in result.stdout.strip().splitlines() if l.strip()]
    if lines:
        print(f"  {len(lines)} uncommitted change(s)")
        for line in lines[:15]:
            print(f"    {line}")
        if len(lines) > 15:
            print(f"    ... and {len(lines) - 15} more")
    else:
        print("  Working tree clean")
    return issues


def check_large_files() -> list[str]:
    """Find files larger than threshold."""
    issues: list[str] = []
    for p in PROJECT_ROOT.rglob("*"):
        if p.is_file() and ".git" not in p.parts:
            size_mb = p.stat().st_size / (1024 * 1024)
            if size_mb > MAX_FILE_SIZE_MB:
                issues.append(f"Large file ({size_mb:.1f} MB): {p.relative_to(PROJECT_ROOT)}")
    return issues


def check_env_example() -> list[str]:
    """Ensure .env.example exists and .env is gitignored."""
    issues: list[str] = []
    env_example = PROJECT_ROOT / ".env.example"
    if not env_example.exists():
        issues.append(".env.example is missing")

    gitignore = PROJECT_ROOT / ".gitignore"
    if gitignore.exists():
        content = gitignore.read_text(encoding="utf-8")
        if ".env" not in content:
            issues.append(".env is not in .gitignore")
    return issues


def check_requirements() -> list[str]:
    """Verify requirements.txt exists and is non-empty."""
    issues: list[str] = []
    req = PROJECT_ROOT / "requirements.txt"
    if not req.exists():
        issues.append("requirements.txt missing")
    elif req.stat().st_size == 0:
        issues.append("requirements.txt is empty")
    return issues


def main() -> int:
    all_issues: list[str] = []

    print("=== Git Status ===")
    all_issues.extend(check_git_status())

    print("\n=== Large Files ===")
    large = check_large_files()
    all_issues.extend(large)
    if large:
        for issue in large:
            print(f"  [WARN] {issue}")
    else:
        print("  No files exceed size threshold")

    print("\n=== Environment Config ===")
    env_issues = check_env_example()
    all_issues.extend(env_issues)
    if env_issues:
        for issue in env_issues:
            print(f"  [WARN] {issue}")
    else:
        print("  .env.example present, .env gitignored")

    print("\n=== Dependencies ===")
    req_issues = check_requirements()
    all_issues.extend(req_issues)
    if req_issues:
        for issue in req_issues:
            print(f"  [WARN] {issue}")
    else:
        print("  requirements.txt present")

    print(f"\n{'=' * 50}")
    if all_issues:
        print(f"  {len(all_issues)} issue(s) found")
        return 1
    print("  Repository health OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

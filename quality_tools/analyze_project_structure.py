"""
Project Structure Analysis — validates directory layout and reports anomalies.

Usage:
    python quality_tools/analyze_project_structure.py
"""

from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).parents[1]

EXPECTED_DIRS = [
    "src/fundep/agents",
    "src/fundep/chunking",
    "src/fundep/config",
    "src/fundep/embeddings",
    "src/fundep/integration",
    "src/fundep/parser",
    "src/fundep/reports",
    "src/fundep/scoring",
    "src/fundep/storage",
    "src/fundep/tools",
    "src/fundep/utils",
    "src/mover/agents",
    "src/mover/config",
    "src/mover/notifications",
    "src/mover/storage",
    "src/mover/tools",
    "src/mover/utils",
    "src/shared",
    "data",
    "db",
    "docs",
    "eval",
    "eval/proposals",
    "eval/results",
    "logs",
    "tests",
    "scripts",
    "quality_tools",
]

EXPECTED_FILES = [
    "cli.py",
    "app.py",
    "pyproject.toml",
    "requirements.txt",
    "README.md",
    ".gitignore",
    ".env.example",
    "src/__init__.py",
    "eval/__init__.py",
]


def _check_directories(issues: list[str]) -> None:
    """Check expected directories exist."""
    print("=== Directory Structure Check ===")
    for d in EXPECTED_DIRS:
        path = PROJECT_ROOT / d
        if path.is_dir():
            print(f"  [OK] {d}/")
        else:
            issues.append(f"Missing directory: {d}/")
            print(f"  [MISSING] {d}/")


def _check_files(issues: list[str]) -> None:
    """Check expected files exist."""
    print("\n=== Key Files Check ===")
    for f in EXPECTED_FILES:
        path = PROJECT_ROOT / f
        if path.is_file():
            print(f"  [OK] {f}")
        else:
            issues.append(f"Missing file: {f}")
            print(f"  [MISSING] {f}")


_EXPECTED_ROOT = {
    ".env", ".env.example", ".git", ".github", ".gitignore",
    ".pytest_cache", "app.py", "cli.py", "data", "db", "docs",
    "eval", "logs", "pyproject.toml", "README.md", "requirements.txt",
    "src", "tests", "scripts", "quality_tools",
}


def _check_root_contents(issues: list[str]) -> None:
    """Find stray files in root (not expected)."""
    print("\n=== Root Directory Contents ===")
    for item in sorted(PROJECT_ROOT.iterdir()):
        name = item.name
        if name not in _EXPECTED_ROOT:
            issues.append(f"Unexpected item in root: {name}")
            print(f"  [UNEXPECTED] {name}")
        else:
            print(f"  [OK] {name}")


def _check_package_inits(issues: list[str]) -> None:
    """Check for __init__.py in packages."""
    print("\n=== Package Init Check ===")
    for d in EXPECTED_DIRS:
        path = PROJECT_ROOT / d
        if not (path.is_dir() and d.startswith("src/")):
            continue
        init = path / "__init__.py"
        if init.exists():
            print(f"  [OK] {d}/__init__.py")
        else:
            issues.append(f"Missing __init__.py in {d}/")
            print(f"  [MISSING] {d}/__init__.py")


def main() -> int:
    issues: list[str] = []
    _check_directories(issues)
    _check_files(issues)
    _check_root_contents(issues)
    _check_package_inits(issues)

    print(f"\n{'=' * 50}")
    if issues:
        print(f"  Found {len(issues)} issue(s):")
        for issue in issues:
            print(f"    - {issue}")
        return 1
    print("  Project structure looks good!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

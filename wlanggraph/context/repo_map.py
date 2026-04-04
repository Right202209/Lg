from __future__ import annotations

from pathlib import Path
import re

from ..planning import analyze_task_goal, classify_file_role
from ..tools.filesystem import read_text_file

IGNORED_DIRS = {
    ".git",
    ".idea",
    ".venv",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".ai",
    ".claude",
}
TEXT_EXTENSIONS = {
    ".md",
    ".py",
    ".txt",
    ".toml",
    ".yaml",
    ".yml",
    ".json",
}
CONFIG_FILES = {
    "pyproject.toml",
    "requirements.txt",
    "mypy.ini",
    "ruff.toml",
    ".env",
}
TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_]+")


def _iter_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if any(part in IGNORED_DIRS for part in path.parts):
            continue
        if path.suffix.lower() not in TEXT_EXTENSIONS:
            continue
        files.append(path)
    return files


def _extract_keywords(task_goal: str) -> list[str]:
    words = TOKEN_PATTERN.findall(task_goal.lower())
    return [word for word in words if len(word) >= 3]


def _score_file(
    task_keywords: list[str],
    relative_path: str,
    snippet: str,
    *,
    desired_roles: list[str],
) -> int:
    haystack = f"{relative_path}\n{snippet}".lower()
    score = sum(1 for keyword in task_keywords if keyword in haystack)
    role = classify_file_role(relative_path)
    if role in desired_roles:
        score += 3 + max(0, len(desired_roles) - desired_roles.index(role) - 1)
    if role == "docs" and relative_path.lower().endswith("readme.md"):
        score += 2
    if role == "config" and Path(relative_path).name.lower() in CONFIG_FILES:
        score += 2
    return score


def build_repo_context(
    workspace_root: str,
    task_goal: str,
    *,
    round_index: int,
    max_selected_files: int | None = None,
) -> dict[str, object]:
    root = Path(workspace_root)
    top_level_dirs = sorted(path.name for path in root.iterdir() if path.is_dir())
    top_level_files = sorted(path.name for path in root.iterdir() if path.is_file())
    config_files = [name for name in top_level_files if name in CONFIG_FILES]
    test_dirs = [name for name in top_level_dirs if "test" in name.lower()]
    all_files = _iter_files(root)
    keywords = _extract_keywords(task_goal)
    task_analysis = analyze_task_goal(task_goal)
    selected_limit = max_selected_files or (4 if round_index <= 1 else 8)

    scored_files: list[tuple[int, str, str]] = []
    for file_path in all_files:
        relative_path = file_path.relative_to(root).as_posix()
        snippet = read_text_file(workspace_root, relative_path, max_bytes=1200)
        score = _score_file(
            keywords,
            relative_path,
            snippet,
            desired_roles=list(task_analysis["desired_roles"]),
        )
        scored_files.append((score, relative_path, snippet))

    scored_files.sort(key=lambda item: (-item[0], item[1]))
    selected = [
        (relative_path, snippet)
        for score, relative_path, snippet in scored_files
        if score > 0
    ][:selected_limit]

    if not selected:
        selected = [
            (relative_path, snippet)
            for _, relative_path, snippet in scored_files[:selected_limit]
        ]

    selected_files = [relative_path for relative_path, _ in selected]
    selected_file_snippets = {
        relative_path: snippet
        for relative_path, snippet in selected
    }
    context_status = "ready" if selected_files else "insufficient"
    repo_summary = (
        f"Workspace: {root.name}\n"
        f"Top-level dirs: {', '.join(top_level_dirs[:12]) or '(none)'}\n"
        f"Top-level files: {', '.join(top_level_files[:12]) or '(none)'}\n"
        f"Config files: {', '.join(config_files) or '(none)'}\n"
        f"Test dirs: {', '.join(test_dirs) or '(none)'}\n"
        f"Primary intent: {task_analysis['primary_intent']}\n"
        f"Candidate files: {', '.join(selected_files) or '(none)'}"
    )

    return {
        "repo_summary": repo_summary,
        "repo_map": {
            "top_level_dirs": top_level_dirs,
            "top_level_files": top_level_files,
            "config_files": config_files,
            "test_dirs": test_dirs,
            "candidate_files": selected_files,
            "candidate_file_roles": {
                relative_path: classify_file_role(relative_path)
                for relative_path in selected_files
            },
            "task_analysis": task_analysis,
        },
        "selected_files": selected_files,
        "selected_file_snippets": selected_file_snippets,
        "context_status": context_status,
    }

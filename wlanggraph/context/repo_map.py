from __future__ import annotations

import ast
from pathlib import Path, PurePosixPath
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
PYTHON_SUMMARY_MAX_BYTES = 16_000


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
    focus_roles: list[str],
    explicit_paths: set[str],
) -> int:
    haystack = f"{relative_path}\n{snippet}".lower()
    score = sum(1 for keyword in task_keywords if keyword in haystack)
    role = classify_file_role(relative_path)
    if role in desired_roles:
        score += 3 + max(0, len(desired_roles) - desired_roles.index(role) - 1)
    if role in focus_roles:
        score += 6 + max(0, len(focus_roles) - focus_roles.index(role) - 1)
    if relative_path.lower() in explicit_paths:
        score += 10
    if role == "docs" and relative_path.lower().endswith("readme.md"):
        score += 2
    if role == "config" and Path(relative_path).name.lower() in CONFIG_FILES:
        score += 2
    return score


def _dedupe_preserve_order(values: list[str]) -> list[str]:
    seen: set[str] = set()
    deduped: list[str] = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        deduped.append(value)
    return deduped


def _counterpart_key(relative_path: str) -> str:
    stem = PurePosixPath(relative_path).stem.lower()
    if stem.startswith("test_"):
        return stem[5:]
    return stem


def _iter_counterpart_candidates(
    previous_selected_files: list[str],
    scored_files: list[tuple[int, str, str, str]],
    *,
    focus_roles: list[str],
) -> list[str]:
    candidates: list[str] = []
    counterpart_index: dict[tuple[str, str], list[str]] = {}
    for _, relative_path, _, role in scored_files:
        counterpart_index.setdefault((_counterpart_key(relative_path), role), []).append(relative_path)

    for relative_path in previous_selected_files:
        role = classify_file_role(relative_path)
        wanted_roles: list[str] = []
        if role == "source":
            wanted_roles.append("test")
        elif role == "test":
            wanted_roles.append("source")
        for focus_role in focus_roles:
            if focus_role not in wanted_roles:
                wanted_roles.append(focus_role)

        counterpart_key = _counterpart_key(relative_path)
        for wanted_role in wanted_roles:
            for candidate in counterpart_index.get((counterpart_key, wanted_role), []):
                if candidate != relative_path and candidate not in candidates:
                    candidates.append(candidate)
    return candidates


def _summarize_python_file(
    workspace_root: str,
    relative_path: str,
) -> dict[str, object]:
    source = read_text_file(
        workspace_root,
        relative_path,
        max_bytes=PYTHON_SUMMARY_MAX_BYTES,
    )
    file_size = (Path(workspace_root) / relative_path).stat().st_size

    imports: list[str] = []
    symbols: list[str] = []
    parse_error: str | None = None

    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        parse_error = f"{exc.msg} at line {exc.lineno}"
    else:
        for node in tree.body:
            if isinstance(node, ast.Import):
                imports.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                module = "." * node.level + (node.module or "")
                imports.extend(
                    f"{module}.{alias.name}".strip(".")
                    if module
                    else alias.name
                    for alias in node.names
                )
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                symbols.append(node.name)

    return {
        "imports": _dedupe_preserve_order(imports)[:12],
        "symbols": _dedupe_preserve_order(symbols)[:12],
        "parse_error": parse_error,
        "truncated": file_size > PYTHON_SUMMARY_MAX_BYTES,
    }


def build_repo_context(
    workspace_root: str,
    task_goal: str,
    *,
    round_index: int,
    max_selected_files: int | None = None,
    focus_roles: list[str] | None = None,
    previous_selected_files: list[str] | None = None,
) -> dict[str, object]:
    root = Path(workspace_root)
    top_level_dirs = sorted(path.name for path in root.iterdir() if path.is_dir())
    top_level_files = sorted(path.name for path in root.iterdir() if path.is_file())
    config_files = [name for name in top_level_files if name in CONFIG_FILES]
    test_dirs = [name for name in top_level_dirs if "test" in name.lower()]
    all_files = _iter_files(root)
    available_paths = [file_path.relative_to(root).as_posix() for file_path in all_files]
    available_path_set = set(available_paths)
    available_path_lookup = {
        relative_path.lower(): relative_path
        for relative_path in available_paths
    }
    keywords = _extract_keywords(task_goal)
    task_analysis = analyze_task_goal(task_goal)
    selected_limit = max_selected_files or (4 if round_index <= 1 else 8)
    focus_roles = _dedupe_preserve_order(list(focus_roles or []))
    previous_selected_files = [
        path
        for path in _dedupe_preserve_order(list(previous_selected_files or []))
        if path in available_path_set
    ]
    explicit_file_candidates = [
        available_path_lookup[path.lower()]
        for path in task_analysis["explicit_file_candidates"]
        if path.lower() in available_path_lookup
    ]
    explicit_paths = {
        path.lower()
        for path in explicit_file_candidates
    }

    scored_files: list[tuple[int, str, str, str]] = []
    for file_path in all_files:
        relative_path = file_path.relative_to(root).as_posix()
        snippet = read_text_file(workspace_root, relative_path, max_bytes=1200)
        role = classify_file_role(relative_path)
        score = _score_file(
            keywords,
            relative_path,
            snippet,
            desired_roles=list(task_analysis["desired_roles"]),
            focus_roles=focus_roles,
            explicit_paths=explicit_paths,
        )
        scored_files.append((score, relative_path, snippet, role))

    scored_files.sort(key=lambda item: (-item[0], item[1]))
    record_by_path = {
        relative_path: {
            "score": score,
            "snippet": snippet,
            "role": role,
        }
        for score, relative_path, snippet, role in scored_files
    }
    selected_paths: list[str] = []

    def add_path(relative_path: str) -> None:
        if relative_path not in record_by_path:
            return
        if relative_path in selected_paths:
            return
        if len(selected_paths) >= selected_limit:
            return
        selected_paths.append(relative_path)

    if round_index > 1:
        for relative_path in previous_selected_files:
            add_path(relative_path)

    for relative_path in explicit_file_candidates:
        add_path(relative_path)

    for relative_path in _iter_counterpart_candidates(
        previous_selected_files,
        scored_files,
        focus_roles=focus_roles,
    ):
        add_path(relative_path)

    for focus_role in focus_roles:
        for _, relative_path, _, role in scored_files:
            if role == focus_role:
                add_path(relative_path)
                break

    for score, relative_path, _, _ in scored_files:
        if score > 0:
            add_path(relative_path)

    if not selected_paths:
        for _, relative_path, _, _ in scored_files[:selected_limit]:
            add_path(relative_path)

    selected_files = list(selected_paths)
    selected_file_snippets = {
        relative_path: str(record_by_path[relative_path]["snippet"])
        for relative_path in selected_files
    }
    python_file_summaries = {
        relative_path: _summarize_python_file(workspace_root, relative_path)
        for relative_path in selected_files
        if relative_path.lower().endswith(".py")
    }
    context_status = "ready" if selected_files else "insufficient"
    repo_summary = (
        f"Workspace: {root.name}\n"
        f"Top-level dirs: {', '.join(top_level_dirs[:12]) or '(none)'}\n"
        f"Top-level files: {', '.join(top_level_files[:12]) or '(none)'}\n"
        f"Config files: {', '.join(config_files) or '(none)'}\n"
        f"Test dirs: {', '.join(test_dirs) or '(none)'}\n"
        f"Primary intent: {task_analysis['primary_intent']}\n"
        f"Focus roles: {', '.join(focus_roles) or '(none)'}\n"
        f"Python files profiled: {', '.join(python_file_summaries) or '(none)'}\n"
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
            "candidate_file_imports": {
                relative_path: list(summary["imports"])
                for relative_path, summary in python_file_summaries.items()
            },
            "candidate_file_symbols": {
                relative_path: list(summary["symbols"])
                for relative_path, summary in python_file_summaries.items()
            },
            "python_file_summaries": python_file_summaries,
            "task_analysis": task_analysis,
            "focus_roles": focus_roles,
            "previous_selected_files": previous_selected_files,
        },
        "selected_files": selected_files,
        "selected_file_snippets": selected_file_snippets,
        "context_status": context_status,
    }

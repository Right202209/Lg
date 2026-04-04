from __future__ import annotations

import re

PatchOperation = dict[str, str | int]
_FILE_TOKEN_PATTERN = re.compile(
    r"""(?P<path>
    (?:[\w.\-]+[\\/])+[\w.\-]+
    |
    [\w.\-]+\.(?:py|md|txt|toml|ya?ml|json|ini|cfg)
    )""",
    re.IGNORECASE | re.VERBOSE,
)

_QUOTED_PATH = r"(?:\".*?\"|'.*?'|\S+)"
_REPLACE_PATTERN = re.compile(
    rf"""^replace\s+(?P<old_quote>["'])(?P<old>.*?)(?P=old_quote)\s+with\s+
    (?P<new_quote>["'])(?P<new>.*?)(?P=new_quote)\s+in\s+(?P<path>{_QUOTED_PATH})$""",
    re.IGNORECASE | re.VERBOSE,
)
_APPEND_PATTERN = re.compile(
    rf"""^append\s+(?P<text_quote>["'])(?P<text>.*?)(?P=text_quote)\s+to\s+(?P<path>{_QUOTED_PATH})$""",
    re.IGNORECASE | re.VERBOSE,
)
_PREPEND_PATTERN = re.compile(
    rf"""^prepend\s+(?P<text_quote>["'])(?P<text>.*?)(?P=text_quote)\s+to\s+(?P<path>{_QUOTED_PATH})$""",
    re.IGNORECASE | re.VERBOSE,
)
_WRITE_PATTERN = re.compile(
    rf"""^(?:write|create)\s+(?P<content_quote>["'])(?P<content>.*?)(?P=content_quote)\s+to\s+(?P<path>{_QUOTED_PATH})$""",
    re.IGNORECASE | re.VERBOSE,
)
_INSERT_AFTER_PATTERN = re.compile(
    rf"""^insert\s+(?P<text_quote>["'])(?P<text>.*?)(?P=text_quote)\s+after\s+
    (?P<needle_quote>["'])(?P<needle>.*?)(?P=needle_quote)\s+in\s+(?P<path>{_QUOTED_PATH})$""",
    re.IGNORECASE | re.VERBOSE,
)
_INSERT_BEFORE_PATTERN = re.compile(
    rf"""^insert\s+(?P<text_quote>["'])(?P<text>.*?)(?P=text_quote)\s+before\s+
    (?P<needle_quote>["'])(?P<needle>.*?)(?P=needle_quote)\s+in\s+(?P<path>{_QUOTED_PATH})$""",
    re.IGNORECASE | re.VERBOSE,
)


def _strip_optional_quotes(raw: str) -> str:
    value = raw.strip().rstrip(".,")
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value


def infer_task_file_candidates(task_goal: str) -> list[str]:
    candidates: list[str] = []
    for match in _FILE_TOKEN_PATTERN.finditer(task_goal):
        candidate = _strip_optional_quotes(match.group("path")).strip("`")
        normalized = candidate.replace("\\", "/")
        if normalized and normalized not in candidates:
            candidates.append(normalized)
    return candidates


def infer_patch_operations(task_goal: str) -> list[PatchOperation]:
    operations: list[PatchOperation] = []
    clauses = [clause.strip() for clause in re.split(r"[;\n]+", task_goal) if clause.strip()]

    for clause in clauses:
        match = _REPLACE_PATTERN.match(clause)
        if match:
            operations.append(
                {
                    "op": "replace_text",
                    "path": _strip_optional_quotes(match.group("path")),
                    "old": match.group("old"),
                    "new": match.group("new"),
                }
            )
            continue

        match = _APPEND_PATTERN.match(clause)
        if match:
            operations.append(
                {
                    "op": "append_text",
                    "path": _strip_optional_quotes(match.group("path")),
                    "text": match.group("text"),
                }
            )
            continue

        match = _PREPEND_PATTERN.match(clause)
        if match:
            operations.append(
                {
                    "op": "prepend_text",
                    "path": _strip_optional_quotes(match.group("path")),
                    "text": match.group("text"),
                }
            )
            continue

        match = _WRITE_PATTERN.match(clause)
        if match:
            operations.append(
                {
                    "op": "write_file",
                    "path": _strip_optional_quotes(match.group("path")),
                    "content": match.group("content"),
                }
            )
            continue

        match = _INSERT_AFTER_PATTERN.match(clause)
        if match:
            operations.append(
                {
                    "op": "insert_after",
                    "path": _strip_optional_quotes(match.group("path")),
                    "needle": match.group("needle"),
                    "text": match.group("text"),
                }
            )
            continue

        match = _INSERT_BEFORE_PATTERN.match(clause)
        if match:
            operations.append(
                {
                    "op": "insert_before",
                    "path": _strip_optional_quotes(match.group("path")),
                    "needle": match.group("needle"),
                    "text": match.group("text"),
                }
            )

    return operations


def summarize_patch_operations(operations: list[PatchOperation]) -> list[str]:
    summaries: list[str] = []
    for operation in operations:
        op = str(operation["op"])
        path = str(operation["path"])
        if op == "replace_text":
            summaries.append(f"Replace text in {path}")
        elif op == "append_text":
            summaries.append(f"Append text to {path}")
        elif op == "prepend_text":
            summaries.append(f"Prepend text to {path}")
        elif op == "write_file":
            summaries.append(f"Rewrite {path}")
        elif op == "insert_after":
            summaries.append(f"Insert text after anchor in {path}")
        elif op == "insert_before":
            summaries.append(f"Insert text before anchor in {path}")
        else:
            summaries.append(f"Apply {op} in {path}")
    return summaries


def summarize_context_guided_changes(
    task_goal: str,
    target_files: list[str],
) -> list[str]:
    goal = task_goal.strip()
    lowered_goal = goal.lower()
    summaries: list[str] = []

    for path in target_files:
        lowered_path = path.lower()
        if "test" in lowered_goal and "test" in lowered_path:
            summaries.append(f"Review and update test coverage in {path} for: {goal}")
        elif "readme" in lowered_goal or lowered_path.endswith(".md"):
            summaries.append(f"Inspect and update documentation in {path} for: {goal}")
        elif any(keyword in lowered_goal for keyword in {"refactor", "cleanup", "clean up"}):
            summaries.append(f"Refine implementation in {path} to support: {goal}")
        elif any(keyword in lowered_goal for keyword in {"config", "setting", "settings"}):
            summaries.append(f"Adjust configuration in {path} to satisfy: {goal}")
        else:
            summaries.append(f"Inspect and update {path} to satisfy: {goal}")

    return summaries

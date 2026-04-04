from __future__ import annotations

import re
from pathlib import PurePosixPath

PatchOperation = dict[str, str | int]
_FILE_TOKEN_PATTERN = re.compile(
    r"""(?P<path>
    (?:[\w.\-]+[\\/])+[\w.\-]+
    |
    [\w.\-]+\.(?:py|md|txt|toml|ya?ml|json|ini|cfg)
    )""",
    re.IGNORECASE | re.VERBOSE,
)
_TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_]+")
_DOC_FILENAMES = {"readme.md", "changelog.md", "docs.md"}
_CONFIG_FILENAMES = {
    "pyproject.toml",
    "requirements.txt",
    "mypy.ini",
    "ruff.toml",
    ".env",
}

_QUOTED_PATH = r"(?:\".*?\"|'.*?'|\S+)"
_REPLACE_PATTERN = re.compile(
    rf"""^replace\s+(?P<old_quote>["'])(?P<old>.*?)(?P=old_quote)\s+with\s+
    (?P<new_quote>["'])(?P<new>.*?)(?P=new_quote)\s+in\s+(?P<path>{_QUOTED_PATH})$""",
    re.IGNORECASE | re.VERBOSE,
)
_CHANGE_PATTERN = re.compile(
    rf"""^change\s+(?P<old_quote>["'])(?P<old>.*?)(?P=old_quote)\s+to\s+
    (?P<new_quote>["'])(?P<new>.*?)(?P=new_quote)\s+in\s+(?P<path>{_QUOTED_PATH})$""",
    re.IGNORECASE | re.VERBOSE,
)
_RENAME_PATTERN = re.compile(
    rf"""^rename\s+(?P<old_quote>["'])(?P<old>.*?)(?P=old_quote)\s+to\s+
    (?P<new_quote>["'])(?P<new>.*?)(?P=new_quote)\s+in\s+(?P<path>{_QUOTED_PATH})$""",
    re.IGNORECASE | re.VERBOSE,
)
_APPEND_PATTERN = re.compile(
    rf"""^append\s+(?P<text_quote>["'])(?P<text>.*?)(?P=text_quote)\s+to\s+(?P<path>{_QUOTED_PATH})$""",
    re.IGNORECASE | re.VERBOSE,
)
_ADD_PATTERN = re.compile(
    rf"""^add\s+(?P<text_quote>["'])(?P<text>.*?)(?P=text_quote)\s+to\s+(?P<path>{_QUOTED_PATH})$""",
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
_REMOVE_PATTERN = re.compile(
    rf"""^(?:remove|delete)\s+(?P<text_quote>["'])(?P<text>.*?)(?P=text_quote)\s+from\s+(?P<path>{_QUOTED_PATH})$""",
    re.IGNORECASE | re.VERBOSE,
)


def _strip_optional_quotes(raw: str) -> str:
    value = raw.strip().rstrip(".,")
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"', "`"}:
        return value[1:-1]
    return value


def _extract_keywords(task_goal: str) -> list[str]:
    words = _TOKEN_PATTERN.findall(task_goal.lower())
    return [word for word in words if len(word) >= 3]


def classify_file_role(path: str) -> str:
    normalized_path = path.replace("\\", "/").lower()
    name = PurePosixPath(normalized_path).name

    if (
        "/tests/" in normalized_path
        or normalized_path.startswith("tests/")
        or name.startswith("test_")
        or name.endswith("_test.py")
    ):
        return "test"
    if name in _DOC_FILENAMES or normalized_path.endswith(".md") or "/docs/" in normalized_path:
        return "docs"
    if name in _CONFIG_FILENAMES or normalized_path.endswith((".toml", ".yaml", ".yml", ".json", ".ini", ".cfg")):
        return "config"
    if normalized_path.endswith(".py"):
        return "source"
    return "other"


def analyze_task_goal(task_goal: str) -> dict[str, object]:
    lowered_goal = task_goal.lower()
    keywords = _extract_keywords(task_goal)
    intents: list[str] = []

    if any(keyword in lowered_goal for keyword in {"readme", "docs", "documentation", "changelog"}):
        intents.append("docs")
    if any(keyword in lowered_goal for keyword in {"config", "settings", "setting", "env", "pyproject", "toml", "yaml", "json"}):
        intents.append("config")
    if any(keyword in lowered_goal for keyword in {"test", "tests", "coverage", "assert"}):
        intents.append("tests")
    if any(keyword in lowered_goal for keyword in {"refactor", "cleanup", "clean up", "rename", "simplify"}):
        intents.append("refactor")
    if any(keyword in lowered_goal for keyword in {"fix", "bug", "broken", "failing", "failure", "error"}):
        intents.append("bugfix")
    if any(keyword in lowered_goal for keyword in {"add", "implement", "support", "introduce", "create"}):
        intents.append("feature")
    if not intents:
        intents.append("general")

    primary_intent = intents[0]
    desired_roles: list[str]
    required_roles: list[str]
    verification_preset_hint: str

    if primary_intent == "docs":
        desired_roles = ["docs"]
        required_roles = ["docs"]
        verification_preset_hint = "none"
    elif primary_intent == "config":
        desired_roles = ["config", "source"]
        required_roles = ["config"]
        verification_preset_hint = "fast"
    elif primary_intent == "tests":
        desired_roles = ["test", "source"]
        required_roles = ["test"]
        verification_preset_hint = "default"
    elif primary_intent == "refactor":
        desired_roles = ["source", "test"]
        required_roles = ["source"]
        verification_preset_hint = "fast"
    elif primary_intent == "bugfix":
        desired_roles = ["source", "test"]
        required_roles = ["source"]
        verification_preset_hint = "default"
    elif primary_intent == "feature":
        desired_roles = ["source", "test", "docs"]
        required_roles = ["source"]
        verification_preset_hint = "default"
    else:
        desired_roles = ["source", "test", "config", "docs"]
        required_roles = []
        verification_preset_hint = "default"

    return {
        "task_goal": task_goal.strip(),
        "keywords": keywords,
        "intents": intents,
        "primary_intent": primary_intent,
        "desired_roles": desired_roles,
        "required_roles": required_roles,
        "verification_preset_hint": verification_preset_hint,
        "explicit_file_candidates": infer_task_file_candidates(task_goal),
    }


def infer_task_file_candidates(task_goal: str) -> list[str]:
    candidates: list[str] = []
    for match in _FILE_TOKEN_PATTERN.finditer(task_goal):
        candidate = _strip_optional_quotes(match.group("path")).strip("`")
        normalized = candidate.replace("\\", "/")
        if normalized and normalized not in candidates:
            candidates.append(normalized)
    return candidates


def rank_target_files(
    task_goal: str,
    candidate_files: list[str],
) -> list[str]:
    analysis = analyze_task_goal(task_goal)
    explicit_paths = {
        str(path).lower()
        for path in analysis["explicit_file_candidates"]
    }
    desired_roles = list(analysis["desired_roles"])

    indexed_files = list(enumerate(candidate_files))

    def score(item: tuple[int, str]) -> tuple[int, int]:
        index, path = item
        normalized_path = path.replace("\\", "/").lower()
        role = classify_file_role(path)
        role_score = 0
        if role in desired_roles:
            role_score = 40 - desired_roles.index(role) * 10
        explicit_score = 100 if normalized_path in explicit_paths else 0
        return (explicit_score + role_score, -index)

    ranked = sorted(indexed_files, key=score, reverse=True)
    return [path for _, path in ranked]


def find_missing_context_roles(
    task_goal: str,
    target_files: list[str],
) -> list[str]:
    analysis = analyze_task_goal(task_goal)
    observed_roles = {classify_file_role(path) for path in target_files}
    return [
        role
        for role in analysis["required_roles"]
        if role not in observed_roles
    ]


def build_target_file_reasons(
    task_goal: str,
    target_files: list[str],
) -> dict[str, str]:
    analysis = analyze_task_goal(task_goal)
    desired_roles = list(analysis["desired_roles"])
    explicit_paths = {
        str(path).lower()
        for path in analysis["explicit_file_candidates"]
    }
    reasons: dict[str, str] = {}

    for path in target_files:
        normalized_path = path.replace("\\", "/").lower()
        role = classify_file_role(path)
        if normalized_path in explicit_paths:
            reasons[path] = "Explicitly referenced in the task goal."
        elif role in desired_roles:
            reasons[path] = f"Matches the task's preferred file role: {role}."
        else:
            reasons[path] = "Selected from repository context as a likely relevant file."

    return reasons


def infer_patch_operations(task_goal: str) -> list[PatchOperation]:
    operations: list[PatchOperation] = []
    clauses = [clause.strip() for clause in re.split(r"[;\n]+", task_goal) if clause.strip()]

    for clause in clauses:
        for pattern in (_REPLACE_PATTERN, _CHANGE_PATTERN, _RENAME_PATTERN):
            match = pattern.match(clause)
            if match:
                operations.append(
                    {
                        "op": "replace_text",
                        "path": _strip_optional_quotes(match.group("path")),
                        "old": match.group("old"),
                        "new": match.group("new"),
                    }
                )
                break
        else:
            match = None
        if match:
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

        match = _ADD_PATTERN.match(clause)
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
            continue

        match = _REMOVE_PATTERN.match(clause)
        if match:
            operations.append(
                {
                    "op": "replace_text",
                    "path": _strip_optional_quotes(match.group("path")),
                    "old": match.group("text"),
                    "new": "",
                }
            )

    return operations


def summarize_patch_operations(operations: list[PatchOperation]) -> list[str]:
    summaries: list[str] = []
    for operation in operations:
        op = str(operation["op"])
        path = str(operation["path"])
        if op == "replace_text":
            if str(operation.get("new", "")) == "":
                summaries.append(f"Remove text from {path}")
            else:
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
    analysis = analyze_task_goal(task_goal)
    primary_intent = str(analysis["primary_intent"])
    summaries: list[str] = []

    for path in target_files:
        role = classify_file_role(path)
        if primary_intent == "tests" and role == "test":
            summaries.append(f"Review and update test coverage in {path} for: {goal}")
        elif primary_intent == "docs" and role == "docs":
            summaries.append(f"Inspect and update documentation in {path} for: {goal}")
        elif primary_intent == "config" and role == "config":
            summaries.append(f"Adjust configuration in {path} to satisfy: {goal}")
        elif primary_intent == "refactor" and role == "source":
            summaries.append(f"Refine implementation in {path} to support: {goal}")
        elif primary_intent == "bugfix" and role == "source":
            summaries.append(f"Inspect and patch implementation in {path} to resolve: {goal}")
        else:
            summaries.append(f"Inspect and update {path} to satisfy: {goal}")

    return summaries

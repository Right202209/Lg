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
_EDIT_TASK_HINTS = {
    "add",
    "change",
    "clean up",
    "cleanup",
    "create",
    "delete",
    "fix",
    "implement",
    "insert",
    "introduce",
    "modify",
    "patch",
    "prepend",
    "refactor",
    "remove",
    "rename",
    "replace",
    "rewrite",
    "support",
    "update",
    "write",
}
_ANALYZE_TASK_HINTS = {
    "analyse",
    "analyze",
    "describe",
    "explain",
    "explore",
    "how does",
    "inspect",
    "overview",
    "read",
    "review",
    "show",
    "structure",
    "summarise",
    "summarize",
    "understand",
    "walk through",
    "walkthrough",
    "what does",
}
_CONVERSATIONAL_INPUTS = {
    "good afternoon",
    "good evening",
    "good morning",
    "hello",
    "hey",
    "hi",
    "how are you",
    "sup",
    "thanks",
    "thank you",
    "yo",
}

_OPERATION_REGEX_FLAGS = re.IGNORECASE | re.VERBOSE | re.DOTALL
_QUOTED_PATH = r"(?:\".*?\"|'.*?'|\S+)"
_REPLACE_PATTERN = re.compile(
    rf"""^replace\s+(?P<old_quote>["'])(?P<old>.*?)(?P=old_quote)\s+with\s+
    (?P<new_quote>["'])(?P<new>.*?)(?P=new_quote)\s+in\s+(?P<path>{_QUOTED_PATH})$""",
    _OPERATION_REGEX_FLAGS,
)
_CHANGE_PATTERN = re.compile(
    rf"""^change\s+(?P<old_quote>["'])(?P<old>.*?)(?P=old_quote)\s+to\s+
    (?P<new_quote>["'])(?P<new>.*?)(?P=new_quote)\s+in\s+(?P<path>{_QUOTED_PATH})$""",
    _OPERATION_REGEX_FLAGS,
)
_RENAME_PATTERN = re.compile(
    rf"""^rename\s+(?P<old_quote>["'])(?P<old>.*?)(?P=old_quote)\s+to\s+
    (?P<new_quote>["'])(?P<new>.*?)(?P=new_quote)\s+in\s+(?P<path>{_QUOTED_PATH})$""",
    _OPERATION_REGEX_FLAGS,
)
_APPEND_PATTERN = re.compile(
    rf"""^append\s+(?P<text_quote>["'])(?P<text>.*?)(?P=text_quote)\s+to\s+(?P<path>{_QUOTED_PATH})$""",
    _OPERATION_REGEX_FLAGS,
)
_ADD_PATTERN = re.compile(
    rf"""^add\s+(?P<text_quote>["'])(?P<text>.*?)(?P=text_quote)\s+to\s+(?P<path>{_QUOTED_PATH})$""",
    _OPERATION_REGEX_FLAGS,
)
_PREPEND_PATTERN = re.compile(
    rf"""^prepend\s+(?P<text_quote>["'])(?P<text>.*?)(?P=text_quote)\s+to\s+(?P<path>{_QUOTED_PATH})$""",
    _OPERATION_REGEX_FLAGS,
)
_WRITE_PATTERN = re.compile(
    rf"""^(?:write|create)\s+(?P<content_quote>["'])(?P<content>.*?)(?P=content_quote)\s+to\s+(?P<path>{_QUOTED_PATH})$""",
    _OPERATION_REGEX_FLAGS,
)
_INSERT_AFTER_PATTERN = re.compile(
    rf"""^insert\s+(?P<text_quote>["'])(?P<text>.*?)(?P=text_quote)\s+after\s+
    (?P<needle_quote>["'])(?P<needle>.*?)(?P=needle_quote)\s+in\s+(?P<path>{_QUOTED_PATH})$""",
    _OPERATION_REGEX_FLAGS,
)
_INSERT_BEFORE_PATTERN = re.compile(
    rf"""^insert\s+(?P<text_quote>["'])(?P<text>.*?)(?P=text_quote)\s+before\s+
    (?P<needle_quote>["'])(?P<needle>.*?)(?P=needle_quote)\s+in\s+(?P<path>{_QUOTED_PATH})$""",
    _OPERATION_REGEX_FLAGS,
)
_REMOVE_PATTERN = re.compile(
    rf"""^(?:remove|delete)\s+(?P<text_quote>["'])(?P<text>.*?)(?P=text_quote)\s+from\s+(?P<path>{_QUOTED_PATH})$""",
    _OPERATION_REGEX_FLAGS,
)


def _strip_optional_quotes(raw: str) -> str:
    value = raw.strip().rstrip(".,")
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"', "`"}:
        return value[1:-1]
    return value


def _extract_keywords(task_goal: str) -> list[str]:
    words = _TOKEN_PATTERN.findall(task_goal.lower())
    return [word for word in words if len(word) >= 3]


def _normalize_task_goal(task_goal: str) -> str:
    lowered = re.sub(r"\s+", " ", task_goal.strip().lower())
    return lowered.strip(" \t\r\n.!?,")


def _contains_hint(task_goal: str, hints: set[str]) -> bool:
    normalized_goal = _normalize_task_goal(task_goal)
    for hint in hints:
        if " " in hint:
            if hint in normalized_goal:
                return True
            continue
        if re.search(rf"\b{re.escape(hint)}\b", normalized_goal):
            return True
    return False


def infer_task_actionability(
    task_goal: str,
    *,
    intents: list[str] | None = None,
    explicit_file_candidates: list[str] | None = None,
    has_patch_operations: bool | None = None,
) -> dict[str, str | bool]:
    normalized_goal = _normalize_task_goal(task_goal)
    intents = intents or ["general"]
    explicit_file_candidates = explicit_file_candidates or infer_task_file_candidates(task_goal)
    has_patch_operations = (
        bool(infer_patch_operations(task_goal))
        if has_patch_operations is None
        else has_patch_operations
    )

    if normalized_goal in _CONVERSATIONAL_INPUTS:
        return {
            "is_actionable": False,
            "suggested_mode": "clarify",
            "reason": "Need a concrete repository task instead of a greeting or conversational input.",
        }

    has_non_general_intent = any(intent != "general" for intent in intents)
    has_edit_request = (
        has_patch_operations
        or has_non_general_intent
        or _contains_hint(normalized_goal, _EDIT_TASK_HINTS)
    )
    has_analyze_request = _contains_hint(normalized_goal, _ANALYZE_TASK_HINTS)

    if has_edit_request:
        return {
            "is_actionable": True,
            "suggested_mode": "edit",
            "reason": "",
        }
    if has_analyze_request:
        return {
            "is_actionable": True,
            "suggested_mode": "analyze",
            "reason": "Task asks for repository analysis rather than a concrete edit.",
        }

    if explicit_file_candidates:
        return {
            "is_actionable": False,
            "suggested_mode": "clarify",
            "reason": "Need a concrete action for the referenced files, not just file names.",
        }

    return {
        "is_actionable": False,
        "suggested_mode": "clarify",
        "reason": (
            "Need a concrete repository task such as a code change, docs update, test update, "
            "or repository analysis request."
        ),
    }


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

    explicit_file_candidates = infer_task_file_candidates(task_goal)
    actionability = infer_task_actionability(
        task_goal,
        intents=intents,
        explicit_file_candidates=explicit_file_candidates,
    )

    return {
        "task_goal": task_goal.strip(),
        "keywords": keywords,
        "intents": intents,
        "primary_intent": primary_intent,
        "desired_roles": desired_roles,
        "required_roles": required_roles,
        "verification_preset_hint": verification_preset_hint,
        "explicit_file_candidates": explicit_file_candidates,
        "is_actionable": bool(actionability["is_actionable"]),
        "suggested_mode": str(actionability["suggested_mode"]),
        "actionability_reason": str(actionability["reason"]),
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


def _split_task_clauses(task_goal: str) -> list[str]:
    clauses: list[str] = []
    current: list[str] = []
    quote_char: str | None = None
    escape_next = False

    for char in task_goal:
        if escape_next:
            current.append(char)
            escape_next = False
            continue
        if char == "\\":
            current.append(char)
            escape_next = True
            continue
        if quote_char is not None:
            current.append(char)
            if char == quote_char:
                quote_char = None
            continue
        if char in {"'", '"'}:
            quote_char = char
            current.append(char)
            continue
        if char in {";", "\n"}:
            clause = "".join(current).strip()
            if clause:
                clauses.append(clause)
            current = []
            continue
        current.append(char)

    clause = "".join(current).strip()
    if clause:
        clauses.append(clause)
    return clauses


def infer_patch_operations(task_goal: str) -> list[PatchOperation]:
    operations: list[PatchOperation] = []
    clauses = _split_task_clauses(task_goal)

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

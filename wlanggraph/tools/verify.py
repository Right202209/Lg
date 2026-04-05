from __future__ import annotations

import shlex
import subprocess
from time import perf_counter

DEFAULT_VERIFY_COMMANDS = [
    "pytest",
    "ruff check .",
    "mypy wlanggraph",
]
VERIFY_PRESETS = {
    "default": tuple(DEFAULT_VERIFY_COMMANDS),
    "fast": ("ruff check .", "mypy wlanggraph"),
    "none": (),
}
UNSAFE_CONTROL_TOKENS = ("&&", "||", "|", ";", ">", "<", "&")


def normalize_verification_command(command: str) -> str:
    return " ".join(command.strip().split())


def classify_verification_command(command: str) -> str:
    normalized = normalize_verification_command(command).lower()
    if normalized == "pytest" or normalized.startswith("pytest ") or normalized.startswith("python -m pytest"):
        return "test"
    if normalized == "ruff check ." or normalized.startswith("ruff check ") or normalized.startswith("python -m ruff check"):
        return "lint"
    if normalized == "mypy" or normalized.startswith("mypy ") or normalized.startswith("python -m mypy"):
        return "typecheck"
    return "custom"


def resolve_verification_commands(
    verify_commands: list[str] | tuple[str, ...] | None,
    *,
    preset: str = "default",
) -> tuple[str, ...]:
    if verify_commands:
        return tuple(
            normalized
            for command in verify_commands
            if (normalized := normalize_verification_command(command))
        )

    try:
        preset_commands = VERIFY_PRESETS[preset]
    except KeyError as exc:
        raise ValueError(f"Unknown verify preset: {preset}") from exc
    return tuple(preset_commands)


def _find_unquoted_control_tokens(command: str) -> list[str]:
    found_tokens: list[str] = []
    in_single_quote = False
    in_double_quote = False
    index = 0

    while index < len(command):
        char = command[index]

        if char == "\\" and in_double_quote and index + 1 < len(command):
            index += 2
            continue
        if char == "'" and not in_double_quote:
            in_single_quote = not in_single_quote
            index += 1
            continue
        if char == '"' and not in_single_quote:
            in_double_quote = not in_double_quote
            index += 1
            continue
        if not in_single_quote and not in_double_quote:
            matched_token = next(
                (
                    token
                    for token in UNSAFE_CONTROL_TOKENS
                    if command.startswith(token, index)
                ),
                None,
            )
            if matched_token is not None:
                if matched_token not in found_tokens:
                    found_tokens.append(matched_token)
                index += len(matched_token)
                continue

        index += 1

    return found_tokens


def _parse_verification_command(command: str) -> dict[str, object]:
    normalized_command = normalize_verification_command(command)
    blocked_tokens = _find_unquoted_control_tokens(normalized_command)
    parse_error: str | None = None
    argv: list[str] = []

    if not blocked_tokens:
        try:
            argv = shlex.split(normalized_command, posix=True)
        except ValueError as exc:
            parse_error = (
                "Verification command could not be parsed without shell semantics: "
                f"{exc}"
            )

    if not blocked_tokens and not argv and parse_error is None:
        parse_error = "Verification command is empty."

    return {
        "argv": argv,
        "blocked_tokens": blocked_tokens,
        "parse_error": parse_error,
    }


def inspect_verification_command(
    command: str,
    *,
    source: str,
) -> dict[str, object]:
    normalized_command = normalize_verification_command(command)
    command_kind = classify_verification_command(normalized_command)
    parse_result = _parse_verification_command(normalized_command)
    blocked_tokens = list(parse_result["blocked_tokens"])
    parse_error = parse_result["parse_error"]
    argv = [str(part) for part in parse_result["argv"]]
    issues: list[str] = []
    if blocked_tokens:
        issues.append(
            f"Verification commands may not contain shell control operators: {', '.join(blocked_tokens)}"
        )
    if parse_error:
        issues.append(str(parse_error))
    if command_kind == "custom":
        issues.append("Custom verification command requires explicit review.")

    return {
        "command": command,
        "normalized_command": normalized_command,
        "argv": argv,
        "executable": argv[0] if argv else "",
        "uses_shell": False,
        "parse_error": parse_error,
        "kind": command_kind,
        "source": source,
        "risk_level": (
            "high"
            if blocked_tokens or parse_error
            else "medium"
            if command_kind == "custom"
            else "low"
        ),
        "is_safe": not blocked_tokens and parse_error is None,
        "blocked_tokens": blocked_tokens,
        "issues": issues,
    }


def build_verification_policy(
    commands: list[str] | tuple[str, ...],
    *,
    preset: str = "default",
    profile: str = "preset",
) -> dict[str, object]:
    source = f"preset:{preset}" if profile == "preset" else "custom_override"
    command_entries = [
        inspect_verification_command(command, source=source)
        for command in commands
    ]
    issues: list[str] = []
    for entry in command_entries:
        for issue in entry["issues"]:
            if issue not in issues:
                issues.append(str(issue))

    return {
        "preset": preset,
        "profile": profile,
        "execution_mode": "direct_subprocess",
        "command_count": len(command_entries),
        "commands": command_entries,
        "requires_shell_approval": bool(command_entries),
        "has_custom_commands": any(entry["kind"] == "custom" for entry in command_entries),
        "has_unsafe_commands": any(not entry["is_safe"] for entry in command_entries),
        "issues": issues,
    }


def run_verification_commands(
    workspace_root: str,
    commands: list[str],
) -> list[dict[str, str | int]]:
    results: list[dict[str, str | int]] = []
    for command in commands:
        command_entry = inspect_verification_command(command, source="runtime")
        normalized_command = str(command_entry["normalized_command"])
        command_kind = str(command_entry["kind"])
        argv = [str(part) for part in command_entry["argv"]]
        started_at = perf_counter()
        if not command_entry["is_safe"]:
            results.append(
                {
                    "command": command,
                    "normalized_command": normalized_command,
                    "kind": command_kind,
                    "status": "blocked",
                    "returncode": -1,
                    "stdout": "",
                    "stderr": str(command_entry["parse_error"] or ""),
                    "duration_ms": int((perf_counter() - started_at) * 1000),
                }
            )
            continue
        try:
            completed = subprocess.run(
                argv,
                cwd=workspace_root,
                capture_output=True,
                text=True,
                shell=False,
            )
        except OSError as exc:
            results.append(
                {
                    "command": command,
                    "normalized_command": normalized_command,
                    "kind": command_kind,
                    "status": "error",
                    "returncode": -1,
                    "stdout": "",
                    "stderr": str(exc),
                    "duration_ms": int((perf_counter() - started_at) * 1000),
                }
            )
            continue

        results.append(
            {
                "command": command,
                "normalized_command": normalized_command,
                "kind": command_kind,
                "status": "passed" if completed.returncode == 0 else "failed",
                "returncode": completed.returncode,
                "stdout": completed.stdout.strip(),
                "stderr": completed.stderr.strip(),
                "duration_ms": int((perf_counter() - started_at) * 1000),
            }
        )
    return results

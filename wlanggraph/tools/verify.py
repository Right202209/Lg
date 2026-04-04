from __future__ import annotations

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
UNSAFE_CONTROL_TOKENS = ("&&", "||", "|", ";")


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


def inspect_verification_command(
    command: str,
    *,
    source: str,
) -> dict[str, object]:
    normalized_command = normalize_verification_command(command)
    command_kind = classify_verification_command(normalized_command)
    blocked_tokens = [token for token in UNSAFE_CONTROL_TOKENS if token in normalized_command]
    issues: list[str] = []
    if blocked_tokens:
        issues.append(
            f"Verification commands may not contain shell control operators: {', '.join(blocked_tokens)}"
        )
    if command_kind == "custom":
        issues.append("Custom verification command requires explicit review.")

    return {
        "command": command,
        "normalized_command": normalized_command,
        "kind": command_kind,
        "source": source,
        "risk_level": "medium" if command_kind == "custom" else "low",
        "is_safe": not blocked_tokens,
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
        normalized_command = normalize_verification_command(command)
        command_kind = classify_verification_command(command)
        started_at = perf_counter()
        try:
            completed = subprocess.run(
                command,
                cwd=workspace_root,
                capture_output=True,
                text=True,
                shell=True,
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

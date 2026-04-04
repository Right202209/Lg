from __future__ import annotations

import subprocess
from time import perf_counter

DEFAULT_VERIFY_COMMANDS = [
    "pytest",
    "ruff check .",
    "mypy wlanggraph",
]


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

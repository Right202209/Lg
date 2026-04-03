from __future__ import annotations

import uuid
from typing import Any


def read_cli_input(prompt: str = "> ") -> str | None:
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return None


def handle_cli_command(
    user_input: str,
    config: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    if not user_input:
        return "continue", config

    if user_input == "/exit":
        return "exit", config

    if user_input == "/clear":
        thread_id = str(uuid.uuid4())
        new_config = {"configurable": {"thread_id": thread_id}}
        print(f"Conversation cleared. New thread_id={thread_id}\n")
        return "continue", new_config

    return "message", config



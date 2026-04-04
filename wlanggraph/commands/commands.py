from __future__ import annotations

import uuid
from typing import Any


def read_cli_input(prompt: str = "> ") -> str | None:
    # 统一处理 Ctrl+C / Ctrl+D，让 CLI 主循环可以平稳退出。
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return None


def handle_cli_command(
    user_input: str,
    config: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    # 返回值里的 action 由上层 CLI 主循环消费，用来决定是退出、忽略还是继续发给图。
    if not user_input:
        return "continue", config

    if user_input == "/exit":
        return "exit", config

    if user_input == "/clear":
        # 切换新的 thread_id，等价于让 LangGraph 从一个全新的对话线程开始执行。
        thread_id = str(uuid.uuid4())
        new_config = {"configurable": {"thread_id": thread_id}}
        print(f"Conversation cleared. New thread_id={thread_id}\n")
        return "continue", new_config

    return "message", config



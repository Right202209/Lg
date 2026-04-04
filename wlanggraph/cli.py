"""Interactive CLI for the LangGraph agent."""

from __future__ import annotations

import argparse
import json
import uuid
from typing import Any
from typing import Sequence

from langchain.messages import HumanMessage
from langgraph.types import Command

try:
    from .commands.commands import handle_cli_command, read_cli_input
    from .persistence import create_checkpointer
except ImportError:
    from commands.commands import handle_cli_command, read_cli_input
    from persistence import create_checkpointer


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Interactive CLI for the LangGraph agent.")
    parser.add_argument(
        "--thread-id",
        help="Reuse an existing thread ID to resume a persisted conversation.",
    )
    parser.add_argument(
        "--checkpointer",
        choices=("memory", "postgres"),
        help="Checkpoint backend. Defaults to WLANGGRAPH_CHECKPOINTER or postgres when WLANGGRAPH_POSTGRES_DSN is set.",
    )
    parser.add_argument(
        "--checkpoint-dsn",
        help="PostgreSQL DSN when using the postgres checkpointer.",
    )
    return parser.parse_args(argv)


def _format_interrupt_payload(payload: Any) -> str:
    if isinstance(payload, (dict, list)):
        return json.dumps(payload, ensure_ascii=False, indent=2)
    return str(payload)


def _prompt_resume_value(interrupt_value: Any) -> Any:
    print("Graph interrupted. Review the payload below:")
    print(_format_interrupt_payload(interrupt_value))

    if isinstance(interrupt_value, dict) and interrupt_value.get("kind") == "tool_approval":
        print("Approve with 'y', cancel with 'n', or paste a JSON object to edit arguments.")
        while True:
            raw_value = read_cli_input("(y/n/json)> ")
            if raw_value is None:
                return {"action": "cancel"}

            lowered = raw_value.lower()
            if lowered in {"y", "yes"}:
                return {"action": "approve"}
            if lowered in {"n", "no"}:
                return {"action": "cancel"}

            try:
                resume_value = json.loads(raw_value)
            except json.JSONDecodeError:
                print("Invalid input. Enter 'y', 'n', or a JSON object.")
                continue

            if not isinstance(resume_value, dict):
                print("JSON resume payload must be an object.")
                continue

            resume_value.setdefault("action", "approve")
            return resume_value

    raw_value = read_cli_input("(resume)> ")
    return "" if raw_value is None else raw_value


def _stream_turn(agent: Any, initial_input: Any, config: dict[str, Any]) -> None:
    current_input = initial_input

    while True:
        interrupted = False
        for chunk in agent.stream(
            current_input,
            config=config,
            stream_mode=["updates"],
            version="v2",
        ):
            if chunk["type"] != "updates":
                continue

            data = chunk["data"]
            if "__interrupt__" in data:
                interrupt_value = data["__interrupt__"][0].value
                # 根据 LangGraph 的 interrupt 机制，恢复时必须复用同一个 thread_id。
                # Command(resume=...) 的值会回到节点/工具中的 interrupt() 调用处。
                current_input = Command(resume=_prompt_resume_value(interrupt_value))
                interrupted = True
                break

            for node_delta in data.values():
                if "messages" in node_delta:
                    for message in node_delta["messages"]:
                        message.pretty_print()

        if not interrupted:
            return


def main(argv: Sequence[str] | None = None) -> None:
    args = parse_args(argv)
    checkpointer = create_checkpointer(
        kind=args.checkpointer,
        dsn=args.checkpoint_dsn,
    )

    try:
        from .agent import build_agent
    except ImportError:
        from agent import build_agent

    agent = build_agent(checkpointer=checkpointer)
    thread_id = args.thread_id or str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}

    print(f"LangGraph Agent CLI (thread_id={thread_id})")
    print("Commands: /exit to quit, /clear to start a new thread")
    print()

    while True:
        user_input = read_cli_input()
        if user_input is None:
            break
        action, config = handle_cli_command(user_input, config)

        if action == "exit":
            break
        if action == "continue":
            continue

        messages = [HumanMessage(content=user_input)]

        _stream_turn(agent, {"messages": messages}, config=config)


if __name__ == "__main__":
    main()

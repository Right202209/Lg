"""Interactive CLI for the LangGraph agent."""

from __future__ import annotations

import argparse
import uuid
from typing import Sequence

from langchain.messages import HumanMessage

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

        for chunk in agent.stream({"messages": messages}, config=config):
            for node_name, node_delta in chunk.items():
                if "messages" in node_delta:
                    for message in node_delta["messages"]:
                        message.pretty_print()


if __name__ == "__main__":
    main()

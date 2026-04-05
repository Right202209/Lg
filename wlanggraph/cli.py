"""CLI entrypoint for the LangGraph coding workflow."""

from __future__ import annotations

import argparse
import json
import uuid
from typing import Any, Sequence

from langgraph.types import Command

try:
    from .agent import build_agent
    from .config import build_run_config
    from .observability import (
        compare_trace_summaries,
        format_trace_comparison,
        format_trace_replay,
        load_trace_payload,
        summarize_trace_payload,
        write_trace_file,
    )
    from .persistence import create_checkpointer
    from .state import build_initial_state
except ImportError:
    from wlanggraph.agent import build_agent
    from wlanggraph.config import build_run_config
    from wlanggraph.observability import (
        compare_trace_summaries,
        format_trace_comparison,
        format_trace_replay,
        load_trace_payload,
        summarize_trace_payload,
        write_trace_file,
    )
    from wlanggraph.persistence import create_checkpointer
    from wlanggraph.state import build_initial_state


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the LangGraph coding workflow.")
    parser.add_argument("task", nargs="?", help="Task goal for the workflow.")
    parser.add_argument(
        "--workspace-root",
        default=".",
        help="Workspace root used as the sandbox boundary.",
    )
    parser.add_argument(
        "--mode",
        choices=("analyze", "plan", "edit"),
        default="edit",
        help="Workflow mode.",
    )
    parser.add_argument(
        "--dry-run",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Generate plans and proposed edits without writing files or running shell commands.",
    )
    parser.add_argument(
        "--allow-writes",
        action="store_true",
        help="Allow non-dry-run file writes after policy approval.",
    )
    parser.add_argument(
        "--allow-shell",
        action="store_true",
        help="Allow non-dry-run verification commands after policy approval.",
    )
    parser.add_argument(
        "--verify-command",
        action="append",
        default=[],
        help="Override verification commands. Repeat to add multiple commands.",
    )
    parser.add_argument(
        "--verify-preset",
        choices=("default", "fast", "none"),
        default="default",
        help="Verification preset to use when --verify-command is not provided.",
    )
    parser.add_argument(
        "--trace-path",
        help="Optional JSON trace output path.",
    )
    parser.add_argument(
        "--max-files-changed",
        type=int,
        default=5,
        help="Maximum number of files a non-dry-run patch plan may modify.",
    )
    parser.add_argument(
        "--max-patch-operations",
        type=int,
        default=20,
        help="Maximum number of patch operations allowed in a non-dry-run plan.",
    )
    parser.add_argument(
        "--max-file-write-bytes",
        type=int,
        default=200_000,
        help="Maximum estimated bytes a non-dry-run plan may write to any single file.",
    )
    parser.add_argument(
        "--replay-trace",
        help="Replay a previously saved trace JSON instead of running a new workflow.",
    )
    parser.add_argument(
        "--compare-traces",
        nargs=2,
        metavar=("LEFT_TRACE", "RIGHT_TRACE"),
        help="Compare two previously saved trace JSON files.",
    )
    parser.add_argument(
        "--thread-id",
        help="Reuse an existing thread ID to resume a persisted workflow.",
    )
    parser.add_argument(
        "--checkpointer",
        choices=("memory", "postgres"),
        help="Checkpoint backend. Defaults to env-based resolution.",
    )
    parser.add_argument(
        "--checkpoint-dsn",
        help="PostgreSQL DSN when using the postgres checkpointer.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print the final workflow state as JSON.",
    )
    return parser.parse_args(argv)


def _format_interrupt_payload(payload: Any) -> str:
    if isinstance(payload, (dict, list)):
        return json.dumps(payload, ensure_ascii=False, indent=2)
    return str(payload)


def _prompt_resume_value(interrupt_value: Any) -> Any:
    print("Workflow interrupted. Review the payload below:")
    print(_format_interrupt_payload(interrupt_value))
    print("Approve with 'y', cancel with 'n', or paste a JSON object to override fields.")

    while True:
        try:
            raw_value = input("(y/n/json)> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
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


def _invoke_with_interrupts(agent: Any, initial_input: Any, config: dict[str, Any]) -> dict[str, Any]:
    current_input = initial_input
    while True:
        result = agent.invoke(current_input, config=config)
        if "__interrupt__" not in result:
            return result
        interrupt_value = result["__interrupt__"][0].value
        current_input = Command(resume=_prompt_resume_value(interrupt_value))


def _print_human_result(result: dict[str, Any]) -> None:
    print()
    print("Summary")
    print(result.get("final_summary", "(no summary)"))

    plan = result.get("plan")
    if plan:
        print()
        print("Plan")
        print(json.dumps(plan, ensure_ascii=False, indent=2))

    if result.get("trace_events"):
        print()
        print(f"Trace events: {len(result['trace_events'])}")


def main(argv: Sequence[str] | None = None) -> None:
    args = parse_args(argv)
    if args.compare_traces:
        left_path, right_path = args.compare_traces
        comparison = compare_trace_summaries(
            summarize_trace_payload(load_trace_payload(left_path)),
            summarize_trace_payload(load_trace_payload(right_path)),
        )
        if args.json:
            print(json.dumps(comparison, ensure_ascii=False, indent=2, default=str))
            return
        print(format_trace_comparison(comparison))
        return
    if args.replay_trace:
        replay_summary = summarize_trace_payload(load_trace_payload(args.replay_trace))
        if args.json:
            print(json.dumps(replay_summary, ensure_ascii=False, indent=2, default=str))
            return
        print(format_trace_replay(replay_summary))
        return

    task = args.task
    if not task:
        try:
            task = input("task> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return

    run_config = build_run_config(
        task,
        workspace_root=args.workspace_root,
        mode=args.mode,
        dry_run=args.dry_run,
        allow_writes=args.allow_writes,
        allow_shell=args.allow_shell,
        trace_path=args.trace_path,
        verify_preset=args.verify_preset,
        verify_commands=args.verify_command,
        max_files_changed=args.max_files_changed,
        max_patch_operations=args.max_patch_operations,
        max_file_write_bytes=args.max_file_write_bytes,
    )
    checkpointer = create_checkpointer(
        kind=args.checkpointer,
        dsn=args.checkpoint_dsn,
    )
    agent = build_agent(checkpointer=checkpointer)
    thread_id = args.thread_id or str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}
    initial_state = build_initial_state(run_config, thread_id=thread_id)
    result = _invoke_with_interrupts(agent, initial_state, config)

    if run_config.trace_path:
        write_trace_file(
            run_config.trace_path,
            {
                "thread_id": thread_id,
                "result": result,
                "trace_events": result.get("trace_events", []),
            },
        )

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
        return

    print(f"LangGraph Coding Workflow (thread_id={thread_id})")
    _print_human_result(result)


if __name__ == "__main__":
    main()

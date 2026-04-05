from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any


def load_trace_payload(trace_path: str) -> dict[str, Any]:
    return json.loads(Path(trace_path).read_text(encoding="utf-8"))


def _count_values(values: list[str]) -> dict[str, int]:
    return dict(Counter(values))


def summarize_trace_payload(payload: dict[str, Any]) -> dict[str, Any]:
    result = dict(payload.get("result", {}))
    trace_events = list(payload.get("trace_events") or result.get("trace_events") or [])
    node_sequence = [str(event.get("node", "unknown")) for event in trace_events]
    stop_event = trace_events[-1] if trace_events else {}
    verification_results = list(result.get("verification_results", []))

    approval_events = [
        {
            "node": str(event.get("node", "unknown")),
            "status": str(event.get("status", "unknown")),
            "message": str(event.get("message", "")),
            "requested_flags": dict(event.get("details", {}).get("requested_flags", {})),
        }
        for event in trace_events
        if (
            str(event.get("node", "")) == "approval_gate"
            or str(event.get("status", "")) == "awaiting_approval"
        )
    ]

    verification_by_status = _count_values(
        [str(item.get("status", "unknown")) for item in verification_results]
    )
    verification_by_kind = _count_values(
        [str(item.get("kind", "custom")) for item in verification_results]
    )

    return {
        "thread_id": payload.get("thread_id"),
        "run_id": result.get("run_id"),
        "mode": result.get("mode"),
        "task_goal": result.get("task_goal"),
        "final_status": result.get("status"),
        "plan_status": result.get("plan_status"),
        "stop_node": stop_event.get("node"),
        "stop_status": stop_event.get("status") or result.get("status"),
        "event_count": len(trace_events),
        "node_sequence": node_sequence,
        "node_counts": _count_values(node_sequence),
        "approval_events": approval_events,
        "verification_summary": {
            "total": len(verification_results),
            "by_status": verification_by_status,
            "by_kind": verification_by_kind,
        },
        "diagnosis": dict(result.get("last_diagnosis") or {}),
        "final_summary": result.get("final_summary", ""),
    }


def _diff_counter_maps(left: dict[str, int], right: dict[str, int]) -> dict[str, int]:
    keys = set(left) | set(right)
    return {
        key: int(right.get(key, 0)) - int(left.get(key, 0))
        for key in sorted(keys)
        if int(right.get(key, 0)) - int(left.get(key, 0)) != 0
    }


def compare_trace_summaries(
    left: dict[str, Any],
    right: dict[str, Any],
) -> dict[str, Any]:
    left_verification = dict(left.get("verification_summary", {}))
    right_verification = dict(right.get("verification_summary", {}))
    left_diagnosis = dict(left.get("diagnosis", {}))
    right_diagnosis = dict(right.get("diagnosis", {}))

    changed_fields = [
        field
        for field in (
            "thread_id",
            "run_id",
            "mode",
            "task_goal",
            "final_status",
            "plan_status",
            "stop_node",
            "stop_status",
        )
        if left.get(field) != right.get(field)
    ]
    if list(left.get("node_sequence", [])) != list(right.get("node_sequence", [])):
        changed_fields.append("node_sequence")
    if left_diagnosis.get("kind") != right_diagnosis.get("kind"):
        changed_fields.append("diagnosis")

    return {
        "left": left,
        "right": right,
        "changed_fields": changed_fields,
        "same_thread": left.get("thread_id") == right.get("thread_id"),
        "same_task_goal": left.get("task_goal") == right.get("task_goal"),
        "same_node_sequence": list(left.get("node_sequence", [])) == list(right.get("node_sequence", [])),
        "event_count_delta": int(right.get("event_count", 0)) - int(left.get("event_count", 0)),
        "approval_count_delta": len(right.get("approval_events", [])) - len(left.get("approval_events", [])),
        "node_count_delta": _diff_counter_maps(
            dict(left.get("node_counts", {})),
            dict(right.get("node_counts", {})),
        ),
        "verification_total_delta": int(right_verification.get("total", 0)) - int(left_verification.get("total", 0)),
        "verification_status_delta": _diff_counter_maps(
            dict(left_verification.get("by_status", {})),
            dict(right_verification.get("by_status", {})),
        ),
        "verification_kind_delta": _diff_counter_maps(
            dict(left_verification.get("by_kind", {})),
            dict(right_verification.get("by_kind", {})),
        ),
        "diagnosis_changed": left_diagnosis.get("kind") != right_diagnosis.get("kind"),
    }


def format_trace_replay(summary: dict[str, Any]) -> str:
    node_sequence = " -> ".join(summary.get("node_sequence", [])) or "(none)"
    approval_events = list(summary.get("approval_events", []))
    approval_summary = (
        " | ".join(
            (
                f"{event['status']}"
                + (
                    f"[{', '.join(flag for flag, enabled in event['requested_flags'].items() if enabled)}]"
                    if event["requested_flags"]
                    else ""
                )
            )
            for event in approval_events
        )
        or "(none)"
    )
    verification_summary = dict(summary.get("verification_summary", {}))
    by_status = verification_summary.get("by_status", {})
    by_kind = verification_summary.get("by_kind", {})
    diagnosis = dict(summary.get("diagnosis", {}))

    return (
        "Trace Replay\n"
        f"Thread ID: {summary.get('thread_id') or '(none)'}\n"
        f"Run ID: {summary.get('run_id') or '(none)'}\n"
        f"Mode: {summary.get('mode') or '(unknown)'}\n"
        f"Task: {summary.get('task_goal') or '(none)'}\n"
        f"Final status: {summary.get('final_status') or '(unknown)'}\n"
        f"Stop point: {summary.get('stop_node') or '(none)'} ({summary.get('stop_status') or '(unknown)'})\n"
        f"Events: {summary.get('event_count', 0)}\n"
        f"Node sequence: {node_sequence}\n"
        f"Approvals: {approval_summary}\n"
        f"Verification: total={verification_summary.get('total', 0)}; "
        f"by_status={json.dumps(by_status, ensure_ascii=False, sort_keys=True)}; "
        f"by_kind={json.dumps(by_kind, ensure_ascii=False, sort_keys=True)}\n"
        f"Diagnosis: {diagnosis.get('kind', '(none)')}\n"
        "Final summary:\n"
        f"{summary.get('final_summary') or '(none)'}"
    )


def format_trace_comparison(comparison: dict[str, Any]) -> str:
    left = dict(comparison.get("left", {}))
    right = dict(comparison.get("right", {}))

    return (
        "Trace Comparison\n"
        f"Left run: {left.get('run_id') or '(none)'} [{left.get('final_status') or '(unknown)'}]\n"
        f"Right run: {right.get('run_id') or '(none)'} [{right.get('final_status') or '(unknown)'}]\n"
        f"Same thread: {comparison.get('same_thread')}\n"
        f"Same task: {comparison.get('same_task_goal')}\n"
        f"Changed fields: {', '.join(comparison.get('changed_fields', [])) or '(none)'}\n"
        f"Stop point: {left.get('stop_node') or '(none)'} -> {right.get('stop_node') or '(none)'}\n"
        f"Event delta: {comparison.get('event_count_delta', 0)}\n"
        f"Approval delta: {comparison.get('approval_count_delta', 0)}\n"
        f"Same node sequence: {comparison.get('same_node_sequence')}\n"
        "Node count delta: "
        f"{json.dumps(comparison.get('node_count_delta', {}), ensure_ascii=False, sort_keys=True)}\n"
        "Verification delta: "
        f"total={comparison.get('verification_total_delta', 0)}; "
        f"by_status={json.dumps(comparison.get('verification_status_delta', {}), ensure_ascii=False, sort_keys=True)}; "
        f"by_kind={json.dumps(comparison.get('verification_kind_delta', {}), ensure_ascii=False, sort_keys=True)}\n"
        f"Diagnosis changed: {comparison.get('diagnosis_changed')}\n"
        f"Diagnosis: {left.get('diagnosis', {}).get('kind', '(none)')} -> {right.get('diagnosis', {}).get('kind', '(none)')}"
    )

from __future__ import annotations

from typing import Any

from langgraph.types import interrupt

from ..observability import build_trace_event
from ..state.schema import GraphState


def _resolve_approval_response(response: Any) -> tuple[bool, dict[str, Any]]:
    if isinstance(response, bool):
        return response, {}

    if isinstance(response, str):
        normalized = response.strip().lower()
        return normalized in {"approve", "approved", "true", "yes", "y", "1"}, {}

    if not isinstance(response, dict):
        raise TypeError("Approval response must be a bool, string, or JSON object.")

    normalized = str(response.get("action", "approve")).strip().lower()
    approved = normalized not in {"cancel", "cancelled", "reject", "denied", "no", "n"}
    return approved, dict(response)


def approval_gate_node(state: GraphState) -> GraphState:
    payload = state.get("pending_approval") or {
        "kind": "policy_approval",
        "message": "Approval required.",
        "requested_flags": {},
    }
    response = interrupt(payload)
    approved, overrides = _resolve_approval_response(response)

    if not approved:
        return {
            "pending_approval": None,
            "status": "cancelled",
            "messages": ["Execution cancelled during approval."],
            "trace_events": [
                build_trace_event(
                    "approval_gate",
                    "Approval was rejected.",
                    status="cancelled",
                )
            ],
        }

    requested_flags = payload.get("requested_flags", {})
    update: GraphState = {
        "pending_approval": None,
        "status": "approval_granted",
        "messages": ["Approval granted."],
    }
    if requested_flags.get("allow_writes"):
        update["allow_writes"] = bool(overrides.get("allow_writes", True))
    if requested_flags.get("allow_shell"):
        update["allow_shell"] = bool(overrides.get("allow_shell", True))
    update["trace_events"] = [
        build_trace_event(
            "approval_gate",
            "Approval granted and policy flags updated.",
            status="approval_granted",
            details={"requested_flags": requested_flags},
        )
    ]
    return update


def route_after_approval_gate(state: GraphState) -> str:
    if state.get("status") == "cancelled":
        return "finish"
    return "policy_check"

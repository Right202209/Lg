from __future__ import annotations

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph

try:
    from .nodes import (
        approval_gate_node,
        bootstrap_node,
        context_scan_node,
        context_select_node,
        diagnose_node,
        editor_node,
        finish_node,
        plan_review_node,
        planner_node,
        policy_check_node,
        route_after_approval_gate,
        route_after_context_select,
        route_after_editor,
        route_after_plan_review,
        route_after_policy_check,
        route_after_router,
        route_after_verifier,
        router_node,
        verifier_node,
    )
    from .persistence import create_checkpointer
    from .state import GraphState
except ImportError:
    from wlanggraph.nodes import (
        approval_gate_node,
        bootstrap_node,
        context_scan_node,
        context_select_node,
        diagnose_node,
        editor_node,
        finish_node,
        plan_review_node,
        planner_node,
        policy_check_node,
        route_after_approval_gate,
        route_after_context_select,
        route_after_editor,
        route_after_plan_review,
        route_after_policy_check,
        route_after_router,
        route_after_verifier,
        router_node,
        verifier_node,
    )
    from wlanggraph.persistence import create_checkpointer
    from wlanggraph.state import GraphState


def build_agent(checkpointer: BaseCheckpointSaver | None = None):
    if checkpointer is None:
        checkpointer = create_checkpointer()

    agent_builder = StateGraph(GraphState)
    agent_builder.add_node("bootstrap", bootstrap_node)
    agent_builder.add_node("context_scan", context_scan_node)
    agent_builder.add_node("context_select", context_select_node)
    agent_builder.add_node("planner", planner_node)
    agent_builder.add_node("plan_review", plan_review_node)
    agent_builder.add_node("policy_check", policy_check_node)
    agent_builder.add_node("approval_gate", approval_gate_node)
    agent_builder.add_node("editor", editor_node)
    agent_builder.add_node("verifier", verifier_node)
    agent_builder.add_node("diagnose", diagnose_node)
    agent_builder.add_node("router", router_node)
    agent_builder.add_node("finish", finish_node)

    agent_builder.add_edge(START, "bootstrap")
    agent_builder.add_edge("bootstrap", "context_scan")
    agent_builder.add_edge("context_scan", "context_select")
    agent_builder.add_conditional_edges(
        "context_select",
        route_after_context_select,
        {
            "context_scan": "context_scan",
            "planner": "planner",
        },
    )
    agent_builder.add_edge("planner", "plan_review")
    agent_builder.add_conditional_edges(
        "plan_review",
        route_after_plan_review,
        {
            "context_scan": "context_scan",
            "planner": "planner",
            "policy_check": "policy_check",
            "finish": "finish",
        },
    )
    agent_builder.add_conditional_edges(
        "policy_check",
        route_after_policy_check,
        {
            "approval_gate": "approval_gate",
            "editor": "editor",
            "finish": "finish",
        },
    )
    agent_builder.add_conditional_edges(
        "approval_gate",
        route_after_approval_gate,
        {
            "policy_check": "policy_check",
            "finish": "finish",
        },
    )
    agent_builder.add_conditional_edges(
        "editor",
        route_after_editor,
        {
            "verifier": "verifier",
            "diagnose": "diagnose",
        },
    )
    agent_builder.add_conditional_edges(
        "verifier",
        route_after_verifier,
        {
            "finish": "finish",
            "diagnose": "diagnose",
        },
    )
    agent_builder.add_edge("diagnose", "router")
    agent_builder.add_conditional_edges(
        "router",
        route_after_router,
        {
            "editor": "editor",
            "planner": "planner",
            "context_scan": "context_scan",
            "finish": "finish",
        },
    )
    agent_builder.add_edge("finish", END)
    return agent_builder.compile(checkpointer=checkpointer)


agent = build_agent()

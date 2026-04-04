from __future__ import annotations

import unittest

from wlanggraph.nodes.plan_review import plan_review_node, route_after_plan_review
from wlanggraph.nodes.planner import planner_node


class PlannerNodeTests(unittest.TestCase):
    def test_planner_marks_explicit_patch_tasks_executable(self) -> None:
        result = planner_node(
            {
                "task_goal": 'replace "return a + b" with "return a - b" in wlanggraph/app.py',
                "mode": "edit",
                "dry_run": False,
                "allow_writes": False,
                "allow_shell": False,
                "requested_verification": [],
                "selected_files": ["wlanggraph/app.py"],
            }
        )

        plan = result["plan"]
        self.assertTrue(plan["is_executable"])
        self.assertEqual(plan["plan_source"], "heuristic_patch")
        self.assertEqual(plan["execution_readiness"], "executable")
        self.assertEqual(plan["missing_information"], [])
        self.assertEqual(plan["target_files"], ["wlanggraph/app.py"])

    def test_planner_uses_context_guided_plan_for_fuzzy_tasks(self) -> None:
        result = planner_node(
            {
                "task_goal": "update app tests",
                "mode": "edit",
                "dry_run": True,
                "allow_writes": False,
                "allow_shell": False,
                "requested_verification": [],
                "selected_files": ["tests/test_app.py", "wlanggraph/app.py"],
            }
        )

        plan = result["plan"]
        self.assertFalse(plan["is_executable"])
        self.assertEqual(plan["plan_source"], "context_guided")
        self.assertEqual(plan["execution_readiness"], "proposal_only")
        self.assertTrue(plan["missing_information"])
        self.assertIn("tests/test_app.py", plan["target_files"])


class PlanReviewNodeTests(unittest.TestCase):
    def test_plan_review_allows_proposal_only_dry_run(self) -> None:
        result = plan_review_node(
            {
                "mode": "edit",
                "dry_run": True,
                "context_round": 1,
                "plan_round": 1,
                "limits": {"context_rounds": 2, "plan_rounds": 2},
                "plan": {
                    "target_files": ["tests/test_app.py"],
                    "is_executable": False,
                },
            }
        )

        self.assertEqual(result["plan_status"], "ready_proposal_only")
        self.assertEqual(route_after_plan_review(result), "policy_check")

    def test_plan_review_requests_replan_when_edit_plan_is_not_executable(self) -> None:
        result = plan_review_node(
            {
                "mode": "edit",
                "dry_run": False,
                "context_round": 1,
                "plan_round": 1,
                "limits": {"context_rounds": 2, "plan_rounds": 2},
                "plan": {
                    "target_files": ["wlanggraph/app.py"],
                    "is_executable": False,
                },
            }
        )

        self.assertEqual(result["plan_status"], "needs_replan")
        self.assertEqual(route_after_plan_review(result), "planner")

    def test_plan_review_fails_after_replan_budget_is_spent(self) -> None:
        result = plan_review_node(
            {
                "mode": "edit",
                "dry_run": False,
                "context_round": 2,
                "plan_round": 2,
                "limits": {"context_rounds": 2, "plan_rounds": 2},
                "plan": {
                    "target_files": ["wlanggraph/app.py"],
                    "is_executable": False,
                },
            }
        )

        self.assertEqual(result["plan_status"], "failed")
        self.assertEqual(result["last_error"]["kind"], "plan_not_executable")

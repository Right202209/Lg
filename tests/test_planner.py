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

    def test_planner_marks_change_tasks_executable(self) -> None:
        result = planner_node(
            {
                "task_goal": 'change "return a + b" to "return a - b" in wlanggraph/app.py',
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
        self.assertEqual(plan["patches"][0]["op"], "replace_text")
        self.assertEqual(plan["patches"][0]["old"], "return a + b")
        self.assertEqual(plan["patches"][0]["new"], "return a - b")

    def test_planner_marks_remove_tasks_executable(self) -> None:
        result = planner_node(
            {
                "task_goal": 'remove "# debug\\n" from wlanggraph/app.py',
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
        self.assertEqual(plan["patches"][0]["op"], "replace_text")
        self.assertEqual(plan["patches"][0]["new"], "")
        self.assertIn("Remove text", plan["planned_changes"][0])

    def test_planner_supports_multiline_and_semicolon_text_in_patch_syntax(self) -> None:
        result = planner_node(
            {
                "task_goal": 'append "line 1;\nline 2\n" to README.md',
                "mode": "edit",
                "dry_run": False,
                "allow_writes": False,
                "allow_shell": False,
                "requested_verification": [],
                "selected_files": ["README.md"],
            }
        )

        plan = result["plan"]
        self.assertTrue(plan["is_executable"])
        self.assertEqual(plan["patches"][0]["op"], "append_text")
        self.assertEqual(plan["patches"][0]["path"], "README.md")
        self.assertEqual(plan["patches"][0]["text"], "line 1;\nline 2\n")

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

    def test_planner_rejects_conversational_input(self) -> None:
        result = planner_node(
            {
                "task_goal": "hi",
                "mode": "edit",
                "dry_run": True,
                "allow_writes": False,
                "allow_shell": False,
                "requested_verification": [],
                "selected_files": ["tests/test_app.py", "wlanggraph/app.py"],
            }
        )

        plan = result["plan"]
        self.assertFalse(plan["task_actionable"])
        self.assertEqual(plan["suggested_mode"], "clarify")
        self.assertEqual(plan["plan_source"], "task_validation")
        self.assertEqual(plan["execution_readiness"], "needs_clarification")
        self.assertEqual(plan["target_files"], [])
        self.assertEqual(plan["verification"], [])
        self.assertIn("greeting", plan["missing_information"][0].lower())

    def test_planner_flags_analysis_requests_in_edit_mode(self) -> None:
        result = planner_node(
            {
                "task_goal": "inspect repository structure",
                "mode": "edit",
                "dry_run": True,
                "allow_writes": False,
                "allow_shell": False,
                "requested_verification": [],
                "selected_files": ["README.md", "wlanggraph/app.py"],
            }
        )

        plan = result["plan"]
        self.assertTrue(plan["task_actionable"])
        self.assertEqual(plan["suggested_mode"], "analyze")
        self.assertTrue(plan["task_mode_mismatch"])
        self.assertEqual(plan["target_files"], [])
        self.assertEqual(plan["verification"], [])
        self.assertIn("--mode analyze", plan["missing_information"][0])

    def test_planner_prioritizes_docs_files_for_docs_tasks(self) -> None:
        result = planner_node(
            {
                "task_goal": "update README documentation",
                "mode": "edit",
                "dry_run": True,
                "allow_writes": False,
                "allow_shell": False,
                "requested_verification": ["pytest", "ruff check .", "mypy wlanggraph"],
                "verify_preset": "default",
                "verification_profile": "preset",
                "selected_files": ["wlanggraph/app.py", "README.md"],
            }
        )

        plan = result["plan"]
        self.assertEqual(plan["task_analysis"]["primary_intent"], "docs")
        self.assertEqual(plan["target_files"][0], "README.md")
        self.assertEqual(plan["target_file_reasons"]["README.md"], "Matches the task's preferred file role: docs.")
        self.assertEqual(plan["missing_context_roles"], [])
        self.assertEqual(plan["verification_preset"], "none")
        self.assertEqual(plan["verification"], [])

    def test_planner_uses_fast_verification_for_config_tasks(self) -> None:
        result = planner_node(
            {
                "task_goal": "update configuration for mypy strict mode",
                "mode": "edit",
                "dry_run": True,
                "allow_writes": False,
                "allow_shell": False,
                "requested_verification": ["pytest", "ruff check .", "mypy wlanggraph"],
                "verify_preset": "default",
                "verification_profile": "preset",
                "selected_files": ["wlanggraph/app.py", "pyproject.toml"],
            }
        )

        plan = result["plan"]
        self.assertEqual(plan["task_analysis"]["primary_intent"], "config")
        self.assertEqual(plan["target_files"][0], "pyproject.toml")
        self.assertEqual(plan["verification_preset"], "fast")
        self.assertEqual(plan["verification"], ["ruff check .", "mypy wlanggraph"])

    def test_planner_builds_analysis_report_in_analyze_mode(self) -> None:
        result = planner_node(
            {
                "task_goal": "inspect repository structure",
                "mode": "analyze",
                "dry_run": True,
                "allow_writes": False,
                "allow_shell": False,
                "requested_verification": [],
                "repo_summary": "Workspace: demo",
                "repo_map": {
                    "candidate_file_roles": {"wlanggraph/app.py": "source"},
                    "candidate_file_symbols": {"wlanggraph/app.py": ["add"]},
                    "candidate_file_imports": {"wlanggraph/app.py": ["os"]},
                },
                "selected_files": ["wlanggraph/app.py", "README.md"],
                "selected_file_snippets": {
                    "wlanggraph/app.py": "def add(a, b):\n    return a + b\n",
                },
            }
        )

        analysis_report = result["analysis_report"]
        self.assertEqual(analysis_report["report_version"], "alpha.v1")
        self.assertEqual(analysis_report["primary_intent"], "general")
        self.assertTrue(analysis_report["target_files"])
        self.assertEqual(analysis_report["file_findings"][0]["path"], "wlanggraph/app.py")
        self.assertEqual(analysis_report["file_findings"][0]["symbols"], ["add"])


class PlanReviewNodeTests(unittest.TestCase):
    def test_plan_review_fails_for_non_actionable_task(self) -> None:
        result = plan_review_node(
            {
                "mode": "edit",
                "dry_run": True,
                "context_round": 1,
                "plan_round": 1,
                "limits": {"context_rounds": 2, "plan_rounds": 2},
                "plan": {
                    "target_files": [],
                    "is_executable": False,
                    "task_actionable": False,
                    "actionability_reason": "Need a concrete repository task instead of a greeting or conversational input.",
                },
            }
        )

        self.assertEqual(result["plan_status"], "failed")
        self.assertEqual(result["last_error"]["kind"], "plan_not_executable")
        self.assertIn("greeting", result["last_error"]["reason"].lower())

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

    def test_plan_review_requests_more_context_when_required_role_is_missing(self) -> None:
        result = plan_review_node(
            {
                "mode": "edit",
                "dry_run": True,
                "context_round": 1,
                "plan_round": 1,
                "limits": {"context_rounds": 2, "plan_rounds": 2},
                "plan": {
                    "target_files": ["wlanggraph/app.py"],
                    "is_executable": False,
                    "missing_context_roles": ["docs"],
                },
            }
        )

        self.assertEqual(result["plan_status"], "needs_context")
        self.assertEqual(route_after_plan_review(result), "context_scan")

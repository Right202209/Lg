from __future__ import annotations

import shutil
import sys
import unittest
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from wlanggraph.agent import build_agent
from wlanggraph.config import build_run_config
from wlanggraph.state import build_initial_state


class WorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workspace = Path("tests") / "tmp_workflow"
        shutil.rmtree(self.workspace, ignore_errors=True)
        (self.workspace / "wlanggraph").mkdir(parents=True, exist_ok=True)
        (self.workspace / "tests").mkdir(parents=True, exist_ok=True)
        (self.workspace / "wlanggraph" / "app.py").write_text(
            "def add(a, b):\n    return a + b\n",
            encoding="utf-8",
        )
        (self.workspace / "tests" / "test_app.py").write_text(
            "from wlanggraph.app import add\n\n\ndef test_add():\n    assert add(1, 2) == 3\n",
            encoding="utf-8",
        )
        (self.workspace / "README.md").write_text(
            "# Demo workspace\n",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        shutil.rmtree(self.workspace, ignore_errors=True)

    def _invoke(self, **kwargs):
        run_config = build_run_config(
            kwargs.pop("task_goal"),
            workspace_root=str(self.workspace),
            mode=kwargs.pop("mode", "edit"),
            dry_run=kwargs.pop("dry_run", True),
            allow_writes=kwargs.pop("allow_writes", False),
            allow_shell=kwargs.pop("allow_shell", False),
            verify_commands=kwargs.pop("verify_commands", None),
            verify_preset=kwargs.pop("verify_preset", "default"),
            max_files_changed=kwargs.pop("max_files_changed", 5),
            max_patch_operations=kwargs.pop("max_patch_operations", 20),
            max_file_write_bytes=kwargs.pop("max_file_write_bytes", 200_000),
        )
        graph = build_agent(checkpointer=InMemorySaver())
        config = {"configurable": {"thread_id": "test-thread"}}
        initial_state = build_initial_state(run_config, thread_id="test-thread")
        return graph, config, graph.invoke(initial_state, config=config)

    def test_plan_mode_generates_structured_plan(self) -> None:
        _, _, result = self._invoke(task_goal="update app tests", mode="plan")

        self.assertEqual(result["status"], "plan-only")
        self.assertIn("goal", result["plan"])
        self.assertTrue(result["plan"]["target_files"])
        self.assertIn("Outcome: plan-only", result["final_summary"])

    def test_analyze_mode_returns_dedicated_analysis_report(self) -> None:
        _, _, result = self._invoke(task_goal="inspect repository structure", mode="analyze")

        self.assertEqual(result["status"], "completed")
        self.assertTrue(result["analysis_report"])
        self.assertIn("file_findings", result["analysis_report"])
        self.assertIn("Analysis findings:", result["final_summary"])
        self.assertIn("Suggested next steps:", result["final_summary"])

    def test_edit_mode_dry_run_finishes_with_proposed_edits(self) -> None:
        _, _, result = self._invoke(task_goal="update app tests", mode="edit", dry_run=True)

        self.assertEqual(result["status"], "completed")
        self.assertTrue(result["trace_events"])
        self.assertTrue(result["verification_results"])
        self.assertEqual(result["verification_results"][0]["status"], "skipped")
        self.assertIn("Execution readiness: proposal_only", result["final_summary"])
        self.assertIn(
            "Edit disposition: proposal only; no executable patch plan was generated",
            result["final_summary"],
        )

    def test_edit_mode_greeting_task_fails_with_clarification(self) -> None:
        _, _, result = self._invoke(task_goal="hi", mode="edit", dry_run=True)

        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["plan"]["target_files"], [])
        self.assertIn("Need a concrete repository task", result["final_summary"])
        self.assertIn("Failure reason:", result["final_summary"])
        self.assertIn("Outcome: failed", result["final_summary"])

    def test_edit_mode_analysis_request_requires_analyze_mode(self) -> None:
        _, _, result = self._invoke(task_goal="inspect repository structure", mode="edit", dry_run=True)

        self.assertEqual(result["status"], "failed")
        self.assertTrue(result["plan"]["task_mode_mismatch"])
        self.assertIn("--mode analyze", result["final_summary"])

    def test_edit_mode_non_executable_plan_fails_before_side_effects(self) -> None:
        _, _, result = self._invoke(task_goal="update app tests", mode="edit", dry_run=False)

        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["last_error"]["kind"], "plan_not_executable")
        self.assertIn("Need a concrete patch strategy", result["final_summary"])

    def test_edit_mode_denies_patch_plan_that_exceeds_edit_budget(self) -> None:
        _, _, result = self._invoke(
            task_goal='append " docs update" to README.md; append " helper note" to wlanggraph/app.py',
            mode="edit",
            dry_run=False,
            allow_writes=True,
            verify_preset="none",
            max_files_changed=1,
        )

        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["last_error"]["kind"], "edit_budget_exceeded")
        self.assertIn("changed-file budget", result["final_summary"])

    def test_edit_mode_non_dry_run_applies_patch_after_approval(self) -> None:
        verify_command = f'"{sys.executable}" -c "print(\'ok\')"'
        graph, config, initial = self._invoke(
            task_goal='replace "return a + b" with "return a - b" in wlanggraph/app.py',
            mode="edit",
            dry_run=False,
            verify_commands=[verify_command],
        )

        self.assertIn("__interrupt__", initial)
        resumed = graph.invoke(Command(resume={"action": "approve"}), config=config)

        self.assertEqual(resumed["status"], "completed")
        self.assertIn("wlanggraph/app.py", resumed["final_summary"])
        self.assertTrue(resumed["applied_edits"])
        self.assertEqual(resumed["verification_results"][0]["status"], "passed")
        self.assertIn(
            "return a - b",
            (self.workspace / "wlanggraph" / "app.py").read_text(encoding="utf-8"),
        )

    def test_edit_mode_supports_change_syntax_after_approval(self) -> None:
        verify_command = f'"{sys.executable}" -c "print(\'ok\')"'
        graph, config, initial = self._invoke(
            task_goal='change "return a + b" to "return a - b" in wlanggraph/app.py',
            mode="edit",
            dry_run=False,
            verify_commands=[verify_command],
        )

        self.assertIn("__interrupt__", initial)
        resumed = graph.invoke(Command(resume={"action": "approve"}), config=config)

        self.assertEqual(resumed["status"], "completed")
        self.assertTrue(resumed["applied_edits"])
        self.assertIn(
            "return a - b",
            (self.workspace / "wlanggraph" / "app.py").read_text(encoding="utf-8"),
        )

    def test_edit_mode_patch_context_mismatch_eventually_fails(self) -> None:
        verify_command = f'"{sys.executable}" -c "print(\'ok\')"'
        graph, config, initial = self._invoke(
            task_goal='replace "return missing" with "return a - b" in wlanggraph/app.py',
            mode="edit",
            dry_run=False,
            verify_commands=[verify_command],
        )

        self.assertIn("__interrupt__", initial)
        resumed = graph.invoke(Command(resume={"action": "approve"}), config=config)

        self.assertEqual(resumed["status"], "failed")
        self.assertEqual(resumed["last_diagnosis"]["kind"], "repeated_same_failure")

    def test_edit_mode_stops_on_no_progress_after_retry(self) -> None:
        verify_command = f'"{sys.executable}" -c "import sys; sys.exit(1)"'
        graph, config, initial = self._invoke(
            task_goal='replace "return a + b" with "return a - b" in wlanggraph/app.py',
            mode="edit",
            dry_run=False,
            verify_commands=[verify_command],
        )

        self.assertIn("__interrupt__", initial)
        resumed = graph.invoke(Command(resume={"action": "approve"}), config=config)

        self.assertEqual(resumed["status"], "failed")
        self.assertEqual(resumed["last_diagnosis"]["kind"], "no_progress_failure")
        self.assertEqual(resumed["last_route"], "fail")
        self.assertIn("Latest failure:", resumed["final_summary"])

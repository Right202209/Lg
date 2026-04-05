from __future__ import annotations

import io
import json
import shutil
import unittest
from pathlib import Path
from unittest.mock import patch

from wlanggraph.cli import main
from wlanggraph.observability import (
    compare_trace_summaries,
    format_trace_comparison,
    format_trace_replay,
    summarize_trace_payload,
)


class TraceReplayTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workspace = Path("tests") / "tmp_observability"
        shutil.rmtree(self.workspace, ignore_errors=True)
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.trace_path = self.workspace / "trace.json"

    def tearDown(self) -> None:
        shutil.rmtree(self.workspace, ignore_errors=True)

    def _payload(self) -> dict[str, object]:
        return {
            "thread_id": "thread-123",
            "result": {
                "run_id": "run-123",
                "mode": "edit",
                "task_goal": "replace return value",
                "status": "completed",
                "plan_status": "ready",
                "verification_results": [
                    {"kind": "test", "status": "passed"},
                    {"kind": "lint", "status": "passed"},
                ],
                "last_diagnosis": {"kind": "test_failed", "reason": "pytest"},
                "final_summary": "Outcome: completed",
            },
            "trace_events": [
                {"node": "bootstrap", "status": "created", "message": "boot", "details": {}},
                {
                    "node": "policy_check",
                    "status": "awaiting_approval",
                    "message": "approval requested",
                    "details": {"requested_flags": {"allow_writes": True}},
                },
                {
                    "node": "approval_gate",
                    "status": "approval_granted",
                    "message": "approved",
                    "details": {"requested_flags": {"allow_writes": True}},
                },
                {"node": "finish", "status": "completed", "message": "done", "details": {}},
            ],
        }

    def _payload_variant(self) -> dict[str, object]:
        return {
            "thread_id": "thread-123",
            "result": {
                "run_id": "run-456",
                "mode": "edit",
                "task_goal": "replace return value",
                "status": "failed",
                "plan_status": "ready",
                "verification_results": [
                    {"kind": "test", "status": "failed"},
                ],
                "last_diagnosis": {"kind": "test_failed", "reason": "pytest"},
                "final_summary": "Outcome: failed",
            },
            "trace_events": [
                {"node": "bootstrap", "status": "created", "message": "boot", "details": {}},
                {
                    "node": "policy_check",
                    "status": "awaiting_approval",
                    "message": "approval requested",
                    "details": {"requested_flags": {"allow_writes": True}},
                },
                {
                    "node": "approval_gate",
                    "status": "approval_granted",
                    "message": "approved",
                    "details": {"requested_flags": {"allow_writes": True}},
                },
                {"node": "editor", "status": "edit_ready_for_verify", "message": "edited", "details": {}},
                {"node": "verifier", "status": "verification_failed", "message": "verify failed", "details": {}},
                {"node": "finish", "status": "failed", "message": "done", "details": {}},
            ],
        }

    def test_summarize_trace_payload_collects_replay_fields(self) -> None:
        summary = summarize_trace_payload(self._payload())

        self.assertEqual(summary["thread_id"], "thread-123")
        self.assertEqual(summary["run_id"], "run-123")
        self.assertEqual(summary["stop_node"], "finish")
        self.assertEqual(summary["node_counts"]["approval_gate"], 1)
        self.assertEqual(summary["verification_summary"]["by_kind"]["test"], 1)
        self.assertEqual(summary["approval_events"][0]["status"], "awaiting_approval")

    def test_format_trace_replay_renders_human_summary(self) -> None:
        replay_text = format_trace_replay(summarize_trace_payload(self._payload()))

        self.assertIn("Trace Replay", replay_text)
        self.assertIn("Node sequence: bootstrap -> policy_check -> approval_gate -> finish", replay_text)
        self.assertIn("Approvals: awaiting_approval[allow_writes] | approval_granted[allow_writes]", replay_text)
        self.assertIn("Verification: total=2;", replay_text)

    def test_compare_trace_summaries_reports_deltas(self) -> None:
        comparison = compare_trace_summaries(
            summarize_trace_payload(self._payload()),
            summarize_trace_payload(self._payload_variant()),
        )

        self.assertIn("run_id", comparison["changed_fields"])
        self.assertIn("final_status", comparison["changed_fields"])
        self.assertEqual(comparison["event_count_delta"], 2)
        self.assertEqual(comparison["verification_total_delta"], -1)
        self.assertEqual(comparison["verification_status_delta"]["failed"], 1)
        self.assertEqual(comparison["verification_status_delta"]["passed"], -2)
        self.assertFalse(comparison["same_node_sequence"])

    def test_format_trace_comparison_renders_human_summary(self) -> None:
        comparison_text = format_trace_comparison(
            compare_trace_summaries(
                summarize_trace_payload(self._payload()),
                summarize_trace_payload(self._payload_variant()),
            )
        )

        self.assertIn("Trace Comparison", comparison_text)
        self.assertIn("Left run: run-123 [completed]", comparison_text)
        self.assertIn("Right run: run-456 [failed]", comparison_text)
        self.assertIn("Event delta: 2", comparison_text)

    def test_cli_can_replay_trace_file(self) -> None:
        self.trace_path.write_text(
            json.dumps(self._payload(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        stdout = io.StringIO()
        with patch("sys.stdout", stdout):
            main(["--replay-trace", str(self.trace_path)])

        output = stdout.getvalue()
        self.assertIn("Trace Replay", output)
        self.assertIn("Final status: completed", output)

    def test_cli_can_compare_trace_files(self) -> None:
        other_trace_path = self.workspace / "trace-other.json"
        self.trace_path.write_text(
            json.dumps(self._payload(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        other_trace_path.write_text(
            json.dumps(self._payload_variant(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        stdout = io.StringIO()
        with patch("sys.stdout", stdout):
            main(["--compare-traces", str(self.trace_path), str(other_trace_path)])

        output = stdout.getvalue()
        self.assertIn("Trace Comparison", output)
        self.assertIn("Right run: run-456 [failed]", output)

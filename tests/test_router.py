from __future__ import annotations

import unittest

from wlanggraph.nodes.diagnose import diagnose_node
from wlanggraph.nodes.router import router_node


class RouterTests(unittest.TestCase):
    def test_diagnose_preserves_patch_context_mismatch(self) -> None:
        result = diagnose_node(
            {
                "status": "edit_failed",
                "last_error": {
                    "kind": "patch_context_mismatch",
                    "reason": "missing anchor",
                },
                "same_failure_count": 0,
                "failure_signature": None,
            }
        )

        self.assertEqual(result["last_diagnosis"]["kind"], "patch_context_mismatch")

    def test_diagnose_flags_no_progress_after_retry_with_same_plan(self) -> None:
        first = diagnose_node(
            {
                "status": "verification_failed",
                "retry_count": 0,
                "plan_hash": "plan-123",
                "selected_files_hash": "ctx-123",
                "plan": {"target_files": ["wlanggraph/app.py"]},
                "verification_results": [
                    {
                        "command": "python -m pytest",
                        "normalized_command": "python -m pytest",
                        "kind": "test",
                        "status": "failed",
                    }
                ],
                "same_failure_count": 0,
                "failure_signature": None,
                "no_progress_count": 0,
                "progress_signature": None,
            }
        )
        second = diagnose_node(
            {
                "status": "edit_failed",
                "retry_count": 1,
                "plan_hash": "plan-123",
                "selected_files_hash": "ctx-123",
                "plan": {"target_files": ["wlanggraph/app.py"]},
                "last_error": {
                    "kind": "patch_context_mismatch",
                    "reason": "replace_text could not find expected text in wlanggraph/app.py.",
                },
                "same_failure_count": first["same_failure_count"],
                "failure_signature": first["failure_signature"],
                "no_progress_count": first["no_progress_count"],
                "progress_signature": first["progress_signature"],
            }
        )

        self.assertEqual(second["last_diagnosis"]["kind"], "no_progress_failure")
        self.assertEqual(second["no_progress_count"], 2)

    def test_router_recontexts_for_patch_context_mismatch(self) -> None:
        result = router_node(
            {
                "last_diagnosis": {"kind": "patch_context_mismatch"},
                "retry_count": 0,
                "context_round": 1,
                "plan_round": 1,
                "limits": {
                    "context_rounds": 3,
                    "plan_rounds": 2,
                    "retry_count": 2,
                },
            }
        )

        self.assertEqual(result["last_route"], "recontext")

    def test_router_fails_for_no_progress_failure(self) -> None:
        result = router_node(
            {
                "last_diagnosis": {"kind": "no_progress_failure"},
                "retry_count": 1,
                "context_round": 1,
                "plan_round": 1,
                "limits": {
                    "context_rounds": 3,
                    "plan_rounds": 2,
                    "retry_count": 2,
                },
            }
        )

        self.assertEqual(result["last_route"], "fail")

    def test_router_fails_for_shell_not_allowed(self) -> None:
        result = router_node(
            {
                "last_diagnosis": {"kind": "shell_not_allowed"},
                "retry_count": 0,
                "context_round": 0,
                "plan_round": 0,
                "limits": {
                    "context_rounds": 2,
                    "plan_rounds": 2,
                    "retry_count": 2,
                },
            }
        )

        self.assertEqual(result["last_route"], "fail")

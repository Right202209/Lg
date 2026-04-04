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

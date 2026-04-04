from __future__ import annotations

import unittest

from wlanggraph.nodes.policy_check import policy_check_node
from wlanggraph.tools.verify import build_verification_policy


class PolicyCheckTests(unittest.TestCase):
    def test_policy_check_denies_unsafe_verification_commands(self) -> None:
        verification_policy = build_verification_policy(
            ["pytest && echo hacked"],
            preset="default",
            profile="custom",
        )

        result = policy_check_node(
            {
                "mode": "edit",
                "workspace_root": ".",
                "task_goal": "run verification",
                "dry_run": False,
                "allow_writes": False,
                "allow_shell": True,
                "plan": {
                    "target_files": [],
                    "patches": [],
                    "verification": ["pytest && echo hacked"],
                    "verification_policy": verification_policy,
                },
            }
        )

        self.assertEqual(result["status"], "policy_denied")
        self.assertEqual(result["last_error"]["kind"], "verification_command_not_allowed")
        self.assertIn("unsupported shell control operators", result["last_error"]["reason"])

    def test_policy_check_includes_verification_policy_in_approval_payload(self) -> None:
        verification_policy = build_verification_policy(
            ['python -c "print(\'ok\')"'],
            preset="default",
            profile="custom",
        )

        result = policy_check_node(
            {
                "mode": "edit",
                "workspace_root": ".",
                "task_goal": "run verification",
                "dry_run": False,
                "allow_writes": False,
                "allow_shell": False,
                "plan": {
                    "target_files": [],
                    "patches": [],
                    "verification": ['python -c "print(\'ok\')"'],
                    "verification_policy": verification_policy,
                },
            }
        )

        self.assertEqual(result["status"], "awaiting_approval")
        self.assertEqual(
            result["pending_approval"]["verification_policy"]["profile"],
            "custom",
        )

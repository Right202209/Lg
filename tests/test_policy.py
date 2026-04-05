from __future__ import annotations

import sys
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
        self.assertIn("shell control operators", result["last_error"]["reason"])

    def test_policy_check_includes_verification_policy_in_approval_payload(self) -> None:
        command = f'"{sys.executable}" -c "print(\'ok\')"'
        verification_policy = build_verification_policy(
            [command],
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
                    "verification": [command],
                    "verification_policy": verification_policy,
                },
            }
        )

        self.assertEqual(result["status"], "awaiting_approval")
        self.assertEqual(
            result["pending_approval"]["verification_policy"]["profile"],
            "custom",
        )
        self.assertEqual(
            result["pending_approval"]["verification_policy"]["commands"][0]["argv"],
            [sys.executable, "-c", "print('ok')"],
        )
        self.assertFalse(
            result["pending_approval"]["verification_policy"]["commands"][0]["uses_shell"]
        )

    def test_policy_check_denies_shell_redirection(self) -> None:
        verification_policy = build_verification_policy(
            ["pytest > report.txt"],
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
                    "verification": ["pytest > report.txt"],
                    "verification_policy": verification_policy,
                },
            }
        )

        self.assertEqual(result["status"], "policy_denied")
        self.assertEqual(result["last_error"]["kind"], "verification_command_not_allowed")
        self.assertIn(">", result["last_error"]["reason"])

    def test_policy_check_denies_patch_plan_that_changes_too_many_files(self) -> None:
        result = policy_check_node(
            {
                "mode": "edit",
                "workspace_root": ".",
                "task_goal": "apply large patch",
                "dry_run": False,
                "allow_writes": True,
                "allow_shell": True,
                "limits": {
                    "files_changed": 1,
                    "patch_operations": 10,
                    "file_write_bytes": 1024,
                },
                "plan": {
                    "target_files": ["a.py", "b.py"],
                    "patches": [
                        {"op": "append_text", "path": "a.py", "text": "x"},
                        {"op": "append_text", "path": "b.py", "text": "y"},
                    ],
                    "verification": [],
                },
            }
        )

        self.assertEqual(result["status"], "policy_denied")
        self.assertEqual(result["last_error"]["kind"], "edit_budget_exceeded")
        self.assertIn("changed-file budget", result["last_error"]["reason"])

    def test_policy_check_denies_patch_plan_that_exceeds_file_write_budget(self) -> None:
        result = policy_check_node(
            {
                "mode": "edit",
                "workspace_root": ".",
                "task_goal": "apply large patch",
                "dry_run": False,
                "allow_writes": True,
                "allow_shell": True,
                "limits": {
                    "files_changed": 5,
                    "patch_operations": 10,
                    "file_write_bytes": 8,
                },
                "plan": {
                    "target_files": ["a.py"],
                    "patches": [
                        {"op": "append_text", "path": "a.py", "text": "0123456789"},
                    ],
                    "verification": [],
                },
            }
        )

        self.assertEqual(result["status"], "policy_denied")
        self.assertEqual(result["last_error"]["kind"], "edit_budget_exceeded")
        self.assertIn("per-file write budget", result["last_error"]["reason"])

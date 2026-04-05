from __future__ import annotations

import subprocess
import sys
import unittest
from unittest.mock import patch

from wlanggraph.nodes.diagnose import diagnose_node
from wlanggraph.nodes.verifier import verifier_node
from wlanggraph.tools.verify import (
    build_verification_policy,
    classify_verification_command,
    run_verification_commands,
)


class VerificationToolTests(unittest.TestCase):
    def test_classify_verification_command_detects_common_python_checks(self) -> None:
        self.assertEqual(classify_verification_command("pytest"), "test")
        self.assertEqual(classify_verification_command("ruff check ."), "lint")
        self.assertEqual(classify_verification_command("mypy wlanggraph"), "typecheck")
        self.assertEqual(classify_verification_command('python -c "print(1)"'), "custom")

    def test_verification_policy_records_shell_free_argv(self) -> None:
        command = f'"{sys.executable}" -c "print(\'ok\')"'
        policy = build_verification_policy(
            [command],
            preset="default",
            profile="custom",
        )

        entry = policy["commands"][0]
        self.assertEqual(entry["argv"], [sys.executable, "-c", "print('ok')"])
        self.assertEqual(entry["executable"], sys.executable)
        self.assertFalse(entry["uses_shell"])
        self.assertIsNone(entry["parse_error"])

    @patch("wlanggraph.tools.verify.subprocess.run")
    def test_run_verification_commands_executes_without_shell(self, mock_run) -> None:
        mock_run.return_value = subprocess.CompletedProcess(
            args=[sys.executable, "-c", "print('ok')"],
            returncode=0,
            stdout="ok\n",
            stderr="",
        )

        command = f'"{sys.executable}" -c "print(\'ok\')"'
        results = run_verification_commands(".", [command])

        mock_run.assert_called_once()
        args, kwargs = mock_run.call_args
        self.assertEqual(args[0], [sys.executable, "-c", "print('ok')"])
        self.assertFalse(kwargs["shell"])
        self.assertEqual(results[0]["status"], "passed")

    def test_verifier_blocks_shell_execution_with_structured_results(self) -> None:
        result = verifier_node(
            {
                "workspace_root": ".",
                "dry_run": False,
                "allow_shell": False,
                "plan": {
                    "verification": ["pytest tests/test_app.py"],
                    "verification_policy": build_verification_policy(
                        ["pytest tests/test_app.py"],
                        preset="default",
                        profile="custom",
                    ),
                },
            }
        )

        self.assertEqual(result["status"], "verification_failed")
        self.assertEqual(result["verification_results"][0]["status"], "blocked")
        self.assertEqual(result["verification_results"][0]["kind"], "test")
        self.assertEqual(result["verification_results"][0]["source"], "custom_override")

    def test_verifier_rejects_unsafe_verification_commands(self) -> None:
        result = verifier_node(
            {
                "workspace_root": ".",
                "dry_run": False,
                "allow_shell": True,
                "plan": {
                    "verification": ["pytest && echo hacked"],
                    "verification_policy": build_verification_policy(
                        ["pytest && echo hacked"],
                        preset="default",
                        profile="custom",
                    ),
                },
            }
        )

        self.assertEqual(result["status"], "verification_failed")
        self.assertEqual(result["last_error"]["kind"], "verification_command_not_allowed")
        self.assertEqual(result["verification_results"][0]["reason"], "unsafe_verification_command")

    def test_verifier_rejects_unparseable_verification_commands(self) -> None:
        result = verifier_node(
            {
                "workspace_root": ".",
                "dry_run": False,
                "allow_shell": True,
                "plan": {
                    "verification": ['python -c "print(1)'],
                    "verification_policy": build_verification_policy(
                        ['python -c "print(1)'],
                        preset="default",
                        profile="custom",
                    ),
                },
            }
        )

        self.assertEqual(result["status"], "verification_failed")
        self.assertEqual(result["last_error"]["kind"], "verification_command_not_allowed")
        self.assertIn("could not be parsed", result["last_error"]["reason"])

    def test_diagnose_promotes_repeated_same_verification_failure(self) -> None:
        first = diagnose_node(
            {
                "status": "verification_failed",
                "verification_results": [
                    {
                        "command": "pytest tests/test_app.py",
                        "normalized_command": "pytest tests/test_app.py",
                        "kind": "test",
                        "status": "failed",
                        "stderr": "AssertionError",
                    }
                ],
                "plan": {"target_files": ["tests/test_app.py"]},
                "plan_hash": "abc123",
                "same_failure_count": 0,
                "failure_signature": None,
                "last_error": None,
            }
        )
        second = diagnose_node(
            {
                "status": "verification_failed",
                "verification_results": [
                    {
                        "command": "pytest tests/test_app.py",
                        "normalized_command": "pytest tests/test_app.py",
                        "kind": "test",
                        "status": "failed",
                        "stderr": "Different output this time",
                    }
                ],
                "plan": {"target_files": ["tests/test_app.py"]},
                "plan_hash": "abc123",
                "same_failure_count": first["same_failure_count"],
                "failure_signature": first["failure_signature"],
                "last_error": None,
            }
        )

        self.assertEqual(first["last_diagnosis"]["kind"], "test_failed")
        self.assertEqual(second["last_diagnosis"]["kind"], "repeated_same_failure")

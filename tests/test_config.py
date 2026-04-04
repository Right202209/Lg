from __future__ import annotations

import unittest
from pathlib import Path

from wlanggraph.config import build_run_config


class RunConfigTests(unittest.TestCase):
    def test_build_run_config_normalizes_defaults(self) -> None:
        config = build_run_config("inspect repo", workspace_root=".")

        self.assertTrue(Path(config.workspace_root).is_absolute())
        self.assertEqual(config.mode, "edit")
        self.assertTrue(config.dry_run)
        self.assertFalse(config.allow_writes)
        self.assertFalse(config.allow_shell)

    def test_build_run_config_rejects_empty_task(self) -> None:
        with self.assertRaises(ValueError):
            build_run_config("   ")

    def test_build_run_config_stores_verify_commands(self) -> None:
        config = build_run_config(
            "inspect repo",
            verify_commands=["python -m pytest", "ruff check ."],
        )

        self.assertEqual(
            config.verify_commands,
            ("python -m pytest", "ruff check ."),
        )

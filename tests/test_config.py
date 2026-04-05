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

    def test_build_run_config_stores_edit_budgets(self) -> None:
        config = build_run_config(
            "inspect repo",
            max_files_changed=3,
            max_patch_operations=7,
            max_file_write_bytes=4096,
        )

        self.assertEqual(config.max_files_changed, 3)
        self.assertEqual(config.max_patch_operations, 7)
        self.assertEqual(config.max_file_write_bytes, 4096)

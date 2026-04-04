from __future__ import annotations

import shutil
import unittest
from pathlib import Path

from wlanggraph.tools.filesystem import (
    WorkspaceViolationError,
    resolve_workspace_path,
    write_text_file,
)


class FilesystemToolTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workspace = Path("tests") / "tmp_filesystem"
        shutil.rmtree(self.workspace, ignore_errors=True)
        self.workspace.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        shutil.rmtree(self.workspace, ignore_errors=True)

    def test_resolve_workspace_path_blocks_escape(self) -> None:
        with self.assertRaises(WorkspaceViolationError):
            resolve_workspace_path(str(self.workspace), "..\\outside.txt")

    def test_write_text_file_in_dry_run_does_not_create_file(self) -> None:
        target = self.workspace / "notes.txt"

        result = write_text_file(
            str(self.workspace),
            "notes.txt",
            "hello",
            allow_writes=True,
            dry_run=True,
        )

        self.assertEqual(result["status"], "dry_run")
        self.assertFalse(target.exists())

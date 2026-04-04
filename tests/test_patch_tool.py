from __future__ import annotations

import shutil
import unittest
from pathlib import Path

from wlanggraph.tools.patch import PatchContextMismatchError, apply_patch_plan


class PatchToolTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workspace = Path("tests") / "tmp_patch_tool"
        shutil.rmtree(self.workspace, ignore_errors=True)
        self.workspace.mkdir(parents=True, exist_ok=True)
        (self.workspace / "sample.py").write_text(
            "def add(a, b):\n    return a + b\n",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        shutil.rmtree(self.workspace, ignore_errors=True)

    def test_apply_patch_plan_dry_run_keeps_file_unchanged(self) -> None:
        results = apply_patch_plan(
            str(self.workspace),
            [
                {
                    "op": "replace_text",
                    "path": "sample.py",
                    "old": "return a + b",
                    "new": "return a - b",
                },
                {
                    "op": "append_text",
                    "path": "sample.py",
                    "text": "\n# patched\n",
                },
            ],
            allow_writes=False,
            dry_run=True,
        )

        self.assertEqual(results[0]["status"], "dry_run")
        self.assertIn("return a - b", results[0]["diff"])
        self.assertIn("# patched", results[0]["diff"])
        self.assertIn("return a + b", (self.workspace / "sample.py").read_text(encoding="utf-8"))

    def test_apply_patch_plan_writes_file_when_allowed(self) -> None:
        results = apply_patch_plan(
            str(self.workspace),
            [
                {
                    "op": "replace_text",
                    "path": "sample.py",
                    "old": "return a + b",
                    "new": "return a - b",
                }
            ],
            allow_writes=True,
            dry_run=False,
        )

        self.assertEqual(results[0]["status"], "written")
        self.assertIn("return a - b", (self.workspace / "sample.py").read_text(encoding="utf-8"))

    def test_apply_patch_plan_raises_on_context_mismatch(self) -> None:
        with self.assertRaises(PatchContextMismatchError):
            apply_patch_plan(
                str(self.workspace),
                [
                    {
                        "op": "replace_text",
                        "path": "sample.py",
                        "old": "return missing",
                        "new": "return a - b",
                    }
                ],
                allow_writes=True,
                dry_run=False,
            )

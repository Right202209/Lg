from __future__ import annotations

import shutil
import unittest
from pathlib import Path

from wlanggraph.context.repo_map import build_repo_context


class RepoMapTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workspace = Path("tests") / "tmp_repo_map"
        shutil.rmtree(self.workspace, ignore_errors=True)
        (self.workspace / "wlanggraph").mkdir(parents=True, exist_ok=True)
        (self.workspace / "tests").mkdir(parents=True, exist_ok=True)
        (self.workspace / "README.md").write_text("# Demo\n", encoding="utf-8")
        (self.workspace / "pyproject.toml").write_text("[tool.mypy]\nstrict = false\n", encoding="utf-8")
        (self.workspace / "wlanggraph" / "app.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
        (self.workspace / "tests" / "test_app.py").write_text(
            "from wlanggraph.app import add\n\n\ndef test_add():\n    assert add(1, 2) == 3\n",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        shutil.rmtree(self.workspace, ignore_errors=True)

    def test_repo_map_prioritizes_docs_files_for_docs_tasks(self) -> None:
        context = build_repo_context(
            str(self.workspace),
            "update documentation in the README",
            round_index=1,
        )

        self.assertEqual(context["selected_files"][0], "README.md")
        self.assertEqual(
            context["repo_map"]["candidate_file_roles"]["README.md"],
            "docs",
        )

    def test_repo_map_prioritizes_config_files_for_config_tasks(self) -> None:
        context = build_repo_context(
            str(self.workspace),
            "update configuration for mypy strict mode",
            round_index=1,
        )

        self.assertEqual(context["selected_files"][0], "pyproject.toml")
        self.assertEqual(
            context["repo_map"]["candidate_file_roles"]["pyproject.toml"],
            "config",
        )

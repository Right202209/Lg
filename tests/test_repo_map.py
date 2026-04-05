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
        (self.workspace / "wlanggraph" / "app.py").write_text(
            "import os\n"
            "from pathlib import Path\n\n"
            "class Calculator:\n"
            "    pass\n\n"
            "def add(a, b):\n"
            "    return a + b\n",
            encoding="utf-8",
        )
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

    def test_repo_map_builds_python_import_and_symbol_summaries(self) -> None:
        context = build_repo_context(
            str(self.workspace),
            "fix add implementation",
            round_index=1,
        )

        app_summary = context["repo_map"]["python_file_summaries"]["wlanggraph/app.py"]
        self.assertIn("os", app_summary["imports"])
        self.assertIn("pathlib.Path", app_summary["imports"])
        self.assertIn("Calculator", app_summary["symbols"])
        self.assertIn("add", app_summary["symbols"])
        self.assertEqual(
            context["repo_map"]["candidate_file_imports"]["wlanggraph/app.py"],
            app_summary["imports"],
        )
        self.assertEqual(
            context["repo_map"]["candidate_file_symbols"]["wlanggraph/app.py"],
            app_summary["symbols"],
        )
        self.assertIn("Python files profiled:", context["repo_summary"])

    def test_repo_map_expands_missing_roles_from_previous_context(self) -> None:
        first_round = build_repo_context(
            str(self.workspace),
            "fix add implementation",
            round_index=1,
            max_selected_files=1,
        )

        second_round = build_repo_context(
            str(self.workspace),
            "fix add implementation",
            round_index=2,
            max_selected_files=2,
            focus_roles=["test"],
            previous_selected_files=first_round["selected_files"],
        )

        self.assertEqual(first_round["selected_files"], ["wlanggraph/app.py"])
        self.assertEqual(
            second_round["selected_files"],
            ["wlanggraph/app.py", "tests/test_app.py"],
        )
        self.assertEqual(second_round["repo_map"]["focus_roles"], ["test"])
        self.assertIn("Focus roles: test", second_round["repo_summary"])

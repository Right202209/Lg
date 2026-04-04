from __future__ import annotations

import shutil
import unittest
import uuid
from pathlib import Path
from typing import TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from wlanggraph.utils.tool import write_file


class ToolInterruptState(TypedDict, total=False):
    result: str


def build_write_file_graph(directory: str, filename: str, content: str):
    def write_file_node(state: ToolInterruptState) -> ToolInterruptState:
        return {
            "result": write_file.invoke(
                {
                    "directory": directory,
                    "filename": filename,
                    "content": content,
                }
            )
        }

    builder = StateGraph(ToolInterruptState)
    builder.add_node("write_file", write_file_node)
    builder.add_edge(START, "write_file")
    builder.add_edge("write_file", END)
    return builder.compile(checkpointer=InMemorySaver())


class ToolInterruptTests(unittest.TestCase):
    def setUp(self) -> None:
        self.sandbox = Path("tests") / "tmp_tool_interrupts"
        shutil.rmtree(self.sandbox, ignore_errors=True)
        self.sandbox.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        shutil.rmtree(self.sandbox, ignore_errors=True)

    def test_write_file_requires_resume_before_writing(self) -> None:
        target = self.sandbox / "approved.txt"
        graph = build_write_file_graph(str(self.sandbox), target.name, "approved")
        config = {"configurable": {"thread_id": str(uuid.uuid4())}}

        # 第一次调用会在工具内部触发 interrupt，只返回审批请求，不产生写文件副作用。
        first_result = graph.invoke({}, config=config)

        self.assertIn("__interrupt__", first_result)
        self.assertFalse(target.exists())
        self.assertEqual(first_result["__interrupt__"][0].value["tool"], "write_file")

        # 使用同一个 thread_id 恢复后，write_file 才会真正执行写盘。
        resumed = graph.invoke(Command(resume={"action": "approve"}), config=config)

        self.assertEqual(resumed["result"], f"Wrote file: {target}")
        self.assertTrue(target.exists())
        self.assertEqual(target.read_text(encoding="utf-8"), "approved")

    def test_write_file_can_be_cancelled(self) -> None:
        target = self.sandbox / "cancelled.txt"
        graph = build_write_file_graph(str(self.sandbox), target.name, "cancelled")
        config = {"configurable": {"thread_id": str(uuid.uuid4())}}

        graph.invoke({}, config=config)
        resumed = graph.invoke(Command(resume={"action": "cancel"}), config=config)

        self.assertEqual(resumed["result"], f"File write cancelled: {target}")
        self.assertFalse(target.exists())

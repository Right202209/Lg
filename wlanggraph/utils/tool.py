import os
from functools import lru_cache
from pathlib import Path
from typing import Any

from langchain.chat_models import init_chat_model
from langchain.tools import tool
from langchain_core.vectorstores import InMemoryVectorStore
from langchain_openai import OpenAIEmbeddings
from langgraph.types import interrupt

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


def _load_local_env() -> None:
    if not ENV_FILE.exists():
        return

    for line in ENV_FILE.read_text(encoding="utf-8-sig").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue

        name, value = stripped.split("=", 1)
        os.environ.setdefault(name.strip(), value.strip().strip("\"'"))


_load_local_env()


def _request_tool_approval(tool_name: str, message: str, **payload: Any) -> Any:
    # 中断负载必须保持为可 JSON 序列化的数据，方便持久化和恢复。
    return interrupt(
        {
            "kind": "tool_approval",
            "tool": tool_name,
            "message": message,
            **payload,
        }
    )


def _resolve_tool_approval(response: Any) -> tuple[bool, dict[str, Any]]:
    if isinstance(response, bool):
        return response, {}

    if isinstance(response, str):
        normalized = response.strip().lower()
        return normalized in {"approve", "approved", "true", "yes", "y", "1"}, {}

    if not isinstance(response, dict):
        raise TypeError(
            "Tool approval resume payload must be a bool or a JSON object."
        )

    overrides = dict(response)
    nested_args = overrides.pop("args", None)
    if isinstance(nested_args, dict):
        # 兼容 {"action": "approve", "args": {...}} 这类恢复格式。
        overrides = {**nested_args, **overrides}

    if "approved" in response and isinstance(response["approved"], bool):
        approved = response["approved"]
    elif isinstance(response.get("action"), bool):
        approved = response["action"]
    else:
        normalized = str(response.get("action", "approve")).strip().lower()
        approved = normalized not in {
            "cancel",
            "cancelled",
            "reject",
            "rejected",
            "deny",
            "denied",
            "false",
            "0",
            "no",
            "n",
        }
    return approved, overrides


@lru_cache(maxsize=1)
def _get_retriever():
    from wlanggraph.utils.prehandle import doc_splits

    store = InMemoryVectorStore.from_documents(
        documents=doc_splits,
        embedding=OpenAIEmbeddings(),
    )
    return store.as_retriever()


@tool
def retrieve_blog_posts(query: str) -> str:
    """Search and return information about Lilian Weng blog posts."""
    docs = _get_retriever().invoke(query)
    return "\n\n".join([doc.page_content for doc in docs])


@tool
def make_directory(path: str) -> str:
    """Create a directory if it does not already exist."""
    response = _request_tool_approval(
        "make_directory",
        "Approve creating this directory?",
        path=path,
    )
    approved, overrides = _resolve_tool_approval(response)
    if not approved:
        return f"Directory creation cancelled: {path}"

    # interrupt 恢复时节点会重跑，所以副作用必须放在审批之后。
    final_path = str(overrides.get("path", path))
    Path(final_path).mkdir(parents=True, exist_ok=True)
    return f"Created directory: {final_path}"


@tool
def write_file(directory: str, filename: str, content: str) -> str:
    """Create or overwrite a file with the provided content."""
    response = _request_tool_approval(
        "write_file",
        "Approve writing this file?",
        directory=directory,
        filename=filename,
        content=content,
    )
    approved, overrides = _resolve_tool_approval(response)
    if not approved:
        return f"File write cancelled: {Path(directory) / filename}"

    # 恢复时允许人工覆盖原始工具参数，再执行真正写盘动作。
    final_directory = str(overrides.get("directory", directory))
    final_filename = str(overrides.get("filename", filename))
    final_content = str(overrides.get("content", content))
    file_path = Path(final_directory) / final_filename
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(final_content, encoding="utf-8")
    return f"Wrote file: {file_path}"


tools = [make_directory, write_file, retrieve_blog_posts]

tools_by_name = {tool_.name: tool_ for tool_ in tools}


@lru_cache(maxsize=1)
def get_model_with_tools():
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError(
            f"OPENAI_API_KEY is not set. Add it to {ENV_FILE} or export it in your shell."
        )

    model_name = os.getenv("OPENAI_MODEL", "gpt-5.4")
    model = init_chat_model(
        model_name,
        temperature=0.5,
    )
    return model.bind_tools(tools)

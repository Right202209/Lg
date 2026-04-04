import os
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Any

from langchain.chat_models import init_chat_model
from langchain_community.embeddings import VoyageEmbeddings
from langchain.tools import tool
from langchain_core.documents import Document
from langchain_core.vectorstores import InMemoryVectorStore
from langchain_openai import OpenAIEmbeddings
from langgraph.types import interrupt

from .prehandle import (
    DEFAULT_BLOG_URLS,
    extract_urls,
    load_and_split_urls,
    strip_urls,
)

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
TOKEN_PATTERN = re.compile(r"[\u4e00-\u9fff]+|[A-Za-z0-9_]+")


def _load_local_env() -> None:
    # 从项目内 .env 补充本地运行需要的环境变量。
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
    # 根据 LangGraph 文档，interrupt 的 payload 应保持为可 JSON 序列化的数据，
    # 这样 checkpointer 才能持久化，并在 Command(resume=...) 时恢复。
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
        # 兼容 {"action": "approve", "args": {...}} 这种恢复格式。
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
    # 固定博客知识库只初始化一次，避免每轮对话都重复抓取和切分文档。
    return _build_retriever(load_and_split_urls(DEFAULT_BLOG_URLS))


class _KeywordRetriever:
    """embedding 检索失败时的本地关键词兜底检索器。"""

    def __init__(self, documents: list[Document], *, limit: int = 4) -> None:
        self.documents = documents
        self.limit = limit

    def invoke(self, query: str) -> list[Document]:
        if not self.documents:
            return []

        query_text = (query or "").strip().lower()
        query_tokens = Counter(_tokenize(query_text))
        if not query_tokens:
            return self.documents[: self.limit]

        scored_documents: list[tuple[int, int, Document]] = []
        for index, document in enumerate(self.documents):
            content = document.page_content or ""
            content_lower = content.lower()
            content_tokens = Counter(_tokenize(content_lower))
            title_lower = str(document.metadata.get("title", "")).lower()
            source_lower = str(document.metadata.get("source", "")).lower()

            overlap_score = sum(
                min(content_tokens[token], count)
                for token, count in query_tokens.items()
            )
            title_score = sum(2 for token in query_tokens if token in title_lower)
            source_score = sum(1 for token in query_tokens if token in source_lower)
            phrase_score = 3 if query_text and query_text in content_lower else 0
            total_score = overlap_score + title_score + source_score + phrase_score
            scored_documents.append((total_score, index, document))

        ranked_documents = [
            document
            for score, _, document in sorted(
                scored_documents,
                key=lambda item: (-item[0], item[1]),
            )
            if score > 0
        ]
        return (ranked_documents or self.documents)[: self.limit]


class _FallbackRetriever:
    """优先走向量检索，失败时自动退回关键词检索。"""

    def __init__(self, primary: Any, fallback: _KeywordRetriever) -> None:
        self.primary = primary
        self.fallback = fallback

    def invoke(self, query: str) -> list[Document]:
        try:
            return self.primary.invoke(query)
        except Exception:
            return self.fallback.invoke(query)


def _tokenize(text: str) -> list[str]:
    return TOKEN_PATTERN.findall(text.lower())


@lru_cache(maxsize=1)
def _get_embeddings_client():
    # 聊天模型和 embedding 模型分开配置，避免 OpenAI 兼容接口不支持 embeddings 时直接报错。
    provider = os.getenv("EMBEDDING_PROVIDER", "openai").strip().lower()

    if provider == "voyage":
        api_key = os.getenv("VOYAGE_API_KEY")
        if not api_key:
            raise RuntimeError(
                f"VOYAGE_API_KEY is not set. Add it to {ENV_FILE} or export it in your shell."
            )

        model_name = os.getenv("VOYAGE_EMBEDDING_MODEL", "voyage-4")
        voyage_api_base = os.getenv(
            "VOYAGE_API_BASE",
            "https://api.voyageai.com/v1/embeddings",
        )
        max_retries = int(os.getenv("VOYAGE_EMBEDDING_MAX_RETRIES", "1"))
        return VoyageEmbeddings(
            model=model_name,
            voyage_api_key=api_key,
            voyage_api_base=voyage_api_base,
            max_retries=max_retries,
        )

    if provider == "openai":
        model_name = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-large")
        return OpenAIEmbeddings(model=model_name)

    raise RuntimeError(
        "EMBEDDING_PROVIDER must be either 'openai' or 'voyage'."
    )


def _build_retriever(documents):
    # 远端 embedding 服务异常时，不中断整体流程，而是自动降级到本地关键词检索。
    fallback_retriever = _KeywordRetriever(documents)
    try:
        store = InMemoryVectorStore.from_documents(
            documents=documents,
            embedding=_get_embeddings_client(),
        )
    except Exception:
        return fallback_retriever
    return _FallbackRetriever(store.as_retriever(), fallback_retriever)


def _format_retrieved_docs(docs) -> str:
    # 检索结果带上标题和来源，方便模型在下一轮回答中组织上下文。
    if not docs:
        return "No relevant content found."

    formatted_chunks: list[str] = []
    for index, doc in enumerate(docs, start=1):
        metadata_parts = [f"chunk={index}"]
        title = doc.metadata.get("title")
        source = doc.metadata.get("source")
        if title:
            metadata_parts.append(f"title={title}")
        if source:
            metadata_parts.append(f"source={source}")

        formatted_chunks.append(
            f"[{' | '.join(metadata_parts)}]\n{doc.page_content.strip()}"
        )
    return "\n\n".join(formatted_chunks)


@tool
def retrieve_blog_posts(query: str) -> str:
    """Search and return information about Lilian Weng blog posts."""

    docs = _get_retriever().invoke(query)
    return _format_retrieved_docs(docs)


@tool
def parse_urls_from_message(message: str) -> str:
    """
    Extract URLs from a user's chat message, fetch the linked webpages,
    and return relevant snippets. Pass the full user message when it contains URLs.
    """

    urls = extract_urls(message)
    if not urls:
        return "No URL found in the message."

    # 去掉 URL 后剩余的文本作为查询词；如果没有额外说明，就默认做摘要。
    query = strip_urls(message) or "Summarize the main points of this webpage."
    retriever = _build_retriever(load_and_split_urls(urls))
    docs = retriever.invoke(query)
    return _format_retrieved_docs(docs)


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

    # LangGraph 恢复时会从 interrupt 所在位置重新执行，所以副作用要放在审批之后。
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

    # 恢复时允许人工覆盖原始工具参数，然后再真正写盘。
    final_directory = str(overrides.get("directory", directory))
    final_filename = str(overrides.get("filename", filename))
    final_content = str(overrides.get("content", content))
    file_path = Path(final_directory) / final_filename
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(final_content, encoding="utf-8")
    return f"Wrote file: {file_path}"


tools = [make_directory, write_file, retrieve_blog_posts, parse_urls_from_message]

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
    # bind_tools 后，模型输出会按这些工具的 schema 生成 tool_calls。
    return model.bind_tools(tools)

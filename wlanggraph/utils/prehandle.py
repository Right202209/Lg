from __future__ import annotations

import re
from typing import Iterable

from langchain_community.document_loaders import WebBaseLoader
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

DEFAULT_BLOG_URLS = (
    "https://lilianweng.github.io/posts/2024-11-28-reward-hacking/",
    "https://lilianweng.github.io/posts/2024-07-07-hallucination/",
    "https://lilianweng.github.io/posts/2024-04-12-diffusion-video/",
)

# 从聊天消息中提取 http/https 链接。
URL_PATTERN = re.compile(r'https?://[^\s<>\"]+')
URL_TRAILING_CHARS = ".,;:!?)]}>\"'"


def _clean_url(url: str) -> str:
    return url.strip().rstrip(URL_TRAILING_CHARS)


def extract_urls(text: str) -> list[str]:
    # 保留消息中的链接顺序，同时去重，便于后续逐页加载。
    seen: set[str] = set()
    urls: list[str] = []
    for matched_url in URL_PATTERN.findall(text):
        cleaned_url = _clean_url(matched_url)
        if cleaned_url and cleaned_url not in seen:
            seen.add(cleaned_url)
            urls.append(cleaned_url)
    return urls


def strip_urls(text: str) -> str:
    return " ".join(URL_PATTERN.sub(" ", text).split())


def normalize_urls(urls: Iterable[str]) -> list[str]:
    # 统一做基础校验，避免后续 WebBaseLoader 收到无效 URL。
    normalized_urls: list[str] = []
    seen: set[str] = set()

    for raw_url in urls:
        cleaned_url = _clean_url(raw_url)
        if not cleaned_url:
            continue
        if not cleaned_url.startswith(("http://", "https://")):
            raise ValueError(f"Only http/https URLs are supported: {cleaned_url}")
        if cleaned_url in seen:
            continue
        seen.add(cleaned_url)
        normalized_urls.append(cleaned_url)

    if not normalized_urls:
        raise ValueError("No valid URL was provided.")

    return normalized_urls


def load_web_documents(urls: Iterable[str]) -> list[Document]:
    # 逐页加载网页，尽量保留原始 metadata，便于后续检索结果带来源返回。
    documents: list[Document] = []
    for url in normalize_urls(urls):
        documents.extend(WebBaseLoader(url).load())
    return documents


def split_web_documents(
    documents: list[Document],
    *,
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
) -> list[Document]:
    # 把长网页切成适合检索的 chunk，供向量检索或关键词检索复用。
    text_splitter = RecursiveCharacterTextSplitter.from_tiktoken_encoder(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
    return text_splitter.split_documents(documents)


def load_and_split_urls(
    urls: Iterable[str],
    *,
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
) -> list[Document]:
    documents = load_web_documents(urls)
    return split_web_documents(
        documents,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )


def load_and_split_message_urls(
    message: str,
    *,
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
) -> list[Document]:
    # 上层直接传整条用户消息即可，这里会自动提取其中的 URL。
    return load_and_split_urls(
        extract_urls(message),
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )

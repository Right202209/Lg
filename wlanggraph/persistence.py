from __future__ import annotations

import atexit
import os
from typing import Literal

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver

CheckpointerKind = Literal["memory", "postgres"]
_OPEN_POOLS = []


def resolve_checkpointer_kind(kind: str | None = None) -> CheckpointerKind:
    # 本地未配置 DSN 时默认用 memory；配置了 Postgres DSN 时优先走持久化存储。
    default_kind = "postgres" if os.getenv("WLANGGRAPH_POSTGRES_DSN") else "memory"
    raw_kind = (kind or os.getenv("WLANGGRAPH_CHECKPOINTER") or default_kind).strip().lower()
    if raw_kind not in {"memory", "postgres"}:
        raise ValueError(
            "Unsupported checkpointer kind "
            f"{raw_kind!r}. Expected one of: 'memory', 'postgres'."
        )
    return raw_kind


def resolve_postgres_dsn(dsn: str | None = None) -> str:
    resolved_dsn = (dsn or os.getenv("WLANGGRAPH_POSTGRES_DSN") or "").strip()
    if not resolved_dsn:
        raise RuntimeError(
            "Postgres checkpointer requires WLANGGRAPH_POSTGRES_DSN "
            "or --checkpoint-dsn."
        )
    return resolved_dsn


def create_checkpointer(
    kind: str | None = None,
    dsn: str | None = None,
) -> BaseCheckpointSaver:
    resolved_kind = resolve_checkpointer_kind(kind)
    if resolved_kind == "memory":
        return InMemorySaver()

    # Postgres checkpointer 更适合 interrupt 之后需要跨进程/跨会话恢复的场景。
    try:
        from langgraph.checkpoint.postgres import PostgresSaver
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool
    except ImportError:
        raise RuntimeError(
            "Postgres checkpointer requires langgraph-checkpoint-postgres "
            'and "psycopg[binary,pool]" to be installed.'
        )

    pool = ConnectionPool(
        conninfo=resolve_postgres_dsn(dsn),
        kwargs={
            "autocommit": True,
            "prepare_threshold": 0,
            "row_factory": dict_row,
        },
        open=True,
    )
    pool.wait()
    _OPEN_POOLS.append(pool)
    checkpointer = PostgresSaver(pool)
    checkpointer.setup()
    return checkpointer


@atexit.register
def _close_open_pools() -> None:
    # 进程退出时主动释放连接池，避免残留连接。
    while _OPEN_POOLS:
        pool = _OPEN_POOLS.pop()
        pool.close()

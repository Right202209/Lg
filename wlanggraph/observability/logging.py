from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def build_trace_event(
    node: str,
    message: str,
    *,
    status: str | None = None,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "node": node,
        "status": status,
        "message": message,
        "details": details or {},
    }


def write_trace_file(trace_path: str, payload: Any) -> None:
    destination = Path(trace_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )

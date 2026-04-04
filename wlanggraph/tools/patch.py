from __future__ import annotations

from collections import OrderedDict
from difflib import unified_diff
from typing import Any

from .filesystem import read_text_file, resolve_workspace_path, write_text_file


class PatchContextMismatchError(ValueError):
    """Raised when a patch operation cannot find its expected context."""


class UnsupportedPatchOperationError(ValueError):
    """Raised when a patch operation is unknown or malformed."""


def build_patch_preview(original: str, updated: str, target_path: str) -> str:
    diff = unified_diff(
        original.splitlines(),
        updated.splitlines(),
        fromfile=target_path,
        tofile=target_path,
        lineterm="",
    )
    return "\n".join(diff)


def _apply_replace_text(content: str, operation: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    old = str(operation.get("old", ""))
    new = str(operation.get("new", ""))
    if not old:
        raise UnsupportedPatchOperationError("replace_text requires a non-empty 'old' value.")

    occurrences = content.count(old)
    if occurrences == 0:
        raise PatchContextMismatchError(
            f"replace_text could not find expected text in {operation['path']}."
        )

    count = operation.get("count")
    applied_count = int(count) if count is not None else occurrences
    updated = content.replace(old, new, applied_count)
    return updated, {"op": "replace_text", "applied_count": min(occurrences, applied_count)}


def _apply_insert(content: str, operation: dict[str, Any], *, before: bool) -> tuple[str, dict[str, Any]]:
    needle = str(operation.get("needle", ""))
    text = str(operation.get("text", ""))
    if not needle:
        raise UnsupportedPatchOperationError("insert operation requires a non-empty 'needle' value.")

    index = content.find(needle)
    if index < 0:
        anchor = "insert_before" if before else "insert_after"
        raise PatchContextMismatchError(f"{anchor} could not find anchor text in {operation['path']}.")

    insert_at = index if before else index + len(needle)
    updated = content[:insert_at] + text + content[insert_at:]
    return updated, {"op": "insert_before" if before else "insert_after", "applied_count": 1}


def _apply_operation(content: str, operation: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    op = str(operation.get("op", ""))
    if op == "replace_text":
        return _apply_replace_text(content, operation)
    if op == "append_text":
        text = str(operation.get("text", ""))
        return content + text, {"op": op, "applied_count": 1}
    if op == "prepend_text":
        text = str(operation.get("text", ""))
        return text + content, {"op": op, "applied_count": 1}
    if op == "write_file":
        updated = str(operation.get("content", ""))
        return updated, {"op": op, "applied_count": 1}
    if op == "insert_after":
        return _apply_insert(content, operation, before=False)
    if op == "insert_before":
        return _apply_insert(content, operation, before=True)
    raise UnsupportedPatchOperationError(f"Unsupported patch operation: {op}")


def apply_patch_plan(
    workspace_root: str,
    operations: list[dict[str, Any]],
    *,
    allow_writes: bool,
    dry_run: bool,
) -> list[dict[str, Any]]:
    if not operations:
        return []

    operations_by_path: OrderedDict[str, list[dict[str, Any]]] = OrderedDict()
    for operation in operations:
        path = str(operation["path"])
        operations_by_path.setdefault(path, []).append(operation)

    results: list[dict[str, Any]] = []
    for relative_path, file_operations in operations_by_path.items():
        try:
            original_content = read_text_file(
                workspace_root,
                relative_path,
                max_bytes=10_000_000,
            )
        except FileNotFoundError:
            original_content = ""

        updated_content = original_content
        operation_summaries: list[dict[str, Any]] = []
        for operation in file_operations:
            updated_content, summary = _apply_operation(updated_content, operation)
            operation_summaries.append(summary)

        write_result = write_text_file(
            workspace_root,
            relative_path,
            updated_content,
            allow_writes=allow_writes,
            dry_run=dry_run,
        )
        resolved_path = resolve_workspace_path(workspace_root, relative_path)
        results.append(
            {
                "path": relative_path,
                "resolved_path": str(resolved_path),
                "status": write_result["status"],
                "bytes": write_result["bytes"],
                "diff": build_patch_preview(original_content, updated_content, relative_path),
                "operations": operation_summaries,
            }
        )
    return results


def apply_text_rewrite(
    workspace_root: str,
    target_path: str,
    updated_content: str,
    *,
    allow_writes: bool,
    dry_run: bool,
) -> dict[str, str | int]:
    try:
        original_content = read_text_file(
            workspace_root,
            target_path,
            max_bytes=10_000_000,
        )
    except FileNotFoundError:
        original_content = ""

    result = write_text_file(
        workspace_root,
        target_path,
        updated_content,
        allow_writes=allow_writes,
        dry_run=dry_run,
    )
    result["diff"] = build_patch_preview(original_content, updated_content, target_path)
    return result

"""Turn contract task results into MCP content blocks."""

from __future__ import annotations

import json
from collections.abc import Iterable

from mcp import types

from .contract import JobTimeoutError, TaskStatus, hint_for


def parse_result_urls(status: TaskStatus) -> list[str]:
    """Decode ``resultJson`` (a JSON-encoded *string*) into result URLs."""
    if not status.result_json:
        return []
    try:
        payload = json.loads(status.result_json)
    except (TypeError, ValueError):
        return []
    if not isinstance(payload, dict):
        return []
    urls = payload.get("resultUrls") or payload.get("result_urls") or []
    if not isinstance(urls, list):
        return []
    return [url for url in urls if isinstance(url, str) and url]


def _data_uri(url: str) -> tuple[str, str] | None:
    if not url.startswith("data:"):
        return None
    header, _, payload = url.partition(",")
    meta = header[len("data:") :]
    if ";base64" not in meta:
        return None
    mime = meta.split(";", 1)[0] or "application/octet-stream"
    return mime, payload


def _media_blocks(url: str, kind: str) -> list[types.ContentBlock]:
    decoded = _data_uri(url)
    if decoded is not None:
        mime, payload = decoded
        if mime.startswith("image/"):
            return [types.ImageContent(type="image", data=payload, mime_type=mime)]
        if mime.startswith("audio/"):
            return [types.AudioContent(type="audio", data=payload, mime_type=mime)]
        return [
            types.TextContent(
                type="text",
                text=f"{kind} result is a {mime} data URI and cannot be rendered inline.",
            )
        ]

    blocks: list[types.ContentBlock] = []
    if kind == "images":
        blocks.append(types.TextContent(type="text", text=f"![result]({url})\n{url}"))
    else:
        blocks.append(types.TextContent(type="text", text=url))
    blocks.append(
        types.ResourceLink(
            type="resource_link",
            name=f"{kind} result",
            uri=url,
        )
    )
    return blocks


def success_blocks(status: TaskStatus, kind: str) -> list[types.ContentBlock]:
    urls = parse_result_urls(status)
    seconds = status.total_seconds
    timing = f" in {seconds:.1f}s" if isinstance(seconds, (int, float)) else ""
    header = f"{kind} task {status.task_id} succeeded{timing}."
    blocks: list[types.ContentBlock] = [types.TextContent(type="text", text=header)]
    if not urls:
        blocks.append(
            types.TextContent(
                type="text",
                text="The server reported success but returned no result URLs.",
            )
        )
    for url in urls:
        blocks.extend(_media_blocks(url, kind))
    if status.clips:
        blocks.append(types.TextContent(type="text", text="Clips:"))
        for clip in status.clips:
            label = f"clip {clip.clip}"
            blocks.append(types.TextContent(type="text", text=f"{label}: {clip.url}"))
            blocks.append(
                types.ResourceLink(
                    type="resource_link",
                    name=label,
                    uri=clip.url,
                )
            )
    return blocks


def failure_blocks(status: TaskStatus) -> list[types.ContentBlock]:
    lines = [f"{status.task_id} failed: {status.fail_code or 'GENERATION_FAILED'}"]
    if status.fail_msg:
        lines.append(status.fail_msg)
    hint = hint_for(status.fail_code)
    if hint:
        lines.append(f"Hint: {hint}")
    return [types.TextContent(type="text", text="\n".join(lines))]


def error_blocks(
    message: str,
    *,
    fail_code: str | None = None,
    code: int | None = None,
) -> list[types.ContentBlock]:
    lines = [message]
    if fail_code:
        lines.append(f"fail_code: {fail_code}")
    if code is not None:
        lines.append(f"code: {code}")
    hint = hint_for(fail_code)
    if hint:
        lines.append(f"Hint: {hint}")
    return [types.TextContent(type="text", text="\n".join(lines))]


def timeout_blocks(error: JobTimeoutError) -> list[types.ContentBlock]:
    progress = ""
    clips_text = ""
    if error.status is not None and error.status.progress is not None:
        progress = f" (last progress: {error.status.progress}%)"
    if error.status is not None and error.status.clips:
        lines = [f"  clip {c.clip}: {c.url}" for c in error.status.clips]
        clips_text = "\nClips ready so far:\n" + "\n".join(lines)
    return [
        types.TextContent(
            type="text",
            text=(
                f"Task {error.task_id} is still running{progress}. "
                f"Use wait_for_task with task_id={error.task_id!r} and "
                f"kind={error.kind!r} to keep waiting, or get_task_status to check it." + clips_text
            ),
        )
    ]


def task_summary(status: TaskStatus) -> str:
    bits = [f"taskId: {status.task_id}", f"state: {status.state}"]
    if status.progress is not None:
        bits.append(f"progress: {status.progress}%")
    if status.elapsed_seconds is not None:
        bits.append(f"elapsed: {status.elapsed_seconds:.1f}s")
    if status.current_node:
        bits.append(f"node: {status.current_node}")
    if status.step is not None and status.total_steps is not None:
        bits.append(f"step: {status.step}/{status.total_steps}")
    if status.fail_code:
        bits.append(f"failCode: {status.fail_code}")
    if status.fail_msg:
        bits.append(f"failMsg: {status.fail_msg}")
    if status.clips:
        bits.append("clips: " + ", ".join(f"clip {c.clip}: {c.url}" for c in status.clips))
    urls = parse_result_urls(status)
    if urls:
        bits.append("resultUrls: " + ", ".join(urls))
    return "\n".join(bits)


def join_lines(lines: Iterable[str]) -> str:
    return "\n".join(line for line in lines if line)

from __future__ import annotations

import base64
import json

from loovie_byo_mcp.contract import JobTimeoutError, TaskStatus
from loovie_byo_mcp.results import (
    error_blocks,
    failure_blocks,
    parse_result_urls,
    success_blocks,
    task_summary,
    timeout_blocks,
)


def make_status(**overrides) -> TaskStatus:
    values = {"taskId": "task_1", "state": "success"}
    values.update(overrides)
    return TaskStatus(**values)


def test_parse_result_urls_handles_json_string() -> None:
    status = make_status(resultJson=json.dumps({"resultUrls": ["https://x/a.png"]}))
    assert parse_result_urls(status) == ["https://x/a.png"]


def test_parse_result_urls_rejects_garbage() -> None:
    assert parse_result_urls(make_status(resultJson="not json")) == []
    assert parse_result_urls(make_status(resultJson='{"resultUrls": "nope"}')) == []
    assert parse_result_urls(make_status()) == []


async def test_success_image_url() -> None:
    blocks = success_blocks(
        make_status(totalSeconds=2.0, resultJson=json.dumps({"resultUrls": ["https://x/a.png"]})),
        "images",
    )
    assert blocks[0].type == "text"
    assert "succeeded in 2.0s" in blocks[0].text  # type: ignore[union-attr]
    assert "![result](https://x/a.png)" in blocks[1].text  # type: ignore[union-attr]
    assert blocks[2].type == "resource_link"


async def test_success_video_url() -> None:
    blocks = success_blocks(
        make_status(resultJson=json.dumps({"resultUrls": ["https://x/a.mp4"]})),
        "videos",
    )
    assert blocks[1].text == "https://x/a.mp4"  # type: ignore[union-attr]
    assert blocks[2].type == "resource_link"


async def test_success_data_uri_image_becomes_image_content() -> None:
    payload = base64.b64encode(b"fake-png").decode()
    blocks = success_blocks(
        make_status(resultJson=json.dumps({"resultUrls": [f"data:image/png;base64,{payload}"]})),
        "images",
    )
    image = blocks[1]
    assert image.type == "image"
    assert image.data == payload  # type: ignore[union-attr]
    assert image.mime_type == "image/png"  # type: ignore[union-attr]


async def test_success_data_uri_audio_becomes_audio_content() -> None:
    payload = base64.b64encode(b"fake-wav").decode()
    blocks = success_blocks(
        make_status(resultJson=json.dumps({"resultUrls": [f"data:audio/wav;base64,{payload}"]})),
        "music",
    )
    assert blocks[1].type == "audio"


async def test_success_data_uri_video_is_text() -> None:
    payload = base64.b64encode(b"fake-mp4").decode()
    blocks = success_blocks(
        make_status(resultJson=json.dumps({"resultUrls": [f"data:video/mp4;base64,{payload}"]})),
        "videos",
    )
    assert blocks[1].type == "text"
    assert "cannot be rendered inline" in blocks[1].text  # type: ignore[union-attr]


async def test_success_without_urls() -> None:
    blocks = success_blocks(make_status(), "images")
    assert "no result URLs" in blocks[1].text  # type: ignore[union-attr]


async def test_failure_blocks_include_code_and_hint() -> None:
    blocks = failure_blocks(
        make_status(state="failed", failCode="MODEL_FILES_MISSING", failMsg="missing x.safetensors")
    )
    text = blocks[0].text  # type: ignore[union-attr]
    assert "MODEL_FILES_MISSING" in text
    assert "missing x.safetensors" in text
    assert "Hint:" in text


async def test_error_blocks_include_hint() -> None:
    blocks = error_blocks("nope", fail_code="MODE_UNSUPPORTED", code=400)
    text = blocks[0].text  # type: ignore[union-attr]
    assert "nope" in text
    assert "fail_code: MODE_UNSUPPORTED" in text
    assert "code: 400" in text
    assert "Hint:" in text


async def test_timeout_blocks_point_at_resume() -> None:
    blocks = timeout_blocks(
        JobTimeoutError("task_1", "videos", make_status(state="processing", progress=42))
    )
    text = blocks[0].text  # type: ignore[union-attr]
    assert "still running" in text
    assert "42%" in text
    assert "wait_for_task" in text


async def test_task_summary() -> None:
    text = task_summary(
        make_status(
            state="processing",
            progress=30,
            elapsedSeconds=5.5,
            currentNode="KSampler",
            step=2,
            totalSteps=10,
        )
    )
    assert "state: processing" in text
    assert "progress: 30%" in text
    assert "node: KSampler" in text
    assert "step: 2/10" in text

from __future__ import annotations

import base64
import json
from pathlib import Path

from tests.fakes import FakeBYO
from tests.fixtures import all_capabilities, empty_capabilities, image_only_capabilities
from tests.mcp_memory import connected_client

ALWAYS_TOOLS = {
    "loovie_health",
    "loovie_capabilities",
    "refresh_capabilities",
    "get_task_status",
    "wait_for_task",
    "upload_file",
}


def text_of(result) -> str:
    return "\n".join(block.text for block in result.content if block.type == "text")


async def tool_names(app) -> set[str]:
    async with connected_client(app.server) as session:
        return {tool.name for tool in (await session.list_tools()).tools}


# --- tool registration -----------------------------------------------------


async def test_all_modalities_register_every_tool(make_app) -> None:
    names = await tool_names(make_app())
    assert names == ALWAYS_TOOLS | {
        "generate_image",
        "generate_video",
        "generate_music",
        "generate_sfx",
        "generate_speech",
        "generate_story",
    }


async def test_image_only_server_registers_only_image_tool(make_app) -> None:
    app = make_app(byo=FakeBYO(image_only_capabilities()))
    names = await tool_names(app)
    assert names == ALWAYS_TOOLS | {"generate_image"}


async def test_empty_server_registers_only_always_tools(make_app) -> None:
    app = make_app(byo=FakeBYO(empty_capabilities()))
    assert await tool_names(app) == ALWAYS_TOOLS


# --- capability-aware schemas ---------------------------------------------


async def test_image_tool_schema_reflects_capabilities(make_app) -> None:
    app = make_app()
    async with connected_client(app.server) as session:
        tools = {tool.name: tool for tool in (await session.list_tools()).tools}
    schema = tools["generate_image"].input_schema
    props = schema["properties"]
    assert props["model"]["enum"] == ["qwen-image-2.1", "ideogram-4.6"]
    assert props["mode"]["enum"] == ["i2i", "t2i"]
    assert props["resolution"]["enum"] == ["1K", "2K"]
    assert props["image_urls"]["maxItems"] == 4
    assert props["mask_url"] is not None
    assert schema["required"] == ["prompt"]


async def test_video_tool_schema_reflects_source_and_reference_modes(make_app) -> None:
    app = make_app()
    async with connected_client(app.server) as session:
        tools = {tool.name: tool for tool in (await session.list_tools()).tools}
    props = tools["generate_video"].input_schema["properties"]
    for field in (
        "start_frame_url",
        "end_frame_url",
        "reference_image_urls",
        "reference_audio_urls",
        "reference_video_urls",
        "source_video_url",
        "retake_start_seconds",
        "extend_side",
        "context_seconds",
        "camera_motion",
        "keep_original_audio",
        "with_audio",
    ):
        assert field in props, field
    assert props["camera_motion"]["enum"] == ["dolly_in", "pan_left", "static"]
    # Generation lengths (4, 5, 6, 8) plus every whole second an extend may add.
    assert props["duration"]["enum"] == list(range(1, 13))


async def test_image_only_schema_omits_reference_fields(make_app) -> None:
    app = make_app(byo=FakeBYO(image_only_capabilities()))
    async with connected_client(app.server) as session:
        tools = {tool.name: tool for tool in (await session.list_tools()).tools}
    props = tools["generate_image"].input_schema["properties"]
    assert "image_urls" not in props
    assert "mask_url" not in props


async def test_story_tool_schema_and_wait_flow(make_app) -> None:
    app = make_app()
    async with connected_client(app.server) as session:
        tools = {tool.name: tool for tool in (await session.list_tools()).tools}
        props = tools["generate_story"].input_schema["properties"]
        assert props["model"]["enum"] == ["h3-motion-story"]
        assert props["variant"]["enum"] == ["official", "turbo"]
        assert props["duration"]["minimum"] == 5
        assert props["duration"]["maximum"] == 120
        assert props["aspect_ratio"]["enum"] == ["16:9", "1:1", "9:16"]

        started = await session.call_tool(
            "generate_story",
            {"prompt": "a fox crosses a frozen stream", "duration": 60, "wait": False},
        )
        text = text_of(started)
        assert "task_stories_1" in text
        assert "kind='stories'" in text

        resumed = await session.call_tool(
            "wait_for_task", {"task_id": "task_stories_1", "kind": "stories"}
        )
        assert "succeeded" in text_of(resumed)
        assert "https://example.com/result.png" in text_of(resumed)


async def test_story_clip_urls_surface_in_status_timeout_and_success(make_app) -> None:
    fake = FakeBYO(all_capabilities())
    clip = {
        "clip": 1,
        "url": "https://example.com/clip1.mp4",
        "filename": "take_001.mp4",
        "subfolder": "Nexus/story_1/video/takes/clip_00001",
    }
    fake.status_script = [
        {"state": "processing", "progress": 40, "clips": [clip]},
        {
            "state": "success",
            "progress": 100,
            "clips": [clip],
            "resultJson": json.dumps({"resultUrls": ["https://example.com/movie.mp4"]}),
        },
    ]
    app = make_app(byo=fake)
    async with connected_client(app.server) as session:
        started = await session.call_tool(
            "generate_story", {"prompt": "a fox", "duration": 5, "wait": False}
        )
        task_id = "task_stories_1"
        assert task_id in text_of(started)

        status = await session.call_tool("get_task_status", {"task_id": task_id})
        status_text = text_of(status)
        assert "clip 1: https://example.com/clip1.mp4" in status_text

    # A fresh task whose wait times out should list the clip ready so far.
    fake2 = FakeBYO(all_capabilities())
    fake2.status_script = [{"state": "processing", "progress": 40, "clips": [clip]}]
    app2 = make_app(byo=fake2)
    async with connected_client(app2.server) as session:
        started = await session.call_tool(
            "generate_story", {"prompt": "a fox", "duration": 5, "wait": False}
        )
        assert "task_stories_1" in text_of(started)
        timed = await session.call_tool(
            "wait_for_task",
            {"task_id": "task_stories_1", "kind": "stories", "timeout_seconds": 0.001},
        )
        timed_text = text_of(timed)
        assert "still running" in timed_text
        assert "Clips ready so far" in timed_text
        assert "https://example.com/clip1.mp4" in timed_text

    # Success output should include the movie and individual clip links.
    fake3 = FakeBYO(all_capabilities())
    fake3.status_script = [
        {"state": "processing", "progress": 40, "clips": [clip]},
        {
            "state": "success",
            "progress": 100,
            "clips": [clip],
            "resultJson": json.dumps({"resultUrls": ["https://example.com/movie.mp4"]}),
        },
    ]
    app3 = make_app(byo=fake3)
    async with connected_client(app3.server) as session:
        result = await session.call_tool("generate_story", {"prompt": "a fox", "duration": 5})
        result_text = text_of(result)
        assert "https://example.com/movie.mp4" in result_text
        assert "clip 1: https://example.com/clip1.mp4" in result_text


async def test_generate_story_end_to_end(make_app) -> None:
    app = make_app()
    async with connected_client(app.server) as session:
        result = await session.call_tool(
            "generate_story",
            {"prompt": "a lantern in the snow", "duration": 30, "aspect_ratio": "16:9"},
        )
    text = text_of(result)
    assert "succeeded" in text
    assert "https://example.com/result.png" in text


# --- generation ------------------------------------------------------------


async def test_generate_image_end_to_end(make_app) -> None:
    app = make_app()
    async with connected_client(app.server) as session:
        result = await session.call_tool("generate_image", {"prompt": "a cat"})
    assert not result.is_error
    text = text_of(result)
    assert "succeeded" in text
    assert "https://example.com/result.png" in text
    assert any(block.type == "resource_link" for block in result.content)


async def test_generate_image_streams_progress(make_app) -> None:
    app = make_app()
    seen: list[tuple[float, float | None, str | None]] = []

    def on_progress(progress: float, total: float | None, message: str | None) -> None:
        seen.append((progress, total, message))

    async with connected_client(app.server) as session:
        await session.call_tool(
            "generate_image",
            {"prompt": "a cat"},
            progress_callback=on_progress,
        )
    assert seen
    assert seen[-1][0] == 100.0
    assert any("processing" in (message or "") for _, _, message in seen)


async def test_generate_image_without_wait_then_resume(make_app) -> None:
    app = make_app()
    async with connected_client(app.server) as session:
        started = await session.call_tool("generate_image", {"prompt": "a cat", "wait": False})
        text = text_of(started)
        assert "taskId task_images_1" in text

        status = await session.call_tool("get_task_status", {"task_id": "task_images_1"})
        assert "state: processing" in text_of(status)

        resumed = await session.call_tool(
            "wait_for_task", {"task_id": "task_images_1", "kind": "images"}
        )
        assert "succeeded" in text_of(resumed)


async def test_wait_for_task_without_known_kind_requires_kind(make_app) -> None:
    app = make_app()
    async with connected_client(app.server) as session:
        result = await session.call_tool("wait_for_task", {"task_id": "unknown"})
    assert "pass kind=" in text_of(result)


async def test_failed_generation_reports_code_and_hint(make_app) -> None:
    fake = FakeBYO(all_capabilities())
    fake.status_script = [
        {"state": "processing", "progress": 10},
        {"state": "failed", "failCode": "EXECUTION_ERROR", "failMsg": "CUDA out of memory"},
    ]
    app = make_app(byo=fake)
    async with connected_client(app.server) as session:
        result = await session.call_tool("generate_video", {"prompt": "a shot", "mode": "t2v"})
    text = text_of(result)
    assert "EXECUTION_ERROR" in text
    assert "CUDA out of memory" in text
    assert "Hint:" in text


async def test_create_error_reports_fail_code(make_app) -> None:
    fake = FakeBYO(all_capabilities())
    fake.create_error = {
        "code": 400,
        "msg": "missing checkpoint",
        "fail_code": "MODEL_FILES_MISSING",
    }
    app = make_app(byo=fake)
    async with connected_client(app.server) as session:
        result = await session.call_tool("generate_image", {"prompt": "a cat"})
    text = text_of(result)
    assert "missing checkpoint" in text
    assert "fail_code: MODEL_FILES_MISSING" in text
    assert "Hint:" in text


async def test_music_sfx_and_speech_generation(make_app) -> None:
    app = make_app()
    async with connected_client(app.server) as session:
        music = await session.call_tool("generate_music", {"prompt": "folk", "duration": 30})
        sfx = await session.call_tool("generate_sfx", {"prompt": "rain"})
        speech = await session.call_tool("generate_speech", {"prompt": "hello there"})
    assert "succeeded" in text_of(music)
    assert "succeeded" in text_of(sfx)
    assert "succeeded" in text_of(speech)


# --- always-on tools -------------------------------------------------------


async def test_health_tool(make_app) -> None:
    app = make_app()
    async with connected_client(app.server) as session:
        result = await session.call_tool("loovie_health", {})
    text = text_of(result)
    assert "status: ok" in text
    assert "phase: ready" in text


async def test_capabilities_tool(make_app) -> None:
    app = make_app()
    async with connected_client(app.server) as session:
        result = await session.call_tool("loovie_capabilities", {})
    text = text_of(result)
    assert "schemaVersion: 3" in text
    assert '"ss_videos"' in text


async def test_refresh_capabilities_tool(make_app) -> None:
    app = make_app()
    async with connected_client(app.server) as session:
        result = await session.call_tool("refresh_capabilities", {})
    text = text_of(result)
    assert "Capabilities refreshed" in text
    assert "images: 2" in text


async def test_upload_file_from_base64(make_app) -> None:
    app = make_app()
    payload = base64.b64encode(b"hello").decode()
    async with connected_client(app.server) as session:
        result = await session.call_tool(
            "upload_file", {"filename": "hello.txt", "data_base64": payload}
        )
    text = text_of(result)
    assert "Uploaded hello.txt" in text
    assert "staged.bin" in text


async def test_upload_file_from_path(make_app, tmp_path: Path) -> None:
    source = tmp_path / "photo.png"
    source.write_bytes(b"\x89PNG\r\n\x1a\n")
    app = make_app()
    async with connected_client(app.server) as session:
        result = await session.call_tool("upload_file", {"path": str(source)})
    assert "Uploaded photo.png" in text_of(result)


async def test_upload_requires_a_source(make_app) -> None:
    app = make_app()
    async with connected_client(app.server) as session:
        result = await session.call_tool("upload_file", {"filename": "x.bin"})
    assert "Provide either path or data_base64" in text_of(result)


# --- resources -------------------------------------------------------------


async def test_resources_are_listed_and_readable(make_app) -> None:
    app = make_app()
    async with connected_client(app.server) as session:
        resources = await session.list_resources()
        uris = {str(resource.uri) for resource in resources.resources}
        assert uris == {"loovie://capabilities", "loovie://health"}

        capabilities = await session.read_resource("loovie://capabilities")
        payload = json.loads(capabilities.contents[0].text)
        assert payload["schemaVersion"] == 3

        health = await session.read_resource("loovie://health")
        assert json.loads(health.contents[0].text)["phase"] == "ready"

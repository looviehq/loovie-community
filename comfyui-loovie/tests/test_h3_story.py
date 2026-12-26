"""H3 Motion Context Story adapter: settings, state building and task loop."""

from __future__ import annotations

import json
from pathlib import Path

from comfyui_loovie import h3_story
from comfyui_loovie.task_store import TaskState, TaskStore

CONFIG = {
    "h3_story": {
        "enabled": True,
        "llm_url": "http://127.0.0.1:8091",
        "llm_model": "qwen4-35b-a3b",
        "chain_prefix": "story",
        "max_duration_seconds": 120,
        "min_duration_seconds": 5,
        "max_clips": 40,
    }
}


def test_story_settings_defaults_and_variants() -> None:
    settings = h3_story.story_settings(CONFIG)
    assert settings["enabled"] is True
    assert settings["frames"] == 124
    assert settings["context_length"] == 22
    assert list(settings["variants"]) == ["official", "turbo"]
    official = settings["variants"]["official"]
    assert official["steps"] == 6
    assert official["shift_video"] == 12.0
    assert official["lora_file"] == "pika_h3_flex_fl2va_comfy_bf16.safetensors"
    turbo = settings["variants"]["turbo"]
    assert turbo["steps"] == 4
    assert turbo["shift_video"] == 6.0


def test_story_disabled_by_default() -> None:
    assert h3_story.story_enabled({}) is False
    assert h3_story.story_enabled(CONFIG) is True


def test_story_settings_managed_llm_command(tmp_path: Path) -> None:
    model = tmp_path / "model.gguf"
    mmproj = tmp_path / "mmproj.gguf"
    model.write_bytes(b"m")
    mmproj.write_bytes(b"p")
    cfg = {
        "h3_story": {
            "enabled": True,
            "llm_mode": "managed",
            "llm_model": "qwen4-35b-a3b",
            "llm_port": 8091,
            "llm_ctx": 24576,
            "llm_model_path": str(model),
            "llm_mmproj_path": str(mmproj),
            "llm_command": [
                "llama-server",
                "--port",
                "{port}",
                "--ctx-size",
                "{ctx}",
                "--model",
                "{model}",
                "--mmproj",
                "{mmproj}",
                "--alias",
                "{alias}",
            ],
        }
    }
    settings = h3_story.story_settings(cfg)
    assert settings["llm_mode"] == "managed"
    assert settings["llm_port"] == 8091
    cmd = h3_story.render_llm_command(settings)
    assert cmd == [
        "llama-server",
        "--port",
        "8091",
        "--ctx-size",
        "24576",
        "--model",
        str(model),
        "--mmproj",
        str(mmproj),
        "--alias",
        "qwen4-35b-a3b",
    ]


def test_render_llm_command_validates_required_files(tmp_path: Path) -> None:
    settings = h3_story.story_settings(
        {
            "h3_story": {
                "enabled": True,
                "llm_mode": "managed",
                "llm_model_path": str(tmp_path / "missing.gguf"),
                "llm_command": ["llama-server", "--model", "{model}"],
            }
        }
    )
    try:
        h3_story.render_llm_command(settings)
    except h3_story.StoryError as exc:
        assert "not found" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("expected missing model error")


def test_render_llm_command_requires_command() -> None:
    settings = h3_story.story_settings({"h3_story": {"enabled": True, "llm_mode": "managed"}})
    try:
        h3_story.render_llm_command(settings)
    except h3_story.StoryError as exc:
        assert "llm_command is empty" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("expected empty command error")


def test_story_model_descriptor() -> None:
    desc = h3_story.story_model_descriptor(CONFIG)
    assert desc["id"] == "h3-motion-story"
    assert desc["capabilities"] == ["t2v"]
    assert desc["resolution"] == ["480p"]
    assert "16:9" in desc["aspectRatios"]
    assert desc["maxDurationSeconds"] == 120
    assert [v["id"] for v in desc["variants"]] == ["official", "turbo"]
    assert desc["variants"][0]["default"] is True
    assert desc["variants"][1]["draft"] is True


def test_clips_for_duration_minute_and_short() -> None:
    assert h3_story.clips_for_duration(5, 124, 22, 40) == 1
    assert h3_story.clips_for_duration(10, 124, 22, 40) == 3
    assert h3_story.clips_for_duration(60, 124, 22, 40) == 14
    assert h3_story.clips_for_duration(60, 124, 22, 4) == 4


def test_build_clip_state_matches_nexus_panel() -> None:
    settings = h3_story.story_settings(CONFIG)
    variant = settings["variants"]["official"]
    state = h3_story.build_clip_state(
        settings,
        variant,
        chain="story_task",
        clip=3,
        clips_total=14,
        idea="a fox in snow",
        aspect_ratio="16:9",
        resolution="480p",
        seed=100,
    )
    assert state["prompt_mode"] == "story"
    assert state["story"]["idea"] == "a fox in snow"
    assert state["story"]["clips"] == 14
    assert state["clip_index"] == 3
    assert state["chain_folder"] == "story_task"
    assert state["width"] == 864
    assert state["height"] == 480
    assert state["steps"] == 6
    assert state["seed"] == 102
    assert state["user_prompt"] == ""
    assert state["lr_refine"] is True
    assert state["loras"][0]["name"] == "pika_h3_flex_fl2va_comfy_bf16.safetensors"
    shift = state["patches"]["sigma_shift"]
    assert shift["custom"] is True
    assert shift["shift_video"] == 12.0


def test_dimensions_for_aspect_ratio() -> None:
    assert h3_story.dimensions_for("16:9", "480p") == (864, 480)
    assert h3_story.dimensions_for("9:16", "480p") == (480, 864)
    assert h3_story.dimensions_for("1:1", "480p") == (480, 480)


def test_run_story_task_success(monkeypatch, tmp_path: Path) -> None:
    store = TaskStore.get_instance()
    task = store.create_task(prompt="a fox", aspect_ratio="16:9", workflow_name="h3-motion-story")
    submitted: list[dict] = []

    monkeypatch.setattr(h3_story, "configure_nexus_prefs", lambda *_a, **_k: None)

    def fake_submit(comfy_url: str, payload: str, clip: int) -> str:
        state = json.loads(payload)
        submitted.append(state)
        path = Path(h3_story.clip_video_file(str(tmp_path), state["chain_folder"], clip))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"clip")
        return f"prompt-{clip}"

    monkeypatch.setattr(h3_story, "submit_clip", fake_submit)
    monkeypatch.setattr(h3_story, "wait_for_prompt", lambda *_a, **_k: None)
    monkeypatch.setattr(
        h3_story,
        "assemble_movie",
        lambda clips, dst: Path(dst).write_bytes(b"movie"),
    )
    settings = h3_story.story_settings(CONFIG)
    h3_story.run_story_task(
        task.task_id,
        settings,
        chain="story_test",
        idea="a fox in snow",
        clips_total=2,
        variant_id="official",
        aspect_ratio="16:9",
        resolution="480p",
        seed=7,
        comfy_url="http://127.0.0.1:8188",
        output_base_url="http://127.0.0.1:8188",
        output_dir=str(tmp_path),
    )
    done = store.get_task(task.task_id)
    assert done is not None
    assert done.state == TaskState.SUCCESS
    assert done.result_url is not None
    assert "/view?" in done.result_url
    assert "story_movie.mp4" in done.result_url
    assert done.result_json is not None
    result = json.loads(done.result_json)
    assert result["clipCount"] == 2
    assert len(result["clips"]) == 2
    assert len(done.story_clips) == 2
    assert [c["clip"] for c in done.story_clips] == [1, 2]
    assert [s["clip_index"] for s in submitted] == [1, 2]
    assert submitted[0]["seed"] == 7
    assert submitted[1]["seed"] == 8


def test_run_story_task_publishes_clips_incrementally(monkeypatch, tmp_path: Path) -> None:
    store = TaskStore.get_instance()
    task = store.create_task(prompt="a fox", aspect_ratio="16:9", workflow_name="h3-motion-story")
    seen: list[int] = []
    original_update = store.update_task

    def spy(task_id: str, **kwargs: object) -> None:
        clips = kwargs.get("story_clips")
        if isinstance(clips, list):
            seen.append(len(clips))
        original_update(task_id, **kwargs)

    monkeypatch.setattr(store, "update_task", spy)
    monkeypatch.setattr(h3_story, "configure_nexus_prefs", lambda *_a, **_k: None)

    def fake_submit(_comfy_url: str, payload: str, clip: int) -> str:
        state = json.loads(payload)
        path = Path(h3_story.clip_video_file(str(tmp_path), state["chain_folder"], clip))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"clip")
        return f"prompt-{clip}"

    monkeypatch.setattr(h3_story, "submit_clip", fake_submit)
    monkeypatch.setattr(h3_story, "wait_for_prompt", lambda *_a, **_k: None)
    monkeypatch.setattr(h3_story, "assemble_movie", lambda _clips, dst: Path(dst).write_bytes(b"m"))
    settings = h3_story.story_settings(CONFIG)
    h3_story.run_story_task(
        task.task_id,
        settings,
        chain="story_live",
        idea="a fox",
        clips_total=2,
        variant_id="official",
        aspect_ratio="16:9",
        resolution="480p",
        seed=1,
        comfy_url="http://127.0.0.1:8188",
        output_base_url="http://127.0.0.1:8188",
        output_dir=str(tmp_path),
    )
    assert seen == [1, 2]
    done = store.get_task(task.task_id)
    assert done is not None and done.state == TaskState.SUCCESS
    assert len(done.story_clips) == 2


def test_run_story_task_managed_llm_lifecycle(monkeypatch, tmp_path: Path) -> None:
    store = TaskStore.get_instance()
    task = store.create_task(prompt="a fox", aspect_ratio="16:9", workflow_name="h3-motion-story")
    events: list[object] = []

    class FakeManaged:
        def acquire(self) -> str:
            events.append("acquire")
            return "http://127.0.0.1:8091"

        def release(self) -> None:
            events.append("release")

    monkeypatch.setattr(h3_story, "managed_llm", lambda _settings: FakeManaged())
    monkeypatch.setattr(h3_story, "read_nexus_prefs", lambda _url: {"own_server": False})
    monkeypatch.setattr(
        h3_story,
        "restore_nexus_llm_prefs",
        lambda _url, old: events.append(("restore", old)),
    )
    seen_urls: list[str] = []

    def fake_prefs(_comfy_url: str, settings: dict[str, object]) -> None:
        seen_urls.append(str(settings.get("llm_url")))

    monkeypatch.setattr(h3_story, "configure_nexus_prefs", fake_prefs)

    def fake_submit(_comfy_url: str, payload: str, clip: int) -> str:
        state = json.loads(payload)
        path = Path(h3_story.clip_video_file(str(tmp_path), state["chain_folder"], clip))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"clip")
        return f"prompt-{clip}"

    monkeypatch.setattr(h3_story, "submit_clip", fake_submit)
    monkeypatch.setattr(h3_story, "wait_for_prompt", lambda *_a, **_k: None)
    monkeypatch.setattr(h3_story, "assemble_movie", lambda _clips, dst: Path(dst).write_bytes(b"m"))
    cfg = {
        "h3_story": {
            "enabled": True,
            "llm_mode": "managed",
            "llm_model": "qwen4-35b-a3b",
            "llm_port": 8091,
            "llm_model_path": "/tmp/unused.gguf",
            "llm_command": ["true"],
        }
    }
    settings = h3_story.story_settings(cfg)
    h3_story.run_story_task(
        task.task_id,
        settings,
        chain="story_managed",
        idea="a fox",
        clips_total=1,
        variant_id="official",
        aspect_ratio="16:9",
        resolution="480p",
        seed=1,
        comfy_url="http://127.0.0.1:8188",
        output_base_url="http://127.0.0.1:8188",
        output_dir=str(tmp_path),
    )
    done = store.get_task(task.task_id)
    assert done is not None and done.state == TaskState.SUCCESS
    assert events == ["acquire", ("restore", {"own_server": False}), "release"]
    assert seen_urls == ["http://127.0.0.1:8091"]


def test_run_story_task_failure(monkeypatch) -> None:
    store = TaskStore.get_instance()
    task = store.create_task(prompt="x", aspect_ratio="16:9", workflow_name="h3-motion-story")

    monkeypatch.setattr(
        h3_story,
        "configure_nexus_prefs",
        lambda *_a, **_k: (_ for _ in ()).throw(h3_story.StoryError("LLM offline")),
    )
    settings = h3_story.story_settings(CONFIG)
    h3_story.run_story_task(
        task.task_id,
        settings,
        chain="story_fail",
        idea="x",
        clips_total=1,
        variant_id="official",
        aspect_ratio="16:9",
        resolution="480p",
        seed=1,
        comfy_url="http://127.0.0.1:8188",
        output_base_url="http://127.0.0.1:8188",
    )
    failed = store.get_task(task.task_id)
    assert failed is not None
    assert failed.state == TaskState.FAILED
    assert failed.fail_code == "STORY_ERROR"
    assert "LLM offline" in (failed.error_message or "")

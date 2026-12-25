"""Loovie Music Input node tests.

The route layer injects the music request body into this node and the YuE2
graph reads its outputs. These tests pin the output contract so a graph
wired against it (the `mode`/`abc_enabled` split in particular) can never
drift when the body handling changes.
"""

from __future__ import annotations

import json
from pathlib import Path

from comfyui_loovie.nodes.loovie_music_input import LoovieMusicInput

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_music_input_declares_seven_outputs() -> None:
    node = LoovieMusicInput()
    assert LoovieMusicInput.RETURN_NAMES == (
        "prompt",
        "lyrics",
        "abc_enabled",
        "seed",
        "duration",
        "mode",
        "score",
    )
    assert node.build("style", "lyrics", False, 7, 120.0, "X:1") == (
        "style",
        "lyrics",
        True,
        7,
        120.0,
        "full",
        "X:1",
    )


def test_music_input_instrumental_disables_abc_and_sets_mode_off() -> None:
    """Instrumental renders skip the ABC plan and generate without a plan."""
    _, _, abc_enabled, _, _, mode, _ = LoovieMusicInput().build("lofi beat", "", True, -1, 60.0)
    assert abc_enabled is False
    assert mode == "off"


def test_music_input_instrumental_folds_the_upstream_style_directive() -> None:
    """YuE2 is a song model: the style itself has to forbid vocals."""
    style, _, _, _, _, _, _ = LoovieMusicInput().build(
        "warm lofi piano, 80 bpm", "", True, -1, 60.0
    )
    assert style.startswith("Instrumental, warm lofi piano, 80 bpm")
    for condition in ("no vocals", "no singing", "no choir", "no spoken words"):
        assert condition in style


def test_music_input_instrumental_never_sings_supplied_lyrics() -> None:
    """The flag wins over a lyric sheet: nothing is sung on an instrumental."""
    _, lyrics, _, _, _, _, _ = LoovieMusicInput().build(
        "lofi beat", "[Verse]\nsome words", True, -1, 60.0
    )
    assert lyrics == ""


def test_music_input_instrumental_style_is_idempotent() -> None:
    """Re-running the directive never doubles it up."""
    first, _, _, _, _, _, _ = LoovieMusicInput().build("lofi beat", "", True, -1, 60.0)
    second, _, _, _, _, _, _ = LoovieMusicInput().build(first, "", True, -1, 60.0)
    assert first == second
    assert second.lower().count("no vocals") == 1


def test_music_input_instrumental_with_empty_style_still_gets_a_style() -> None:
    style, _, _, _, _, _, _ = LoovieMusicInput().build("", "", True, -1, 60.0)
    assert style.startswith("Instrumental, expressive instrumental music")


def test_music_input_leaves_a_vocal_request_untouched() -> None:
    """Non-instrumental requests pass style and lyrics through verbatim."""
    style, lyrics, abc_enabled, _, _, mode, _ = LoovieMusicInput().build(
        "warm lofi piano", "[Verse]\nwords", False, -1, 60.0
    )
    assert style == "warm lofi piano"
    assert lyrics == "[Verse]\nwords"
    assert abc_enabled is True
    assert mode == "full"


def test_music_input_casts_seed_and_duration() -> None:
    _, _, _, seed, duration, _, _ = LoovieMusicInput().build("style", "", False, 3, 90)
    assert seed == 3
    assert isinstance(seed, int)
    assert duration == 90.0
    assert isinstance(duration, float)


def test_music_input_passes_the_score_through() -> None:
    *_, score = LoovieMusicInput().build("style", "", False, -1, 60.0, "X:1\nK:C")
    assert score == "X:1\nK:C"


def test_registered_workflows_inject_into_music_input_node() -> None:
    """Every shipped music graph carries a `LoovieMusicInput` node to inject into."""
    for name in (
        "yue2_t2m_fast.json",
        "ace_music_flash_t2m.json",
        "ace_music_flash_cover.json",
        "ace_music_flash_cover_audio.json",
    ):
        workflow = json.loads((REPO_ROOT / "workflows" / name).read_text())
        classes = {node["class_type"] for node in workflow.values()}
        assert "LoovieMusicInput" in classes, name


def test_ace_music_flash_cover_follows_the_supplied_score() -> None:
    """The cover graph feeds `LoovieMusicInput.score` to the encoder's `abc`."""
    workflow = json.loads((REPO_ROOT / "workflows" / "ace_music_flash_cover.json").read_text())
    input_id = next(
        node_id for node_id, node in workflow.items() if node["class_type"] == "LoovieMusicInput"
    )
    by_class = {node["class_type"]: node for node in workflow.values()}
    encoder = by_class["TextEncodeAceMusicFlash"]["inputs"]
    assert encoder["abc"] == [input_id, 6]
    assert encoder["use_abc"] is False
    assert encoder["plan_mode"] == "generate"
    # The cover graph relies on the caller's score, so it has no ABC writer.
    assert "AceMusicFlashGenerateABC" not in by_class


def test_ace_music_flash_cover_audio_wires_sheetsage2_into_the_encoder() -> None:
    """The audio cover graph transcribes the source song and follows that ABC."""
    workflow = json.loads(
        (REPO_ROOT / "workflows" / "ace_music_flash_cover_audio.json").read_text()
    )
    input_id = next(
        node_id for node_id, node in workflow.items() if node["class_type"] == "LoovieMusicInput"
    )
    by_class = {node["class_type"]: node for node in workflow.values()}
    audio_id = next(
        node_id for node_id, node in workflow.items() if node["class_type"] == "LoovieCoverAudio"
    )
    loader = by_class["AudioEncoderLoader"]["inputs"]
    assert loader["audio_encoder_name"] == "sheetsage2_bf16.safetensors"
    transcriber = by_class["SheetSage2AudioToABC"]["inputs"]
    assert transcriber["audio"] == [audio_id, 0]
    assert transcriber["mode"] == "full"
    encoder = by_class["TextEncodeAceMusicFlash"]["inputs"]
    assert encoder["abc"] == [
        next(
            node_id
            for node_id, node in workflow.items()
            if node["class_type"] == "SheetSage2AudioToABC"
        ),
        0,
    ]
    assert encoder["use_abc"] is False
    assert encoder["caption"] == [input_id, 0]
    assert encoder["lyrics"] == [input_id, 1]


def test_ace_music_flash_graph_wires_caption_lyrics_duration_and_seed() -> None:
    """The ACE graph reads the request from `LoovieMusicInput`, not literals."""
    workflow = json.loads((REPO_ROOT / "workflows" / "ace_music_flash_t2m.json").read_text())
    input_id = next(
        node_id for node_id, node in workflow.items() if node["class_type"] == "LoovieMusicInput"
    )
    by_class = {node["class_type"]: node for node in workflow.values()}

    loader = by_class["CheckpointLoaderSimple"]
    assert loader["inputs"]["ckpt_name"] == "ace_music_v1_flash_int8_convrot.safetensors"

    for class_type in ("AceMusicFlashGenerateABC", "TextEncodeAceMusicFlash"):
        inputs = by_class[class_type]["inputs"]
        assert inputs["caption"] == [input_id, 0]
        assert inputs["lyrics"] == [input_id, 1]
        assert inputs["seed"] == [input_id, 3]
        assert inputs["duration"] == [input_id, 4]

    sampler = by_class["KSampler"]["inputs"]
    assert sampler["sampler_name"] == "ab3"
    assert sampler["steps"] == 15
    assert sampler["cfg"] == 1

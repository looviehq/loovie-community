"""LongCat-Video-Avatar 1.6: model descriptor, graph wiring and audio adapter."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from comfyui_loovie.helpers.model_files import missing_model_files
from comfyui_loovie.models import available_models
from comfyui_loovie.nodes.loovie_avatar_audio import LoovieAvatarAudio

WORKFLOWS_DIR = Path(__file__).resolve().parents[1] / "workflows"
WORKFLOW = "longcat-avatar-1-6-distilled"


def _load() -> dict[str, Any]:
    return json.loads((WORKFLOWS_DIR / f"{WORKFLOW}.json").read_text())


def test_longcat_avatar_is_an_audio_driven_ref2v_model() -> None:
    models = available_models({}, [WORKFLOW])
    spec = next(m for m in models if m.id == "longcat-avatar-1.6")
    assert spec.modality == "video"
    assert spec.capabilities == ("ref2v",)
    assert spec.max_reference_images == 1
    assert spec.max_reference_audios == 1
    assert spec.max_reference_videos == 0
    assert spec.audio == "always"
    assert spec.workflows[("ref2v", "distilled")] == WORKFLOW
    # The speech decides the length, but the contract requires a non-empty
    # duration list: 4 s floor (one 93-frame segment) to 30 s nominal.
    assert spec.durations[0] == 4
    assert spec.durations[-1] == 30


def test_graph_wires_image_audio_and_the_avatar_node() -> None:
    workflow = _load()
    avatar = workflow["32"]
    assert avatar["class_type"] == "LongCatAvatarVideo"
    inputs = avatar["inputs"]
    assert inputs["model"] == ["20", 0]
    assert inputs["positive"] == ["23", 0]
    assert inputs["vae"] == ["22", 0]
    assert inputs["audio_features"] == ["31", 0]
    assert inputs["audio"] == ["30", 0]
    assert inputs["start_image"] == ["12", 0]
    assert inputs["dmd_lora"] == "longcat_video_avatar_1.6_dmd_lora_bf16.safetensors"
    assert inputs["opsd_lora"] == "longcat_video_avatar_1.6_opsd_lora_bf16.safetensors"

    assert workflow["20"]["class_type"] == "LongCatAvatarModelLoader"
    assert workflow["24"]["class_type"] == "AudioEncoderLoader"
    assert workflow["31"]["class_type"] == "LongCatAvatarAudioEncode"
    assert workflow["40"]["inputs"]["video"] == ["32", 0]


def test_audio_adapter_picks_the_first_clip() -> None:
    first = {"waveform": "a", "sample_rate": 16000}
    second = {"waveform": "b", "sample_rate": 16000}
    assert LoovieAvatarAudio().pick(audios=[first, second], audio_count=2) == (first,)


def test_audio_adapter_refuses_a_request_without_speech() -> None:
    with pytest.raises(ValueError, match="speech clip"):
        LoovieAvatarAudio().pick(audios=[], audio_count=0)


def test_audio_encoder_is_a_tracked_model_file() -> None:
    graph = {
        "1": {
            "class_type": "AudioEncoderLoader",
            "inputs": {"audio_encoder_name": "whisper_large_v3_encoder_fp16.safetensors"},
        }
    }
    missing = missing_model_files(graph, listing={"audio_encoders": set()})
    assert [item.filename for item in missing] == ["whisper_large_v3_encoder_fp16.safetensors"]
    assert missing[0].folders == ("audio_encoders",)

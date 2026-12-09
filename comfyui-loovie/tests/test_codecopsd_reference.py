"""CodecOPSD ref2v wiring: the Loovie adapter and the shipped graph.

The CodecOPSD encode node comes from the `ComfyUI-CodecOPSD` pack, so the
adapter resolves it from ComfyUI's `NODE_CLASS_MAPPINGS` at call time. These
tests stand in a fake `nodes` module to check the delegation contract, and read
the shipped workflow JSON so the graph cannot drift from the node's inputs.
"""

from __future__ import annotations

import json
import sys
import types
from pathlib import Path
from typing import Any

import pytest

from comfyui_loovie.nodes.loovie_h3_reference_codecopsd import (
    LoovieH3ReferenceToVideoCodecOPSD,
    _codecopsd_encode_node,
)

WORKFLOWS_DIR = Path(__file__).resolve().parents[1] / "workflows"
WORKFLOW_NAME = "pika-flex-ref2v-codecopsd"


class _FakeResult:
    def __init__(self, result: tuple[Any, Any]) -> None:
        self.result = result


def _fake_pack(captured: dict[str, Any]) -> types.ModuleType:
    class FakeEncode:
        @classmethod
        def execute(cls, **kwargs: Any) -> _FakeResult:
            captured.update(kwargs)
            return _FakeResult(("cond", "latent"))

    module = types.ModuleType("nodes")
    module.NODE_CLASS_MAPPINGS = {"CodecOPSDRef2VAEncode": FakeEncode}  # type: ignore[attr-defined]
    return module


def _images(count: int) -> _Images:
    return _Images(count)


class _Images:
    """Stand-in for the stacked IMAGE batch (conftest stubs numpy)."""

    def __init__(self, count: int) -> None:
        self.shape = (count, 2, 2, 3)
        self._slots = [f"image-{index}" for index in range(count)]

    def __getitem__(self, item: slice) -> list[str]:
        return self._slots[item]


def test_adapter_builds_numbered_reference_maps(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}
    monkeypatch.setitem(sys.modules, "nodes", _fake_pack(captured))

    result = LoovieH3ReferenceToVideoCodecOPSD().build(
        clip=None,
        vae=None,
        audio_vae=None,
        prompt="p",
        width=1344,
        height=768,
        length=124,
        images=_images(2),
        image_count=2,
        audios=[{"waveform": "a"}],
        audio_count=1,
        videos=["clip1", "clip2"],
        video_count=2,
        codec_pruning="priority",
        drop_rate=75,
        vlm_drop=False,
    )

    assert result == ("cond", "latent")
    assert set(captured["ref_images"]) == {"ref_image_0", "ref_image_1"}
    assert set(captured["ref_videos"]) == {"ref_video_1", "ref_video_2"}
    assert captured["ref_audios"] == {"ref_audio_1": {"waveform": "a"}}
    assert captured["codec_pruning"] == "priority"
    assert captured["drop_rate"] == 75
    assert captured["vlm_drop"] is False


def test_adapter_caps_references_at_the_h3_maximum(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}
    monkeypatch.setitem(sys.modules, "nodes", _fake_pack(captured))

    LoovieH3ReferenceToVideoCodecOPSD().build(
        clip=None,
        vae=None,
        audio_vae=None,
        prompt="p",
        width=1344,
        height=768,
        length=124,
        images=_images(12),
        image_count=12,
        audios=[{"waveform": n} for n in range(5)],
        audio_count=5,
        videos=list("abcde"),
        video_count=5,
    )

    assert len(captured["ref_images"]) == 9
    assert len(captured["ref_audios"]) == 3
    assert len(captured["ref_videos"]) == 3


def test_adapter_explains_a_missing_codecopsd_pack(monkeypatch: pytest.MonkeyPatch) -> None:
    module = types.ModuleType("nodes")
    module.NODE_CLASS_MAPPINGS = {}  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "nodes", module)

    with pytest.raises(RuntimeError, match="ComfyUI-CodecOPSD"):
        _codecopsd_encode_node()


def test_shipped_graph_wires_the_codecopsd_nodes() -> None:
    workflow = json.loads((WORKFLOWS_DIR / f"{WORKFLOW_NAME}.json").read_text())

    reference = workflow["40"]
    assert reference["class_type"] == "LoovieH3ReferenceToVideoCodecOPSD"
    inputs = reference["inputs"]
    assert inputs["images"] == ["12", 0]
    assert inputs["image_count"] == ["12", 2]
    assert inputs["audios"] == ["13", 0]
    assert inputs["audio_count"] == ["13", 1]
    assert inputs["videos"] == ["14", 0]
    assert inputs["video_count"] == ["14", 1]
    assert inputs["codec_pruning"] == "default"
    assert inputs["vlm_precision"] == "bf16"

    lora = workflow["25"]
    assert lora["class_type"] == "CodecOPSDLoRA"
    assert lora["inputs"]["lora_name"] == "codecopsd_minimax_h3_ref2va.safetensors"
    # The scheduler and guider must read the CodecOPSD-patched model.
    assert workflow["42"]["inputs"]["model"] == ["25", 0]
    assert workflow["43"]["inputs"]["model"] == ["25", 0]

    unet = workflow["20"]["inputs"]["unet_name"]
    assert unet == "minimax_h3_ref2va_pruned_int8_convrot.safetensors"


def test_extra_graph_uses_tae_sol_vae_sparse_and_sage() -> None:
    workflow = json.loads((WORKFLOWS_DIR / "pika-flex-ref2v-codecopsd-extra.json").read_text())

    encode_vae = workflow["23"]["inputs"]["vae_name"]
    decode_vae = workflow["27"]["inputs"]["vae_name"]
    assert encode_vae == "taeh3.safetensors"
    assert decode_vae == "minimax_h3_sol_vae_fp16.safetensors"
    assert workflow["46"]["inputs"]["vae"] == ["27", 0]
    assert workflow["40"]["inputs"]["vae"] == ["23", 0]

    # UNET -> Pika LoRA -> Sol-Attn -> CodecOPSD LoRA -> guider.
    assert workflow["26"]["class_type"] == "BlockSparseAttention"
    assert workflow["26"]["inputs"]["model"] == ["21", 0]
    assert workflow["26"]["inputs"]["selection"] == "sol-attn"
    assert workflow["25"]["inputs"]["model"] == ["26", 0]
    assert workflow["25"]["inputs"]["sage_attention"] is True
    assert workflow["43"]["inputs"]["model"] == ["25", 0]

    assert workflow["41"]["inputs"]["sampler_name"] == "lcm"
    assert workflow["42"]["inputs"]["sigmas"].split(", ")[0] == "1.0"
    assert workflow["49"]["class_type"] == "FastSaveVideoCodecOPSD"


def test_video_preset_uses_priority_pruning_at_90_percent() -> None:
    workflow = json.loads((WORKFLOWS_DIR / "pika-flex-ref2v-codecopsd-video.json").read_text())
    inputs = workflow["40"]["inputs"]
    assert inputs["codec_pruning"] == "priority"
    assert inputs["drop_rate"] == 90

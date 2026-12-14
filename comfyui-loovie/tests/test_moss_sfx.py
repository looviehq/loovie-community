"""Unit tests for the optional MOSS SoundEffect node."""

from __future__ import annotations

import sys
import types

import pytest

from comfyui_loovie.nodes import loovie_moss_sfx
from comfyui_loovie.nodes.loovie_moss_sfx import LoovieMossSfx


class _FakeAudio:
    def detach(self) -> _FakeAudio:
        return self

    def float(self) -> _FakeAudio:
        return self

    def cpu(self) -> _FakeAudio:
        return self


class _FakePipeline:
    sample_rate = 48_000
    loads = 0

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        return _FakeAudio()


@pytest.fixture
def fake_moss(monkeypatch: pytest.MonkeyPatch) -> _FakePipeline:
    pipeline = _FakePipeline()
    module = types.ModuleType("moss_soundeffect_v2")

    class Pipeline:
        @staticmethod
        def from_pretrained(model_id, torch_dtype=None, device=None):
            _FakePipeline.loads += 1
            pipeline.model_id = model_id
            pipeline.device = device
            return pipeline

    module.MossSoundEffectPipeline = Pipeline  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "moss_soundeffect_v2", module)
    monkeypatch.setattr(loovie_moss_sfx, "_PIPELINE", None)
    monkeypatch.setattr(loovie_moss_sfx, "_PIPELINE_KEY", None)
    _FakePipeline.loads = 0
    return pipeline


def test_generate_returns_comfy_audio(fake_moss: _FakePipeline) -> None:
    (audio,) = LoovieMossSfx().generate(
        prompt="rain on a roof",
        seconds=5.0,
        seed=7,
        steps=20,
        cfg_scale=4.0,
        dtype="bfloat16",
        device="cuda",
    )
    assert audio == {"waveform": audio["waveform"], "sample_rate": 48_000}
    assert fake_moss.calls[0] == {
        "prompt": "rain on a roof",
        "seconds": 5.0,
        "num_inference_steps": 20,
        "cfg_scale": 4.0,
        "seed": 7,
    }


def test_pipeline_is_cached_across_calls(fake_moss: _FakePipeline) -> None:
    node = LoovieMossSfx()
    for _ in range(3):
        node.generate(
            prompt="x", seconds=2.0, seed=1, steps=5, cfg_scale=1.0, dtype="bfloat16", device="cuda"
        )
    assert _FakePipeline.loads == 1


def test_negative_seed_is_randomised(fake_moss: _FakePipeline) -> None:
    LoovieMossSfx().generate(
        prompt="x", seconds=2.0, seed=-1, steps=5, cfg_scale=1.0, dtype="bfloat16", device="cuda"
    )
    assert fake_moss.calls[0]["seed"] >= 0


def test_missing_dependency_is_a_clear_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delitem(sys.modules, "moss_soundeffect_v2", raising=False)
    monkeypatch.setattr(loovie_moss_sfx, "_PIPELINE", None)
    monkeypatch.setattr(loovie_moss_sfx, "_PIPELINE_KEY", None)
    with pytest.raises(RuntimeError, match="not installed"):
        LoovieMossSfx().generate(
            prompt="x", seconds=2.0, seed=1, steps=5, cfg_scale=1.0, dtype="bfloat16", device="cuda"
        )

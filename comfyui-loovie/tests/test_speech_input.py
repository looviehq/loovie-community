"""LoovieSpeechInput contract: the values the VoxCPM2 graph consumes."""

from __future__ import annotations

from pathlib import Path

import pytest

from comfyui_loovie.nodes import loovie_audio_input, loovie_cover_audio
from comfyui_loovie.nodes.loovie_speech_input import LoovieSpeechInput
from comfyui_loovie.nodes.loovie_voxcpm_tts import (
    _compose_text,
    _resolve_reference,
    _validate_reference_duration,
)


def test_speech_input_forwards_prompt_voice_reference_seed_duration() -> None:
    out = LoovieSpeechInput().build(
        prompt="Hello there.",
        voice="warm female voice",
        seed=7,
        duration=4.5,
        reference_audio="http://example.test/ref.wav",
    )
    assert out == ("Hello there.", "warm female voice", "http://example.test/ref.wav", 7, 4.5)


def test_reference_defaults_to_empty_and_values_are_coerced() -> None:
    out = LoovieSpeechInput().build("x", "", 3, 4)  # type: ignore[arg-type]
    assert out[2] == ""
    assert isinstance(out[3], int)
    assert isinstance(out[4], float)


def test_voice_description_is_wrapped_only_when_present() -> None:
    assert _compose_text("Hi.", "calm voice", False) == "(calm voice)Hi."
    assert _compose_text("Hi.", "  ", False) == "Hi."


def test_resolve_reference_passes_through_local_paths() -> None:
    assert _resolve_reference(" /tmp/ref.wav ") == "/tmp/ref.wav"
    assert _resolve_reference("") == ""


def test_resolve_reference_uses_safe_public_audio_download(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    expected = Path("/tmp/downloaded-ref.wav")

    def fake_download(url: str) -> Path:
        calls.append(url)
        return expected

    monkeypatch.setattr(loovie_cover_audio, "_download_public_audio", fake_download)
    assert _resolve_reference("https://api.example/v1/files/ref.wav?token=t") == str(expected)
    assert calls == ["https://api.example/v1/files/ref.wav?token=t"]


def test_validate_reference_duration_rejects_clips_over_the_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeWaveform:
        def __init__(self, samples: int) -> None:
            self.shape = (1, 1, samples)

    monkeypatch.setattr(
        loovie_audio_input,
        "_load_audio",
        lambda _path: {"waveform": FakeWaveform(61 * 8000), "sample_rate": 8000},
    )
    with pytest.raises(ValueError, match="maximum is 60s"):
        _validate_reference_duration("/tmp/long.wav")

    monkeypatch.setattr(
        loovie_audio_input,
        "_load_audio",
        lambda _path: {"waveform": FakeWaveform(10 * 8000), "sample_rate": 8000},
    )
    _validate_reference_duration("/tmp/ok.wav")
    _validate_reference_duration("")

"""LoovieSpeechInput contract: the values the VoxCPM2 graph consumes."""

from __future__ import annotations

from comfyui_loovie.nodes.loovie_speech_input import LoovieSpeechInput
from comfyui_loovie.nodes.loovie_voxcpm_tts import _compose_text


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

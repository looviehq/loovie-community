"""Loovie Speech Input node.

The route layer scans the workflow JSON by `class_type` and injects the speech
request fields (text, voice description, reference audio, seed, duration) into
this node before submitting the graph to ComfyUI, the same way
`LoovieSfxInput` carries a sound-effect request.

Outputs (consumed by the VoxCPM2 graph):
  0 `prompt`           STRING - the words to speak.
  1 `voice`            STRING - a voice description for design, or a style note
                                for clone. Empty means "no guidance".
  2 `reference_audio`  STRING - URL or local path of the clip to clone. Empty
                                selects voice design.
  3 `seed`             INT.
  4 `duration`         FLOAT - target seconds; 0 lets the model decide.
"""

from __future__ import annotations

from typing import Any


class LoovieSpeechInput:
    """Carries a speech request from the HTTP body into the graph."""

    @classmethod
    def INPUT_TYPES(cls) -> dict[str, Any]:
        return {
            "required": {
                "prompt": ("STRING", {"default": "", "multiline": True}),
                "voice": ("STRING", {"default": "", "multiline": True}),
                "seed": ("INT", {"default": -1}),
                "duration": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 120.0}),
            },
            "optional": {
                "reference_audio": ("STRING", {"default": ""}),
            },
        }

    RETURN_TYPES = ("STRING", "STRING", "STRING", "INT", "FLOAT")
    RETURN_NAMES = ("prompt", "voice", "reference_audio", "seed", "duration")
    FUNCTION = "build"
    CATEGORY = "loovie"

    def build(
        self,
        prompt: str,
        voice: str,
        seed: int,
        duration: float,
        reference_audio: str = "",
    ) -> tuple[str, str, str, int, float]:
        return (
            str(prompt or ""),
            str(voice or ""),
            str(reference_audio or ""),
            int(seed),
            float(duration or 0.0),
        )


__all__ = ["LoovieSpeechInput"]

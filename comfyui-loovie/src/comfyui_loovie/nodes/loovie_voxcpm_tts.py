"""Loovie VoxCPM2 text-to-speech node.

Runs OpenBMB/VoxCPM2 inside ComfyUI and returns a native AUDIO value that the
stock ``SaveAudioAdvanced`` node can write. One model covers both speech
variants:

  - voice design: a written description in parentheses steers a brand-new
    voice, no reference audio needed;
  - voice clone: a short reference clip is copied for timbre, and the same
    parenthetical description becomes a style note (pace, emotion).

``voxcpm`` is an OPTIONAL dependency: it is imported lazily on the first
generation so a ComfyUI install without it still boots and serves every other
model. Install it into the ComfyUI environment with::

    pip install voxcpm

The reference implementation lives at https://github.com/OpenBMB/VoxCPM.
"""

from __future__ import annotations

import os
import random
from typing import Any

# One pipeline per (model, device): loading the 2B backbone is the expensive
# part, generation is fast.
_PIPELINE: Any = None
_PIPELINE_KEY: tuple[str, str] | None = None

DEFAULT_MODEL = "openbmb/VoxCPM2"


def _load_pipeline(device: str) -> Any:
    global _PIPELINE, _PIPELINE_KEY

    model_id = os.environ.get("LOOVIE_VOXCPM_MODEL", DEFAULT_MODEL)
    key = (model_id, device)
    if _PIPELINE is not None and key == _PIPELINE_KEY:
        return _PIPELINE

    try:
        from voxcpm import VoxCPM
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "VoxCPM is not installed in this ComfyUI environment. "
            "Install it with: pip install voxcpm"
        ) from exc

    kwargs: dict[str, Any] = {"load_denoiser": False}
    if device:
        kwargs["device"] = device
    _PIPELINE = VoxCPM.from_pretrained(model_id, **kwargs)
    _PIPELINE_KEY = key
    return _PIPELINE


def _resolve_reference(reference_audio: str) -> str:
    """Return a local path for the reference clip (downloads a URL once)."""

    value = str(reference_audio or "").strip()
    if not value:
        return ""
    if value.startswith(("http://", "https://")):
        from .loovie_audio_input import _download

        return str(_download(value))
    return value


def _compose_text(prompt: str, voice: str, cloning: bool) -> str:
    """Fold the voice field into VoxCPM2's parenthetical control prefix.

    For design the description *is* the voice, so an empty one is left off
    rather than sending "()". For clone it is a style note, same syntax.
    """

    text = str(prompt or "")
    description = str(voice or "").strip()
    if not description:
        return text
    return f"({description}){text}"


class LoovieVoxCPMTTS:
    """Generate speech with VoxCPM2 (voice design or voice clone)."""

    @classmethod
    def INPUT_TYPES(cls) -> dict[str, Any]:
        return {
            "required": {
                "prompt": ("STRING", {"default": "", "multiline": True, "forceInput": True}),
                "voice": ("STRING", {"default": "", "multiline": True, "forceInput": True}),
                "seed": ("INT", {"default": -1, "forceInput": True}),
                "duration": (
                    "FLOAT",
                    {"default": 0.0, "min": 0.0, "max": 120.0, "forceInput": True},
                ),
                "cfg_value": ("FLOAT", {"default": 2.0, "min": 0.0, "max": 10.0}),
                "inference_timesteps": ("INT", {"default": 10, "min": 1, "max": 100}),
                "device": (["cuda", "mps", "cpu"], {"default": "cuda"}),
            },
            "optional": {
                "reference_audio": ("STRING", {"default": "", "forceInput": True}),
            },
        }

    RETURN_TYPES = ("AUDIO",)
    RETURN_NAMES = ("audio",)
    FUNCTION = "generate"
    CATEGORY = "loovie"

    def generate(
        self,
        prompt: str,
        voice: str,
        seed: int,
        duration: float,
        cfg_value: float,
        inference_timesteps: int,
        device: str,
        reference_audio: str = "",
    ) -> tuple[dict[str, Any]]:
        pipeline = _load_pipeline(device)
        reference = _resolve_reference(reference_audio)
        text = _compose_text(prompt, voice, bool(reference))
        resolved_seed = random.randint(0, 2**31 - 1) if seed is None or int(seed) < 0 else int(seed)

        kwargs: dict[str, Any] = {
            "text": text,
            "cfg_value": float(cfg_value),
            "inference_timesteps": int(inference_timesteps),
            "seed": resolved_seed,
        }
        if reference:
            kwargs["reference_wav_path"] = reference

        waveform = pipeline.generate(**kwargs)
        if hasattr(waveform, "detach"):
            waveform = waveform.detach().float().cpu()
        return (
            {
                "waveform": waveform,
                "sample_rate": int(pipeline.tts_model.sample_rate),
            },
        )


__all__ = ["LoovieVoxCPMTTS"]

"""Loovie MOSS SoundEffect node.

Runs OpenMOSS/MOSS-SoundEffect-v2.0 (Diffusion Transformer + flow matching,
DAC VAE, Qwen3 text encoder) inside ComfyUI and returns a native AUDIO value
that the stock ``SaveAudioAdvanced`` node can write.

``moss_soundeffect_v2`` is an OPTIONAL dependency: the package is imported
lazily on the first generation so a ComfyUI install without it still boots and
serves every other model. Install it into the ComfyUI environment with::

    pip install -e /path/to/MOSS-TTS/moss_soundeffect_v2

The reference pipeline lives at https://github.com/OpenMOSS/MOSS-TTS.
"""

from __future__ import annotations

import os
import random
from typing import Any

# One pipeline per (model, dtype, device): loading the 1.3B DiT + DAC VAE +
# Qwen3 encoder is the expensive part, generation is seconds.
_PIPELINE: Any = None
_PIPELINE_KEY: tuple[str, str, str] | None = None

DEFAULT_MODEL = "OpenMOSS-Team/MOSS-SoundEffect-v2.0"


def _load_pipeline(dtype: str, device: str) -> Any:
    global _PIPELINE, _PIPELINE_KEY

    model_id = os.environ.get("LOOVIE_MOSS_MODEL", DEFAULT_MODEL)
    key = (model_id, dtype, device)
    if _PIPELINE is not None and key == _PIPELINE_KEY:
        return _PIPELINE

    try:
        import torch
        from moss_soundeffect_v2 import MossSoundEffectPipeline
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "MOSS SoundEffect is not installed in this ComfyUI environment. "
            "Install it with: pip install -e /path/to/MOSS-TTS/moss_soundeffect_v2"
        ) from exc

    torch_dtype = getattr(torch, dtype, None)
    if torch_dtype is None:
        torch_dtype = torch.float32
    _PIPELINE = MossSoundEffectPipeline.from_pretrained(
        model_id,
        torch_dtype=torch_dtype,
        device=device,
    )
    _PIPELINE_KEY = key
    return _PIPELINE


class LoovieMossSfx:
    """Generate a sound effect with MOSS-SoundEffect v2."""

    @classmethod
    def INPUT_TYPES(cls) -> dict[str, Any]:
        return {
            "required": {
                "prompt": ("STRING", {"default": "", "multiline": True, "forceInput": True}),
                "seconds": (
                    "FLOAT",
                    {"default": 5.0, "min": 1.0, "max": 30.0, "step": 0.5, "forceInput": True},
                ),
                "seed": ("INT", {"default": -1, "forceInput": True}),
                "steps": ("INT", {"default": 20, "min": 1, "max": 200}),
                "cfg_scale": ("FLOAT", {"default": 4.0, "min": 0.0, "max": 20.0}),
                "dtype": (["bfloat16", "float16", "float32"], {"default": "bfloat16"}),
                "device": (["cuda", "cpu"], {"default": "cuda"}),
            },
        }

    RETURN_TYPES = ("AUDIO",)
    RETURN_NAMES = ("audio",)
    FUNCTION = "generate"
    CATEGORY = "loovie"

    def generate(
        self,
        prompt: str,
        seconds: float,
        seed: int,
        steps: int,
        cfg_scale: float,
        dtype: str,
        device: str,
    ) -> tuple[dict[str, Any]]:
        pipeline = _load_pipeline(dtype, device)
        resolved_seed = random.randint(0, 2**31 - 1) if seed is None or int(seed) < 0 else int(seed)
        audio = pipeline(
            prompt=prompt,
            seconds=float(seconds),
            num_inference_steps=int(steps),
            cfg_scale=float(cfg_scale),
            seed=resolved_seed,
        )
        waveform = audio.detach().float().cpu() if hasattr(audio, "detach") else audio
        return (
            {
                "waveform": waveform,
                "sample_rate": int(pipeline.sample_rate),
            },
        )


__all__ = ["LoovieMossSfx"]

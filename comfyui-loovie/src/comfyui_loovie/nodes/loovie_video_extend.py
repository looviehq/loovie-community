"""`LoovieVideoExtend` node: prepare a source clip's tail/head for H3 extend.

The Pika Flex extend graphs condition MiniMax H3 with ``MiniMaxH3AddGuide``:
the graph anchors a short clip (picture + audio) at the start or end of the
target timeline and generates a longer clip around it. This node does the
clip arithmetic for H3's ``17n + 5`` frame grid:

* snap the requested context to a legal guide length (5, 22, 39 or 56 frames),
* snap the requested extension to a whole 17-frame cycle so the total stays on
  the model's ``17n + 5`` grid,
* slice the matching audio window,
* return the guide frame index the AddGuide node needs (0 for an end extension,
  ``total - context`` for a start extension).

The route layer injects ``video_url``, ``duration_seconds``, ``context_seconds``,
``extend_side`` and ``fps`` from the `/videos/create` request.
"""

from __future__ import annotations

import logging
from pathlib import Path

import torch

from .loovie_video_input import (
    _decode_frames,
    _download,
    _extract_audio,
    _silent_audio,
)

logger = logging.getLogger("comfyui_loovie.nodes.video_extend")

_FRAME_STEP = 17
_FRAME_OFFSET = 5
_MAX_CONTEXT_FRAMES = 56
# H3's single-pass trained range tops out near 362 frames (~15 s at 24 fps).
_MAX_TOTAL_FRAMES = 362


def _snap_context_frames(requested: int) -> int:
    """Largest legal H3 guide length (5, 22, 39, 56) not above `requested`."""

    if requested <= 5:
        return 5
    capped = min(int(requested), _MAX_CONTEXT_FRAMES)
    while capped > 5 and capped % _FRAME_STEP != _FRAME_OFFSET:
        capped -= 1
    return max(5, capped)


def _snap_extension_frames(requested: int, context_frames: int) -> int:
    """Nearest whole 17-frame extension that keeps total inside H3's range."""

    requested = max(1, int(requested))
    steps = max(1, round(requested / _FRAME_STEP))
    extension = steps * _FRAME_STEP
    max_extension = max(0, (_MAX_TOTAL_FRAMES - context_frames) // _FRAME_STEP) * _FRAME_STEP
    if max_extension >= _FRAME_STEP:
        extension = min(extension, max_extension)
    return extension


def _slice_audio(
    audio: dict[str, object] | None,
    *,
    start_seconds: float,
    duration_seconds: float,
    fallback_frames: int,
    fps: float,
) -> dict[str, object]:
    """Take an exact audio window, zero-padding a short tail."""

    if not audio:
        return _silent_audio(fallback_frames, fps)
    waveform = audio.get("waveform")
    raw_rate = audio.get("sample_rate")
    try:
        sample_rate = int(float(str(raw_rate))) if raw_rate is not None else 44100
    except (TypeError, ValueError):
        sample_rate = 44100
    if not isinstance(waveform, torch.Tensor) or waveform.ndim != 3:
        return audio
    start = max(0, round(start_seconds * sample_rate))
    target = max(1, round(duration_seconds * sample_rate))
    segment = waveform[..., start : start + target]
    if segment.shape[-1] < target:
        pad = torch.zeros(
            (*segment.shape[:-1], target - segment.shape[-1]),
            dtype=segment.dtype,
            device=segment.device,
        )
        segment = torch.cat([segment, pad], dim=-1)
    return {**audio, "waveform": segment, "sample_rate": sample_rate}


class LoovieVideoExtend:
    @classmethod
    def INPUT_TYPES(cls) -> dict[str, object]:
        return {
            "required": {
                "video_url": ("STRING", {"default": "", "multiline": False}),
                "max_frames": ("INT", {"default": 505, "min": 5, "max": 2048}),
                "duration_seconds": ("FLOAT", {"default": 5.0, "min": 1.0, "max": 15.0}),
                "context_seconds": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 20.0}),
                "extend_side": (["end", "start"], {"default": "end"}),
                "fps": ("FLOAT", {"default": 24.0, "min": 1.0, "max": 120.0}),
            },
        }

    RETURN_TYPES = ("IMAGE", "AUDIO", "INT", "INT")
    RETURN_NAMES = (
        "CONTEXT_IMAGES",
        "CONTEXT_AUDIO",
        "TOTAL_FRAMES",
        "GUIDE_FRAME_INDEX",
    )
    FUNCTION = "process"
    CATEGORY = "loovie"

    def process(
        self,
        video_url: str,
        max_frames: int = 505,
        duration_seconds: float = 5.0,
        context_seconds: float = 1.0,
        extend_side: str = "end",
        fps: float = 24.0,
    ) -> tuple[object, object, int, int]:
        url = (video_url or "").strip()
        if not url:
            empty = torch.zeros((5, 64, 64, 3), dtype=torch.float32)
            return (
                empty,
                _silent_audio(5, 24.0),
                22,
                0,
            )

        import numpy as np

        path: Path = _download(url)
        frames_np, source_fps = _decode_frames(path, max_frames)
        effective_fps = float(fps or source_fps or 24.0)
        if frames_np.shape[0] < 5:
            raise ValueError("LoovieVideoExtend needs at least 5 source frames")

        context_target = max(1, round(float(context_seconds) * effective_fps))
        context_frames_count = min(_snap_context_frames(context_target), int(frames_np.shape[0]))
        requested_extension = round(float(duration_seconds) * effective_fps)
        extension_frames = _snap_extension_frames(requested_extension, context_frames_count)
        total_frames = context_frames_count + extension_frames

        if str(extend_side).lower() == "start":
            source_slice = frames_np[:context_frames_count]
            guide_index = extension_frames
            audio_start = 0.0
        else:
            source_slice = frames_np[-context_frames_count:]
            guide_index = 0
            audio_start = max(
                0.0,
                float(frames_np.shape[0]) / effective_fps - context_frames_count / effective_fps,
            )

        context_images = torch.from_numpy(np.ascontiguousarray(source_slice)).float().div(255.0)
        source_audio = _extract_audio(path)
        context_audio = _slice_audio(
            source_audio,
            start_seconds=audio_start,
            duration_seconds=context_frames_count / effective_fps,
            fallback_frames=context_frames_count,
            fps=effective_fps,
        )
        logger.info(
            "Video extend source ready: context=%d extension=%d total=%d guide=%d",
            context_frames_count,
            extension_frames,
            total_frames,
            guide_index,
        )
        return (context_images, context_audio, total_frames, guide_index)


__all__ = ["LoovieVideoExtend"]

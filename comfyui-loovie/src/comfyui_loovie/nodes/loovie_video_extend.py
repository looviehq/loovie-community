"""H3 extend nodes: prepare the source context, then keep only the new footage.

The Pika Flex extend graphs condition MiniMax H3 with ``MiniMaxH3AddGuide``:
the graph anchors a short clip (picture + audio) at the start or end of the
target timeline and generates a longer clip around it.

* `LoovieVideoExtend` reads the source's tail (or head), resamples it to H3's
  24 fps, snaps it to the ``17n + 5`` frame grid and slices the matching audio.
* `LoovieVideoExtendTrim` runs after the decode and removes the context again.
  The contract's ``duration`` is the length ADDED, and only the server knows
  how many frames the context took, so the saved file is the new footage only.

The arithmetic lives in ``helpers/h3_extend.py``. The route layer injects
``video_url``, ``duration_seconds``, ``context_seconds`` and ``extend_side``
from the `/videos/create` request.
"""

from __future__ import annotations

import logging
from collections import deque
from pathlib import Path
from typing import Any

import torch

from ..helpers.h3_extend import H3_FPS, context_window_frames, plan_extend
from .loovie_video_input import _download, _extract_audio, _silent_audio

logger = logging.getLogger("comfyui_loovie.nodes.video_extend")


def _read_window(path: Path, extend_side: str) -> tuple[list[Any], int, float]:
    """Decode only the source frames an extend can use.

    Returns the window, the number of frames decoded to reach it and the
    source frame rate. Frames outside the window are dropped as they are read,
    so a long or high-fps source does not have to fit in memory.
    """

    import imageio.v3 as iio

    meta = iio.immeta(str(path), exclude_applied=False)
    source_fps = float(meta.get("fps") or H3_FPS)
    size = context_window_frames(source_fps)
    window: deque[Any] = deque(maxlen=size)
    decoded = 0
    for frame in iio.imiter(str(path)):
        window.append(frame)
        decoded += 1
        if extend_side == "start" and decoded >= size:
            break
    return list(window), decoded, source_fps


def _to_rgb(frame: Any) -> Any:
    import numpy as np

    if frame.ndim == 2:
        return np.stack([frame] * 3, axis=-1)
    return frame[..., :3]


def _slice_audio(
    audio: dict[str, Any] | None,
    *,
    start_seconds: float,
    frames: int,
) -> dict[str, Any]:
    """Take the audio under `frames` 24 fps frames, zero-padding a short tail."""

    if not audio:
        return _silent_audio(frames, H3_FPS)
    waveform = audio["waveform"]
    sample_rate = int(audio["sample_rate"])
    start = round(start_seconds * sample_rate)
    target = max(1, round(frames / H3_FPS * sample_rate))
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
                "duration_seconds": ("FLOAT", {"default": 5.0, "min": 0.0, "max": 15.0}),
                "context_seconds": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 20.0}),
                "extend_side": (["end", "start"], {"default": "end"}),
            },
        }

    RETURN_TYPES = ("IMAGE", "AUDIO", "INT", "INT", "INT", "INT")
    RETURN_NAMES = (
        "CONTEXT_IMAGES",
        "CONTEXT_AUDIO",
        "TOTAL_FRAMES",
        "GUIDE_FRAME_INDEX",
        "KEEP_START",
        "KEEP_FRAMES",
    )
    FUNCTION = "process"
    CATEGORY = "loovie"

    def process(
        self,
        video_url: str,
        duration_seconds: float = 5.0,
        context_seconds: float = 1.0,
        extend_side: str = "end",
    ) -> tuple[object, object, int, int, int, int]:
        url = (video_url or "").strip()
        if not url:
            empty = torch.zeros((5, 64, 64, 3), dtype=torch.float32)
            return (empty, _silent_audio(5, H3_FPS), 22, 0, 5, 17)

        import numpy as np

        side = str(extend_side).lower()
        path: Path = _download(url)
        window, decoded, source_fps = _read_window(path, side)
        plan = plan_extend(
            source_frames=len(window),
            source_fps=source_fps,
            duration_seconds=float(duration_seconds),
            context_seconds=float(context_seconds),
            extend_side=side,
        )

        picked = np.stack([_to_rgb(window[i]) for i in plan.context_indices], axis=0)
        context_images = torch.from_numpy(picked.astype(np.uint8)).float().div(255.0)
        # The plan's audio time is relative to the window, the track to the file.
        window_start = (decoded - len(window)) / source_fps
        context_audio = _slice_audio(
            _extract_audio(path),
            start_seconds=window_start + plan.audio_start_seconds,
            frames=len(plan.context_indices),
        )
        logger.info(
            "Video extend source ready: fps=%.3f context=%d extension=%d total=%d guide=%d",
            source_fps,
            len(plan.context_indices),
            plan.keep_frames,
            plan.total_frames,
            plan.guide_index,
        )
        return (
            context_images,
            context_audio,
            plan.total_frames,
            plan.guide_index,
            plan.keep_start,
            plan.keep_frames,
        )


class LoovieVideoExtendTrim:
    """Keep only the new footage of a decoded extend, picture and sound."""

    @classmethod
    def INPUT_TYPES(cls) -> dict[str, object]:
        return {
            "required": {
                "images": ("IMAGE",),
                "audio": ("AUDIO",),
                "keep_start": ("INT", {"default": 0, "min": 0, "max": 9999}),
                "keep_frames": ("INT", {"default": 17, "min": 1, "max": 9999}),
            },
        }

    RETURN_TYPES = ("IMAGE", "AUDIO")
    RETURN_NAMES = ("IMAGES", "AUDIO")
    FUNCTION = "process"
    CATEGORY = "loovie"

    def process(
        self, images: Any, audio: dict[str, Any], keep_start: int, keep_frames: int
    ) -> tuple[object, object]:
        return (
            images[keep_start : keep_start + keep_frames],
            _slice_audio(audio, start_seconds=keep_start / H3_FPS, frames=keep_frames),
        )


__all__ = ["LoovieVideoExtend", "LoovieVideoExtendTrim"]

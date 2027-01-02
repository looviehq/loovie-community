"""Frame and audio arithmetic for MiniMax H3 extend graphs.

Pure functions on plain numbers, kept out of the node so they are tested
without torch, numpy or a live ComfyUI.

H3 works at 24 fps on a ``17n + 5`` frame grid. A source clip can have any
frame rate, so the context is always picked by TIME: one source frame per
24 fps tick, never "the last N frames of the file".
"""

from __future__ import annotations

import math
from typing import NamedTuple

H3_FPS = 24.0
FRAME_STEP = 17
FRAME_OFFSET = 5
MAX_CONTEXT_FRAMES = 56
# H3's single-pass trained range tops out near 362 frames (~15 s at 24 fps).
MAX_TOTAL_FRAMES = 362


class ExtendPlan(NamedTuple):
    """Everything the extend graph needs to know about one request."""

    # Source frame indices, one per 24 fps context tick.
    context_indices: list[int]
    # Where the context's audio starts in the source window, in seconds.
    audio_start_seconds: float
    # Length the model renders: context plus extension.
    total_frames: int
    # Where the context sits on the rendered timeline.
    guide_index: int
    # The new footage inside the render, i.e. what is saved.
    keep_start: int
    keep_frames: int


def snap_context_frames(requested: int) -> int:
    """Largest legal H3 guide length (5, 22, 39, 56) not above `requested`."""

    if requested <= FRAME_OFFSET:
        return FRAME_OFFSET
    capped = min(int(requested), MAX_CONTEXT_FRAMES)
    return capped - (capped - FRAME_OFFSET) % FRAME_STEP


def snap_extension_frames(requested: int, context_frames: int) -> int:
    """Nearest whole 17-frame extension that keeps the total in H3's range."""

    steps = max(1, round(max(1, int(requested)) / FRAME_STEP))
    max_steps = max(1, (MAX_TOTAL_FRAMES - context_frames) // FRAME_STEP)
    return min(steps, max_steps) * FRAME_STEP


def context_window_frames(source_fps: float) -> int:
    """Source frames that always cover the longest context at `source_fps`."""

    return math.ceil(MAX_CONTEXT_FRAMES * source_fps / H3_FPS) + 2


def plan_extend(
    *,
    source_frames: int,
    source_fps: float,
    duration_seconds: float,
    context_seconds: float,
    extend_side: str,
) -> ExtendPlan:
    """Plan an extend from a window of `source_frames` at `source_fps`.

    The window is the clip's tail for an end extension and its head for a
    start extension; indices and audio times are relative to that window.
    """

    available = math.floor(source_frames * H3_FPS / source_fps + 1e-6)
    if available < FRAME_OFFSET:
        raise ValueError("LoovieVideoExtend needs at least 5 frames (at 24 fps) of source")

    # Snapping AFTER the clamp matters: an off-grid context is silently cropped
    # from its tail by MiniMaxH3AddGuide, which would move the seam.
    context = snap_context_frames(min(round(context_seconds * H3_FPS), available))
    extension = snap_extension_frames(round(duration_seconds * H3_FPS), context)
    step = source_fps / H3_FPS

    if extend_side.lower() == "start":
        return ExtendPlan(
            context_indices=[min(source_frames - 1, int(i * step + 1e-6)) for i in range(context)],
            audio_start_seconds=0.0,
            total_frames=context + extension,
            guide_index=extension,
            keep_start=0,
            keep_frames=extension,
        )

    # Count back from the last frame so the context ends exactly where the
    # source does, whatever its frame rate.
    last = source_frames - 1
    return ExtendPlan(
        context_indices=[
            max(0, last - int((context - 1 - i) * step + 1e-6)) for i in range(context)
        ],
        audio_start_seconds=max(0.0, source_frames / source_fps - context / H3_FPS),
        total_frames=context + extension,
        guide_index=0,
        keep_start=context,
        keep_frames=extension,
    )


__all__ = [
    "H3_FPS",
    "ExtendPlan",
    "context_window_frames",
    "plan_extend",
    "snap_context_frames",
    "snap_extension_frames",
]

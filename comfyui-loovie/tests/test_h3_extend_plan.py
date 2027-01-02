"""Frame, seam and audio arithmetic of the H3 extend graphs."""

from __future__ import annotations

import pytest

from comfyui_loovie.helpers.h3_extend import (
    ExtendPlan,
    context_window_frames,
    plan_extend,
    snap_context_frames,
    snap_extension_frames,
)


def _near(actual: float, expected: float, *, within: float) -> bool:
    # Not pytest.approx: it probes numpy, which conftest stubs in CI.
    return abs(actual - expected) <= within + 1e-6


def _plan(
    source_frames: int,
    source_fps: float,
    *,
    duration: float = 5,
    context: float = 3,
    side: str = "end",
) -> ExtendPlan:
    return plan_extend(
        source_frames=source_frames,
        source_fps=source_fps,
        duration_seconds=duration,
        context_seconds=context,
        extend_side=side,
    )


@pytest.mark.parametrize(
    "requested,expected",
    [(0, 5), (5, 5), (21, 5), (22, 22), (38, 22), (39, 39), (56, 56), (72, 56)],
)
def test_context_snaps_down_to_a_legal_guide_length(requested: int, expected: int) -> None:
    assert snap_context_frames(requested) == expected


@pytest.mark.parametrize(
    "requested,context,expected", [(1, 5, 17), (120, 56, 119), (288, 56, 289), (360, 56, 306)]
)
def test_extension_is_whole_steps_inside_the_trained_range(
    requested: int, context: int, expected: int
) -> None:
    assert snap_extension_frames(requested, context) == expected


@pytest.mark.parametrize("fps", [12.0, 23.976, 24.0, 25.0, 30.0, 50.0, 60.0, 120.0])
def test_end_context_covers_real_time_and_ends_on_the_last_frame(fps: float) -> None:
    frames = round(3 * fps)
    plan = _plan(frames, fps)
    indices = plan.context_indices
    assert len(indices) == 56
    assert indices[-1] == frames - 1
    assert indices == sorted(indices)
    # 55 ticks at 24 fps, measured on the source's own clock.
    assert _near((indices[-1] - indices[0]) / fps, 55 / 24, within=1 / fps)
    # Sound starts with the picture.
    assert _near(plan.audio_start_seconds, indices[0] / fps, within=1 / fps + 1 / 24)


@pytest.mark.parametrize("fps", [24.0, 30.0, 60.0])
def test_start_context_begins_on_the_first_frame(fps: float) -> None:
    plan = _plan(round(3 * fps), fps, side="start")
    assert plan.context_indices[0] == 0
    assert _near(plan.context_indices[-1] / fps, 55 / 24, within=1 / fps)
    assert plan.audio_start_seconds == 0


@pytest.mark.parametrize("side", ["end", "start"])
@pytest.mark.parametrize("duration", [1, 5, 12])
def test_only_the_new_footage_is_kept(side: str, duration: int) -> None:
    plan = _plan(90, 30.0, duration=duration, side=side)
    context = len(plan.context_indices)
    assert plan.total_frames == context + plan.keep_frames
    assert plan.total_frames % 17 == 5
    assert _near(plan.keep_frames / 24, duration, within=9 / 24)
    if side == "end":
        assert (plan.guide_index, plan.keep_start) == (0, context)
    else:
        assert (plan.guide_index, plan.keep_start) == (plan.keep_frames, 0)


def test_a_short_source_still_gives_a_legal_context() -> None:
    # 30 frames is between two legal lengths; an off-grid guide loses its tail.
    plan = _plan(30, 24.0)
    assert len(plan.context_indices) == 22
    assert plan.context_indices[-1] == 29


def test_too_little_source_is_refused() -> None:
    with pytest.raises(ValueError, match="at least 5 frames"):
        _plan(4, 24.0)


@pytest.mark.parametrize("fps", [1.0, 23.976, 24.0, 30.0, 60.0, 120.0])
def test_the_decode_window_always_holds_the_longest_context(fps: float) -> None:
    assert context_window_frames(fps) * 24 / fps >= 56

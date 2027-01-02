from __future__ import annotations

import pytest

from loovie_byo_mcp.contract import Capabilities
from loovie_byo_mcp.contract.models import (
    ImageCreateRequest,
    MusicCreateRequest,
    SfxCreateRequest,
    SpeechCreateRequest,
    StoryCreateRequest,
    VideoCreateRequest,
)
from loovie_byo_mcp.validation import (
    ValidationFailure,
    validate_image,
    validate_music,
    validate_sfx,
    validate_speech,
    validate_story,
    validate_video,
)
from tests.fixtures import all_capabilities


@pytest.fixture
def caps() -> Capabilities:
    return Capabilities.model_validate(all_capabilities())


def expect(fail_code: str, call, *args):
    with pytest.raises(ValidationFailure) as info:
        call(*args)
    assert info.value.fail_code == fail_code, info.value.message
    return info.value


# --- image -----------------------------------------------------------------


def test_image_defaults_are_valid(caps: Capabilities) -> None:
    model = validate_image(ImageCreateRequest(prompt="a cat"), caps)
    assert model.id == "qwen-image-2.1"


def test_image_unknown_model(caps: Capabilities) -> None:
    expect("MODEL_NOT_ENABLED", validate_image, ImageCreateRequest(prompt="x", model="nope"), caps)


def test_image_mode_unsupported(caps: Capabilities) -> None:
    expect(
        "MODE_UNSUPPORTED",
        validate_image,
        ImageCreateRequest(prompt="x", model="ideogram-4.6", mode="i2i"),
        caps,
    )


def test_image_variant_is_model_scoped(caps: Capabilities) -> None:
    expect(
        "VARIANT_UNSUPPORTED",
        validate_image,
        ImageCreateRequest(prompt="x", model="ideogram-4.6", variant="turbo"),
        caps,
    )


def test_image_resolution_unsupported(caps: Capabilities) -> None:
    expect(
        "RESOLUTION_UNSUPPORTED",
        validate_image,
        ImageCreateRequest(prompt="x", resolution="4K"),
        caps,
    )


def test_image_too_many_references(caps: Capabilities) -> None:
    expect(
        "REFERENCES_UNSUPPORTED",
        validate_image,
        ImageCreateRequest(
            prompt="x",
            mode="i2i",
            image_urls=[f"https://example.com/{i}.png" for i in range(5)],
        ),
        caps,
    )


def test_image_references_only_for_i2i(caps: Capabilities) -> None:
    expect(
        "REFERENCES_UNSUPPORTED",
        validate_image,
        ImageCreateRequest(prompt="x", mode="t2i", image_urls=["https://example.com/a.png"]),
        caps,
    )


def test_image_mask_requires_image(caps: Capabilities) -> None:
    expect(
        "REFERENCES_REQUIRED",
        validate_image,
        ImageCreateRequest(prompt="x", mode="i2i", mask_url="https://example.com/m.png"),
        caps,
    )


def test_image_mask_requires_bbox_model(caps: Capabilities) -> None:
    expect(
        "REFERENCES_UNSUPPORTED",
        validate_image,
        ImageCreateRequest(
            prompt="x",
            model="ideogram-4.6",
            image_urls=["https://example.com/a.png"],
            mask_url="https://example.com/m.png",
        ),
        caps,
    )


def test_image_prompt_limit_is_per_model(caps: Capabilities) -> None:
    expect(
        "INVALID_ARGUMENTS",
        validate_image,
        ImageCreateRequest(prompt="x" * 1001, model="ideogram-4.6"),
        caps,
    )
    # The same prompt is fine on the 3000-char model.
    validate_image(ImageCreateRequest(prompt="x" * 1001), caps)


def test_image_urls_must_be_http(caps: Capabilities) -> None:
    expect(
        "REFERENCES_UNSUPPORTED",
        validate_image,
        ImageCreateRequest(prompt="x", mode="i2i", image_urls=["file:///etc/passwd"]),
        caps,
    )


# --- video -----------------------------------------------------------------


def test_video_defaults_are_valid(caps: Capabilities) -> None:
    model = validate_video(VideoCreateRequest(prompt="a shot"), caps)
    assert model.id == "pika-h3-flex"


def test_video_duration_unsupported(caps: Capabilities) -> None:
    expect(
        "DURATION_UNSUPPORTED",
        validate_video,
        VideoCreateRequest(prompt="x", duration=7),
        caps,
    )


def test_video_i2v_requires_start_frame(caps: Capabilities) -> None:
    expect(
        "START_FRAME_REQUIRED",
        validate_video,
        VideoCreateRequest(prompt="x", mode="i2v"),
        caps,
    )


def test_video_fl2v_requires_end_frame(caps: Capabilities) -> None:
    expect(
        "END_FRAME_REQUIRED",
        validate_video,
        VideoCreateRequest(prompt="x", mode="fl2v", start_frame_url="https://x/a.png"),
        caps,
    )


def test_video_end_frame_only_for_fl2v(caps: Capabilities) -> None:
    expect(
        "MODE_UNSUPPORTED",
        validate_video,
        VideoCreateRequest(
            prompt="x",
            mode="i2v",
            start_frame_url="https://x/a.png",
            end_frame_url="https://x/b.png",
        ),
        caps,
    )


def test_video_ref2v_respects_image_budget(caps: Capabilities) -> None:
    expect(
        "REFERENCES_UNSUPPORTED",
        validate_video,
        VideoCreateRequest(
            prompt="x",
            model="pika-h3-flex",
            mode="ref2v",
            reference_image_urls=[f"https://x/{i}.png" for i in range(3)],
        ),
        caps,
    )


def test_video_ref2v_audio_needs_visual_reference(caps: Capabilities) -> None:
    expect(
        "REFERENCE_AUDIO_UNSUPPORTED",
        validate_video,
        VideoCreateRequest(
            prompt="x",
            mode="ref2v",
            reference_audio_urls=["https://x/a.wav"],
        ),
        caps,
    )


def test_video_ref2v_audio_budget(caps: Capabilities) -> None:
    expect(
        "REFERENCE_AUDIO_UNSUPPORTED",
        validate_video,
        VideoCreateRequest(
            prompt="x",
            mode="ref2v",
            reference_image_urls=["https://x/a.png"],
            reference_audio_urls=[f"https://x/{i}.wav" for i in range(3)],
        ),
        caps,
    )


def test_video_audio_rejected_outside_ref2v(caps: Capabilities) -> None:
    expect(
        "REFERENCE_AUDIO_UNSUPPORTED",
        validate_video,
        VideoCreateRequest(prompt="x", mode="t2v", reference_audio_urls=["https://x/a.wav"]),
        caps,
    )


def test_video_ref2v_excludes_frames(caps: Capabilities) -> None:
    expect(
        "REFERENCES_UNSUPPORTED",
        validate_video,
        VideoCreateRequest(
            prompt="x",
            model="pika-h3-flex",
            mode="ref2v",
            start_frame_url="https://x/a.png",
            reference_image_urls=["https://x/b.png"],
        ),
        caps,
    )


def test_video_motion_requires_one_reference_video(caps: Capabilities) -> None:
    expect(
        "REFERENCE_VIDEO_REQUIRED",
        validate_video,
        VideoCreateRequest(
            prompt="x",
            model="ltx-2.5",
            mode="motion",
            start_frame_url="https://x/a.png",
        ),
        caps,
    )


def test_video_source_mode_requires_source(caps: Capabilities) -> None:
    expect(
        "SOURCE_VIDEO_REQUIRED",
        validate_video,
        VideoCreateRequest(prompt="x", model="ltx-2.5", mode="edit"),
        caps,
    )


def test_video_source_rejected_for_t2v(caps: Capabilities) -> None:
    expect(
        "SOURCE_VIDEO_UNSUPPORTED",
        validate_video,
        VideoCreateRequest(prompt="x", mode="t2v", source_video_url="https://x/a.mp4"),
        caps,
    )


def test_video_source_mode_rejects_frames(caps: Capabilities) -> None:
    expect(
        "SOURCE_VIDEO_UNSUPPORTED",
        validate_video,
        VideoCreateRequest(
            prompt="x",
            model="ltx-2.5",
            mode="edit",
            source_video_url="https://x/a.mp4",
            start_frame_url="https://x/b.png",
        ),
        caps,
    )


def test_video_extend_accepts_references_when_advertised(caps: Capabilities) -> None:
    model = validate_video(
        VideoCreateRequest(
            prompt="x",
            model="pika-h3-flex",
            mode="extend",
            source_video_url="https://x/a.mp4",
            reference_image_urls=["https://x/ref.png"],
        ),
        caps,
    )
    assert model.id == "pika-h3-flex"


def test_video_extend_reference_budget_enforced(caps: Capabilities) -> None:
    expect(
        "REFERENCES_UNSUPPORTED",
        validate_video,
        VideoCreateRequest(
            prompt="x",
            model="pika-h3-flex",
            mode="extend",
            source_video_url="https://x/a.mp4",
            reference_image_urls=[f"https://x/{i}.png" for i in range(3)],
        ),
        caps,
    )


def test_video_extend_references_rejected_when_not_advertised(caps: Capabilities) -> None:
    expect(
        "REFERENCES_UNSUPPORTED",
        validate_video,
        VideoCreateRequest(
            prompt="x",
            model="ltx-2.5",
            mode="extend",
            source_video_url="https://x/a.mp4",
            reference_image_urls=["https://x/ref.png"],
        ),
        caps,
    )


@pytest.mark.parametrize("duration", [1, 7, 12])
def test_video_extend_uses_its_own_duration_limit(caps: Capabilities, duration: int) -> None:
    # The model generates 5 or 8 s clips; an extend adds anything up to 12 s.
    validate_video(
        VideoCreateRequest(
            prompt="x",
            model="pika-h3-flex",
            mode="extend",
            source_video_url="https://x/a.mp4",
            duration=duration,
        ),
        caps,
    )


@pytest.mark.parametrize("duration", [0, 13])
def test_video_extend_duration_out_of_range(caps: Capabilities, duration: int) -> None:
    expect(
        "DURATION_UNSUPPORTED",
        validate_video,
        VideoCreateRequest(
            prompt="x",
            model="pika-h3-flex",
            mode="extend",
            source_video_url="https://x/a.mp4",
            duration=duration,
        ),
        caps,
    )


def test_video_extend_rejects_frames(caps: Capabilities) -> None:
    expect(
        "SOURCE_VIDEO_UNSUPPORTED",
        validate_video,
        VideoCreateRequest(
            prompt="x",
            model="pika-h3-flex",
            mode="extend",
            source_video_url="https://x/a.mp4",
            start_frame_url="https://x/b.png",
            reference_image_urls=["https://x/ref.png"],
        ),
        caps,
    )


def test_video_retake_requires_range(caps: Capabilities) -> None:
    expect(
        "RETAKE_RANGE_INVALID",
        validate_video,
        VideoCreateRequest(
            prompt="x", model="ltx-2.5", mode="retake", source_video_url="https://x/a.mp4"
        ),
        caps,
    )


def test_video_retake_respects_max_duration(caps: Capabilities) -> None:
    expect(
        "RETAKE_RANGE_INVALID",
        validate_video,
        VideoCreateRequest(
            prompt="x",
            model="ltx-2.5",
            mode="retake",
            source_video_url="https://x/a.mp4",
            retake_start_seconds=0,
            retake_duration_seconds=20,
        ),
        caps,
    )


def test_video_context_only_for_retake_extend(caps: Capabilities) -> None:
    expect(
        "CONTEXT_UNSUPPORTED",
        validate_video,
        VideoCreateRequest(prompt="x", mode="t2v", context_seconds=2),
        caps,
    )


def test_video_keep_original_audio_gate(caps: Capabilities) -> None:
    expect(
        "KEEP_ORIGINAL_AUDIO_UNSUPPORTED",
        validate_video,
        VideoCreateRequest(prompt="x", mode="t2v", keep_original_audio=True),
        caps,
    )
    # Valid on LTX edit.
    validate_video(
        VideoCreateRequest(
            prompt="x",
            model="ltx-2.5",
            mode="edit",
            source_video_url="https://x/a.mp4",
            keep_original_audio=True,
        ),
        caps,
    )


def test_video_camera_motion_gate(caps: Capabilities) -> None:
    expect(
        "CAMERA_MOTION_UNSUPPORTED",
        validate_video,
        VideoCreateRequest(prompt="x", model="pika-h3-flex", camera_motion="dolly_in"),
        caps,
    )
    validate_video(
        VideoCreateRequest(prompt="x", model="ltx-2.5", camera_motion="dolly_in"),
        caps,
    )


def test_video_variant_capabilities_narrow_modes(caps: Capabilities) -> None:
    expect(
        "VARIANT_UNSUPPORTED",
        validate_video,
        VideoCreateRequest(prompt="x", model="pika-h3-flex", variant="turbo", mode="ref2v"),
        caps,
    )


# --- music / sfx -----------------------------------------------------------


def test_music_duration_limit(caps: Capabilities) -> None:
    expect(
        "DURATION_UNSUPPORTED",
        validate_music,
        MusicCreateRequest(prompt="folk", model="ace-music-flash", duration=200),
        caps,
    )


def test_music_score_requires_support(caps: Capabilities) -> None:
    expect(
        "MODE_UNSUPPORTED",
        validate_music,
        MusicCreateRequest(prompt="folk", score="X:1\nK:C"),
        caps,
    )
    validate_music(
        MusicCreateRequest(prompt="folk", model="ace-music-flash", score="X:1\nK:C"),
        caps,
    )


def test_music_cover_audio_requires_cover_support(caps: Capabilities) -> None:
    expect(
        "MODE_UNSUPPORTED",
        validate_music,
        MusicCreateRequest(prompt="folk", model="yue2", audio_url="https://example.com/a.mp3"),
        caps,
    )
    validate_music(
        MusicCreateRequest(
            prompt="folk", model="ace-music-flash", audio_url="https://example.com/a.mp3"
        ),
        caps,
    )


def test_music_cover_audio_rejects_bad_url_variant_and_conflict(caps: Capabilities) -> None:
    expect(
        "INVALID_ARGUMENTS",
        validate_music,
        MusicCreateRequest(prompt="folk", model="ace-music-flash", audio_url="file:///tmp/a.mp3"),
        caps,
    )
    expect(
        "MODE_UNSUPPORTED",
        validate_music,
        MusicCreateRequest(
            prompt="folk",
            model="ace-music-flash",
            variant="flash",
            audio_url="https://example.com/a.mp3",
        ),
        caps,
    )
    expect(
        "INVALID_ARGUMENTS",
        validate_music,
        MusicCreateRequest(
            prompt="folk",
            model="ace-music-flash",
            score="X:1\nK:C",
            audio_url="https://example.com/a.mp3",
        ),
        caps,
    )


def test_music_vocals_gate(caps: Capabilities) -> None:
    raw = all_capabilities()
    raw["models"]["music"][0]["supportsVocals"] = False
    local = Capabilities.model_validate(raw)
    expect(
        "MODE_UNSUPPORTED",
        validate_music,
        MusicCreateRequest(prompt="folk", model="yue2", lyrics="[Verse]\nhi"),
        local,
    )


def test_sfx_duration_and_negative_prompt(caps: Capabilities) -> None:
    expect(
        "DURATION_UNSUPPORTED",
        validate_sfx,
        SfxCreateRequest(prompt="rain", duration=61),
        caps,
    )
    raw = all_capabilities()
    raw["models"]["sfx"][0]["supportsNegativePrompt"] = False
    local = Capabilities.model_validate(raw)
    expect(
        "MODE_UNSUPPORTED",
        validate_sfx,
        SfxCreateRequest(prompt="rain", negative_prompt="music"),
        local,
    )


# --- speech ----------------------------------------------------------------


def test_speech_happy_path(caps: Capabilities) -> None:
    model = validate_speech(SpeechCreateRequest(prompt="hello", duration=30), caps)
    assert model.id == "voxcpm2"


def test_speech_duration_limit(caps: Capabilities) -> None:
    expect(
        "DURATION_UNSUPPORTED",
        validate_speech,
        SpeechCreateRequest(prompt="hello", duration=121),
        caps,
    )


def test_speech_clone_requires_reference_audio(caps: Capabilities) -> None:
    expect(
        "REFERENCE_AUDIO_REQUIRED",
        validate_speech,
        SpeechCreateRequest(prompt="hello", variant="clone"),
        caps,
    )
    validate_speech(
        SpeechCreateRequest(
            prompt="hello",
            variant="clone",
            reference_audio_urls=["https://example.com/voice.wav"],
        ),
        caps,
    )


def test_speech_reference_audio_needs_clone_support(caps: Capabilities) -> None:
    raw = all_capabilities()
    raw["models"]["speech"][0]["supportsVoiceClone"] = False
    local = Capabilities.model_validate(raw)
    expect(
        "REFERENCE_AUDIO_UNSUPPORTED",
        validate_speech,
        SpeechCreateRequest(prompt="hello", reference_audio_urls=["https://example.com/voice.wav"]),
        local,
    )


def test_speech_accepts_only_one_reference_clip(caps: Capabilities) -> None:
    expect(
        "REFERENCE_AUDIO_UNSUPPORTED",
        validate_speech,
        SpeechCreateRequest(
            prompt="hello",
            reference_audio_urls=["https://example.com/a.wav", "https://example.com/b.wav"],
        ),
        caps,
    )


def test_speech_reference_audio_must_be_http(caps: Capabilities) -> None:
    expect(
        "REFERENCES_UNSUPPORTED",
        validate_speech,
        SpeechCreateRequest(prompt="hello", reference_audio_urls=["file:///etc/passwd"]),
        caps,
    )


# --- story -----------------------------------------------------------------


def test_story_happy_path(caps: Capabilities) -> None:
    model = validate_story(
        StoryCreateRequest(
            prompt="a fox crosses a frozen stream",
            duration=60,
            aspect_ratio="16:9",
            variant="official",
        ),
        caps,
    )
    assert model.id == "h3-motion-story"


def test_story_duration_limits(caps: Capabilities) -> None:
    expect(
        "DURATION_UNSUPPORTED",
        validate_story,
        StoryCreateRequest(prompt="x", duration=121),
        caps,
    )
    expect(
        "DURATION_UNSUPPORTED",
        validate_story,
        StoryCreateRequest(prompt="x", duration=4),
        caps,
    )


def test_story_rejects_unknown_variant_and_resolution(caps: Capabilities) -> None:
    expect(
        "VARIANT_UNSUPPORTED",
        validate_story,
        StoryCreateRequest(prompt="x", variant="hd"),
        caps,
    )
    expect(
        "RESOLUTION_UNSUPPORTED",
        validate_story,
        StoryCreateRequest(prompt="x", resolution="1080p"),
        caps,
    )

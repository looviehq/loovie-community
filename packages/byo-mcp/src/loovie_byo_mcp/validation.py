"""Pre-flight validation of generation requests against the capability manifest.

The BYO server validates everything again; this layer exists so the agent gets
an immediate, contract-shaped error (with an actionable hint) before a round
trip, and so the MCP tool schemas can stay permissive while the semantics are
enforced per selected model.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import NoReturn, TypeVar
from urllib.parse import urlsplit

from .capabilities import default_variant, find_model
from .contract.errors import hint_for
from .contract.models import (
    Capabilities,
    ImageCreateRequest,
    ImageModel,
    ModelVariant,
    MusicCreateRequest,
    MusicModel,
    SfxCreateRequest,
    SfxModel,
    SpeechCreateRequest,
    SpeechModel,
    StoryCreateRequest,
    StoryModel,
    VideoCreateRequest,
    VideoModel,
)

ModelT = TypeVar("ModelT", ImageModel, VideoModel, MusicModel, SfxModel, SpeechModel, StoryModel)

_SOURCE_MODES = frozenset({"edit", "retake", "extend", "upscale"})


class ValidationFailure(Exception):
    """A request that cannot succeed against the advertised capabilities."""

    def __init__(self, fail_code: str, message: str) -> None:
        super().__init__(message)
        self.fail_code = fail_code
        self.message = message
        self.hint = hint_for(fail_code)


def _fail(fail_code: str, message: str) -> NoReturn:
    raise ValidationFailure(fail_code, message)


def _resolve_model(models: Sequence[ModelT], model_id: str | None, kind: str) -> ModelT:
    if not models:
        _fail("MODEL_NOT_ENABLED", f"This server advertises no {kind} models.")
    model = find_model(models, model_id)
    if model is None:
        available = ", ".join(m.id for m in models)
        _fail(
            "MODEL_NOT_ENABLED",
            f"Unknown {kind} model {model_id!r}. Available: {available}.",
        )
    return model


def _resolve_mode(mode: str | None, capabilities: Sequence[str]) -> str | None:
    if mode is None:
        return None
    if mode not in capabilities:
        _fail(
            "MODE_UNSUPPORTED",
            f"Mode {mode!r} is not advertised by this model. Supported: {', '.join(capabilities)}.",
        )
    return mode


def _resolve_variant(
    model: ImageModel | VideoModel | MusicModel | SfxModel | SpeechModel | StoryModel,
    variant_id: str | None,
    mode: str | None,
) -> ModelVariant | None:
    if variant_id is None:
        variant = default_variant(model)
    else:
        variant = next((v for v in model.variants if v.id == variant_id), None)
        if variant is None:
            available = ", ".join(v.id for v in model.variants) or "none"
            _fail(
                "VARIANT_UNSUPPORTED",
                f"Variant {variant_id!r} does not belong to model {model.id!r}. "
                f"Available: {available}.",
            )
    if (
        variant is not None
        and variant.capabilities
        and mode is not None
        and mode not in variant.capabilities
    ):
        _fail(
            "VARIANT_UNSUPPORTED",
            f"Variant {variant.id!r} does not support mode {mode!r}.",
        )
    return variant


def _check_prompt(prompt: str, limit: int | None, default_limit: int) -> None:
    cap = limit or default_limit
    if not prompt or not prompt.strip():
        _fail("INVALID_ARGUMENTS", "prompt must not be empty.")
    if len(prompt) > cap:
        _fail("INVALID_ARGUMENTS", f"prompt is {len(prompt)} characters; the limit is {cap}.")


def _check_urls(urls: Sequence[str], *, field: str) -> None:
    for url in urls:
        parts = urlsplit(url)
        if parts.scheme not in {"http", "https"} or not parts.netloc:
            _fail(
                "REFERENCES_UNSUPPORTED",
                f"{field} entries must be http(s) URLs; got {url!r}.",
            )


def _check_enum(
    value: str | None,
    allowed: Sequence[str],
    fail_code: str,
    label: str,
) -> None:
    if value is not None and allowed and value not in allowed:
        _fail(
            fail_code,
            f"{label} {value!r} is not advertised by this model. Supported: {', '.join(allowed)}.",
        )


# --- image -----------------------------------------------------------------


def validate_image(request: ImageCreateRequest, caps: Capabilities) -> ImageModel:
    model = _resolve_model(caps.models.images, request.model, "image")
    mode = _resolve_mode(request.mode, model.capabilities)
    _resolve_variant(model, request.variant, mode)
    _check_enum(request.resolution, model.resolution, "RESOLUTION_UNSUPPORTED", "resolution")
    _check_enum(
        request.aspect_ratio,
        model.aspect_ratios,
        "ASPECT_RATIO_UNSUPPORTED",
        "aspect_ratio",
    )
    _check_prompt(request.prompt, model.prompt_char_limit, 3000)

    if request.image_urls:
        if mode is not None and mode != "i2i":
            _fail("REFERENCES_UNSUPPORTED", "image_urls are only valid in i2i mode.")
        if len(request.image_urls) > model.reference_count:
            _fail(
                "REFERENCES_UNSUPPORTED",
                f"This model accepts at most {model.reference_count} reference images; "
                f"got {len(request.image_urls)}.",
            )
        _check_urls(request.image_urls, field="image_urls")
    if request.mask_url:
        if not request.image_urls:
            _fail("REFERENCES_REQUIRED", "mask_url requires image_urls.")
        if not model.bbox:
            _fail("REFERENCES_UNSUPPORTED", "This model does not advertise mask/bbox support.")
        _check_urls([request.mask_url], field="mask_url")
    return model


# --- video -----------------------------------------------------------------


def _validate_video_references(
    request: VideoCreateRequest,
    model: VideoModel,
    mode: str | None,
) -> None:
    images = request.reference_image_urls or []
    audios = request.reference_audio_urls or []
    videos = request.reference_video_urls or []

    if mode == "ref2v":
        if len(images) > model.max_reference_images:
            _fail(
                "REFERENCES_UNSUPPORTED",
                f"This model accepts at most {model.max_reference_images} reference images; "
                f"got {len(images)}.",
            )
        if audios:
            if model.max_reference_audios <= 0:
                _fail("REFERENCE_AUDIO_UNSUPPORTED", "This model does not accept reference audio.")
            if len(audios) > model.max_reference_audios:
                _fail(
                    "REFERENCE_AUDIO_UNSUPPORTED",
                    f"This model accepts at most {model.max_reference_audios} reference audios; "
                    f"got {len(audios)}.",
                )
            if not images and not videos:
                _fail(
                    "REFERENCE_AUDIO_UNSUPPORTED",
                    "Reference audio needs at least one reference image or video alongside it.",
                )
        if len(videos) > model.max_reference_videos:
            _fail(
                "REFERENCE_VIDEO_UNSUPPORTED",
                f"This model accepts at most {model.max_reference_videos} reference videos; "
                f"got {len(videos)}.",
            )
        if model.references_exclude_frames and (request.start_frame_url or request.end_frame_url):
            _fail(
                "REFERENCES_UNSUPPORTED",
                "This model excludes first/last frames when reference images are used.",
            )
    elif mode == "extend" and images:
        if model.extend_max_reference_images <= 0:
            _fail(
                "REFERENCES_UNSUPPORTED",
                "This model does not accept reference images on extend.",
            )
        if len(images) > model.extend_max_reference_images:
            _fail(
                "REFERENCES_UNSUPPORTED",
                f"This model accepts at most {model.extend_max_reference_images} reference "
                f"images on extend; got {len(images)}.",
            )
    elif images:
        _fail(
            "REFERENCES_UNSUPPORTED",
            "reference_image_urls are only valid in ref2v mode, or extend on models that "
            "advertise extendMaxReferenceImages.",
        )
    if mode != "ref2v" and audios:
        _fail("REFERENCE_AUDIO_UNSUPPORTED", "reference_audio_urls are only valid in ref2v mode.")

    if mode == "motion":
        if len(videos) != 1:
            _fail("REFERENCE_VIDEO_REQUIRED", "motion mode requires exactly one reference video.")
        if not request.start_frame_url:
            _fail("START_FRAME_REQUIRED", "motion mode requires start_frame_url.")
    elif videos and mode != "ref2v":
        _fail(
            "REFERENCE_VIDEO_UNSUPPORTED",
            "reference_video_urls are only valid in ref2v or motion mode.",
        )

    _check_urls(images, field="reference_image_urls")
    _check_urls(audios, field="reference_audio_urls")
    _check_urls(videos, field="reference_video_urls")


def _validate_video_mode_fields(
    request: VideoCreateRequest, model: VideoModel, mode: str | None
) -> None:
    if mode in {"i2v", "fl2v"} and not request.start_frame_url:
        _fail("START_FRAME_REQUIRED", f"mode {mode!r} requires start_frame_url.")
    if mode == "fl2v" and not request.end_frame_url:
        _fail("END_FRAME_REQUIRED", "fl2v requires end_frame_url (and start_frame_url).")
    if mode != "fl2v" and request.end_frame_url:
        _fail("MODE_UNSUPPORTED", "end_frame_url is only valid in fl2v mode.")

    if mode in _SOURCE_MODES:
        if not request.source_video_url:
            _fail("SOURCE_VIDEO_REQUIRED", f"mode {mode!r} requires source_video_url.")
        if request.start_frame_url or request.end_frame_url:
            _fail(
                "SOURCE_VIDEO_UNSUPPORTED",
                "Source-video modes reject first/last frames.",
            )
        if request.reference_image_urls and mode != "extend":
            _fail(
                "SOURCE_VIDEO_UNSUPPORTED",
                "Only extend accepts image references alongside a source video.",
            )
    elif request.source_video_url:
        _fail(
            "SOURCE_VIDEO_UNSUPPORTED",
            "source_video_url is only valid for edit/retake/extend/upscale.",
        )

    if mode == "retake":
        if request.retake_start_seconds is None or request.retake_duration_seconds is None:
            _fail(
                "RETAKE_RANGE_INVALID",
                "retake requires retake_start_seconds and retake_duration_seconds.",
            )
        if (
            model.retake_max_duration_seconds is not None
            and request.retake_duration_seconds > model.retake_max_duration_seconds
        ):
            _fail(
                "RETAKE_RANGE_INVALID",
                f"retake_duration_seconds exceeds this model's limit of "
                f"{model.retake_max_duration_seconds}.",
            )
    if request.context_seconds is not None:
        if mode not in {"retake", "extend"}:
            _fail("CONTEXT_UNSUPPORTED", "context_seconds is only valid for retake/extend.")
        if (
            model.max_context_seconds is not None
            and request.context_seconds > model.max_context_seconds
        ):
            _fail(
                "CONTEXT_UNSUPPORTED",
                f"context_seconds exceeds this model's limit of {model.max_context_seconds}.",
            )

    if request.keep_original_audio and (
        mode not in {"edit", "motion", "upscale"} or not model.supports_keep_original_audio
    ):
        _fail(
            "KEEP_ORIGINAL_AUDIO_UNSUPPORTED",
            "keep_original_audio is only valid for edit/motion/upscale on models that support it.",
        )
    if request.with_audio is not None:
        if model.audio == "none" and request.with_audio:
            _fail("AUDIO_UNSUPPORTED", "This model produces no audio.")
        if model.audio == "always" and request.with_audio is False:
            _fail(
                "AUDIO_UNSUPPORTED", "This model always produces audio; with_audio cannot be false."
            )

    if request.camera_motion is not None and request.camera_motion not in model.camera_motions:
        _fail(
            "CAMERA_MOTION_UNSUPPORTED",
            f"camera_motion {request.camera_motion!r} is not advertised by this model."
            + (f" Supported: {', '.join(model.camera_motions)}." if model.camera_motions else ""),
        )


def _validate_video_duration(
    request: VideoCreateRequest, model: VideoModel, mode: str | None
) -> None:
    if request.duration is None:
        return
    # On extend, `duration` is the length ADDED: it has its own limit and the
    # model's generation lengths do not apply to it.
    if mode == "extend" and model.extend_max_duration_seconds is not None:
        if not 0 < request.duration <= model.extend_max_duration_seconds:
            _fail(
                "DURATION_UNSUPPORTED",
                f"extend adds at most {model.extend_max_duration_seconds:g} seconds on this "
                f"model; got {request.duration}.",
            )
        return
    if model.durations and request.duration not in model.durations:
        _fail(
            "DURATION_UNSUPPORTED",
            f"duration {request.duration} is not advertised. Supported: "
            f"{', '.join(str(d) for d in model.durations)}.",
        )


def validate_video(request: VideoCreateRequest, caps: Capabilities) -> VideoModel:
    model = _resolve_model(caps.models.ss_videos, request.model, "video")
    mode = _resolve_mode(request.mode, model.capabilities)
    _resolve_variant(model, request.variant, mode)
    _check_enum(request.resolution, model.resolution, "RESOLUTION_UNSUPPORTED", "resolution")
    _check_enum(
        request.aspect_ratio,
        model.aspect_ratios,
        "ASPECT_RATIO_UNSUPPORTED",
        "aspect_ratio",
    )
    _validate_video_duration(request, model, mode)
    _check_prompt(request.prompt, model.prompt_char_limit, 3000)
    _validate_video_references(request, model, mode)
    _validate_video_mode_fields(request, model, mode)
    return model


# --- music / sfx -----------------------------------------------------------


def validate_music(request: MusicCreateRequest, caps: Capabilities) -> MusicModel:
    model = _resolve_model(caps.models.music, request.model, "music")
    mode = _resolve_mode(request.mode, model.capabilities)
    _resolve_variant(model, request.variant, mode)
    _check_prompt(request.prompt, model.prompt_char_limit, 2000)
    if (
        request.duration is not None
        and model.max_duration_seconds is not None
        and request.duration > model.max_duration_seconds
    ):
        _fail(
            "DURATION_UNSUPPORTED",
            f"duration exceeds this model's maximum of {model.max_duration_seconds}s.",
        )
    if request.score and not model.supports_score:
        _fail("MODE_UNSUPPORTED", "This model does not accept an ABC score.")
    if request.audio_url:
        if not model.supports_cover:
            _fail("MODE_UNSUPPORTED", "This model does not cover source audio.")
        if len(request.audio_url) > 4096:
            _fail("INVALID_ARGUMENTS", "audio_url is longer than 4096 characters.")
        parts = urlsplit(request.audio_url)
        if parts.scheme not in {"http", "https"} or not parts.netloc:
            _fail("INVALID_ARGUMENTS", "audio_url must be an http(s) URL.")
        if request.variant is not None and request.variant != "cover":
            _fail("MODE_UNSUPPORTED", "audio_url requires the cover variant.")
        if request.score:
            _fail("INVALID_ARGUMENTS", "Send either audio_url or score, not both.")
    if request.lyrics and not model.supports_vocals:
        _fail("MODE_UNSUPPORTED", "This model does not support vocals/lyrics.")
    if request.instrumental and not model.supports_instrumental:
        _fail("MODE_UNSUPPORTED", "This model does not support instrumental renders.")
    return model


def validate_sfx(request: SfxCreateRequest, caps: Capabilities) -> SfxModel:
    model = _resolve_model(caps.models.sfx, request.model, "sfx")
    mode = _resolve_mode(request.mode, model.capabilities)
    _resolve_variant(model, request.variant, mode)
    _check_prompt(request.prompt, model.prompt_char_limit, 2000)
    if (
        request.duration is not None
        and model.max_duration_seconds is not None
        and request.duration > model.max_duration_seconds
    ):
        _fail(
            "DURATION_UNSUPPORTED",
            f"duration exceeds this model's maximum of {model.max_duration_seconds}s.",
        )
    if request.negative_prompt and not model.supports_negative_prompt:
        _fail("MODE_UNSUPPORTED", "This model does not accept a negative prompt.")
    return model


def validate_speech(request: SpeechCreateRequest, caps: Capabilities) -> SpeechModel:
    model = _resolve_model(caps.models.speech, request.model, "speech")
    mode = _resolve_mode(request.mode, model.capabilities)
    variant = _resolve_variant(model, request.variant, mode)
    _check_prompt(request.prompt, model.prompt_char_limit, 4000)
    if (
        request.duration is not None
        and model.max_duration_seconds is not None
        and request.duration > model.max_duration_seconds
    ):
        _fail(
            "DURATION_UNSUPPORTED",
            f"duration exceeds this model's maximum of {model.max_duration_seconds}s.",
        )
    references = request.reference_audio_urls or []
    _check_urls(references, field="reference_audio_urls")
    if references and not model.supports_voice_clone:
        _fail("REFERENCE_AUDIO_UNSUPPORTED", "This model cannot clone from reference audio.")
    if len(references) > 1:
        _fail("REFERENCE_AUDIO_UNSUPPORTED", "Only one reference clip is accepted.")
    if variant is not None and variant.id == "clone" and not references:
        _fail("REFERENCE_AUDIO_REQUIRED", "Voice cloning requires a reference audio clip.")
    return model


def validate_story(request: StoryCreateRequest, caps: Capabilities) -> StoryModel:
    model = _resolve_model(caps.models.stories, request.model, "story")
    mode = _resolve_mode(request.mode, model.capabilities)
    _resolve_variant(model, request.variant, mode)
    _check_enum(request.resolution, model.resolution, "RESOLUTION_UNSUPPORTED", "resolution")
    _check_enum(
        request.aspect_ratio,
        model.aspect_ratios,
        "ASPECT_RATIO_UNSUPPORTED",
        "aspect_ratio",
    )
    _check_prompt(request.prompt, model.prompt_char_limit, 3000)
    if request.duration is not None:
        if model.max_duration_seconds is not None and request.duration > model.max_duration_seconds:
            _fail(
                "DURATION_UNSUPPORTED",
                f"duration exceeds this model's maximum of {model.max_duration_seconds}s.",
            )
        if model.min_duration_seconds is not None and request.duration < model.min_duration_seconds:
            _fail(
                "DURATION_UNSUPPORTED",
                f"duration is below this model's minimum of {model.min_duration_seconds}s.",
            )
    return model

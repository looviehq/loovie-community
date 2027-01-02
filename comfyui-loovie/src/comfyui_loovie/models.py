"""Model catalogue for the BYO server.

The contract is model-agnostic, but a *server* has to know which models it
actually offers. This module is that registry: it turns the workflows registered
in ``config.yaml`` into a set of model descriptors the capabilities manifest can
publish and the create routes can validate against.

A model is only advertised when at least one of its workflows is registered. A
partially installed model (say, LTX 2.5 fast but not pro) advertises only the
modes/variants whose workflow exists, so the app never offers something the
server cannot run.

Workflow names are deliberately conventional (``ltx25-t2v-fast``,
``pika-flex-ref2v-official``) and every entry can be overridden in
``config.yaml`` under ``models.workflows``. The app never sees a workflow name;
it sees a model id + variant, and the server maps those here.
"""

from __future__ import annotations

import copy
import subprocess
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from functools import lru_cache
from typing import Any

# Audio policy for a model.
AUDIO_NONE = "none"
AUDIO_OPTIONAL = "optional"
AUDIO_ALWAYS = "always"

# LTX 2.5 advanced video operations. `edit` is a full-clip restyle, `retake`
# regenerates a time window, `extend` lengthens a clip, and `motion` follows a
# reference video. Ingredients reuse `ref2v`. Camera control is a request field
# on any of these modes, not a mode of its own.
VIDEO_MODES = (
    "t2v",
    "i2v",
    "fl2v",
    "ref2v",
    "edit",
    "retake",
    "extend",
    "motion",
    "upscale",
)
SOURCE_VIDEO_MODES = ("edit", "retake", "extend", "upscale")
IMAGE_MODES = ("t2i", "i2i")
SFX_MODES = ("t2s",)
# Speech generation. `t2sp` is text-to-speech; the variant decides whether the
# voice comes from a written description (`design`) or a reference clip
# (`clone`).
SPEECH_MODES = ("t2sp",)

# Camera moves the LTX 2.5 prompt conditioning understands. The reference
# implementation turns these into explicit camera language in the prompt.
CAMERA_MOTIONS = (
    "static",
    "dolly_in",
    "dolly_out",
    "dolly_left",
    "dolly_right",
    "jib_up",
    "jib_down",
    "pan_left",
    "pan_right",
    "tilt_up",
    "tilt_down",
    "focus_shift",
)

# How this model wants references SPELLED in the prompt. Loovie's compiler
# (`compilePromptReferences`) reads this and rewrites the user's `@Tag`
# handles into the model's own positional vocabulary, so the value has to
# match what the graph actually feeds the model:
#
#   minimax-h3       H3 ref2va: numbered `<Picture N>` / `<Video N>` / `<Audio N>`
#   minimax-h3-max   fal's H3 Max, bare `Image N` (no angle brackets)
#   seedance-2       `@ImageN` / `@VideoN`
#   wan-3-0          bare `ImageN` (no space)
#   pika-h3-flex     Pika's hosted Flex API, `reference image N` prose
#   kling-o3         elements (`@ElementN`) plus images (`@ImageN`)
#   none             no positional contract; `@Tag` is flattened to the bare
#                    name and given a plain legend, which is what a graph that
#                    composites its references into ONE picture needs
REFERENCE_DIALECTS = (
    "minimax-h3",
    "minimax-h3-max",
    "seedance-2",
    "wan-3-0",
    "pika-h3-flex",
    "kling-o3",
    "none",
)

# How this model wants spoken dialogue written.
#
#   h3              `<d>[Language] words</d>` blocks, the only form H3 speaks
#                   (words outside a block are scene description)
#   language-hints  inline "in <Language>" hints for an audio-capable model
#                   that does not use H3's block syntax
#   none            speech is left exactly as the user wrote it
DIALOGUE_SYNTAXES = ("h3", "language-hints", "none")

# V1 closed enums. The legacy compatibility view must stay inside these; an old
# app fails the WHOLE parse on an unknown value.
_V1_VIDEO_MODES = ("t2v", "i2v", "fl2v")
_V1_VIDEO_RESOLUTIONS = ("720p", "1080p")
_V1_VIDEO_ASPECTS = ("auto", "16:9", "9:16", "1:1")
_V1_IMAGE_MODES = ("t2i", "i2i")
_V1_IMAGE_RESOLUTIONS = ("720p", "1K", "2K")
_V1_IMAGE_ASPECTS = ("auto", "1:1", "16:9", "9:16", "4:3")
_V1_VARIANTS = ("fast", "pro")


@dataclass(frozen=True)
class VariantSpec:
    """One user-selectable recipe inside a model."""

    id: str
    label: str
    description: str = ""
    default: bool = False
    draft: bool = False
    # Optional narrowing for this variant only (e.g. Pika HD cannot take refs).
    capabilities: tuple[str, ...] | None = None
    max_reference_images: int | None = None
    # None inherits the model's max_reference_audios.
    max_reference_audios: int | None = None
    # None inherits the model's max_reference_videos.
    max_reference_videos: int | None = None
    # Optional per-variant workflow-name suffix override; defaults to the id.
    workflow_suffix: str | None = None
    # Whether this variant can follow a caller-supplied ABC score. Drives the
    # music model's `supportsScore` flag: it is only advertised when an
    # accepting variant's workflow is actually registered.
    accepts_score: bool = False


@dataclass(frozen=True)
class ModelSpec:
    id: str
    modality: str  # "image" | "video" | "music" | "sfx" | "speech"
    label: str
    description: str
    capabilities: tuple[str, ...]
    variants: tuple[VariantSpec, ...]
    # (mode, variant_id) -> registered workflow name.
    workflows: Mapping[tuple[str, str], str]
    resolutions: tuple[str, ...]
    aspect_ratios: tuple[str, ...]
    durations: tuple[int, ...] = ()
    reference_count: int = 0
    max_reference_images: int = 0
    # Reference audio clips accepted for ref2v (condition the generated
    # soundtrack or performance, e.g. lip-sync). Leave at 0 unless the model's
    # workflow graph has an audio-conditioning input that consumes
    # `reference_audio_urls`. Setting it advertises the capability in the
    # manifest, so a model must only set it once its graph can actually use it.
    # The H3 ref2va graphs do: `LoovieAudioInput` -> `LoovieH3ReferenceToVideo`
    # `ref_audios` (H3 takes up to 3, 2-15 s each, 15 s combined, 15 MB each).
    max_reference_audios: int = 0
    # Reference VIDEO clips accepted for ref2v (distinct from the single
    # `motion` clip). Leave at 0 unless the model's workflow graph has a
    # video-conditioning input that consumes `reference_video_urls` in ref2v
    # mode; setting it advertises the capability in the manifest.
    max_reference_videos: int = 0
    references_exclude_frames: bool = False
    audio: str = AUDIO_NONE
    # Source-video limits for edit/retake/extend/motion. 0 = unsupported.
    max_source_video_seconds: int = 0
    min_source_video_seconds: int = 0
    retake_max_duration_seconds: int = 0
    extend_max_duration_seconds: int = 0
    max_context_seconds: int = 0
    # Reference images accepted by `extend` in addition to the source clip.
    # 0 = extend takes no image references. `extend_reference_workflows`
    # supplies the Ref2VA graph used when references are present; requests
    # without references keep using the model's ordinary `(extend, variant)`
    # workflow.
    extend_max_reference_images: int = 0
    extend_reference_workflows: Mapping[tuple[str, str], str] = field(default_factory=dict)
    # Upscale targets and the largest factor the model can apply.
    upscale_resolutions: tuple[str, ...] = ()
    max_upscale_factor: int = 0
    # Camera moves this model can follow; empty = no camera control.
    camera_motions: tuple[str, ...] = ()
    # Whether edit/motion can keep the source clip's audio track.
    supports_keep_original_audio: bool = False
    # Music-only capabilities.
    max_duration_seconds: int = 240
    supports_vocals: bool = True
    supports_instrumental: bool = True
    # Whether the music graph can follow a caller-supplied ABC score instead
    # of writing its own (a cover of that score's melody and chords).
    supports_score: bool = False
    # Whether the music graph can cover a source song: transcribe the supplied
    # audio to ABC (SheetSage2) and follow that score. Advertised as
    # `supportsCover` and only true when `cover_audio_workflow` is registered.
    supports_cover: bool = False
    # Workflow that covers a source song. Picked when the request carries
    # `audio_url`; the ordinary `cover` workflow still handles score-only
    # covers, so a server without SheetSage2 keeps that variant.
    cover_audio_workflow: str = ""
    # Speech-only capabilities. `voice_design` builds a voice from a written
    # description; `voice_clone` copies timbre from a reference clip (bounded by
    # `max_reference_audio_seconds`). Each is advertised only when the matching
    # workflow is registered.
    supports_voice_design: bool = False
    supports_voice_clone: bool = False
    max_reference_audio_seconds: int = 0
    supports_negative_prompt: bool = True
    # Image models only: honour the requested 1K/2K/4K resolution by scaling
    # the canvas (see `helpers.aspect_ratio.IMAGE_RESOLUTION_AREAS`) instead of
    # using the legacy 768 px table. Off by default so existing graphs keep
    # rendering at the size they were tuned for.
    resolution_scales_canvas: bool = False
    # Optional frame-grid constraint (H3: 17n + 5 at 24 fps). 0 disables.
    frame_step: int = 0
    frame_offset: int = 0
    prompt_char_limit: int = 3000
    # Prompt profile, declared so Loovie can compile a prompt into the shape
    # THIS graph reads (see the constants above). Both default to `none`, which
    # means the prompt is sent exactly as the user wrote it, so a model that
    # declares nothing keeps the old behaviour.
    reference_dialect: str = "none"
    dialogue_syntax: str = "none"
    # Image models only: the model understands a structured caption with
    # bounding boxes. The value names the caption dialect Loovie compiles the
    # user's regions into (currently `ideogram-4.6`); None means no bbox input.
    bbox_format: str | None = None
    vram_gb: float | None = None
    recommended_vram_gb: float | None = None
    # Weight group that must be resident for this model. A switch between
    # groups may require an explicit unload; see `switch_policy`.
    residency_group: str = ""
    # v1 fast/pro -> v2 variant id. Used by old app builds and the flat view.
    legacy_variants: Mapping[str, str] = field(default_factory=dict)
    default: bool = False
    recommended: bool = False
    min_comfyui: str | None = None
    # Per-mode residency overrides (H3 FL2VA vs Ref2VA are different checkpoints).
    residency_by_mode: Mapping[str, str] = field(default_factory=dict)


def _grid(
    modes: Iterable[str], variants: Iterable[str], template: str
) -> dict[tuple[str, str], str]:
    out: dict[tuple[str, str], str] = {}
    for mode in modes:
        for variant in variants:
            out[(mode, variant)] = template.format(mode=mode, variant=variant)
    return out


def _ltx(model_id: str, prefix: str, generation: str) -> ModelSpec:
    workflows = _grid(
        ("t2v", "i2v", "fl2v"),
        ("fast", "pro"),
        f"{prefix}-{{mode}}-{{variant}}",
    )
    return ModelSpec(
        id=model_id,
        modality="video",
        label=f"LTX {generation}",
        description=(
            "Lightricks LTX video with synchronized audio. "
            "fast is the distilled recipe, pro the two-stage quality recipe."
        ),
        capabilities=("t2v", "i2v", "fl2v"),
        variants=(
            VariantSpec("fast", "Fast", "Distilled, faster."),
            VariantSpec(
                "pro",
                "Pro",
                "Two-stage spatial upscale, highest quality.",
            ),
        ),
        workflows=workflows,
        # LTX 2.5's distilled transformer rejects latents below 540p
        # (tensor-size mismatch at the sampler); 384p/480p are H3 cells.
        resolutions=("540p", "720p", "1080p", "2K"),
        aspect_ratios=("auto", "16:9", "9:16", "1:1", "4:3", "3:4"),
        durations=tuple(range(1, 9)) if generation == "2.3" else tuple(range(2, 11)),
        audio=AUDIO_OPTIONAL,
        # LTX reads a prose prompt with no positional reference vocabulary, so
        # there is nothing to compile; its audio path does take the inline
        # language hints the hosted LTX renders already get.
        dialogue_syntax="language-hints",
        vram_gb=24,
        recommended_vram_gb=32,
        residency_group=f"{model_id}-group",
        legacy_variants={"fast": "fast", "pro": "pro"},
        min_comfyui="0.32.0",
    )


def _ltx25() -> ModelSpec:
    """LTX 2.5: generation plus the advanced edit/retake/extend/motion surface.

    The advanced modes are advertised only when their workflow exists, so a
    server that ships only the generation graphs still behaves exactly as it
    did before. Ingredients are `ref2v`; camera control is a request field.
    """

    model_id = "ltx-2.5"
    workflows = {
        ("t2v", "fast"): "ltx25-t2v-fast",
        ("i2v", "fast"): "ltx25-i2v-fast",
        ("fl2v", "fast"): "ltx25-fl2v-fast",
        ("ref2v", "fast"): "ltx25-ref2v-fast",
        ("edit", "fast"): "ltx25-edit-fast",
        ("retake", "fast"): "ltx25-retake-fast",
        ("extend", "fast"): "ltx25-extend-fast",
        ("motion", "fast"): "ltx25-motion-fast",
        ("upscale", "fast"): "ltx25-upscale-fast",
    }
    return ModelSpec(
        id=model_id,
        modality="video",
        label="LTX 2.5",
        description=(
            "Lightricks LTX video with synchronized audio. "
            "fast is the distilled recipe; supports text/image/first-last-frame "
            "generation, ingredient references, editing, retake, extension, "
            "motion control and camera moves."
        ),
        capabilities=VIDEO_MODES,
        variants=(VariantSpec("fast", "Fast", "Distilled, faster.", default=True),),
        workflows=workflows,
        # LTX 2.5's distilled transformer rejects latents below 540p
        # (tensor-size mismatch at the sampler); 384p/480p are H3 cells.
        resolutions=("540p", "720p", "1080p", "2K"),
        aspect_ratios=("auto", "16:9", "9:16", "1:1", "4:3", "3:4"),
        durations=tuple(range(2, 11)),
        reference_count=1,
        max_reference_images=4,
        references_exclude_frames=True,
        audio=AUDIO_OPTIONAL,
        # LTX 2.5 accepts up to ~21 s of source footage. Retake can replace up
        # to 16 s in one pass; extend adds up to 20 s per request.
        max_source_video_seconds=21,
        min_source_video_seconds=3,
        retake_max_duration_seconds=16,
        extend_max_duration_seconds=20,
        max_context_seconds=20,
        upscale_resolutions=("1080p", "2K", "4K"),
        max_upscale_factor=2,
        camera_motions=CAMERA_MOTIONS,
        supports_keep_original_audio=True,
        # `ref2v` builds ONE reference sheet (`LoovieReferenceSheet`), so the
        # prompt addresses the composite by description, not by ordinal:
        # `none` flattens `@Tag` to a bare name and appends a plain legend.
        reference_dialect="none",
        dialogue_syntax="language-hints",
        # Gemma4-12B encoder has 262k tokens of context; the LTX connector
        # RoPE tops out at 4,096 tokens (~21k English chars), so 10k chars
        # stays comfortably inside the model's real input window.
        prompt_char_limit=10000,
        vram_gb=24,
        recommended_vram_gb=32,
        residency_group=f"{model_id}-group",
        legacy_variants={"fast": "fast", "pro": "fast"},
        min_comfyui="0.43.0",
    )


def _pika() -> ModelSpec:
    """MiniMax H3 with Pika's recipes as model-scoped variants.

    The 8-step HD recipe is FL2VA-only and takes no references, so it narrows
    those capabilities on the variant instead of being a separate model.
    """

    model_id = "pika-flex"
    variants = (
        VariantSpec(
            "official",
            "Official",
            "Pika's 6-step recipe; best quality, references supported.",
            default=True,
        ),
        VariantSpec(
            "turbo",
            "Turbo",
            "4-step distill; faster, draft-grade on references.",
            draft=True,
        ),
        VariantSpec(
            "hd",
            "HD",
            "8-step HD recipe, including reference-to-video.",
        ),
        VariantSpec(
            "codecopsd",
            "CodecOPSD",
            "Reference-to-video with codec-pruned condition tokens; "
            "needs the ComfyUI-CodecOPSD custom node.",
            capabilities=("ref2v",),
        ),
        VariantSpec(
            "codecopsd-extra",
            "CodecOPSD Extra",
            "CodecOPSD plus TAEH3 encode, Sol-H3-VAE decode, Sol-Attn and "
            "SageAttention; needs the ComfyUI-CodecOPSD custom node.",
            capabilities=("ref2v",),
        ),
        VariantSpec(
            "codecopsd-video",
            "CodecOPSD Video",
            "Priority pruning at 90% for reference videos; fastest, more drift.",
            capabilities=("ref2v",),
            draft=True,
        ),
    )
    modes = ("t2v", "i2v", "fl2v", "ref2v", "extend")
    workflows: dict[tuple[str, str], str] = {}
    extend_reference_workflows: dict[tuple[str, str], str] = {}
    for variant in variants:
        suffix = variant.workflow_suffix or variant.id
        for mode in modes:
            if variant.capabilities is not None and mode not in variant.capabilities:
                continue
            workflows[(mode, variant.id)] = f"{model_id}-{mode}-{suffix}"
            if mode == "extend":
                extend_reference_workflows[(mode, variant.id)] = f"{model_id}-extend-ref2v-{suffix}"
    return ModelSpec(
        id=model_id,
        modality="video",
        label="Pika H3 Flex",
        description="MiniMax H3 with Pika's 6-step adapters, native audio and reference-to-video.",
        capabilities=modes,
        variants=variants,
        workflows=workflows,
        extend_reference_workflows=extend_reference_workflows,
        resolutions=("384p", "480p", "540p", "768p"),
        aspect_ratios=("auto", "16:9", "9:16", "1:1", "4:3", "3:4"),
        durations=tuple(range(5, 16)),
        max_reference_images=9,
        references_exclude_frames=True,
        # H3 ref2va takes up to three standalone reference audio clips (2-15 s
        # each, 15 s combined) and both ref2v graphs consume them: the
        # `LoovieAudioInput` node feeds `LoovieH3ReferenceToVideo`'s
        # `ref_audios`. The HD variant narrows this to zero.
        max_reference_audios=3,
        # Reference clips (up to 3, 2-15 s each, decoded to 24 fps frames):
        # `LoovieReferenceVideoInput` feeds `LoovieH3ReferenceToVideo`'s
        # `ref_videos`. The HD variant narrows this to zero.
        max_reference_videos=3,
        audio=AUDIO_ALWAYS,
        frame_step=17,
        frame_offset=5,
        # Extend continues a source clip with 17n+5 grid context and Pika's
        # native audio. The H3 single-pass trained ceiling is ~362 frames, so
        # the per-request extension is capped at 12 s and context at 3 s; the
        # server uses a 22-56 frame guide window inside that limit. Reference
        # images run on the Ref2VA checkpoint with the same guide conditioning.
        max_source_video_seconds=15,
        min_source_video_seconds=3,
        extend_max_duration_seconds=12,
        max_context_seconds=3,
        extend_max_reference_images=9,
        # H3 ref2va hands the model numbered `ref_image_N` entries and the
        # tokenizer labels them `<Picture N>`, so the prompt names references by
        # ordinal. Speech only exists inside `<d>` blocks. HD takes no
        # references, but it is the same H3 stack and the dialect costs nothing
        # to declare, so a variant that gains refs inherits the right one.
        reference_dialect="minimax-h3",
        dialogue_syntax="h3",
        # Qwen3-VL-32B (262k-token context) leaves the 3000 default far short.
        prompt_char_limit=10000,
        vram_gb=24,
        recommended_vram_gb=32,
        residency_group="h3-fl2va",
        residency_by_mode={"ref2v": "h3-ref2va", "extend-references": "h3-ref2va"},
        legacy_variants={"fast": "turbo", "pro": "official"},
        min_comfyui="0.43.0",
    )


def _hyperflow_flash() -> ModelSpec:
    """Video Rebirth's 14B few-step distillation of MiniMax H3 (GGUF path)."""

    model_id = "hyperflow-h3-flash"
    workflows = {
        (mode, variant): f"{model_id}-{mode}-{variant}"
        for mode in ("t2v", "i2v", "fl2v", "ref2v")
        for variant in ("fast", "flash", "hq")
    }
    return ModelSpec(
        id=model_id,
        modality="video",
        label="HyperFlow H3 Flash",
        description=(
            "Video Rebirth's 14B distillation of MiniMax H3. "
            "Native audio, first/last-frame and reference-to-video, with a "
            "smaller transformer and lower latency than the full H3 recipes."
        ),
        capabilities=("t2v", "i2v", "fl2v", "ref2v"),
        variants=(
            VariantSpec(
                "fast",
                "Fast",
                "4-step schedule; fastest, draft quality.",
                draft=True,
            ),
            VariantSpec(
                "flash",
                "Flash",
                "6-step schedule; the balanced default.",
                default=True,
            ),
            VariantSpec(
                "hq",
                "HQ",
                "8-step schedule; highest quality, slower.",
            ),
        ),
        workflows=workflows,
        resolutions=("384p", "480p", "540p", "768p"),
        aspect_ratios=("auto", "16:9", "9:16", "1:1", "4:3", "3:4"),
        durations=tuple(range(5, 16)),
        max_reference_images=9,
        references_exclude_frames=True,
        # H3 ref2va: three standalone reference audio clips. The ref2v graphs
        # wire `LoovieAudioInput` into `LoovieH3ReferenceToVideo`'s
        # `ref_audios`, so a voice/timbre reference actually reaches the model.
        max_reference_audios=3,
        # H3 ref2v reference clips: `LoovieReferenceVideoInput` wired into
        # `LoovieH3ReferenceToVideo`'s `ref_videos`.
        max_reference_videos=3,
        audio=AUDIO_ALWAYS,
        frame_step=17,
        frame_offset=5,
        # Same H3 reference and dialogue vocabulary as Pika Flex: numbered
        # `<Picture N>` references, speech only inside `<d>` blocks.
        reference_dialect="minimax-h3",
        dialogue_syntax="h3",
        # Qwen3-VL-32B (262k-token context) leaves the 3000 default far short.
        prompt_char_limit=10000,
        vram_gb=24,
        recommended_vram_gb=32,
        residency_group="hyperflow-h3-fl2va",
        residency_by_mode={"ref2v": "hyperflow-h3-ref2va"},
        legacy_variants={"fast": "fast", "pro": "hq"},
        min_comfyui="0.43.0",
    )


def _singularity_v3() -> ModelSpec:
    """MiniMax H3 PRISM merge with LightX2V TurboFusion 8-step baked in."""

    model_id = "singularity-v3"
    workflows = {
        ("t2v", "turbo-fusion"): "singularity-v3-t2v-turbo-fusion",
        ("ref2v", "turbo-fusion"): "singularity-v3-ref2v-turbo-fusion",
    }
    return ModelSpec(
        id=model_id,
        modality="video",
        label="Singularity V3",
        description=(
            "MiniMax H3 PRISM merge of Singularity V3 and 10Eros Max, with "
            "TurboFusion 8-step baked in. Native audio and reference-to-video."
        ),
        capabilities=("t2v", "ref2v"),
        variants=(
            VariantSpec(
                "turbo-fusion",
                "TurboFusion 8s",
                "8-step Euler recipe baked on the Singularity V3 x 10Eros Max "
                "INT8 merge; no extra LoRA.",
                default=True,
            ),
        ),
        workflows=workflows,
        resolutions=("384p", "480p", "540p", "768p"),
        aspect_ratios=("auto", "16:9", "9:16", "1:1", "4:3", "3:4"),
        durations=tuple(range(5, 16)),
        reference_count=1,
        max_reference_images=9,
        references_exclude_frames=True,
        max_reference_audios=3,
        max_reference_videos=3,
        audio=AUDIO_ALWAYS,
        frame_step=17,
        frame_offset=5,
        # H3 ref2va: numbered `<Picture N>` references and `<d>` dialogue.
        reference_dialect="minimax-h3",
        dialogue_syntax="h3",
        # Qwen3-VL-32B (262k-token context) leaves the 3000 default far short.
        prompt_char_limit=10000,
        vram_gb=24,
        recommended_vram_gb=32,
        residency_group="h3-singularity",
        legacy_variants={"fast": "turbo-fusion", "pro": "turbo-fusion"},
        min_comfyui="0.43.0",
    )


CATALOG: tuple[ModelSpec, ...] = (
    # ── images ─────────────────────────────────────────────────────────────
    ModelSpec(
        id="qwen-image-2.1",
        modality="image",
        label="Qwen-Image 2.1",
        description="7B Qwen image model with native 2K output and up to 10 references.",
        capabilities=("t2i", "i2i"),
        variants=(
            VariantSpec("turbo", "Turbo", "8-step distilled.", default=True),
            VariantSpec("base", "Base", "Full 25-step recipe."),
            VariantSpec(
                "dwd",
                "Turbo + DWD",
                "Turbo with a decoder-free last step (no VAE decode); needs the "
                "Pruna DWD node pack and ComfyUI 0.46+.",
            ),
        ),
        workflows=_grid(
            ("t2i", "i2i"),
            ("turbo", "base", "dwd"),
            "qwen-image-2-1-{mode}-{variant}",
        ),
        resolutions=("1K", "2K"),
        aspect_ratios=("auto", "1:1", "4:3", "3:4", "3:2", "2:3", "16:9", "9:16"),
        reference_count=10,
        # Qwen3-VL-8B encoder: 262k-token context, no truncation.
        prompt_char_limit=10000,
        vram_gb=12,
        recommended_vram_gb=24,
        residency_group="qwen21",
        legacy_variants={"fast": "turbo", "pro": "base"},
        min_comfyui="0.37.0",
    ),
    ModelSpec(
        id="ideogram-4.6-dev",
        modality="image",
        label="Ideogram 4.6 Dev",
        description=(
            "9.3B Ideogram 4.6 Dev: typography-first text-to-image and "
            "one-instruction image editing, INT8 weights."
        ),
        capabilities=("t2i", "i2i"),
        variants=(
            VariantSpec(
                "int8",
                "INT8",
                "INT8 backbone with the Qwen3-VL-8B INT8 encoder, 12-step schedule.",
                default=True,
            ),
        ),
        workflows={
            ("t2i", "int8"): "ideogram-4-6-dev-t2i",
            ("i2i", "int8"): "ideogram-4-6-dev-i2i",
        },
        resolutions=("1K", "2K"),
        aspect_ratios=("auto", "1:1", "4:3", "3:4", "3:2", "2:3", "16:9", "9:16"),
        reference_count=4,
        supports_negative_prompt=False,
        prompt_char_limit=10000,
        bbox_format="ideogram-4.6",
        vram_gb=24,
        recommended_vram_gb=32,
        residency_group="ideogram46",
        legacy_variants={"fast": "int8", "pro": "int8"},
        min_comfyui="0.45.0",
        resolution_scales_canvas=True,
    ),
    ModelSpec(
        id="flux-3-klein",
        modality="image",
        label="FLUX 3 Image Klein",
        description="5.6B FLUX 3 Klein with 4K output and multi-reference editing.",
        capabilities=("t2i", "i2i"),
        variants=(
            VariantSpec("distilled", "Distilled", "16-step distilled.", default=True),
            VariantSpec("base", "Base", "Full 50-step recipe."),
        ),
        workflows=_grid(
            ("t2i", "i2i"),
            ("distilled", "base"),
            "flux-3-klein-{mode}-{variant}",
        ),
        resolutions=("1K", "2K", "4K"),
        aspect_ratios=("auto", "1:1", "4:3", "3:4", "3:2", "2:3", "16:9", "9:16"),
        reference_count=10,
        # Qwen3-VL-4B encoder: 262k-token context, no truncation.
        prompt_char_limit=10000,
        vram_gb=12,
        recommended_vram_gb=16,
        residency_group="flux3-klein",
        legacy_variants={"fast": "distilled", "pro": "base"},
        min_comfyui="0.41.0",
    ),
    ModelSpec(
        id="minimax-h3-image",
        modality="image",
        label="MiniMax H3 Image",
        description=(
            "33B H3 image model: 6-step text-to-image and reference-driven "
            "editing, native from 1 to 16 megapixels."
        ),
        capabilities=("t2i", "i2i"),
        variants=(
            VariantSpec(
                "default",
                "Default",
                "6-step distilled schedule, guidance 1.",
                default=True,
            ),
        ),
        workflows={
            ("t2i", "default"): "minimax-h3-image-t2i",
            ("i2i", "default"): "minimax-h3-image-i2i",
        },
        resolutions=("1K", "2K", "4K"),
        aspect_ratios=("auto", "1:1", "4:3", "3:4", "3:2", "2:3", "16:9", "9:16"),
        # H3 Image takes up to 16 references; the shipped i2i graph wires all
        # sixteen `images.image_N` slots.
        reference_count=16,
        # Guidance is fixed at 1, so the model has no negative-prompt pass.
        supports_negative_prompt=False,
        prompt_char_limit=10000,
        vram_gb=36,
        recommended_vram_gb=64,
        residency_group="h3-image",
        min_comfyui="0.45.0",
        resolution_scales_canvas=True,
    ),
    ModelSpec(
        id="p-image-oss",
        modality="image",
        label="P-Image-OSS (Pruna)",
        description=(
            "Pruna's optimized MiniMax H3 image model: 8-step text-to-image and "
            "editing at up to 8 references, INT8 weights with native ComfyUI nodes."
        ),
        capabilities=("t2i", "i2i"),
        variants=(
            VariantSpec(
                "int8",
                "INT8",
                "INT8 weights, 8-step schedule, no CFG.",
                default=True,
            ),
        ),
        workflows={
            ("t2i", "int8"): "p-image-oss-t2i-int8",
            ("i2i", "int8"): "p-image-oss-i2i-int8",
        },
        # The model renders best at 8 MP; 4 MP is the edit floor. The app's
        # 1K/2K/4K areas map to 1/4/16 MP, so advertise the two useful cells.
        resolutions=("2K", "4K"),
        aspect_ratios=("auto", "1:1", "4:3", "3:4", "3:2", "2:3", "16:9", "9:16"),
        # image_1 is the picture to edit; up to seven further references.
        reference_count=8,
        supports_negative_prompt=False,
        prompt_char_limit=10000,
        reference_dialect="minimax-h3",
        vram_gb=32,
        recommended_vram_gb=48,
        residency_group="p-image-oss",
        min_comfyui="0.45.0",
        resolution_scales_canvas=True,
    ),
    ModelSpec(
        id="moss-image",
        modality="image",
        label="MOSS-Image",
        description="5B OpenMOSS image model with layout control and strong text rendering.",
        capabilities=("t2i", "i2i"),
        variants=(
            VariantSpec("sft", "SFT", "Instruction-tuned.", default=True),
            VariantSpec("base", "Base", "Base checkpoint."),
        ),
        workflows=_grid(("t2i", "i2i"), ("sft", "base"), "moss-image-{mode}-{variant}"),
        resolutions=("1K", "2K"),
        aspect_ratios=("auto", "1:1", "4:3", "3:4", "16:9", "9:16"),
        reference_count=4,
        vram_gb=8,
        recommended_vram_gb=16,
        residency_group="moss-image",
        legacy_variants={"fast": "sft", "pro": "base"},
        min_comfyui="0.32.0",
    ),
    ModelSpec(
        id="stable-audio-3",
        modality="sfx",
        label="Stable Audio 3",
        description="Stable Audio 3 Small SFX: short text-to-sound effects and ambience.",
        capabilities=("t2s",),
        variants=(
            VariantSpec(
                "small",
                "Small",
                "Stable Audio 3 Small, 8-step LCM recipe.",
                default=True,
            ),
        ),
        workflows={("t2s", "small"): "stable-audio-3-t2s-small"},
        resolutions=(),
        aspect_ratios=(),
        max_duration_seconds=60,
        supports_negative_prompt=True,
        prompt_char_limit=2000,
        vram_gb=4,
        recommended_vram_gb=8,
        residency_group="stable-audio-3",
        default=True,
    ),
    ModelSpec(
        id="moss-soundeffect-v2",
        modality="sfx",
        label="MOSS SoundEffect v2",
        description=(
            "MOSS-SoundEffect v2: open text-to-SFX (Apache-2.0), up to 30 s at 48 kHz. "
            "Requires the optional moss_soundeffect_v2 package."
        ),
        capabilities=("t2s",),
        variants=(
            VariantSpec(
                "default",
                "Default",
                "20-step flow-matching recipe with the DAC VAE.",
                default=True,
            ),
        ),
        workflows={("t2s", "default"): "moss-soundeffect-v2-t2s"},
        resolutions=(),
        aspect_ratios=(),
        max_duration_seconds=30,
        supports_negative_prompt=False,
        prompt_char_limit=2000,
        vram_gb=6,
        recommended_vram_gb=12,
        residency_group="moss-soundeffect-v2",
        default=False,
    ),
    # ── speech ─────────────────────────────────────────────────────────────
    ModelSpec(
        id="voxcpm2",
        modality="speech",
        label="VoxCPM2",
        description=(
            "VoxCPM2 text-to-speech: design a voice from a written description, "
            "clone a voice from a short reference clip, or narrate in a preset "
            "voice. Apache-2.0, 30 languages, 48 kHz output."
        ),
        capabilities=("t2sp",),
        variants=(
            VariantSpec(
                "design",
                "Voice design",
                "Build a voice from a description; no reference audio needed.",
                default=True,
            ),
            VariantSpec(
                "clone",
                "Voice clone",
                "Copy the timbre of a short reference clip, with optional style notes.",
            ),
        ),
        workflows={
            ("t2sp", "design"): "voxcpm2-t2sp-design",
            ("t2sp", "clone"): "voxcpm2-t2sp-clone",
        },
        resolutions=(),
        aspect_ratios=(),
        max_duration_seconds=120,
        supports_voice_design=True,
        supports_voice_clone=True,
        max_reference_audio_seconds=60,
        prompt_char_limit=2000,
        vram_gb=8,
        recommended_vram_gb=12,
        residency_group="voxcpm2",
    ),
    # ── music / audio ──────────────────────────────────────────────────────
    ModelSpec(
        id="yue2",
        modality="music",
        label="YuE2",
        description=(
            "YuE2 text-to-music: a full song with vocals or an instrumental "
            "render from a style prompt and optional lyric sheet."
        ),
        capabilities=("t2m",),
        variants=(VariantSpec("fast", "Fast", "Reference YuE2 recipe.", default=True),),
        workflows={("t2m", "fast"): "yue2-t2m-fast"},
        resolutions=(),
        aspect_ratios=(),
        max_duration_seconds=240,
        supports_vocals=True,
        supports_instrumental=True,
        prompt_char_limit=2000,
        vram_gb=4,
        recommended_vram_gb=8,
        residency_group="yue2",
        default=True,
    ),
    # ACE Music Flash's nodes landed after ComfyUI v0.48.2; the Docker pin is
    # the support commit until the next tagged release.
    ModelSpec(
        id="ace-music-flash",
        modality="music",
        label="ACE Music v1 Flash",
        description=(
            "ACE Music v1 Flash text-to-music: a full song with vocals or an "
            "instrumental render from a caption and optional lyric sheet, with "
            "an editable ABC score and plan."
        ),
        capabilities=("t2m",),
        variants=(
            VariantSpec(
                "flash",
                "Flash",
                "ACE Music v1 Flash INT8, 15-step ab3 recipe.",
                default=True,
            ),
            VariantSpec(
                "cover",
                "Cover",
                "Cover a source song, or follow a supplied ABC score.",
                accepts_score=True,
            ),
        ),
        workflows={
            ("t2m", "flash"): "ace-music-flash-t2m",
            ("t2m", "cover"): "ace-music-flash-cover",
        },
        resolutions=(),
        aspect_ratios=(),
        # The graph caps a song at 600 s (10 minutes), 48 kHz stereo.
        max_duration_seconds=600,
        supports_vocals=True,
        supports_instrumental=True,
        supports_score=True,
        supports_cover=True,
        cover_audio_workflow="ace-music-flash-cover-audio",
        prompt_char_limit=2000,
        # ~6.9 GB INT8 checkpoint; upstream runs from 8 GB of GPU memory.
        vram_gb=8,
        recommended_vram_gb=16,
        residency_group="ace-music-flash",
    ),
    # ── video ──────────────────────────────────────────────────────────────
    _ltx("ltx-2.3", "ltx23", "2.3"),
    _ltx25(),
    _pika(),
    _hyperflow_flash(),
    _singularity_v3(),
    ModelSpec(
        id="longcat-avatar-1.6",
        modality="video",
        label="LongCat Video Avatar 1.6",
        description=(
            "Meituan LongCat-Video-Avatar 1.6: audio-driven talking video from a "
            "start picture and a speech clip. The video is as long as the speech."
        ),
        capabilities=("ref2v",),
        variants=(
            VariantSpec(
                "distilled",
                "Distilled",
                "8 steps with the DMD + OPSD LoRAs, cfg 1.",
                default=True,
            ),
        ),
        workflows={("ref2v", "distilled"): "longcat-avatar-1-6-distilled"},
        resolutions=("480p", "720p"),
        aspect_ratios=("auto", "16:9", "9:16", "1:1", "4:3", "3:4"),
        # One start picture (the person) and one speech clip (the audio that
        # drives the lip-sync and is muxed into the result).
        reference_count=1,
        max_reference_images=1,
        max_reference_audios=1,
        max_reference_videos=0,
        audio=AUDIO_ALWAYS,
        # The length comes from the speech, not from the request. The contract
        # still requires a non-empty duration list, so advertise the nominal
        # output window the reference hardware can finish inside the 30-minute
        # task budget: one 93-frame (3.72 s) segment is the floor, and ~30 s is
        # about ten segments at 480p.
        durations=tuple(range(4, 31)),
        # A natural prompt (no `<Picture n>` vocabulary); dialogue is carried by
        # the speech clip, not by `<d>` blocks.
        reference_dialect="none",
        dialogue_syntax="none",
        supports_negative_prompt=False,
        prompt_char_limit=3000,
        vram_gb=16,
        recommended_vram_gb=24,
        residency_group="longcat-avatar",
        min_comfyui="0.44.0",
    ),
)


def _available_modes(spec: ModelSpec, registered: set[str]) -> tuple[str, ...]:
    return tuple(mode for mode in spec.capabilities if _available_variants(spec, mode, registered))


def _available_variants(
    spec: ModelSpec, mode: str, registered: set[str]
) -> tuple[VariantSpec, ...]:
    out = []
    for variant in spec.variants:
        if variant.capabilities is not None and mode not in variant.capabilities:
            continue
        workflow = spec.workflows.get((mode, variant.id))
        if workflow and workflow in registered:
            out.append(variant)
            continue
        # The audio-cover graph is a second route for the `cover` variant. Keep
        # the variant when that graph is registered even if the score-only
        # cover graph is not, so a server can ship song covers without the
        # optional ABC-score path.
        if variant.id == "cover" and spec.cover_audio_workflow in registered:
            out.append(variant)
    return tuple(out)


def _filter_to_available(spec: ModelSpec, registered: set[str]) -> ModelSpec | None:
    modes = _available_modes(spec, registered)
    if not modes:
        return None
    variants = tuple(
        variant
        for variant in spec.variants
        if any(variant in _available_variants(spec, mode, registered) for mode in modes)
    )
    # Keep only workflows whose mode/variant survived AND whose graph is
    # actually registered. The cover variant can survive on the audio-cover
    # graph alone, in which case the score-only graph must not be advertised.
    workflows = {
        key: name
        for key, name in spec.workflows.items()
        if key[0] in modes and any(v.id == key[1] for v in variants) and name in registered
    }
    extend_reference_workflows = {
        key: name
        for key, name in spec.extend_reference_workflows.items()
        if key[0] in modes
        and key[0] in SOURCE_VIDEO_MODES
        and any(v.id == key[1] for v in variants)
        and name in registered
    }
    supports_score = spec.supports_score and any(
        variant.accepts_score and any((mode, variant.id) in workflows for mode in modes)
        for variant in variants
    )
    return replace(
        spec,
        capabilities=modes,
        variants=variants,
        workflows=workflows,
        extend_reference_workflows=extend_reference_workflows,
        extend_max_reference_images=(
            spec.extend_max_reference_images if extend_reference_workflows else 0
        ),
        supports_score=supports_score,
        supports_cover=(
            spec.supports_cover
            and bool(spec.cover_audio_workflow)
            and spec.cover_audio_workflow in registered
            and any(variant.id == "cover" for variant in variants)
        ),
    )


def _config_models(config: Mapping[str, Any] | None) -> Mapping[str, Any]:
    if not config:
        return {}
    value = config.get("models")
    return value if isinstance(value, Mapping) else {}


def _enabled_ids(config: Mapping[str, Any] | None, modality: str) -> set[str] | None:
    enabled = _config_models(config).get("enabled")
    if not isinstance(enabled, Mapping):
        return None
    values = enabled.get(modality)
    if values is None:
        return None
    if isinstance(values, str):
        values = [values]
    if not isinstance(values, list):
        return None
    return {str(v).strip() for v in values if str(v).strip()}


def _workflow_overrides(config: Mapping[str, Any] | None) -> Mapping[str, Any]:
    overrides = _config_models(config).get("workflows")
    return overrides if isinstance(overrides, Mapping) else {}


def _apply_overrides(spec: ModelSpec, config: Mapping[str, Any] | None) -> ModelSpec:
    override = _workflow_overrides(config).get(spec.id)
    if not isinstance(override, Mapping):
        return spec
    workflows = dict(spec.workflows)
    for key, value in override.items():
        if not isinstance(key, str) or "-" not in key:
            continue
        mode, _, variant = key.partition("-")
        if mode and variant and isinstance(value, str) and value.strip():
            workflows[(mode, variant)] = value.strip()
    return replace(spec, workflows=workflows)


def available_models(
    config: Mapping[str, Any] | None,
    workflow_names: Iterable[str],
) -> list[ModelSpec]:
    """Return the models this server can actually serve, filtered by config.

    A model is available when it is enabled (or no enabled list was given) and at
    least one of its workflows is registered. Its advertised modes/variants are
    narrowed to the workflows that exist, so a partial install never promises
    something it cannot run.
    """

    registered = {str(name) for name in workflow_names}
    out: list[ModelSpec] = []
    for base in CATALOG:
        enabled = _enabled_ids(config, base.modality)
        if enabled is not None and base.id not in enabled:
            continue
        spec = _apply_overrides(base, config)
        filtered = _filter_to_available(spec, registered)
        if filtered is None:
            continue
        out.append(filtered)
    return out


def default_model(
    specs: Iterable[ModelSpec], config: Mapping[str, Any] | None, modality: str
) -> ModelSpec | None:
    models = [spec for spec in specs if spec.modality == modality]
    if not models:
        return None
    defaults = _config_models(config).get("defaults")
    explicit = defaults.get(modality) if isinstance(defaults, Mapping) else None
    if isinstance(explicit, str):
        for spec in models:
            if spec.id == explicit:
                return spec
    for spec in models:
        if spec.default:
            return spec
    return models[0]


def default_variant(spec: ModelSpec) -> VariantSpec:
    for variant in spec.variants:
        if variant.default:
            return variant
    return spec.variants[0]


def find_variant(spec: ModelSpec, variant_id: str | None) -> VariantSpec | None:
    """Resolve a requested variant, accepting the v1 fast/pro aliases."""

    raw = (variant_id or "").strip()
    if not raw:
        return default_variant(spec)
    for variant in spec.variants:
        if variant.id == raw:
            return variant
    legacy = spec.legacy_variants.get(raw)
    if legacy:
        for variant in spec.variants:
            if variant.id == legacy:
                return variant
    return None


def _prompt_profile(spec: ModelSpec) -> dict[str, str] | None:
    """The declared prompt profile, or None when the model needs no shaping.

    Both fields are always present: a consumer that reads only one of them gets
    the model's real answer for the other instead of a missing key it has to
    guess a default for.
    """

    if spec.reference_dialect == "none" and spec.dialogue_syntax == "none":
        return None
    return {
        "referenceDialect": spec.reference_dialect,
        "dialogueSyntax": spec.dialogue_syntax,
    }


def model_descriptor(spec: ModelSpec, *, default: bool) -> dict[str, Any]:
    """The v2 `models.*` entry for one model."""

    descriptor: dict[str, Any] = {
        "id": spec.id,
        "label": spec.label,
        "description": spec.description,
        "default": default,
        "capabilities": list(spec.capabilities),
    }
    if spec.recommended:
        descriptor["recommended"] = True
    if spec.vram_gb is not None:
        descriptor["vramGb"] = spec.vram_gb
    if spec.recommended_vram_gb is not None:
        descriptor["recommendedVramGb"] = spec.recommended_vram_gb
    if spec.modality == "music":
        descriptor["maxDurationSeconds"] = spec.max_duration_seconds
        descriptor["supportsVocals"] = spec.supports_vocals
        descriptor["supportsInstrumental"] = spec.supports_instrumental
        descriptor["supportsScore"] = spec.supports_score
        descriptor["supportsCover"] = spec.supports_cover
        descriptor["promptCharLimit"] = spec.prompt_char_limit
        descriptor["variants"] = [
            {
                "id": variant.id,
                "label": variant.label,
                **({"description": variant.description} if variant.description else {}),
                **({"default": True} if variant.default else {}),
            }
            for variant in spec.variants
        ]
        return descriptor
    if spec.modality == "sfx":
        descriptor["maxDurationSeconds"] = spec.max_duration_seconds
        descriptor["supportsNegativePrompt"] = spec.supports_negative_prompt
        descriptor["promptCharLimit"] = spec.prompt_char_limit
        descriptor["variants"] = [
            {
                "id": variant.id,
                "label": variant.label,
                **({"description": variant.description} if variant.description else {}),
                **({"default": True} if variant.default else {}),
            }
            for variant in spec.variants
        ]
        return descriptor
    if spec.modality == "speech":
        descriptor["maxDurationSeconds"] = spec.max_duration_seconds
        descriptor["supportsVoiceDesign"] = spec.supports_voice_design
        descriptor["supportsVoiceClone"] = spec.supports_voice_clone
        if spec.supports_voice_clone:
            descriptor["maxReferenceAudioSeconds"] = spec.max_reference_audio_seconds
        descriptor["promptCharLimit"] = spec.prompt_char_limit
        descriptor["variants"] = [
            {
                "id": variant.id,
                "label": variant.label,
                **({"description": variant.description} if variant.description else {}),
                **({"default": True} if variant.default else {}),
            }
            for variant in spec.variants
        ]
        return descriptor
    if spec.modality == "image":
        descriptor["referenceCount"] = spec.reference_count
        if spec.bbox_format:
            descriptor["bbox"] = True
            descriptor["bboxFormat"] = spec.bbox_format
    else:
        descriptor["referenceCount"] = 1 if "i2v" in spec.capabilities else 0
        descriptor["maxReferenceImages"] = spec.max_reference_images
        descriptor["maxReferenceAudios"] = spec.max_reference_audios
        descriptor["maxReferenceVideos"] = spec.max_reference_videos
        if spec.max_reference_images > 0:
            descriptor["referencesExcludeFrames"] = spec.references_exclude_frames
        descriptor["durations"] = list(spec.durations)
        descriptor["audio"] = spec.audio
        prompt_profile = _prompt_profile(spec)
        if prompt_profile is not None:
            descriptor["prompt"] = prompt_profile
        if spec.max_source_video_seconds and any(
            mode in spec.capabilities for mode in (*SOURCE_VIDEO_MODES, "motion")
        ):
            descriptor["maxSourceVideoSeconds"] = spec.max_source_video_seconds
            if spec.min_source_video_seconds:
                descriptor["minSourceVideoSeconds"] = spec.min_source_video_seconds
        if spec.retake_max_duration_seconds and "retake" in spec.capabilities:
            descriptor["retakeMaxDurationSeconds"] = spec.retake_max_duration_seconds
        if spec.extend_max_duration_seconds and "extend" in spec.capabilities:
            descriptor["extendMaxDurationSeconds"] = spec.extend_max_duration_seconds
        if spec.extend_max_reference_images and "extend" in spec.capabilities:
            descriptor["extendMaxReferenceImages"] = spec.extend_max_reference_images
        if spec.max_context_seconds and (
            "retake" in spec.capabilities or "extend" in spec.capabilities
        ):
            descriptor["maxContextSeconds"] = spec.max_context_seconds
        if spec.upscale_resolutions and "upscale" in spec.capabilities:
            descriptor["upscaleResolutions"] = list(spec.upscale_resolutions)
            if spec.max_upscale_factor:
                descriptor["maxUpscaleFactor"] = spec.max_upscale_factor
        if spec.camera_motions:
            descriptor["cameraMotions"] = list(spec.camera_motions)
        if spec.supports_keep_original_audio:
            descriptor["supportsKeepOriginalAudio"] = True
    descriptor["resolution"] = list(spec.resolutions)
    descriptor["aspectRatios"] = list(spec.aspect_ratios)
    descriptor["promptCharLimit"] = spec.prompt_char_limit
    descriptor["variants"] = [
        {
            "id": variant.id,
            "label": variant.label,
            **({"description": variant.description} if variant.description else {}),
            **({"default": True} if variant.default else {}),
            **({"draft": True} if variant.draft else {}),
            **(
                {"capabilities": list(variant.capabilities)}
                if variant.capabilities is not None
                else {}
            ),
            **(
                {"maxReferenceImages": variant.max_reference_images}
                if variant.max_reference_images is not None
                else {}
            ),
            **(
                {"maxReferenceAudios": variant.max_reference_audios}
                if variant.max_reference_audios is not None
                else {}
            ),
            **(
                {"maxReferenceVideos": variant.max_reference_videos}
                if variant.max_reference_videos is not None
                else {}
            ),
        }
        for variant in spec.variants
    ]
    return descriptor


def _v1_image_section(spec: ModelSpec) -> dict[str, Any] | None:
    modes = [mode for mode in spec.capabilities if mode in _V1_IMAGE_MODES]
    resolutions = [r for r in spec.resolutions if r in _V1_IMAGE_RESOLUTIONS]
    aspects = [a for a in spec.aspect_ratios if a in _V1_IMAGE_ASPECTS]
    available = {variant.id for variant in spec.variants}
    variants = [v for v in _V1_VARIANTS if spec.legacy_variants.get(v) in available]
    if not modes or not resolutions or not aspects or not variants:
        return None
    return {
        "capabilities": modes,
        "referenceCount": spec.reference_count,
        "resolution": resolutions,
        "variants": variants,
        "aspectRatios": aspects,
        "promptCharLimit": spec.prompt_char_limit,
    }


def _v1_video_section(spec: ModelSpec) -> dict[str, Any] | None:
    modes = [mode for mode in spec.capabilities if mode in _V1_VIDEO_MODES]
    resolutions = [r for r in spec.resolutions if r in _V1_VIDEO_RESOLUTIONS]
    aspects = [a for a in spec.aspect_ratios if a in _V1_VIDEO_ASPECTS]
    available = {variant.id for variant in spec.variants}
    variants = [v for v in _V1_VARIANTS if spec.legacy_variants.get(v) in available]
    if not modes or not resolutions or not aspects or not variants or not spec.durations:
        return None
    return {
        "capabilities": modes,
        "referenceCount": 1 if "i2v" in spec.capabilities else 0,
        "resolution": resolutions,
        "variants": variants,
        "aspectRatios": aspects,
        "durations": list(spec.durations),
        "supportsAudio": spec.audio != AUDIO_NONE,
        "promptCharLimit": spec.prompt_char_limit,
    }


def _v1_music_section(spec: ModelSpec) -> dict[str, Any]:
    return {
        "capabilities": ["t2m"],
        "maxDurationSeconds": spec.max_duration_seconds,
        "supportsVocals": spec.supports_vocals,
        "supportsInstrumental": spec.supports_instrumental,
        "supportsScore": spec.supports_score,
        "supportsCover": spec.supports_cover,
        "promptCharLimit": spec.prompt_char_limit,
    }


def legacy_section(spec: ModelSpec | None) -> dict[str, Any] | None:
    """The v1 flat view for a default model, or None when it cannot be expressed."""

    if spec is None:
        return None
    if spec.modality == "image":
        return _v1_image_section(spec)
    if spec.modality == "music":
        return _v1_music_section(spec)
    if spec.modality == "sfx":
        return None
    if spec.modality == "speech":
        return None
    return _v1_video_section(spec)


def resolve_model(specs: Iterable[ModelSpec], model_id: str | None) -> ModelSpec | None:
    raw = (model_id or "").strip()
    if not raw:
        return None
    for spec in specs:
        if spec.id == raw:
            return spec
    return None


def resolve_workflow(
    specs: Iterable[ModelSpec],
    *,
    model_id: str | None,
    mode: str,
    variant_id: str | None,
    default_model_id: str | None,
    audio_cover: bool = False,
    has_reference_images: bool = False,
) -> tuple[ModelSpec | None, VariantSpec | None, str | None]:
    """Resolve a request to (model, variant, workflow name).

    Returns ``(None, None, None)`` when no model was named; callers then fall
    back to the legacy default. Raises ``LookupError`` with a stable code when a
    model/variant is named but unusable.

    ``audio_cover`` is set when the request carries `audio_url`: the model's
    cover variant then resolves to its SheetSage2 audio-to-ABC graph instead of
    the score-only cover graph. Omitted/empty `variant` selects `cover`.
    """

    models = list(specs)
    spec = resolve_model(models, model_id)
    if spec is None:
        if (model_id or "").strip():
            raise LookupError("MODEL_NOT_ENABLED")
        spec = resolve_model(models, default_model_id)
        if spec is None:
            return None, None, None
    if mode not in spec.capabilities:
        raise LookupError("MODE_UNSUPPORTED")
    if audio_cover:
        if not spec.supports_cover or not spec.cover_audio_workflow:
            raise LookupError("COVER_UNSUPPORTED")
        cover_variant = find_variant(spec, variant_id or "cover")
        if cover_variant is None or cover_variant.id != "cover":
            raise LookupError("COVER_UNSUPPORTED")
        return spec, cover_variant, spec.cover_audio_workflow
    variant = find_variant(spec, variant_id)
    if variant is None:
        raise LookupError("VARIANT_UNSUPPORTED")
    if variant.capabilities is not None and mode not in variant.capabilities:
        raise LookupError("MODE_UNSUPPORTED")
    if mode == "extend" and has_reference_images:
        workflow = spec.extend_reference_workflows.get((mode, variant.id))
        if not workflow:
            raise LookupError("REFERENCES_UNSUPPORTED")
        return spec, variant, workflow
    workflow = spec.workflows.get((mode, variant.id))
    if not workflow:
        raise LookupError("VARIANT_UNSUPPORTED")
    return spec, variant, workflow


def residency_group(spec: ModelSpec, mode: str, *, has_reference_images: bool = False) -> str:
    if mode == "extend" and has_reference_images:
        return spec.residency_by_mode.get("extend-references", spec.residency_group)
    return spec.residency_by_mode.get(mode, spec.residency_group)


#: Canvas an opted-in image model falls back to when the caller sends no
#: resolution. 4 MP is the documented sweet spot for MiniMax H3 Image: 1 MP is
#: visibly soft and 16 MP costs roughly six times the sampling time.
DEFAULT_SCALED_IMAGE_RESOLUTION = "2K"


def image_canvas_resolution(spec: ModelSpec, requested: str | None) -> str:
    """Resolution to hand `LoovieSettings` for an image request.

    `auto` keeps the legacy 768 px table, which is what every graph that was
    tuned before the resolution field existed expects. Only models that set
    `resolution_scales_canvas` get a real 1K/2K/4K canvas.
    """

    if not spec.resolution_scales_canvas:
        return "auto"
    cleaned = (requested or "").strip()
    if cleaned in spec.resolutions:
        return cleaned
    return DEFAULT_SCALED_IMAGE_RESOLUTION


def validate_request_values(
    spec: ModelSpec,
    variant: VariantSpec,
    *,
    mode: str,
    resolution: str | None = None,
    aspect_ratio: str | None = None,
    duration: float | int | None = None,
    reference_count: int = 0,
    with_audio: bool = False,
    has_start_frame: bool = False,
    has_end_frame: bool = False,
    has_source_video: bool = False,
    reference_video_count: int = 0,
    reference_audio_count: int = 0,
    retake_start_seconds: float | int | None = None,
    retake_duration_seconds: float | int | None = None,
    extend_side: str | None = None,
    context_seconds: float | int | None = None,
    camera_motion: str | None = None,
    keep_original_audio: bool = False,
) -> str | None:
    """Return a stable error code when a request is outside the model's caps.

    The route layer maps the code to a 400. Every branch is checked here rather
    than in the graph so a bad request never reaches ComfyUI's queue.
    """

    if mode not in spec.capabilities:
        return "MODE_UNSUPPORTED"
    if variant.capabilities is not None and mode not in variant.capabilities:
        return "MODE_UNSUPPORTED"

    if camera_motion and camera_motion not in spec.camera_motions:
        return "CAMERA_MOTION_UNSUPPORTED"

    if keep_original_audio and (
        not spec.supports_keep_original_audio or mode not in ("edit", "motion", "upscale")
    ):
        return "KEEP_ORIGINAL_AUDIO_UNSUPPORTED"

    if mode in SOURCE_VIDEO_MODES and not has_source_video:
        return "SOURCE_VIDEO_REQUIRED"
    if mode not in SOURCE_VIDEO_MODES and mode != "motion" and has_source_video:
        return "SOURCE_VIDEO_UNSUPPORTED"
    if mode == "motion":
        if not has_start_frame:
            return "START_FRAME_REQUIRED"
        if reference_video_count != 1:
            return "REFERENCE_VIDEO_REQUIRED"

    if mode in SOURCE_VIDEO_MODES:
        if not spec.max_source_video_seconds:
            return "SOURCE_VIDEO_UNSUPPORTED"
        if mode == "retake":
            if not spec.retake_max_duration_seconds:
                return "MODE_UNSUPPORTED"
            if retake_start_seconds is None or retake_duration_seconds is None:
                return "RETAKE_RANGE_INVALID"
            try:
                start = float(retake_start_seconds)
                length = float(retake_duration_seconds)
            except (TypeError, ValueError):
                return "RETAKE_RANGE_INVALID"
            if start < 0 or length < 2 or length > spec.retake_max_duration_seconds:
                return "RETAKE_RANGE_INVALID"
            if start + length > spec.max_source_video_seconds:
                return "RETAKE_RANGE_INVALID"
        if mode == "extend":
            if not spec.extend_max_duration_seconds:
                return "MODE_UNSUPPORTED"
            if (extend_side or "end").lower() not in ("start", "end"):
                return "EXTEND_SIDE_INVALID"
            if context_seconds is not None:
                try:
                    context = float(context_seconds)
                except (TypeError, ValueError):
                    return "CONTEXT_UNSUPPORTED"
                if context < 0 or context > spec.max_context_seconds:
                    return "CONTEXT_UNSUPPORTED"
                if duration is not None:
                    try:
                        if context + float(duration) > spec.max_source_video_seconds:
                            return "CONTEXT_UNSUPPORTED"
                    except (TypeError, ValueError):
                        return "DURATION_UNSUPPORTED"
        if mode in ("edit", "retake", "extend") and duration is not None:
            try:
                seconds = float(duration)
            except (TypeError, ValueError):
                return "DURATION_UNSUPPORTED"
            upper = (
                spec.retake_max_duration_seconds
                if mode == "retake"
                else spec.extend_max_duration_seconds
                if mode == "extend"
                else spec.max_source_video_seconds
            )
            if seconds <= 0 or seconds > upper:
                return "DURATION_UNSUPPORTED"
        # Source-video modes reject first/last frames. Reference images are
        # accepted by `extend` only on models that advertise
        # `extendMaxReferenceImages`.
        if mode in SOURCE_VIDEO_MODES and (has_start_frame or has_end_frame):
            return "REFERENCES_UNSUPPORTED"
        if (
            mode in SOURCE_VIDEO_MODES
            and reference_count > 0
            and (
                mode != "extend"
                or not spec.extend_max_reference_images
                or reference_count > spec.extend_max_reference_images
            )
        ):
            return "REFERENCES_UNSUPPORTED"

    if spec.modality == "music":
        if duration is not None:
            try:
                if float(duration) > spec.max_duration_seconds:
                    return "DURATION_UNSUPPORTED"
            except (TypeError, ValueError):
                return "DURATION_UNSUPPORTED"
        return None

    if spec.modality == "sfx":
        seconds = 5.0 if duration is None else duration
        try:
            seconds = float(seconds)
        except (TypeError, ValueError):
            return "DURATION_UNSUPPORTED"
        if seconds < 1 or seconds > spec.max_duration_seconds:
            return "DURATION_UNSUPPORTED"
        return None

    if spec.modality == "speech":
        if duration is not None:
            try:
                if float(duration) > spec.max_duration_seconds:
                    return "DURATION_UNSUPPORTED"
            except (TypeError, ValueError):
                return "DURATION_UNSUPPORTED"
        if reference_audio_count > 0 and not spec.supports_voice_clone:
            return "REFERENCE_AUDIO_UNSUPPORTED"
        if reference_audio_count > 1:
            return "REFERENCE_AUDIO_UNSUPPORTED"
        if variant.id == "clone" and reference_audio_count == 0:
            return "REFERENCE_AUDIO_REQUIRED"
        return None

    if mode == "upscale" and resolution and resolution not in spec.upscale_resolutions:
        return "RESOLUTION_UNSUPPORTED"
    if mode != "upscale" and resolution and resolution not in spec.resolutions:
        return "RESOLUTION_UNSUPPORTED"

    if aspect_ratio and aspect_ratio not in spec.aspect_ratios:
        return "ASPECT_RATIO_UNSUPPORTED"

    # Source-video modes validate their own duration windows above; the
    # generation duration list describes output clips, not retake length.
    if duration is not None and spec.durations and mode not in SOURCE_VIDEO_MODES:
        try:
            seconds = round(float(duration))
        except (TypeError, ValueError):
            return "DURATION_UNSUPPORTED"
        if seconds not in spec.durations:
            return "DURATION_UNSUPPORTED"

    if with_audio and spec.audio == AUDIO_NONE:
        return "AUDIO_UNSUPPORTED"

    max_refs = (
        spec.extend_max_reference_images
        if mode == "extend"
        else variant.max_reference_images
        if variant.max_reference_images is not None
        else (spec.max_reference_images or spec.reference_count)
    )
    if reference_count > max_refs:
        return "REFERENCES_UNSUPPORTED"

    if (
        reference_count > 0
        and spec.references_exclude_frames
        and (has_start_frame or has_end_frame)
    ):
        return "REFERENCES_UNSUPPORTED"

    # Reference VIDEO clips. `motion` carries exactly one clip on its own
    # contract (checked above); every other mode except ref2v takes none.
    if reference_video_count > 0 and mode != "motion":
        max_videos = (
            variant.max_reference_videos
            if variant.max_reference_videos is not None
            else spec.max_reference_videos
        )
        if mode != "ref2v" or reference_video_count > max_videos:
            return "REFERENCE_VIDEO_UNSUPPORTED"
        if spec.references_exclude_frames and (has_start_frame or has_end_frame):
            return "REFERENCES_UNSUPPORTED"

    if reference_audio_count > 0:
        max_audios = (
            variant.max_reference_audios
            if variant.max_reference_audios is not None
            else spec.max_reference_audios
        )
        if mode != "ref2v" or reference_audio_count > max_audios:
            return "REFERENCE_AUDIO_UNSUPPORTED"
        # MiniMax H3 requires a picture or a clip alongside reference audio
        # ("Reference audio cannot be used alone, it must be accompanied by a
        # reference image or video"). Audio-only ref2v is NOT a valid request
        # for any model here: it used to be allowed on the theory that audio
        # rides its own budget, and the vendor then answered 400 well after the
        # job had been queued.
        if reference_count == 0 and reference_video_count == 0:
            return "REFERENCE_AUDIO_UNSUPPORTED"

    # Some reference input is required once the mode is ref2v.
    if (
        mode == "ref2v"
        and reference_count == 0
        and reference_audio_count == 0
        and reference_video_count == 0
    ):
        return "REFERENCES_REQUIRED"
    if mode in ("i2v", "fl2v") and not has_start_frame:
        return "START_FRAME_REQUIRED"
    if mode == "fl2v" and not has_end_frame:
        return "END_FRAME_REQUIRED"
    if has_end_frame and not has_start_frame:
        return "START_FRAME_REQUIRED"

    return None


@lru_cache(maxsize=1)
def detect_hardware() -> dict[str, Any] | None:
    """Best-effort GPU name + VRAM. Never raises; None when unknown."""

    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total",
                "--format=csv,noheader,nounits",
            ],
            stderr=subprocess.DEVNULL,
            timeout=2,
            text=True,
        )
    except Exception:
        out = ""
    lines = [line.strip() for line in out.splitlines() if line.strip()]
    # Report the largest card; a multi-GPU ComfyUI still loads one model at a time.
    best: dict[str, Any] | None = None
    for line in lines:
        name, _, memory = line.partition(",")
        try:
            vram = round(float(memory.strip()) / 1024, 1)
        except ValueError:
            continue
        candidate = {"gpuName": name.strip(), "vramGb": vram}
        if best is None or vram > float(best["vramGb"]):
            best = candidate

    # GB10 / unified-memory boxes report `[N/A]` for nvidia-smi's memory.total.
    # Fall back to torch so the app can still show VRAM fit badges.
    if best is None:
        try:
            import torch

            if torch.cuda.is_available():
                props = torch.cuda.get_device_properties(0)
                best = {
                    "gpuName": str(props.name),
                    "vramGb": round(float(props.total_memory) / (1024**3), 1),
                }
        except Exception:
            best = None

    return best


def shared_models_config(config: Mapping[str, Any] | None) -> Mapping[str, Any]:
    return _config_models(config)


def copy_catalog() -> list[ModelSpec]:
    """Deep copy of the built-in catalogue (tests / custom tooling)."""

    return [copy.deepcopy(spec) for spec in CATALOG]

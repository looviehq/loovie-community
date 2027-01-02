"""Capability-driven MCP tool definitions and handlers."""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

from mcp import types

from .capabilities import CapabilitiesRegistry
from .config import Settings
from .contract import (
    ContractClient,
    ImageCreateRequest,
    JobTimeoutError,
    MusicCreateRequest,
    SfxCreateRequest,
    SpeechCreateRequest,
    StoryCreateRequest,
    TaskFailedError,
    TaskKind,
    VideoCreateRequest,
)
from .contract.models import Capabilities
from .jobs import JobRunner
from .results import (
    error_blocks,
    failure_blocks,
    success_blocks,
    task_summary,
    timeout_blocks,
)
from .validation import (
    ValidationFailure,
    validate_image,
    validate_music,
    validate_sfx,
    validate_speech,
    validate_story,
    validate_video,
)

ProgressReporter = Callable[[float, float | None, str | None], Awaitable[None]]
ToolsChangedNotifier = Callable[[], Awaitable[None]]

_SOURCE_MODES = frozenset({"edit", "retake", "extend", "upscale"})


@dataclass
class ToolRuntime:
    client: ContractClient
    registry: CapabilitiesRegistry
    runner: JobRunner
    settings: Settings
    task_kinds: dict[str, TaskKind] = field(default_factory=dict)


@dataclass
class ToolCallContext:
    report_progress: ProgressReporter
    notify_tools_changed: ToolsChangedNotifier


def _union(values: Iterable[Any]) -> list[Any]:
    return sorted({value for value in values if value is not None})


def _control_props() -> dict[str, Any]:
    return {
        "wait": {
            "type": "boolean",
            "default": True,
            "description": (
                "Block until the job finishes (default). Set false to return the "
                "taskId immediately and resume with wait_for_task."
            ),
        },
        "timeout_seconds": {
            "type": "number",
            "minimum": 1,
            "description": (
                "Maximum seconds to wait when wait=true. On timeout the task keeps "
                "running server-side and the taskId is returned."
            ),
        },
    }


def _model_lines(models: Sequence[Any]) -> str:
    lines: list[str] = []
    for model in models:
        bits = [model.id]
        if model.label and model.label != model.id:
            bits[-1] += f" ({model.label})"
        if model.default:
            bits.append("default")
        if model.capabilities:
            bits.append("modes " + ", ".join(model.capabilities))
        for attr, label in (
            ("reference_count", "refs"),
            ("max_reference_images", "ref images"),
            ("max_reference_audios", "ref audios"),
            ("max_reference_videos", "ref videos"),
            ("extend_max_reference_images", "extend ref images"),
        ):
            value = getattr(model, attr, 0)
            if value:
                bits.append(f"{label} {value}")
        if getattr(model, "resolution", None):
            bits.append("resolutions " + ", ".join(model.resolution))
        if getattr(model, "durations", None):
            bits.append("durations " + ", ".join(str(d) for d in model.durations))
        if getattr(model, "extend_max_duration_seconds", None):
            bits.append(f"extend adds up to {model.extend_max_duration_seconds:g}s")
        if getattr(model, "camera_motions", None):
            bits.append("camera " + ", ".join(model.camera_motions))
        if getattr(model, "audio", "none") != "none":
            bits.append(f"audio {model.audio}")
        if getattr(model, "max_duration_seconds", None):
            bits.append(f"max {model.max_duration_seconds}s")
        if model.variants:
            variants = ", ".join(
                variant.id + (" (default)" if variant.default else "") for variant in model.variants
            )
            bits.append("variants " + variants)
        lines.append("- " + "; ".join(bits))
    return "\n".join(lines)


_BLOCKING_NOTE = (
    "The call blocks until the job finishes and streams progress; pass wait=false "
    "to return a taskId immediately."
)


class Toolset:
    def __init__(self, runtime: ToolRuntime) -> None:
        self._runtime = runtime

    # --- registration ---------------------------------------------------

    async def list_tools(self) -> list[types.Tool]:
        caps = await self._runtime.registry.get()
        tools = [
            self._health_tool(),
            self._capabilities_tool(),
            self._refresh_tool(),
            self._status_tool(),
            self._wait_tool(),
            self._upload_tool(),
        ]
        if caps.models.images:
            tools.append(self._image_tool(caps))
        if caps.models.ss_videos:
            tools.append(self._video_tool(caps))
        if caps.models.music:
            tools.append(self._music_tool(caps))
        if caps.models.sfx:
            tools.append(self._sfx_tool(caps))
        if caps.models.speech:
            tools.append(self._speech_tool(caps))
        if caps.models.stories:
            tools.append(self._story_tool(caps))
        return tools

    async def call(
        self,
        name: str,
        arguments: dict[str, Any] | None,
        context: ToolCallContext,
    ) -> list[types.ContentBlock]:
        args = dict(arguments or {})
        handler = {
            "loovie_health": self._call_health,
            "loovie_capabilities": self._call_capabilities,
            "refresh_capabilities": self._call_refresh,
            "get_task_status": self._call_status,
            "wait_for_task": self._call_wait,
            "upload_file": self._call_upload,
            "generate_image": self._call_generate_image,
            "generate_video": self._call_generate_video,
            "generate_music": self._call_generate_music,
            "generate_sfx": self._call_generate_sfx,
            "generate_speech": self._call_generate_speech,
            "generate_story": self._call_generate_story,
        }.get(name)
        if handler is None:
            return error_blocks(f"Unknown tool {name!r}.")
        return await handler(args, context)

    # --- always-on tools ------------------------------------------------

    def _health_tool(self) -> types.Tool:
        return types.Tool(
            name="loovie_health",
            description=(
                "Check whether the Loovie BYO server is reachable, ready, and what phase it is in."
            ),
            input_schema={"type": "object", "properties": {}},
        )

    def _capabilities_tool(self) -> types.Tool:
        return types.Tool(
            name="loovie_capabilities",
            description=(
                "Return the Loovie BYO server's capability manifest: models, modes, "
                "variants, resolutions, reference limits, durations and audio support. "
                "This is the source of truth for what the server can do."
            ),
            input_schema={"type": "object", "properties": {}},
        )

    def _refresh_tool(self) -> types.Tool:
        return types.Tool(
            name="refresh_capabilities",
            description=(
                "Re-fetch the capability manifest from the BYO server and rebuild the "
                "tool list. Use after changing the server's model config."
            ),
            input_schema={"type": "object", "properties": {}},
        )

    def _status_tool(self) -> types.Tool:
        return types.Tool(
            name="get_task_status",
            description=(
                "Poll one generation task and return its current state, progress and result."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "task_id": {
                        "type": "string",
                        "description": "taskId returned by a create call.",
                    },
                    "kind": {
                        "type": "string",
                        "enum": ["images", "videos", "music", "sfx", "speech", "stories"],
                        "description": (
                            "Modality of the task. Optional when this MCP process created "
                            "the task; required after a restart."
                        ),
                    },
                },
                "required": ["task_id"],
            },
        )

    def _wait_tool(self) -> types.Tool:
        return types.Tool(
            name="wait_for_task",
            description=(
                "Wait for an existing generation task to finish, streaming progress, "
                "and return the result."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "task_id": {
                        "type": "string",
                        "description": "taskId returned by a create call.",
                    },
                    "kind": {
                        "type": "string",
                        "enum": ["images", "videos", "music", "sfx", "speech", "stories"],
                        "description": (
                            "Modality of the task. Optional when known from this process."
                        ),
                    },
                    "timeout_seconds": {
                        "type": "number",
                        "minimum": 1,
                        "description": (
                            "Maximum seconds to wait. The task keeps running on timeout."
                        ),
                    },
                },
                "required": ["task_id"],
            },
        )

    def _upload_tool(self) -> types.Tool:
        return types.Tool(
            name="upload_file",
            description=(
                "Stage a local file in the BYO server's input store and return a URL "
                "usable in a later generation request. Provide either path or data_base64."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Local path to the file to upload."},
                    "filename": {
                        "type": "string",
                        "description": "Name to store under. Defaults to the path's file name.",
                    },
                    "data_base64": {
                        "type": "string",
                        "description": "Base64-encoded file bytes, as an alternative to path.",
                    },
                },
            },
        )

    # --- generation tools ----------------------------------------------

    def _image_tool(self, caps: Capabilities) -> types.Tool:
        models = caps.models.images
        modes = _union(c for m in models for c in m.capabilities)
        variants = _union(v.id for m in models for v in m.variants)
        resolutions = _union(r for m in models for r in m.resolution)
        ratios = _union(r for m in models for r in m.aspect_ratios)
        max_refs = max((m.reference_count for m in models), default=0)
        max_prompt = max((m.prompt_char_limit or 3000 for m in models), default=3000)
        supports_mask = any(m.bbox for m in models)
        props: dict[str, Any] = {
            "prompt": {
                "type": "string",
                "maxLength": max_prompt,
                "description": "Text description of the image to generate.",
            },
            "model": {
                "type": "string",
                "enum": [m.id for m in models],
                "description": "Image model id; omit for the server default.",
            },
        }
        if modes:
            props["mode"] = {
                "type": "string",
                "enum": modes,
                "description": "t2i = text-to-image; i2i = image (+ references)-to-image.",
            }
        if variants:
            props["variant"] = {
                "type": "string",
                "enum": variants,
                "description": "Model-scoped variant.",
            }
        if resolutions:
            props["resolution"] = {"type": "string", "enum": resolutions}
        if ratios:
            props["aspect_ratio"] = {"type": "string", "enum": ratios}
        if "i2i" in modes and max_refs > 0:
            props["image_urls"] = {
                "type": "array",
                "items": {"type": "string"},
                "maxItems": max_refs,
                "description": "Reference images for i2i as http(s) URLs the server can fetch.",
            }
        if supports_mask:
            props["mask_url"] = {
                "type": "string",
                "description": "Optional inpainting mask URL (requires image_urls).",
            }
        props["seed"] = {"type": "integer", "default": -1, "description": "-1 means random."}
        props.update(_control_props())
        return types.Tool(
            name="generate_image",
            description=(
                "Generate an image on the Loovie BYO server. "
                f"{_BLOCKING_NOTE}\n\nModels:\n{_model_lines(models)}"
            ),
            input_schema={"type": "object", "properties": props, "required": ["prompt"]},
        )

    def _video_tool(self, caps: Capabilities) -> types.Tool:
        models = caps.models.ss_videos
        all_modes = {mode for m in models for mode in m.capabilities}
        variants = _union(v.id for m in models for v in m.variants)
        resolutions = _union(r for m in models for r in m.resolution)
        ratios = _union(r for m in models for r in m.aspect_ratios)
        # Extend takes any whole second up to its own limit, which can be shorter
        # than the shortest generation length.
        extend_max = max(
            (int(m.extend_max_duration_seconds or 0) for m in models if "extend" in m.capabilities),
            default=0,
        )
        durations = sorted({d for m in models for d in m.durations} | {*range(1, extend_max + 1)})
        max_prompt = max((m.prompt_char_limit or 3000 for m in models), default=3000)
        max_ref_images = max(
            (max(m.max_reference_images, m.extend_max_reference_images) for m in models),
            default=0,
        )
        max_ref_audios = max((m.max_reference_audios for m in models), default=0)
        max_ref_videos = max((m.max_reference_videos for m in models), default=0)
        has_motion = "motion" in all_modes
        if has_motion:
            max_ref_videos = max(max_ref_videos, 1)
        has_start = bool(all_modes & {"i2v", "fl2v"}) or has_motion
        has_end = "fl2v" in all_modes
        has_source = bool(all_modes & _SOURCE_MODES)
        has_retake = "retake" in all_modes
        has_extend = "extend" in all_modes
        camera_motions = _union(c for m in models for c in m.camera_motions)
        keep_audio = any(m.supports_keep_original_audio for m in models)
        audio_optional = any(m.audio == "optional" for m in models)

        props: dict[str, Any] = {
            "prompt": {
                "type": "string",
                "maxLength": max_prompt,
                "description": "Text description of the shot.",
            },
            "model": {
                "type": "string",
                "enum": [m.id for m in models],
                "description": "Video model id; omit for the server default.",
            },
        }
        if all_modes:
            props["mode"] = {
                "type": "string",
                "enum": sorted(all_modes),
                "description": (
                    "t2v text-to-video; i2v image-to-video; fl2v first+last frame; "
                    "ref2v reference-driven; edit/retake/extend/motion/upscale operate "
                    "on a source video. extend also takes reference_image_urls on models "
                    "advertising extendMaxReferenceImages. Per-model availability is in "
                    "the description."
                ),
            }
        if variants:
            props["variant"] = {
                "type": "string",
                "enum": variants,
                "description": "Model-scoped variant.",
            }
        if resolutions:
            props["resolution"] = {"type": "string", "enum": resolutions}
        if ratios:
            props["aspect_ratio"] = {"type": "string", "enum": ratios}
        if durations:
            props["duration"] = {
                "type": "integer",
                "enum": durations,
                "description": (
                    "Clip duration in seconds; must be advertised by the selected model. "
                    "For extend it is the length added, up to the model's extend limit."
                ),
            }
        if has_start:
            props["start_frame_url"] = {
                "type": "string",
                "description": "Start frame http(s) URL (required for i2v/fl2v/motion).",
            }
        if has_end:
            props["end_frame_url"] = {
                "type": "string",
                "description": "End frame URL (fl2v only; requires start_frame_url).",
            }
        if max_ref_images > 0:
            props["reference_image_urls"] = {
                "type": "array",
                "items": {"type": "string"},
                "maxItems": max_ref_images,
                "description": (
                    "Reference images for ref2v, or for extend on models that advertise "
                    "extendMaxReferenceImages."
                ),
            }
        if max_ref_audios > 0:
            props["reference_audio_urls"] = {
                "type": "array",
                "items": {"type": "string"},
                "maxItems": max_ref_audios,
                "description": (
                    "Reference audio clips for ref2v (needs an image or video reference)."
                ),
            }
        if max_ref_videos > 0:
            props["reference_video_urls"] = {
                "type": "array",
                "items": {"type": "string"},
                "maxItems": max_ref_videos,
                "description": "For motion: exactly one clip. For ref2v: conditioning clips.",
            }
        if has_source:
            props["source_video_url"] = {
                "type": "string",
                "description": "Source clip for edit/retake/extend/upscale.",
            }
        if has_retake:
            props["retake_start_seconds"] = {
                "type": "number",
                "minimum": 0,
                "description": "Retake window start in the source clip.",
            }
            props["retake_duration_seconds"] = {
                "type": "number",
                "minimum": 2,
                "description": "Retake window length.",
            }
        if has_extend:
            props["extend_side"] = {
                "type": "string",
                "enum": ["start", "end"],
                "default": "end",
                "description": "Which end of the source clip to extend.",
            }
        if has_retake or has_extend:
            props["context_seconds"] = {
                "type": "number",
                "minimum": 0,
                "description": "Seconds of source context for retake/extend.",
            }
        if camera_motions:
            props["camera_motion"] = {"type": "string", "enum": camera_motions}
        if has_source or has_motion:
            props["source_strength"] = {
                "type": "number",
                "minimum": 0,
                "maximum": 10,
                "description": "How strongly the source clip conditions the output.",
            }
        if keep_audio:
            props["keep_original_audio"] = {
                "type": "boolean",
                "default": False,
                "description": "Keep the source audio (edit/motion/upscale only).",
            }
        if audio_optional:
            props["with_audio"] = {
                "type": "boolean",
                "description": "Opt into synchronized audio where the model makes it optional.",
            }
        props["seed"] = {"type": "integer", "default": -1, "description": "-1 means random."}
        props.update(_control_props())
        return types.Tool(
            name="generate_video",
            description=(
                "Generate a single-shot video on the Loovie BYO server. "
                f"{_BLOCKING_NOTE}\n\nModels:\n{_model_lines(models)}"
            ),
            input_schema={"type": "object", "properties": props, "required": ["prompt"]},
        )

    def _music_tool(self, caps: Capabilities) -> types.Tool:
        models = caps.models.music
        modes = _union(c for m in models for c in m.capabilities)
        variants = _union(v.id for m in models for v in m.variants)
        max_duration = max((m.max_duration_seconds or 0 for m in models), default=0)
        max_prompt = max((m.prompt_char_limit or 2000 for m in models), default=2000)
        supports_score = any(m.supports_score for m in models)
        supports_cover = any(m.supports_cover for m in models)
        supports_vocals = any(m.supports_vocals for m in models)
        supports_instrumental = any(m.supports_instrumental for m in models)
        props: dict[str, Any] = {
            "prompt": {
                "type": "string",
                "maxLength": max_prompt,
                "description": "Style prompt: genre, instruments, vocal character, tempo.",
            },
            "model": {
                "type": "string",
                "enum": [m.id for m in models],
                "description": "Music model id; omit for the server default.",
            },
        }
        if modes:
            props["mode"] = {"type": "string", "enum": modes}
        if variants:
            props["variant"] = {"type": "string", "enum": variants}
        if supports_vocals:
            props["lyrics"] = {
                "type": "string",
                "description": (
                    "Lyric sheet with section tags (e.g. [Verse], [Chorus]); omit for instrumental."
                ),
            }
        if supports_instrumental:
            props["instrumental"] = {
                "type": "boolean",
                "description": "Render instrumental music with no vocals.",
            }
        if supports_score:
            props["score"] = {
                "type": "string",
                "description": "Optional ABC score. The backend follows it instead of composing.",
            }
        if supports_cover:
            props["audio_url"] = {
                "type": "string",
                "description": (
                    "Public http(s) URL of a source song to cover. The backend transcribes it "
                    "to a score and renders a cover with the model's cover variant."
                ),
            }
        if max_duration:
            props["duration"] = {
                "type": "integer",
                "minimum": 1,
                "maximum": max_duration,
                "description": f"Target duration in seconds (max {max_duration}).",
            }
        props["seed"] = {"type": "integer", "default": -1}
        props.update(_control_props())
        return types.Tool(
            name="generate_music",
            description=(
                "Generate music on the Loovie BYO server. "
                f"{_BLOCKING_NOTE}\n\nModels:\n{_model_lines(models)}"
            ),
            input_schema={"type": "object", "properties": props, "required": ["prompt"]},
        )

    def _sfx_tool(self, caps: Capabilities) -> types.Tool:
        models = caps.models.sfx
        modes = _union(c for m in models for c in m.capabilities)
        variants = _union(v.id for m in models for v in m.variants)
        max_duration = max((m.max_duration_seconds or 0 for m in models), default=0)
        max_prompt = max((m.prompt_char_limit or 2000 for m in models), default=2000)
        supports_negative = any(m.supports_negative_prompt for m in models)
        props: dict[str, Any] = {
            "prompt": {
                "type": "string",
                "maxLength": max_prompt,
                "description": "Short description of the sound effect.",
            },
            "model": {
                "type": "string",
                "enum": [m.id for m in models],
                "description": "SFX model id; omit for the server default.",
            },
        }
        if modes:
            props["mode"] = {"type": "string", "enum": modes}
        if variants:
            props["variant"] = {"type": "string", "enum": variants}
        if supports_negative:
            props["negative_prompt"] = {
                "type": "string",
                "description": "Characteristics to steer away from.",
            }
        if max_duration:
            props["duration"] = {
                "type": "integer",
                "minimum": 1,
                "maximum": max_duration,
                "description": f"Target duration in seconds (max {max_duration}).",
            }
        props["seed"] = {"type": "integer", "default": -1}
        props.update(_control_props())
        return types.Tool(
            name="generate_sfx",
            description=(
                "Generate a sound effect on the Loovie BYO server. "
                f"{_BLOCKING_NOTE}\n\nModels:\n{_model_lines(models)}"
            ),
            input_schema={"type": "object", "properties": props, "required": ["prompt"]},
        )

    def _speech_tool(self, caps: Capabilities) -> types.Tool:
        models = caps.models.speech
        modes = _union(c for m in models for c in m.capabilities)
        variants = _union(v.id for m in models for v in m.variants)
        max_duration = max((m.max_duration_seconds or 0 for m in models), default=0)
        max_prompt = max((m.prompt_char_limit or 4000 for m in models), default=4000)
        supports_design = any(m.supports_voice_design for m in models)
        supports_clone = any(m.supports_voice_clone for m in models)
        props: dict[str, Any] = {
            "prompt": {
                "type": "string",
                "maxLength": max_prompt,
                "description": "The text to read aloud.",
            },
            "model": {
                "type": "string",
                "enum": [m.id for m in models],
                "description": "Speech model id; omit for the server default.",
            },
        }
        if modes:
            props["mode"] = {"type": "string", "enum": modes}
        if variants:
            props["variant"] = {"type": "string", "enum": variants}
        if supports_design:
            props["voice"] = {
                "type": "string",
                "description": (
                    "Voice guidance: a description of the voice to design, or a style "
                    "note when cloning."
                ),
            }
        if supports_clone:
            props["reference_audio_urls"] = {
                "type": "array",
                "items": {"type": "string"},
                "maxItems": 1,
                "description": (
                    "One reference clip to clone. Use the speaker's own voice or one you "
                    "have permission to use."
                ),
            }
        if max_duration:
            props["duration"] = {
                "type": "integer",
                "minimum": 1,
                "maximum": max_duration,
                "description": f"Target duration in seconds (max {max_duration}).",
            }
        props["seed"] = {"type": "integer", "default": -1}
        props.update(_control_props())
        return types.Tool(
            name="generate_speech",
            description=(
                "Generate speech on the Loovie BYO server, optionally designing or "
                f"cloning a voice. {_BLOCKING_NOTE}\n\nModels:\n{_model_lines(models)}"
            ),
            input_schema={"type": "object", "properties": props, "required": ["prompt"]},
        )

    def _story_tool(self, caps: Capabilities) -> types.Tool:
        models = caps.models.stories
        modes = _union(c for m in models for c in m.capabilities)
        variants = _union(v.id for m in models for v in m.variants)
        resolutions = _union(r for m in models for r in m.resolution)
        ratios = _union(r for m in models for r in m.aspect_ratios)
        max_duration = max((m.max_duration_seconds or 0 for m in models), default=0)
        min_duration = min(
            (m.min_duration_seconds or 1 for m in models if m.min_duration_seconds),
            default=1,
        )
        max_prompt = max((m.prompt_char_limit or 3000 for m in models), default=3000)
        props: dict[str, Any] = {
            "prompt": {
                "type": "string",
                "maxLength": max_prompt,
                "description": (
                    "The story idea or premise. A local LLM plans the film, writes dialogue "
                    "and prompts each clip, and continues from the previous clip's ending."
                ),
            },
            "model": {
                "type": "string",
                "enum": [m.id for m in models],
                "description": "Story model id; omit for the server default.",
            },
        }
        if modes:
            props["mode"] = {"type": "string", "enum": modes}
        if variants:
            props["variant"] = {
                "type": "string",
                "enum": variants,
                "description": "Story model variant (for example official or turbo).",
            }
        if resolutions:
            props["resolution"] = {"type": "string", "enum": resolutions}
        if ratios:
            props["aspect_ratio"] = {"type": "string", "enum": ratios}
        if max_duration:
            props["duration"] = {
                "type": "integer",
                "minimum": min_duration,
                "maximum": max_duration,
                "description": (
                    f"Target total movie duration in seconds ({min_duration}-{max_duration}). "
                    "The server computes the chained clip count."
                ),
            }
        props["seed"] = {"type": "integer", "default": -1, "description": "-1 means random."}
        props.update(_control_props())
        return types.Tool(
            name="generate_story",
            description=(
                "Generate a long-form chained story video on the Loovie BYO server: an LLM "
                "plans the story and writes each clip, the clips chain with continuous "
                "motion and audio, and the server returns the joined movie URL. Long runs "
                "take many minutes; pass wait=false and poll wait_for_task with "
                "kind='stories'. "
                f"{_BLOCKING_NOTE}\n\nModels:\n{_model_lines(models)}"
            ),
            input_schema={"type": "object", "properties": props, "required": ["prompt"]},
        )

    # --- handlers -------------------------------------------------------

    async def _call_health(
        self, _args: dict[str, Any], _context: ToolCallContext
    ) -> list[types.ContentBlock]:
        health = await self._runtime.client.health()
        lines = [
            f"Loovie BYO server: {self._runtime.client.base_url}",
            f"status: {health.status}",
            f"phase: {health.phase}",
            f"version: {health.version or 'unknown'}",
        ]
        if health.detail:
            lines.append(f"detail: {health.detail}")
        return [types.TextContent(type="text", text="\n".join(lines))]

    async def _call_capabilities(
        self, _args: dict[str, Any], _context: ToolCallContext
    ) -> list[types.ContentBlock]:
        caps = await self._runtime.registry.get()
        payload = caps.model_dump(by_alias=True, exclude_none=True)
        header = f"schemaVersion: {caps.schema_version}"
        if caps.version:
            header += f"\nserver version: {caps.version}"
        if caps.hardware:
            header += (
                f"\nhardware: {caps.hardware.gpu_name or 'unknown'} "
                f"({caps.hardware.vram_gb or '?'} GB)"
            )
        return [
            types.TextContent(
                type="text",
                text=header + "\n\n" + json.dumps(payload, indent=2, sort_keys=True),
            )
        ]

    async def _call_refresh(
        self, _args: dict[str, Any], context: ToolCallContext
    ) -> list[types.ContentBlock]:
        caps = await self._runtime.registry.get(force=True)
        await context.notify_tools_changed()
        counts = {
            "images": len(caps.models.images),
            "videos": len(caps.models.ss_videos),
            "music": len(caps.models.music),
            "sfx": len(caps.models.sfx),
            "speech": len(caps.models.speech),
            "stories": len(caps.models.stories),
        }
        summary = ", ".join(f"{key}: {value}" for key, value in counts.items())
        return [
            types.TextContent(
                type="text",
                text=(
                    f"Capabilities refreshed (schemaVersion {caps.schema_version}). "
                    f"Models: {summary}."
                ),
            )
        ]

    def _resolve_kind(self, args: dict[str, Any]) -> TaskKind:
        task_id = str(args.get("task_id") or "")
        kind = args.get("kind")
        if kind in {"images", "videos", "music", "sfx", "speech", "stories"}:
            return cast(TaskKind, kind)
        known = self._runtime.task_kinds.get(task_id)
        if known is not None:
            return known
        raise ValidationFailure(
            "INVALID_ARGUMENTS",
            f"Unknown modality for task {task_id!r}; pass kind=images|videos|music|sfx.",
        )

    async def _call_status(
        self, args: dict[str, Any], _context: ToolCallContext
    ) -> list[types.ContentBlock]:
        kind = self._resolve_kind(args)
        task_id = str(args["task_id"])
        status = await self._runtime.client.task_status(kind, task_id)
        self._runtime.task_kinds[task_id] = kind
        return [types.TextContent(type="text", text=task_summary(status))]

    async def _call_wait(
        self, args: dict[str, Any], context: ToolCallContext
    ) -> list[types.ContentBlock]:
        kind = self._resolve_kind(args)
        task_id = str(args["task_id"])
        timeout = args.get("timeout_seconds")
        try:
            status = await self._runtime.runner.wait(
                kind,
                task_id,
                on_progress=_progress_callback(context),
                timeout=float(timeout) if timeout is not None else None,
            )
        except TaskFailedError as exc:
            return failure_blocks(exc.status)
        except JobTimeoutError as exc:
            return timeout_blocks(exc)
        return success_blocks(status, kind)

    async def _call_upload(
        self, args: dict[str, Any], _context: ToolCallContext
    ) -> list[types.ContentBlock]:
        path = args.get("path")
        encoded = args.get("data_base64")
        filename = args.get("filename")
        if path:
            file_path = Path(str(path)).expanduser()
            data = file_path.read_bytes()
            filename = filename or file_path.name
        elif encoded:
            import base64

            try:
                data = base64.b64decode(str(encoded), validate=True)
            except ValueError as exc:
                return error_blocks(f"data_base64 is not valid base64: {exc}")
            filename = filename or "upload.bin"
        else:
            return error_blocks("Provide either path or data_base64.")
        result = await self._runtime.client.upload(str(filename), data)
        details = f"Uploaded {filename}"
        if result.filename and result.filename != filename:
            details += f" as {result.filename}"
        size = result.size_bytes if result.size_bytes is not None else len(data)
        return [
            types.TextContent(
                type="text",
                text=f"{details} ({size} bytes).\nurl: {result.url}",
            )
        ]

    async def _call_generate_image(
        self, args: dict[str, Any], context: ToolCallContext
    ) -> list[types.ContentBlock]:
        wait, timeout = _pop_control(args)
        caps = await self._runtime.registry.get()
        request = ImageCreateRequest.model_validate(args)
        model = validate_image(request, caps)
        return await self._generate(
            kind="images",
            label=f"image with {model.id}",
            create=lambda: self._runtime.client.create_image(request),
            context=context,
            wait=wait,
            timeout=timeout,
        )

    async def _call_generate_video(
        self, args: dict[str, Any], context: ToolCallContext
    ) -> list[types.ContentBlock]:
        wait, timeout = _pop_control(args)
        caps = await self._runtime.registry.get()
        request = VideoCreateRequest.model_validate(args)
        model = validate_video(request, caps)
        return await self._generate(
            kind="videos",
            label=f"video with {model.id}",
            create=lambda: self._runtime.client.create_video(request),
            context=context,
            wait=wait,
            timeout=timeout,
        )

    async def _call_generate_music(
        self, args: dict[str, Any], context: ToolCallContext
    ) -> list[types.ContentBlock]:
        wait, timeout = _pop_control(args)
        caps = await self._runtime.registry.get()
        request = MusicCreateRequest.model_validate(args)
        model = validate_music(request, caps)
        return await self._generate(
            kind="music",
            label=f"music with {model.id}",
            create=lambda: self._runtime.client.create_music(request),
            context=context,
            wait=wait,
            timeout=timeout,
        )

    async def _call_generate_sfx(
        self, args: dict[str, Any], context: ToolCallContext
    ) -> list[types.ContentBlock]:
        wait, timeout = _pop_control(args)
        caps = await self._runtime.registry.get()
        request = SfxCreateRequest.model_validate(args)
        model = validate_sfx(request, caps)
        return await self._generate(
            kind="sfx",
            label=f"sfx with {model.id}",
            create=lambda: self._runtime.client.create_sfx(request),
            context=context,
            wait=wait,
            timeout=timeout,
        )

    async def _call_generate_speech(
        self, args: dict[str, Any], context: ToolCallContext
    ) -> list[types.ContentBlock]:
        wait, timeout = _pop_control(args)
        caps = await self._runtime.registry.get()
        request = SpeechCreateRequest.model_validate(args)
        model = validate_speech(request, caps)
        return await self._generate(
            kind="speech",
            label=f"speech with {model.id}",
            create=lambda: self._runtime.client.create_speech(request),
            context=context,
            wait=wait,
            timeout=timeout,
        )

    async def _call_generate_story(
        self, args: dict[str, Any], context: ToolCallContext
    ) -> list[types.ContentBlock]:
        wait, timeout = _pop_control(args)
        caps = await self._runtime.registry.get()
        request = StoryCreateRequest.model_validate(args)
        model = validate_story(request, caps)
        return await self._generate(
            kind="stories",
            label=f"story with {model.id}",
            create=lambda: self._runtime.client.create_story(request),
            context=context,
            wait=wait,
            timeout=timeout,
        )

    # --- generation plumbing -------------------------------------------

    async def _generate(
        self,
        *,
        kind: TaskKind,
        label: str,
        create: Callable[[], Awaitable[str]],
        context: ToolCallContext,
        wait: bool,
        timeout: float | None,
    ) -> list[types.ContentBlock]:
        if not wait:
            task_id = await create()
            self._runtime.task_kinds[task_id] = kind
            return [
                types.TextContent(
                    type="text",
                    text=(
                        f"Started {label}: taskId {task_id}. "
                        f"Use wait_for_task with task_id={task_id!r} and kind={kind!r} "
                        "to wait for the result."
                    ),
                )
            ]

        async def start() -> str:
            task_id = await create()
            self._runtime.task_kinds[task_id] = kind
            return task_id

        try:
            status = await self._runtime.runner.run(
                kind,
                start(),
                on_progress=_progress_callback(context),
                timeout=timeout,
            )
        except TaskFailedError as exc:
            return failure_blocks(exc.status)
        except JobTimeoutError as exc:
            return timeout_blocks(exc)
        return success_blocks(status, kind)


def _pop_control(args: dict[str, Any]) -> tuple[bool, float | None]:
    wait = bool(args.pop("wait", True))
    raw_timeout = args.pop("timeout_seconds", None)
    timeout = float(raw_timeout) if raw_timeout is not None else None
    return wait, timeout


def _progress_callback(context: ToolCallContext) -> Callable[[Any], Awaitable[None]]:
    async def report(status: Any) -> None:
        message = str(status.state)
        if status.progress is not None:
            message += f" {status.progress}%"
        if status.elapsed_seconds is not None:
            message += f" ({status.elapsed_seconds:.0f}s)"
        if status.current_node:
            message += f" node={status.current_node}"
        if status.clips:
            latest = status.clips[-1]
            message += f" clips={len(status.clips)} latest={latest.url}"
        await context.report_progress(float(status.progress or 0), 100.0, message)

    return report

"""Typed mirror of the Loovie BYO server contract.

The normative definition is ``openapi/loovie-server.openapi.yaml``. Only the
fields the MCP adapter consumes are modelled; every model allows extra fields
so a newer contract revision cannot break the parse.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class ContractModel(BaseModel):
    """Base model: camelCase wire format, snake_case Python attributes."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="allow",
    )


# --- Capability manifest ---------------------------------------------------


class ModelVariant(ContractModel):
    id: str
    label: str | None = None
    description: str | None = None
    default: bool = False
    draft: bool = False
    capabilities: list[str] | None = None
    max_reference_images: int | None = None
    max_reference_audios: int | None = None
    max_reference_videos: int | None = None


class Hardware(ContractModel):
    gpu_name: str | None = None
    vram_gb: float | None = None


class PromptProfile(ContractModel):
    reference_dialect: str | None = None
    dialogue_syntax: str | None = None


class ImageModel(ContractModel):
    id: str
    label: str = ""
    description: str | None = None
    default: bool = False
    recommended: bool = False
    vram_gb: float | None = None
    recommended_vram_gb: float | None = None
    capabilities: list[str] = Field(default_factory=list)
    reference_count: int = 0
    resolution: list[str] = Field(default_factory=list)
    variants: list[ModelVariant] = Field(default_factory=list)
    aspect_ratios: list[str] = Field(default_factory=list)
    bbox: bool = False
    prompt_char_limit: int | None = None


class VideoModel(ContractModel):
    id: str
    label: str = ""
    description: str | None = None
    default: bool = False
    recommended: bool = False
    vram_gb: float | None = None
    recommended_vram_gb: float | None = None
    capabilities: list[str] = Field(default_factory=list)
    reference_count: int = 0
    max_reference_images: int = 0
    max_reference_audios: int = 0
    max_reference_videos: int = 0
    references_exclude_frames: bool = False
    resolution: list[str] = Field(default_factory=list)
    variants: list[ModelVariant] = Field(default_factory=list)
    aspect_ratios: list[str] = Field(default_factory=list)
    durations: list[int] = Field(default_factory=list)
    audio: Literal["none", "optional", "always"] = "none"
    prompt: PromptProfile | None = None
    prompt_char_limit: int | None = None
    max_source_video_seconds: float | None = None
    min_source_video_seconds: float | None = None
    retake_max_duration_seconds: float | None = None
    extend_max_duration_seconds: float | None = None
    extend_max_reference_images: int = 0
    max_context_seconds: float | None = None
    camera_motions: list[str] = Field(default_factory=list)
    supports_keep_original_audio: bool = False
    upscale_resolutions: list[str] = Field(default_factory=list)
    max_upscale_factor: float | None = None


class MusicModel(ContractModel):
    id: str
    label: str = ""
    description: str | None = None
    default: bool = False
    capabilities: list[str] = Field(default_factory=list)
    variants: list[ModelVariant] = Field(default_factory=list)
    max_duration_seconds: int | None = None
    supports_vocals: bool = False
    supports_instrumental: bool = False
    supports_score: bool = False
    supports_cover: bool = False
    prompt_char_limit: int | None = None


class SfxModel(ContractModel):
    id: str
    label: str = ""
    description: str | None = None
    default: bool = False
    capabilities: list[str] = Field(default_factory=list)
    variants: list[ModelVariant] = Field(default_factory=list)
    max_duration_seconds: int | None = None
    supports_negative_prompt: bool = False
    prompt_char_limit: int | None = None


class SpeechModel(ContractModel):
    id: str
    label: str = ""
    description: str | None = None
    default: bool = False
    capabilities: list[str] = Field(default_factory=list)
    variants: list[ModelVariant] = Field(default_factory=list)
    max_duration_seconds: int | None = None
    supports_voice_design: bool = False
    supports_voice_clone: bool = False
    max_reference_audio_seconds: int | None = None
    prompt_char_limit: int | None = None


class StoryModel(ContractModel):
    id: str
    label: str = ""
    description: str | None = None
    default: bool = False
    recommended: bool = False
    vram_gb: float | None = None
    recommended_vram_gb: float | None = None
    capabilities: list[str] = Field(default_factory=list)
    resolution: list[str] = Field(default_factory=list)
    aspect_ratios: list[str] = Field(default_factory=list)
    variants: list[ModelVariant] = Field(default_factory=list)
    max_duration_seconds: int | None = None
    min_duration_seconds: int | None = None
    prompt_char_limit: int | None = None


class ModelGroups(ContractModel):
    images: list[ImageModel] = Field(default_factory=list)
    ss_videos: list[VideoModel] = Field(default_factory=list, alias="ss_videos")
    music: list[MusicModel] = Field(default_factory=list)
    sfx: list[SfxModel] = Field(default_factory=list)
    speech: list[SpeechModel] = Field(default_factory=list)
    stories: list[StoryModel] = Field(default_factory=list)


class Delivery(ContractModel):
    direct_upload: bool = False


class Capabilities(ContractModel):
    schema_version: int = 0
    version: str | None = None
    hardware: Hardware | None = None
    models: ModelGroups = Field(default_factory=ModelGroups)
    # v1 compatibility view for released app builds; kept for introspection.
    images: dict[str, Any] | None = None
    ss_videos: dict[str, Any] | None = Field(default=None, alias="ss_videos")
    music: dict[str, Any] | None = None
    sfx: dict[str, Any] | None = None
    speech: dict[str, Any] | None = None
    delivery: Delivery | None = None


class Health(ContractModel):
    version: str = ""
    status: str = "ok"
    phase: str = "ready"
    detail: str = ""


# --- Task lifecycle --------------------------------------------------------


TaskState = Literal["pending", "processing", "success", "failed"]


class TaskRef(ContractModel):
    task_id: str


class StoryClip(ContractModel):
    clip: int
    url: str
    filename: str = ""
    subfolder: str = ""


class TaskStatus(ContractModel):
    task_id: str
    state: TaskState
    progress: int | None = None
    elapsed_seconds: float | None = None
    step: int | None = None
    total_steps: int | None = None
    current_node: str | None = None
    clips: list[StoryClip] = Field(default_factory=list)
    result_json: str | None = None
    total_seconds: float | None = None
    fail_code: str | None = None
    fail_msg: str | None = None


class UploadResult(ContractModel):
    filename: str = ""
    url: str = ""
    size_bytes: int | None = None


# --- Create requests -------------------------------------------------------


class CreateRequest(BaseModel):
    """Request-body base: the contract's JSON bodies use snake_case keys."""

    model_config = ConfigDict(extra="allow")

    def payload(self) -> dict[str, Any]:
        """Wire payload with unset optional fields omitted."""
        return self.model_dump(exclude_none=True)


class ImageCreateRequest(CreateRequest):
    prompt: str
    model: str | None = None
    mode: str | None = None
    variant: str | None = None
    resolution: str | None = None
    aspect_ratio: str | None = None
    image_urls: list[str] | None = None
    mask_url: str | None = None
    seed: int = -1


class VideoCreateRequest(CreateRequest):
    prompt: str
    model: str | None = None
    mode: str | None = None
    variant: str | None = None
    aspect_ratio: str | None = None
    resolution: str | None = None
    duration: int | None = None
    start_frame_url: str | None = None
    end_frame_url: str | None = None
    reference_image_urls: list[str] | None = None
    reference_audio_urls: list[str] | None = None
    source_video_url: str | None = None
    reference_video_urls: list[str] | None = None
    retake_start_seconds: float | None = None
    retake_duration_seconds: float | None = None
    extend_side: Literal["start", "end"] | None = None
    context_seconds: float | None = None
    camera_motion: str | None = None
    source_strength: float | None = None
    keep_original_audio: bool | None = None
    with_audio: bool | None = None
    seed: int = -1


class MusicCreateRequest(CreateRequest):
    prompt: str
    model: str | None = None
    mode: str | None = None
    variant: str | None = None
    lyrics: str | None = None
    score: str | None = None
    audio_url: str | None = None
    instrumental: bool | None = None
    duration: int | None = None
    seed: int = -1


class SfxCreateRequest(CreateRequest):
    prompt: str
    negative_prompt: str | None = None
    model: str | None = None
    mode: str | None = None
    variant: str | None = None
    duration: int | None = None
    seed: int = -1


class SpeechCreateRequest(CreateRequest):
    prompt: str
    voice: str | None = None
    reference_audio_urls: list[str] | None = None
    model: str | None = None
    mode: str | None = None
    variant: str | None = None
    duration: int | None = None
    seed: int = -1


class StoryCreateRequest(CreateRequest):
    prompt: str
    model: str | None = None
    mode: str | None = None
    variant: str | None = None
    aspect_ratio: str | None = None
    resolution: str | None = None
    duration: int | None = None
    seed: int = -1

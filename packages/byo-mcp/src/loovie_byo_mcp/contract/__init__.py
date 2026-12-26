"""Typed client for the Loovie BYO HTTP contract."""

from __future__ import annotations

from .client import CONTRACT_VERSION_HEADER, TASK_KINDS, ContractClient, TaskKind
from .errors import ContractError, JobTimeoutError, TaskFailedError, hint_for
from .models import (
    Capabilities,
    Health,
    ImageCreateRequest,
    MusicCreateRequest,
    SfxCreateRequest,
    SpeechCreateRequest,
    StoryClip,
    StoryCreateRequest,
    TaskStatus,
    UploadResult,
    VideoCreateRequest,
)

__all__ = [
    "CONTRACT_VERSION_HEADER",
    "TASK_KINDS",
    "Capabilities",
    "ContractClient",
    "ContractError",
    "Health",
    "ImageCreateRequest",
    "JobTimeoutError",
    "MusicCreateRequest",
    "SfxCreateRequest",
    "SpeechCreateRequest",
    "StoryClip",
    "StoryCreateRequest",
    "TaskFailedError",
    "TaskKind",
    "TaskStatus",
    "UploadResult",
    "VideoCreateRequest",
    "hint_for",
]

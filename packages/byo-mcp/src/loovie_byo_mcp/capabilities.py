"""Capability discovery, caching, and model lookup helpers."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable, Sequence
from typing import TypeVar

from .contract import Capabilities, ContractClient, ContractError
from .contract.models import (
    ImageModel,
    ModelVariant,
    MusicModel,
    SfxModel,
    SpeechModel,
    StoryModel,
    VideoModel,
)

ModelT = TypeVar("ModelT", ImageModel, VideoModel, MusicModel, SfxModel, SpeechModel, StoryModel)


class CapabilitiesRegistry:
    """Caches the server's capability manifest and refreshes it on demand.

    A stale manifest is preferred over a hard failure: the BYO server may be
    briefly unreachable while it boots, and the tools can still report a useful
    error instead of the MCP server disappearing.
    """

    def __init__(
        self,
        client: ContractClient,
        *,
        ttl: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._client = client
        self._ttl = ttl
        self._clock = clock
        self._manifest: Capabilities | None = None
        self._fetched_at = 0.0
        self._lock = asyncio.Lock()

    @property
    def manifest(self) -> Capabilities | None:
        return self._manifest

    async def get(self, *, force: bool = False) -> Capabilities:
        async with self._lock:
            expired = (self._clock() - self._fetched_at) > self._ttl
            if force or self._manifest is None or expired:
                try:
                    manifest = await self._client.capabilities()
                except ContractError:
                    if self._manifest is None:
                        raise
                    return self._manifest
                self._manifest = manifest
                self._fetched_at = self._clock()
            assert self._manifest is not None
            return self._manifest


def default_model(models: Sequence[ModelT]) -> ModelT | None:
    if not models:
        return None
    for model in models:
        if model.default:
            return model
    return models[0]


def find_model(models: Sequence[ModelT], model_id: str | None) -> ModelT | None:
    if model_id is None:
        return default_model(models)
    return next((model for model in models if model.id == model_id), None)


def default_variant(
    model: ImageModel | VideoModel | MusicModel | SfxModel | SpeechModel | StoryModel,
) -> ModelVariant | None:
    if not model.variants:
        return None
    for variant in model.variants:
        if variant.default:
            return variant
    return model.variants[0]


def model_summary(
    model: ImageModel | VideoModel | MusicModel | SfxModel | StoryModel,
) -> str:
    """One-line description used in tool text output."""
    bits = [f"{model.id} ({model.label or model.id})"]
    if model.default:
        bits.append("default")
    if model.capabilities:
        bits.append("modes: " + ", ".join(model.capabilities))
    return "; ".join(bits)

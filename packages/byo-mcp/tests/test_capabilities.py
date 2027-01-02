from __future__ import annotations

import pytest

from loovie_byo_mcp.capabilities import (
    CapabilitiesRegistry,
    default_model,
    default_variant,
    find_model,
)
from loovie_byo_mcp.contract import Capabilities, ContractError
from tests.fixtures import all_capabilities


def test_manifest_parses_all_groups() -> None:
    caps = Capabilities.model_validate(all_capabilities())

    assert caps.schema_version == 3
    assert caps.version == "0.6.0"
    assert caps.hardware is not None and caps.hardware.vram_gb == 32
    assert [m.id for m in caps.models.images] == ["qwen-image-2.1", "ideogram-4.6"]
    assert [m.id for m in caps.models.ss_videos] == ["pika-h3-flex", "ltx-2.5"]
    assert [m.id for m in caps.models.music] == ["yue2", "ace-music-flash"]
    assert [m.id for m in caps.models.sfx] == ["stable-audio-3"]

    h3 = caps.models.ss_videos[0]
    assert h3.max_reference_audios == 2
    assert h3.extend_max_reference_images == 2
    assert h3.references_exclude_frames is True
    assert h3.audio == "optional"
    assert [v.id for v in h3.variants] == ["official", "turbo"]

    ltx = caps.models.ss_videos[1]
    assert ltx.camera_motions == ["static", "dolly_in", "pan_left"]
    assert ltx.supports_keep_original_audio is True
    assert ltx.upscale_resolutions == ["1080p", "2K"]


def test_manifest_round_trips_camel_case() -> None:
    caps = Capabilities.model_validate(all_capabilities())
    dumped = caps.model_dump(by_alias=True, exclude_none=True)
    assert "ss_videos" in dumped["models"]
    assert dumped["models"]["ss_videos"][0]["maxReferenceAudios"] == 2
    assert dumped["schemaVersion"] == 3


def test_extra_fields_survive() -> None:
    raw = all_capabilities()
    raw["futureFlag"] = {"nested": True}
    caps = Capabilities.model_validate(raw)
    assert caps.model_dump(by_alias=True)["futureFlag"] == {"nested": True}


def test_model_helpers() -> None:
    caps = Capabilities.model_validate(all_capabilities())
    assert default_model(caps.models.images).id == "qwen-image-2.1"  # type: ignore[union-attr]
    assert find_model(caps.models.images, "ideogram-4.6").id == "ideogram-4.6"  # type: ignore[union-attr]
    assert find_model(caps.models.images, "nope") is None
    assert default_variant(caps.models.ss_videos[1]).id == "fast"  # type: ignore[union-attr]


class _StubClient:
    def __init__(self, manifest: Capabilities) -> None:
        self.manifest = manifest
        self.calls = 0
        self.error: Exception | None = None

    async def capabilities(self, contract_version: int = 3) -> Capabilities:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.manifest


async def test_registry_caches_and_refreshes() -> None:
    manifest = Capabilities.model_validate(all_capabilities())
    client = _StubClient(manifest)
    now = [0.0]
    registry = CapabilitiesRegistry(client, ttl=10.0, clock=lambda: now[0])  # type: ignore[arg-type]

    first = await registry.get()
    second = await registry.get()
    assert first is second
    assert client.calls == 1

    now[0] = 11.0
    await registry.get()
    assert client.calls == 2

    await registry.get(force=True)
    assert client.calls == 3


async def test_registry_prefers_stale_manifest_on_error() -> None:
    manifest = Capabilities.model_validate(all_capabilities())
    client = _StubClient(manifest)
    registry = CapabilitiesRegistry(client, ttl=0.0)

    await registry.get()
    client.error = ContractError("server down")
    stale = await registry.get(force=True)
    assert stale is manifest


async def test_registry_raises_without_any_manifest() -> None:
    manifest = Capabilities.model_validate(all_capabilities())
    client = _StubClient(manifest)
    client.error = ContractError("server down")
    registry = CapabilitiesRegistry(client)
    with pytest.raises(ContractError):
        await registry.get()

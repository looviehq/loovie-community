from __future__ import annotations

import json

import httpx
import pytest

from loovie_byo_mcp.contract import (
    ContractClient,
    ContractError,
    ImageCreateRequest,
    MusicCreateRequest,
    SfxCreateRequest,
    VideoCreateRequest,
)
from tests.fakes import FakeBYO
from tests.fixtures import all_capabilities


def make_client(fake: FakeBYO) -> ContractClient:
    return ContractClient(
        "http://byo.test",
        token="test-token",
        transport=fake.transport(),
    )


async def test_health() -> None:
    fake = FakeBYO(all_capabilities())
    async with make_client(fake) as client:
        health = await client.health()
    assert health.status == "ok"
    assert health.phase == "ready"


async def test_capabilities_sends_contract_header() -> None:
    fake = FakeBYO(all_capabilities())
    async with make_client(fake) as client:
        caps = await client.capabilities()
    assert caps.schema_version == 3
    request = fake.requests[-1]
    assert request.headers["x-loovie-byo-contract"] == "3"


async def test_capabilities_error_envelope() -> None:
    fake = FakeBYO(all_capabilities())
    fake.capabilities_error = {"code": 429, "msg": "slow down"}
    async with make_client(fake) as client:
        with pytest.raises(ContractError) as info:
            await client.capabilities()
    assert info.value.code == 429
    assert "slow down" in str(info.value)


async def test_image_create_and_status() -> None:
    fake = FakeBYO(all_capabilities())
    async with make_client(fake) as client:
        task_id = await client.create_image(
            ImageCreateRequest(prompt="a cat", aspect_ratio="16:9", model="qwen-image-2.1")
        )
        status = await client.task_status("images", task_id)
    kind, body = fake.created[0]
    assert kind == "images"
    assert body["aspect_ratio"] == "16:9"
    assert body["prompt"] == "a cat"
    assert "seed" in body  # default -1 is not None, so it is sent
    assert status.state == "processing"
    assert status.progress == 50


async def test_video_create_payload_omits_unset_fields() -> None:
    fake = FakeBYO(all_capabilities())
    async with make_client(fake) as client:
        await client.create_video(
            VideoCreateRequest(prompt="a shot", mode="i2v", start_frame_url="https://x/y.png")
        )
    _, body = fake.created[0]
    assert body == {
        "prompt": "a shot",
        "mode": "i2v",
        "start_frame_url": "https://x/y.png",
        "seed": -1,
    }


async def test_music_and_sfx_create() -> None:
    fake = FakeBYO(all_capabilities())
    async with make_client(fake) as client:
        await client.create_music(MusicCreateRequest(prompt="folk", lyrics="[Verse]\nhi"))
        await client.create_sfx(SfxCreateRequest(prompt="rain", negative_prompt="music"))
    assert [kind for kind, _ in fake.created] == ["music", "sfx"]


async def test_unauthorized() -> None:
    fake = FakeBYO(all_capabilities(), token="other")
    async with make_client(fake) as client:
        with pytest.raises(ContractError) as info:
            await client.create_image(ImageCreateRequest(prompt="a cat"))
    assert info.value.code == 401


async def test_create_error_carries_fail_code() -> None:
    fake = FakeBYO(all_capabilities())
    fake.create_error = {"code": 400, "msg": "missing model", "fail_code": "MODEL_FILES_MISSING"}
    async with make_client(fake) as client:
        with pytest.raises(ContractError) as info:
            await client.create_image(ImageCreateRequest(prompt="a cat"))
    assert info.value.fail_code == "MODEL_FILES_MISSING"
    assert info.value.hint is not None


async def test_unreachable() -> None:
    def boom(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    client = ContractClient("http://byo.test", transport=httpx.MockTransport(boom))
    async with client:
        with pytest.raises(ContractError) as info:
            await client.health()
    assert "Cannot reach" in str(info.value)


async def test_upload() -> None:
    fake = FakeBYO(all_capabilities())
    async with make_client(fake) as client:
        result = await client.upload("hello.txt", b"hello")
    assert result.url.endswith("staged.bin")
    content_type, body = fake.uploads[0]
    assert content_type.startswith("multipart/form-data")
    assert b"hello" in body


async def test_task_not_found() -> None:
    fake = FakeBYO(all_capabilities())
    async with make_client(fake) as client:
        with pytest.raises(ContractError) as info:
            await client.task_status("images", "nope")
    assert info.value.code == 404


async def test_malformed_capabilities() -> None:
    fake = FakeBYO(all_capabilities())
    fake.capabilities = {"not": "a manifest"}
    async with make_client(fake) as client:
        with pytest.raises(ContractError):
            await client.capabilities()
    assert json.loads("{}") == {}

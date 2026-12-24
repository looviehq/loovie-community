from __future__ import annotations

import pytest

from loovie_byo_mcp.contract import ContractClient
from loovie_byo_mcp.origin import ClientOrigin, forwarded_headers, origin_from_headers, use_origin
from tests.fakes import FakeBYO
from tests.fixtures import all_capabilities


def test_origin_uses_the_host_the_client_connected_to() -> None:
    assert origin_from_headers({"host": "192.168.1.20:8199"}) == ClientOrigin(
        "http", "192.168.1.20:8199"
    )


def test_origin_prefers_the_proxy_headers() -> None:
    origin = origin_from_headers(
        {
            "host": "127.0.0.1:8188",
            "x-forwarded-host": "studio.example.com, inner",
            "x-forwarded-proto": "https, http",
        }
    )
    assert origin == ClientOrigin("https", "studio.example.com")


@pytest.mark.parametrize("host", ["", "bad host", "evil.com/path", "user@evil.com"])
def test_malformed_hosts_are_ignored(host: str) -> None:
    assert origin_from_headers({"host": host}) is None


async def test_client_forwards_the_origin_only_inside_the_block() -> None:
    fake = FakeBYO(all_capabilities(), token=None)
    async with ContractClient("http://byo.test", transport=fake.transport()) as client:
        with use_origin(ClientOrigin("http", "192.168.1.20:8199")):
            await client.capabilities()
        await client.capabilities()

    inside, outside = fake.requests
    assert inside.headers["x-forwarded-host"] == "192.168.1.20:8199"
    assert inside.headers["x-forwarded-proto"] == "http"
    assert inside.headers["x-loovie-byo-contract"] == "3"
    assert "x-forwarded-host" not in outside.headers
    assert forwarded_headers() == {}

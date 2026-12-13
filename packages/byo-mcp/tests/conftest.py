from __future__ import annotations

from typing import Any

import pytest

from loovie_byo_mcp.config import Settings
from loovie_byo_mcp.server import LoovieMcpServer
from tests.fakes import FakeBYO
from tests.fixtures import all_capabilities


@pytest.fixture
def fake_byo() -> FakeBYO:
    return FakeBYO(all_capabilities())


@pytest.fixture
async def make_app(fake_byo: FakeBYO):
    created: list[LoovieMcpServer] = []

    def factory(
        *,
        byo: FakeBYO | None = None,
        **settings_overrides: Any,
    ) -> LoovieMcpServer:
        server = byo or fake_byo
        settings = Settings(
            base_url="http://byo.test",
            token="test-token",
            poll_interval=0.001,
            poll_max_interval=0.002,
            job_timeout=5.0,
            capabilities_ttl=60.0,
            **settings_overrides,
        )
        app = LoovieMcpServer(settings)
        # Swap in the mock transport without exposing it on the public API.
        app.client._client._transport = server.transport()  # type: ignore[attr-defined]
        created.append(app)
        return app

    yield factory

    for app in created:
        await app.aclose()

from __future__ import annotations

import json
from typing import Any

from loovie_byo_mcp.config import Settings
from loovie_byo_mcp.entrypoints.http import _authorized, create_app


def _sse_json(text: str) -> dict[str, Any]:
    for line in text.splitlines():
        if line.startswith("data: "):
            return json.loads(line[len("data: ") :])
    return json.loads(text)


def scope(
    *,
    host: str = "127.0.0.1",
    authorization: bytes | None = None,
) -> dict[str, Any]:
    headers = [(b"authorization", authorization)] if authorization else []
    return {"type": "http", "client": (host, 1234), "headers": headers}


def test_loopback_is_allowed_without_a_token() -> None:
    assert _authorized(scope(), None) is True


def test_remote_is_refused_without_a_token() -> None:
    assert _authorized(scope(host="203.0.113.5"), None) is False


def test_remote_requires_the_matching_token() -> None:
    assert _authorized(scope(host="203.0.113.5", authorization=b"Bearer s3cret"), "s3cret") is True
    assert _authorized(scope(host="203.0.113.5", authorization=b"Bearer wrong"), "s3cret") is False
    assert _authorized(scope(host="203.0.113.5"), "s3cret") is False


def test_loopback_proxy_needs_the_token() -> None:
    scope = {
        "client": ("127.0.0.1", 50000),
        "headers": [(b"x-forwarded-for", b"203.0.113.7")],
    }
    assert not _authorized(scope, None)
    assert not _authorized(scope, "secret")
    scope["headers"].append((b"authorization", b"Bearer secret"))
    assert _authorized(scope, "secret")


def test_create_app_returns_starlette_app() -> None:
    from starlette.applications import Starlette

    app = create_app(Settings(base_url="http://127.0.0.1:8188", transport="http"))
    assert isinstance(app, Starlette)


def test_http_entrypoint_serves_initialize(monkeypatch) -> None:
    from starlette.testclient import TestClient

    import loovie_byo_mcp.entrypoints.http as http_entry
    from tests.fakes import FakeBYO
    from tests.fixtures import all_capabilities

    fake = FakeBYO(all_capabilities())
    real_server = http_entry.LoovieMcpServer

    def factory(settings):
        app = real_server(settings)
        app.client._client._transport = fake.transport()  # type: ignore[attr-defined]
        return app

    monkeypatch.setattr(http_entry, "LoovieMcpServer", factory)

    settings = Settings(base_url="http://byo.test", token="secret", transport="http")
    app = http_entry.create_app(settings)
    with TestClient(app) as client:
        response = client.post(
            "/mcp",
            headers={
                "Authorization": "Bearer secret",
                "Accept": "application/json, text/event-stream",
            },
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "test", "version": "0"},
                },
            },
        )
        assert response.status_code == 200
        payload = _sse_json(response.text)
        assert payload["result"]["serverInfo"]["name"] == "loovie-byo-mcp"
        assert payload["result"]["serverInfo"]["title"] == "Loovie BYO MCP"

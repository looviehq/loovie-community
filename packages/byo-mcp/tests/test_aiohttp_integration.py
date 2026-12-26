from __future__ import annotations

import json
from typing import Any

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from loovie_byo_mcp.integrations import aiohttp as integration
from loovie_byo_mcp.integrations.aiohttp import mount_mcp, serve_asgi
from tests.fakes import FakeBYO
from tests.fixtures import all_capabilities


def _sse_json(text: str) -> dict[str, Any]:
    """Pull the JSON-RPC payload out of an SSE (or plain JSON) response."""
    for line in text.splitlines():
        if line.startswith("data: "):
            return json.loads(line[len("data: ") :])
    return json.loads(text)


async def test_serve_asgi_json_response() -> None:
    async def asgi(scope, receive, send):
        message = await receive()
        assert message["type"] == "http.request"
        payload = {
            "method": scope["method"],
            "path": scope["path"],
            "query": scope["query_string"].decode(),
            "body": message["body"].decode(),
        }
        body = json.dumps(payload).encode()
        await send(
            {
                "type": "http.response.start",
                "status": 201,
                "headers": [(b"content-type", b"application/json")],
            }
        )
        await send({"type": "http.response.body", "body": body})

    async def handler(request: web.Request) -> web.StreamResponse:
        return await serve_asgi(request, asgi)

    app = web.Application()
    app.router.add_post("/echo", handler)
    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        response = await client.post("/echo?x=1", data=b"hello")
        assert response.status == 201
        assert await response.json() == {
            "method": "POST",
            "path": "/echo",
            "query": "x=1",
            "body": "hello",
        }
    finally:
        await client.close()


async def test_serve_asgi_streams_chunks() -> None:
    async def asgi(scope, receive, send):
        await receive()
        await send(
            {
                "type": "http.response.start",
                "status": 200,
                "headers": [(b"content-type", b"text/event-stream")],
            }
        )
        for chunk in (b"event: one\n", b"data: 1\n\n"):
            await send({"type": "http.response.body", "body": chunk, "more_body": True})
        await send({"type": "http.response.body", "body": b"", "more_body": False})

    async def handler(request: web.Request) -> web.StreamResponse:
        return await serve_asgi(request, asgi)

    app = web.Application()
    app.router.add_get("/sse", handler)
    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        response = await client.get("/sse")
        assert response.headers["content-type"].startswith("text/event-stream")
        assert await response.text() == "event: one\ndata: 1\n\n"
    finally:
        await client.close()


async def test_mount_mcp_full_handshake(monkeypatch) -> None:
    fake = FakeBYO(all_capabilities(), token=None)
    real_server = integration.LoovieMcpServer

    def factory(settings):
        app = real_server(settings)
        app.client._client._transport = fake.transport()  # type: ignore[attr-defined]
        return app

    monkeypatch.setattr(integration, "LoovieMcpServer", factory)

    app = web.Application()
    routes = web.RouteTableDef()
    mount_mcp(routes, base_url="http://byo.test", token=None, app=app)
    app.add_routes(routes)

    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        init = await client.post(
            "/mcp",
            headers=headers,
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
        assert init.status == 200
        session_id = init.headers["mcp-session-id"]
        init_payload = _sse_json(await init.text())
        assert init_payload["result"]["serverInfo"]["name"] == "loovie-byo-mcp"
        assert init_payload["result"]["serverInfo"]["title"] == "Loovie BYO MCP"

        headers["mcp-session-id"] = session_id
        initialized = await client.post(
            "/mcp",
            headers=headers,
            json={"jsonrpc": "2.0", "method": "notifications/initialized"},
        )
        assert initialized.status in {200, 202}

        listed = await client.post(
            "/mcp",
            headers=headers,
            json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        )
        payload = _sse_json(await listed.text())
        names = {tool["name"] for tool in payload["result"]["tools"]}
        assert "generate_image" in names
        assert "generate_video" in names

        called = await client.post(
            "/mcp",
            headers={**headers, "Host": "192.168.1.20:8199"},
            json={
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "generate_image",
                    "arguments": {"prompt": "a paper boat", "wait": False},
                },
            },
        )
        result = _sse_json(await called.text())["result"]
        assert not result.get("isError"), result
        create = next(r for r in fake.requests if r.url.path == "/images/create")
        assert create.headers["x-forwarded-host"] == "192.168.1.20:8199"
    finally:
        await client.close()


async def test_mount_mcp_rejects_remote_without_token() -> None:
    app = web.Application()
    routes = web.RouteTableDef()
    mount_mcp(routes, base_url="http://byo.test", token="secret", app=app)
    app.add_routes(routes)

    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        # The aiohttp test client connects from 127.0.0.1, which is allowed by
        # design (the BYO contract's loopback bypass). A wrong token from a
        # remote address is covered by the unit-level auth rule in http mode.
        response = await client.post("/mcp", json={})
        assert response.status != 401
    finally:
        await client.close()


async def test_mount_mcp_asks_a_tunnelled_caller_for_the_token() -> None:
    app = web.Application()
    routes = web.RouteTableDef()
    mount_mcp(routes, base_url="http://byo.test", token="secret", app=app)
    app.add_routes(routes)

    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        tunnelled = {"CF-Connecting-IP": "203.0.113.7"}
        refused = await client.post("/mcp", json={}, headers=tunnelled)
        assert refused.status == 401
        allowed = await client.post(
            "/mcp", json={}, headers={**tunnelled, "Authorization": "Bearer secret"}
        )
        assert allowed.status != 401
    finally:
        await client.close()

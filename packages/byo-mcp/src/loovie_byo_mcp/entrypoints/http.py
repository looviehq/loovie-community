"""Streamable HTTP entrypoint: ``loovie-byo-mcp-http``.

Serves the MCP endpoint at ``/mcp``. Auth mirrors the BYO contract: callers on
this machine may connect without a token; remote callers, including those arriving
through a tunnel or proxy, must present
``Authorization: Bearer <LOOVIE_API_TOKEN>`` and are refused when no token is
configured (fail closed).
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from typing import Any

from mcp.server.streamable_http_manager import StreamableHTTPSessionManager

from ..auth import is_local_caller
from ..config import Settings
from ..server import LoovieMcpServer
from ._args import parse_settings

logger = logging.getLogger(__name__)


def _client_host(scope: dict[str, Any]) -> str:
    client = scope.get("client")
    return str(client[0]) if client else ""


def _authorized(scope: dict[str, Any], token: str | None) -> bool:
    headers = {key.lower(): value for key, value in scope.get("headers") or []}
    if is_local_caller(_client_host(scope), (key.decode("latin-1") for key in headers)):
        return True
    if not token:
        return False
    raw = headers.get(b"authorization", b"")
    if not isinstance(raw, (bytes, bytearray)):
        return False
    return bytes(raw).decode("latin-1") == f"Bearer {token}"


async def _deny(send: Any) -> None:
    body = b'{"code":401,"msg":"Unauthorized"}'
    await send(
        {
            "type": "http.response.start",
            "status": 401,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


def create_app(settings: Settings) -> Any:
    from starlette.applications import Starlette
    from starlette.routing import Mount

    app = LoovieMcpServer(settings)
    session_manager = StreamableHTTPSessionManager(
        app=app.server,
        json_response=False,
        stateless=False,
    )

    async def handle_mcp(scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] == "http" and not _authorized(scope, settings.token):
            await _deny(send)
            return
        await session_manager.handle_request(scope, receive, send)

    @asynccontextmanager
    async def lifespan(_: Any) -> AsyncIterator[None]:
        async with session_manager.run():
            try:
                yield
            finally:
                await app.aclose()

    return Starlette(routes=[Mount("/mcp", app=handle_mcp)], lifespan=lifespan)


def main(argv: Sequence[str] | None = None) -> None:
    import uvicorn

    settings, log_level = parse_settings(argv, transport="http", prog="loovie-byo-mcp-http")
    uvicorn.run(
        create_app(settings),
        host=settings.host,
        port=settings.port,
        log_level=log_level.lower(),
    )

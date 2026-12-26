"""aiohttp integration: mount the MCP endpoint on ComfyUI's existing server.

The MCP SDK's Streamable HTTP transport is ASGI, while ComfyUI serves aiohttp.
``serve_asgi`` is a small ASGI-to-aiohttp bridge (JSON responses and SSE
streams) so both live in the same process, port and lifecycle.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from contextlib import suppress
from typing import Any

from aiohttp import web
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager

from ..auth import is_local_caller
from ..config import Settings
from ..server import LoovieMcpServer

logger = logging.getLogger(__name__)

ASGIApp = Callable[[Any, Any, Any], Awaitable[None]]


async def serve_asgi(request: web.Request, asgi_app: ASGIApp) -> web.StreamResponse:
    """Run an ASGI HTTP app behind one aiohttp request."""
    body = await request.read()
    version = request.version
    http_version = f"{version.major}.{version.minor}" if version else "1.1"
    scope: dict[str, Any] = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": http_version,
        "method": request.method,
        "scheme": request.scheme,
        "path": request.path,
        "raw_path": request.rel_url.raw_path.encode("latin-1"),
        "query_string": request.rel_url.raw_query_string.encode("latin-1"),
        "root_path": "",
        "headers": [
            (key.lower().encode("latin-1"), value.encode("latin-1"))
            for key, value in request.headers.items()
        ],
        "client": (request.remote or "", 0),
        "server": (request.url.host or "", request.url.port or 80),
    }

    body_sent = False
    disconnected = asyncio.Event()
    response: web.StreamResponse | None = None

    async def receive() -> dict[str, Any]:
        nonlocal body_sent
        if not body_sent:
            body_sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        await disconnected.wait()
        return {"type": "http.disconnect"}

    async def send(message: dict[str, Any]) -> None:
        nonlocal response
        kind = message["type"]
        if kind == "http.response.start":
            headers = [
                (key.decode("latin-1"), value.decode("latin-1"))
                for key, value in message.get("headers", [])
            ]
            response = web.StreamResponse(status=int(message["status"]), headers=headers)
            await response.prepare(request)
        elif kind == "http.response.body":
            if response is None:
                raise RuntimeError("ASGI app sent a body before the response start")
            chunk = message.get("body", b"")
            if chunk:
                await response.write(chunk)
            if not message.get("more_body", False):
                await response.write_eof()

    async def _invoke() -> None:
        await asgi_app(scope, receive, send)

    task: asyncio.Task[None] = asyncio.create_task(_invoke())
    try:
        await task
    except asyncio.CancelledError:
        task.cancel()
        raise
    except ConnectionResetError:
        logger.debug("MCP client disconnected during a streaming response")
    finally:
        disconnected.set()

    if response is None:
        return web.Response(status=500, text="MCP ASGI application produced no response")
    return response


class _Mount:
    """Lazily starts the session manager on the running event loop."""

    def __init__(self, settings: Settings) -> None:
        self.app = LoovieMcpServer(settings)
        self.manager = StreamableHTTPSessionManager(
            app=self.app.server,
            json_response=False,
            stateless=False,
        )
        self._task: asyncio.Task[None] | None = None
        self._ready = asyncio.Event()
        self._lock = asyncio.Lock()

    async def ensure_started(self) -> None:
        if self._task is not None and not self._task.done():
            return
        async with self._lock:
            if self._task is not None and not self._task.done():
                return
            self._ready.clear()
            self._task = asyncio.create_task(self._run())
            await self._ready.wait()

    async def _run(self) -> None:
        try:
            async with self.manager.run():
                self._ready.set()
                await asyncio.Event().wait()
        finally:
            await self.app.aclose()

    async def close(self) -> None:
        if self._task is None:
            return
        self._task.cancel()
        with suppress(asyncio.CancelledError):
            await self._task
        self._task = None


def mount_mcp(
    routes: web.RouteTableDef,
    *,
    base_url: str,
    token: str | None = None,
    path: str = "/mcp",
    app: web.Application | None = None,
) -> _Mount:
    """Register ``GET/POST/DELETE <path>`` on an aiohttp route table.

    Remote callers, including those arriving through a tunnel or proxy, must
    present the bearer token; callers on this machine bypass it, mirroring the
    BYO contract's auth model. Without a configured token remote requests are
    refused (fail closed).
    """
    settings = Settings(
        base_url=base_url,
        token=token,
        transport="http",
        forward_client_origin=True,
    )
    mount = _Mount(settings)

    async def handle(request: web.Request) -> web.StreamResponse:
        if not is_local_caller(request.remote or "", request.headers.keys()) and (
            not token or request.headers.get("Authorization") != f"Bearer {token}"
        ):
            raise web.HTTPUnauthorized(
                text='{"code":401,"msg":"Unauthorized"}',
                content_type="application/json",
            )
        await mount.ensure_started()
        return await serve_asgi(request, mount.manager.handle_request)

    for method in ("GET", "POST", "DELETE"):
        routes.route(method, path)(handle)

    if app is not None:

        async def _cleanup(_: web.Application) -> None:
            await mount.close()

        app.on_cleanup.append(_cleanup)

    logger.info("Loovie MCP endpoint mounted at %s (BYO server: %s)", path, base_url)
    return mount

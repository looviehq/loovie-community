"""In-memory MCP client helper (mcp 2.x transport)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from mcp.client._memory import InMemoryTransport
from mcp.client.session import ClientSession


@asynccontextmanager
async def connected_client(
    server: Any,
    *,
    raise_exceptions: bool = False,
) -> AsyncIterator[ClientSession]:
    async with (
        InMemoryTransport(server, raise_exceptions=raise_exceptions) as (
            read_stream,
            write_stream,
        ),
        ClientSession(read_stream, write_stream) as session,
    ):
        await session.initialize()
        yield session

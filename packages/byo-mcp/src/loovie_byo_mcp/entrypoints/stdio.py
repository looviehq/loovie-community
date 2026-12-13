"""stdio entrypoint: ``loovie-byo-mcp``."""

from __future__ import annotations

import asyncio
import logging
import sys
from collections.abc import Sequence

from mcp.server.stdio import stdio_server

from ..config import Settings
from ..server import LoovieMcpServer
from ._args import parse_settings


def main(argv: Sequence[str] | None = None) -> None:
    settings, log_level = parse_settings(argv, transport="stdio")
    logging.basicConfig(
        level=getattr(logging, log_level, logging.INFO),
        stream=sys.stderr,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    asyncio.run(run(settings))


async def run(settings: Settings) -> None:
    app = LoovieMcpServer(settings)
    try:
        async with stdio_server() as (read_stream, write_stream):
            await app.server.run(
                read_stream,
                write_stream,
                app.server.create_initialization_options(),
            )
    finally:
        await app.aclose()

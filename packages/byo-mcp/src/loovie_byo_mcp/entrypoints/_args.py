"""Shared CLI argument handling for the entrypoints."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from typing import Literal

from ..config import Settings


def parse_settings(
    argv: Sequence[str] | None,
    *,
    transport: Literal["stdio", "http"] = "stdio",
    prog: str = "loovie-byo-mcp",
) -> tuple[Settings, str]:
    parser = argparse.ArgumentParser(
        prog=prog,
        description="MCP server for the Loovie BYO server contract.",
    )
    parser.add_argument("--url", help="BYO server base URL (default http://127.0.0.1:8188).")
    parser.add_argument("--token", help="Bearer token for the BYO server (or LOOVIE_API_TOKEN).")
    parser.add_argument("--timeout", type=float, help="HTTP request timeout in seconds.")
    parser.add_argument(
        "--job-timeout", type=float, help="Default wait for a generation, in seconds."
    )
    parser.add_argument(
        "--poll-interval", type=float, help="Initial status poll interval, in seconds."
    )
    parser.add_argument("--log-level", default="INFO", help="Python log level (default INFO).")
    if transport == "http":
        parser.add_argument("--host", help="Bind address (default 127.0.0.1).")
        parser.add_argument("--port", type=int, help="Bind port (default 8189).")

    args = parser.parse_args(argv)
    settings = Settings.from_env().with_overrides(
        base_url=args.url,
        token=args.token,
        request_timeout=args.timeout,
        job_timeout=args.job_timeout,
        poll_interval=args.poll_interval,
        host=getattr(args, "host", None),
        port=getattr(args, "port", None),
        transport=transport,
    )
    return settings, str(args.log_level).upper()

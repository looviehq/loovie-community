"""The address an MCP client used to reach this server.

When the adapter is embedded in the BYO server it calls the contract over
loopback, so the server cannot tell which address the client connected to and
would answer with result URLs only it can open. The origin is captured per tool
call and forwarded as ``X-Forwarded-Host`` / ``X-Forwarded-Proto``, which the
server already uses to build result URLs.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

_HOST = re.compile(r"[A-Za-z0-9._-]+(:\d{1,5})?|\[[0-9A-Fa-f:.]+\](:\d{1,5})?")


@dataclass(frozen=True)
class ClientOrigin:
    """Scheme and host (with port) as seen by the MCP client."""

    proto: str
    host: str

    def headers(self) -> dict[str, str]:
        return {"X-Forwarded-Proto": self.proto, "X-Forwarded-Host": self.host}


_current: ContextVar[ClientOrigin | None] = ContextVar("loovie_client_origin", default=None)


def origin_from_headers(headers: Mapping[str, str], scheme: str = "http") -> ClientOrigin | None:
    """Read the origin from request headers, preferring a proxy's view of it."""

    def _first(name: str) -> str:
        return (headers.get(name) or "").split(",")[0].strip()

    host = _first("x-forwarded-host") or _first("host")
    if not _HOST.fullmatch(host):
        return None
    proto = (_first("x-forwarded-proto") or scheme).lower()
    return ClientOrigin(proto=proto if proto in {"http", "https"} else "http", host=host)


@contextmanager
def use_origin(origin: ClientOrigin | None) -> Iterator[None]:
    """Forward ``origin`` on every contract request made inside the block."""
    token = _current.set(origin)
    try:
        yield
    finally:
        _current.reset(token)


def forwarded_headers() -> dict[str, str]:
    origin = _current.get()
    return origin.headers() if origin is not None else {}

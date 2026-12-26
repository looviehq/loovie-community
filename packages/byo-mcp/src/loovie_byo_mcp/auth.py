"""Which HTTP callers may skip the bearer token."""

from __future__ import annotations

from collections.abc import Iterable

_LOOPBACK = frozenset({"127.0.0.1", "::1", "localhost"})

# A tunnel or reverse proxy on this machine connects from loopback on behalf of a
# remote caller and says so with one of these.
_PROXY_HEADERS = frozenset({"forwarded", "x-forwarded-for", "x-real-ip", "cf-connecting-ip"})


def is_local_caller(client_host: str, header_names: Iterable[str]) -> bool:
    """True if the caller is on this machine, not proxied through it."""
    return client_host in _LOOPBACK and not any(
        name.lower() in _PROXY_HEADERS for name in header_names
    )

"""Runtime configuration for the BYO MCP adapter."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

DEFAULT_BASE_URL = "http://127.0.0.1:8188"


@dataclass(frozen=True)
class Settings:
    """Everything the adapter needs to reach a BYO server and expose it over MCP."""

    base_url: str = DEFAULT_BASE_URL
    token: str | None = None
    request_timeout: float = 30.0
    poll_interval: float = 1.0
    poll_max_interval: float = 5.0
    job_timeout: float = 900.0
    capabilities_ttl: float = 60.0
    transport: Literal["stdio", "http"] = "stdio"
    host: str = "127.0.0.1"
    port: int = 8189
    # Only true when the client reaches this adapter and the BYO server at the
    # same address (the embedded /mcp route); a standalone adapter's own address
    # does not serve results.
    forward_client_origin: bool = False

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        source = os.environ if env is None else env

        def _float(name: str, default: float) -> float:
            raw = source.get(name)
            if raw is None or raw == "":
                return default
            try:
                return float(raw)
            except ValueError:
                return default

        def _int(name: str, default: int) -> int:
            raw = source.get(name)
            if raw is None or raw == "":
                return default
            try:
                return int(raw)
            except ValueError:
                return default

        token = source.get("LOOVIE_API_TOKEN") or None
        return cls(
            base_url=source.get("LOOVIE_BYO_URL") or DEFAULT_BASE_URL,
            token=token,
            request_timeout=_float("LOOVIE_BYO_TIMEOUT", 30.0),
            poll_interval=_float("LOOVIE_BYO_POLL_INTERVAL", 1.0),
            poll_max_interval=_float("LOOVIE_BYO_POLL_MAX_INTERVAL", 5.0),
            job_timeout=_float("LOOVIE_BYO_JOB_TIMEOUT", 900.0),
            capabilities_ttl=_float("LOOVIE_BYO_CAPABILITIES_TTL", 60.0),
            transport="http" if source.get("LOOVIE_BYO_MCP_TRANSPORT") == "http" else "stdio",
            host=source.get("LOOVIE_BYO_MCP_HOST") or "127.0.0.1",
            port=_int("LOOVIE_BYO_MCP_PORT", 8189),
        )

    def with_overrides(self, **overrides: object) -> Settings:
        """Return a copy with the provided non-None values replaced."""
        from dataclasses import replace

        clean = {key: value for key, value in overrides.items() if value is not None}
        return replace(self, **clean)  # type: ignore[arg-type]

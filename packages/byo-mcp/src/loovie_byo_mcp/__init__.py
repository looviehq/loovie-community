"""MCP server for the Loovie BYO (bring-your-own) server contract.

The adapter treats ``/loovie/capabilities`` as the source of truth: which tools
exist and which fields each tool accepts are derived from the models the BYO
server advertises. See ``openapi/loovie-server.openapi.yaml`` for the contract.
"""

from __future__ import annotations

__version__ = "0.1.0"

__all__ = ["__version__"]

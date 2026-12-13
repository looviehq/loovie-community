"""Optional MCP endpoint mounted at ``/mcp`` on ComfyUI's aiohttp server.

``loovie-byo-mcp`` is an optional dependency. When it is installed, the MCP
server starts with the BYO server, shares its port and bearer token, and derives
its tools from the same ``/loovie/capabilities`` manifest. When it is not
installed the route is simply absent.
"""

from __future__ import annotations

import logging
import os

logger = logging.getLogger("comfyui_loovie.mcp")


def register_mcp_routes() -> None:
    try:
        from loovie_byo_mcp.integrations.aiohttp import mount_mcp
    except ModuleNotFoundError:
        logger.info(
            "loovie-byo-mcp is not installed; /mcp is disabled "
            "(pip install loovie-byo-mcp to enable it)"
        )
        return

    from server import PromptServer

    instance = PromptServer.instance
    port = getattr(instance, "port", 8188)
    token = os.environ.get("LOOVIE_API_TOKEN") or None
    mount_mcp(
        instance.routes,
        base_url=f"http://127.0.0.1:{port}",
        token=token,
        app=getattr(instance, "app", None),
    )

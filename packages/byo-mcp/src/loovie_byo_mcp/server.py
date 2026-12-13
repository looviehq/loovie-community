"""The MCP server: low-level handlers over the capability-driven toolset."""

from __future__ import annotations

import json
import logging
from typing import Any

from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.lowlevel.helper_types import ReadResourceContents
from pydantic import ValidationError
from pydantic_core import Url

from .capabilities import CapabilitiesRegistry
from .config import Settings
from .contract import ContractClient, ContractError
from .jobs import JobRunner
from .results import error_blocks
from .tools import ToolCallContext, ToolRuntime, Toolset
from .validation import ValidationFailure

logger = logging.getLogger(__name__)

CAPABILITIES_URI = "loovie://capabilities"
HEALTH_URI = "loovie://health"


class LoovieMcpServer:
    """Wires the contract client, capability registry, toolset and MCP server."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.client = ContractClient(
            settings.base_url,
            token=settings.token,
            timeout=settings.request_timeout,
        )
        self.registry = CapabilitiesRegistry(self.client, ttl=settings.capabilities_ttl)
        self.runner = JobRunner(
            self.client,
            poll_interval=settings.poll_interval,
            poll_max_interval=settings.poll_max_interval,
            timeout=settings.job_timeout,
        )
        self.toolset = Toolset(
            ToolRuntime(
                client=self.client,
                registry=self.registry,
                runner=self.runner,
                settings=settings,
            )
        )
        self.server: Server[Any, Any] = Server("loovie-byo")
        self._register_handlers()

    async def aclose(self) -> None:
        await self.client.aclose()

    # --- handlers -------------------------------------------------------

    def _register_handlers(self) -> None:
        server = self.server

        @server.list_tools()
        async def list_tools() -> list[types.Tool]:
            return await self.toolset.list_tools()

        @server.call_tool()
        async def call_tool(
            name: str, arguments: dict[str, Any] | None
        ) -> list[types.ContentBlock]:
            context = ToolCallContext(
                report_progress=self._report_progress,
                notify_tools_changed=self._notify_tools_changed,
            )
            try:
                return await self.toolset.call(name, arguments, context)
            except ValidationFailure as exc:
                return error_blocks(exc.message, fail_code=exc.fail_code)
            except ContractError as exc:
                return error_blocks(str(exc), fail_code=exc.fail_code, code=exc.code)
            except ValidationError as exc:
                return error_blocks(
                    f"Invalid arguments for {name!r}: {exc}", fail_code="INVALID_ARGUMENTS"
                )
            except Exception as exc:
                logger.exception("Tool %s failed", name)
                return error_blocks(f"Tool {name!r} failed: {exc}")

        @server.list_resources()
        async def list_resources() -> list[types.Resource]:
            return [
                types.Resource(
                    uri=CAPABILITIES_URI,  # type: ignore[arg-type]
                    name="capabilities",
                    description="The BYO server's capability manifest.",
                    mimeType="application/json",
                ),
                types.Resource(
                    uri=HEALTH_URI,  # type: ignore[arg-type]
                    name="health",
                    description="The BYO server's readiness signal.",
                    mimeType="application/json",
                ),
            ]

        @server.read_resource()
        async def read_resource(uri: Url) -> list[ReadResourceContents]:
            raw = str(uri)
            if raw == CAPABILITIES_URI:
                caps = await self.registry.get()
                payload = caps.model_dump(by_alias=True, exclude_none=True)
                return [
                    ReadResourceContents(
                        content=json.dumps(payload, indent=2, sort_keys=True),
                        mime_type="application/json",
                    )
                ]
            if raw == HEALTH_URI:
                health = await self.client.health()
                payload = health.model_dump(by_alias=True, exclude_none=True)
                return [
                    ReadResourceContents(
                        content=json.dumps(payload, indent=2, sort_keys=True),
                        mime_type="application/json",
                    )
                ]
            raise ValueError(f"Unknown resource: {raw}")

    # --- request-scoped helpers ----------------------------------------

    async def _report_progress(
        self, progress: float, total: float | None, message: str | None
    ) -> None:
        context = self.server.request_context
        token = context.meta.progressToken if context.meta else None
        if token is None:
            return
        await context.session.send_progress_notification(
            token,
            progress=progress,
            total=total,
            message=message,
            related_request_id=context.request_id,  # type: ignore[arg-type]
        )

    async def _notify_tools_changed(self) -> None:
        await self.server.request_context.session.send_tool_list_changed()

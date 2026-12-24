"""The MCP server: request handlers over the capability-driven toolset."""

from __future__ import annotations

import json
import logging
from typing import Any

from mcp import types
from mcp.server.context import ServerRequestContext
from mcp.server.lowlevel import Server
from pydantic import ValidationError

from . import __version__
from .capabilities import CapabilitiesRegistry
from .config import Settings
from .contract import ContractClient, ContractError
from .jobs import JobRunner
from .origin import ClientOrigin, origin_from_headers, use_origin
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
        self.server: Server[Any] = Server(
            "loovie-byo-mcp",
            title="Loovie BYO MCP",
            version=__version__,
            on_list_tools=self._handle_list_tools,
            on_call_tool=self._handle_call_tool,
            on_list_resources=self._handle_list_resources,
            on_read_resource=self._handle_read_resource,
        )

    async def aclose(self) -> None:
        await self.client.aclose()

    # --- request handlers ----------------------------------------------

    async def _handle_list_tools(
        self,
        _ctx: ServerRequestContext[Any],
        _params: types.PaginatedRequestParams | None,
    ) -> types.ListToolsResult:
        return types.ListToolsResult(tools=await self.toolset.list_tools())

    async def _handle_call_tool(
        self,
        ctx: ServerRequestContext[Any],
        params: types.CallToolRequestParams,
    ) -> types.CallToolResult:
        context = ToolCallContext(
            report_progress=lambda progress, total, message: self._report_progress(
                ctx, progress, total, message
            ),
            notify_tools_changed=ctx.session.send_tool_list_changed,
        )
        try:
            with use_origin(self._client_origin(ctx)):
                blocks = await self.toolset.call(params.name, params.arguments, context)
        except ValidationFailure as exc:
            return types.CallToolResult(
                content=error_blocks(exc.message, fail_code=exc.fail_code),
                is_error=True,
            )
        except ContractError as exc:
            return types.CallToolResult(
                content=error_blocks(str(exc), fail_code=exc.fail_code, code=exc.code),
                is_error=True,
            )
        except ValidationError as exc:
            return types.CallToolResult(
                content=error_blocks(
                    f"Invalid arguments for {params.name!r}: {exc}",
                    fail_code="INVALID_ARGUMENTS",
                ),
                is_error=True,
            )
        except Exception as exc:
            logger.exception("Tool %s failed", params.name)
            return types.CallToolResult(
                content=error_blocks(f"Tool {params.name!r} failed: {exc}"),
                is_error=True,
            )
        return types.CallToolResult(content=blocks)

    async def _handle_list_resources(
        self,
        _ctx: ServerRequestContext[Any],
        _params: types.PaginatedRequestParams | None,
    ) -> types.ListResourcesResult:
        return types.ListResourcesResult(
            resources=[
                types.Resource(
                    uri=CAPABILITIES_URI,
                    name="capabilities",
                    description="The BYO server's capability manifest.",
                    mime_type="application/json",
                ),
                types.Resource(
                    uri=HEALTH_URI,
                    name="health",
                    description="The BYO server's readiness signal.",
                    mime_type="application/json",
                ),
            ]
        )

    async def _handle_read_resource(
        self,
        _ctx: ServerRequestContext[Any],
        params: types.ReadResourceRequestParams,
    ) -> types.ReadResourceResult:
        raw = str(params.uri)
        if raw == CAPABILITIES_URI:
            caps = await self.registry.get()
            payload = caps.model_dump(by_alias=True, exclude_none=True)
            return self._json_resource(params.uri, payload)
        if raw == HEALTH_URI:
            health = await self.client.health()
            payload = health.model_dump(by_alias=True, exclude_none=True)
            return self._json_resource(params.uri, payload)
        raise ValueError(f"Unknown resource: {raw}")

    @staticmethod
    def _json_resource(uri: str, payload: dict[str, Any]) -> types.ReadResourceResult:
        return types.ReadResourceResult(
            contents=[
                types.TextResourceContents(
                    uri=uri,
                    text=json.dumps(payload, indent=2, sort_keys=True),
                    mime_type="application/json",
                )
            ]
        )

    # --- request-scoped helpers ----------------------------------------

    def _client_origin(self, ctx: ServerRequestContext[Any]) -> ClientOrigin | None:
        """Where the client reached us, or None over stdio and when standalone."""
        request: Any = ctx.request
        if not self.settings.forward_client_origin or request is None:
            return None
        return origin_from_headers(request.headers, request.url.scheme)

    async def _report_progress(
        self,
        ctx: ServerRequestContext[Any],
        progress: float,
        total: float | None,
        message: str | None,
    ) -> None:
        meta: dict[str, Any] = dict(ctx.meta or {})
        token = meta.get("progress_token") or meta.get("progressToken")
        if token is None:
            return
        await ctx.session.send_progress_notification(
            token,
            progress=progress,
            total=total,
            message=message,
            related_request_id=ctx.request_id,  # type: ignore[arg-type]
        )

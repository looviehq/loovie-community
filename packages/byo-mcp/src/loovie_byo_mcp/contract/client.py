"""Async client for the Loovie BYO HTTP contract."""

from __future__ import annotations

from typing import Any, Literal

import httpx

from ..origin import forwarded_headers
from .errors import ContractError
from .models import (
    Capabilities,
    Health,
    ImageCreateRequest,
    MusicCreateRequest,
    SfxCreateRequest,
    SpeechCreateRequest,
    StoryCreateRequest,
    TaskStatus,
    UploadResult,
    VideoCreateRequest,
)

TaskKind = Literal["images", "videos", "music", "sfx", "speech", "stories"]

TASK_KINDS: tuple[TaskKind, ...] = ("images", "videos", "music", "sfx", "speech", "stories")

CONTRACT_VERSION_HEADER = "x-loovie-byo-contract"


class ContractClient:
    """Thin, typed wrapper over the BYO endpoints.

    ``transport`` is injectable so tests can drive the client with an
    ``httpx.MockTransport`` without a live server.
    """

    def __init__(
        self,
        base_url: str,
        *,
        token: str | None = None,
        timeout: float = 30.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        headers = {
            "Accept": "application/json",
            "User-Agent": "loovie-byo-mcp/0.1.0",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=timeout,
            headers=headers,
            transport=transport,
        )

    @property
    def base_url(self) -> str:
        return str(self._client.base_url)

    async def aclose(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> ContractClient:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    # --- transport helpers ---------------------------------------------

    async def _request_json(self, method: str, path: str, **kwargs: Any) -> Any:
        headers = {**forwarded_headers(), **(kwargs.pop("headers", None) or {})}
        try:
            response = await self._client.request(method, path, headers=headers, **kwargs)
        except httpx.HTTPError as exc:
            raise ContractError(
                f"Cannot reach the Loovie BYO server at {self.base_url}: {exc}"
            ) from exc

        try:
            body: Any = response.json()
        except ValueError:
            body = None

        if response.status_code >= 400:
            payload = body if isinstance(body, dict) else {}
            raise ContractError(
                str(payload.get("msg") or f"HTTP {response.status_code} from {path}"),
                code=payload.get("code", response.status_code),
                fail_code=payload.get("fail_code"),
                payload=payload,
            )
        return body

    async def _request_data(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        body = await self._request_json(method, path, **kwargs)
        if not isinstance(body, dict):
            raise ContractError(f"Expected a JSON object from {path}")
        code = body.get("code")
        if code is not None and code != 200:
            raise ContractError(
                str(body.get("msg") or f"Request failed with code {code}"),
                code=code,
                fail_code=body.get("fail_code"),
                payload=body,
            )
        data = body.get("data")
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _task_id(data: dict[str, Any]) -> str:
        task_id = data.get("taskId") or data.get("task_id")
        if not isinstance(task_id, str) or not task_id:
            raise ContractError(
                "The server accepted the request but returned no taskId", payload=data
            )
        return task_id

    # --- system ---------------------------------------------------------

    async def health(self) -> Health:
        data = await self._request_data("GET", "/loovie/health")
        return Health.model_validate(data)

    async def capabilities(self, contract_version: int = 3) -> Capabilities:
        body = await self._request_json(
            "GET",
            "/loovie/capabilities",
            headers={CONTRACT_VERSION_HEADER: str(contract_version)},
        )
        if not isinstance(body, dict) or "schemaVersion" not in body:
            if isinstance(body, dict) and body.get("msg"):
                raise ContractError(
                    str(body["msg"]),
                    code=body.get("code"),
                    payload=body,
                )
            raise ContractError("Malformed capability manifest from /loovie/capabilities")
        return Capabilities.model_validate(body)

    # --- create ---------------------------------------------------------

    async def create_image(self, request: ImageCreateRequest) -> str:
        data = await self._request_data("POST", "/images/create", json=request.payload())
        return self._task_id(data)

    async def create_video(self, request: VideoCreateRequest) -> str:
        data = await self._request_data("POST", "/videos/create", json=request.payload())
        return self._task_id(data)

    async def create_music(self, request: MusicCreateRequest) -> str:
        data = await self._request_data("POST", "/music/create", json=request.payload())
        return self._task_id(data)

    async def create_sfx(self, request: SfxCreateRequest) -> str:
        data = await self._request_data("POST", "/sfx/create", json=request.payload())
        return self._task_id(data)

    async def create_speech(self, request: SpeechCreateRequest) -> str:
        data = await self._request_data("POST", "/speech/create", json=request.payload())
        return self._task_id(data)

    async def create_story(self, request: StoryCreateRequest) -> str:
        data = await self._request_data("POST", "/stories/create", json=request.payload())
        return self._task_id(data)

    # --- status ---------------------------------------------------------

    async def task_status(self, kind: TaskKind, task_id: str) -> TaskStatus:
        data = await self._request_data("GET", f"/{kind}/status", params={"taskId": task_id})
        return TaskStatus.model_validate(data)

    # --- upload ---------------------------------------------------------

    async def upload(self, filename: str, data: bytes) -> UploadResult:
        payload = await self._request_data(
            "POST",
            "/loovie/upload",
            files={"file": (filename, data)},
        )
        return UploadResult.model_validate(payload)

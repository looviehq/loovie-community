"""A fake BYO HTTP server for tests, backed by httpx.MockTransport."""

from __future__ import annotations

import json
from typing import Any

import httpx

DEFAULT_RESULT = "https://example.com/result.png"


class FakeBYO:
    def __init__(
        self,
        capabilities: dict[str, Any],
        *,
        token: str | None = "test-token",
    ) -> None:
        self.capabilities = capabilities
        self.token = token
        self.requests: list[httpx.Request] = []
        self.created: list[tuple[str, dict[str, Any]]] = []
        self.tasks: dict[str, dict[str, Any]] = {}
        self.uploads: list[tuple[str, bytes]] = []
        # Each poll pops one entry; the last entry repeats forever.
        self.status_script: list[dict[str, Any]] = [
            {"state": "processing", "progress": 50},
            {
                "state": "success",
                "progress": 100,
                "totalSeconds": 1.5,
                "resultJson": json.dumps({"resultUrls": [DEFAULT_RESULT]}),
            },
        ]
        self.health_payload: dict[str, Any] = {
            "version": "0.6.0",
            "status": "ok",
            "phase": "ready",
            "detail": "",
        }
        self.capabilities_error: dict[str, Any] | None = None
        self.create_error: dict[str, Any] | None = None

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    def _envelope(self, data: dict[str, Any] | None = None, **extra: Any) -> httpx.Response:
        body: dict[str, Any] = {"code": 200}
        if data is not None:
            body["data"] = data
        body.update(extra)
        return httpx.Response(200, json=body)

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path

        if (
            self.token is not None
            and path not in {"/loovie/health", "/loovie/capabilities"}
            and request.headers.get("authorization") != f"Bearer {self.token}"
        ):
            return httpx.Response(401, json={"code": 401, "msg": "Unauthorized"})

        if path == "/loovie/health":
            return self._envelope(self.health_payload)
        if path == "/loovie/capabilities":
            if self.capabilities_error is not None:
                return httpx.Response(429, json=self.capabilities_error)
            return httpx.Response(200, json=self.capabilities)

        for kind in ("images", "videos", "music", "sfx", "speech", "stories"):
            if path == f"/{kind}/create":
                if self.create_error is not None:
                    return httpx.Response(400, json=self.create_error)
                body = json.loads(request.content)
                self.created.append((kind, body))
                task_id = f"task_{kind}_{len(self.tasks) + 1}"
                self.tasks[task_id] = {"kind": kind, "polls": 0}
                return self._envelope({"taskId": task_id})
            if path == f"/{kind}/status":
                task_id = request.url.params["taskId"]
                task = self.tasks.get(task_id)
                if task is None:
                    return httpx.Response(404, json={"code": 404, "msg": "Task not found"})
                index = min(task["polls"], len(self.status_script) - 1)
                task["polls"] += 1
                data = {"taskId": task_id, **self.status_script[index]}
                return self._envelope(data)

        if path == "/loovie/upload":
            content_type = request.headers.get("content-type", "")
            self.uploads.append((content_type, request.content))
            return self._envelope(
                {
                    "filename": "staged.bin",
                    "url": "http://127.0.0.1:8188/input/staged.bin",
                    "sizeBytes": len(request.content),
                }
            )

        return httpx.Response(404, json={"code": 404, "msg": f"No route {path}"})

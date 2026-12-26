"""Framework-agnostic reference implementation of the Loovie BYO contract.

Implements every endpoint described in
``openapi/loovie-server.openapi.yaml`` with placeholder outputs so that:

* people writing their own BYO server in any stack can validate
  connectivity, auth, and capability flow before they wire up a real
  generation pipeline;
* CI can run a contract conformance test (schemathesis) against this
  module without provisioning a GPU.

This is *not* a generation server. ``POST /images/create`` and
``POST /videos/create`` return a task id whose later ``success`` state
points at a bundled 1x1 PNG / 1-byte MP4 ``data:`` URI. Real generation
servers replace the placeholder with their actual model output.

Run locally::

    pip install -e '.[dev]'
    export LOOVIE_API_TOKEN="$(python -c 'import secrets;print(secrets.token_urlsafe(32))')"
    uvicorn app:app --host 0.0.0.0 --port 8188

Then verify::

    curl -s localhost:8188/loovie/health | python -m json.tool
    curl -s localhost:8188/loovie/capabilities | python -m json.tool
"""

from __future__ import annotations

import base64
import json
import os
import secrets
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

# --- Constants ---------------------------------------------------------

VERSION = "0.1.0"
SCHEMA_VERSION = 3
PROMPT_CHAR_LIMIT = 3000
# Tiny, content-addressable placeholders that the device will still
# treat as valid PNG / MP4 (magic bytes are correct).
_PNG_1X1_TRANSPARENT = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
)
_MP4_MINIMAL = bytes.fromhex(
    "0000001c66747970697336" + "6d" + "00000200" + "697336" + "6d" + "6176633100000008"
)

# 10 ms of silence, 8-bit mono 8 kHz. A real music render is far larger; this
# only has to satisfy the contract's magic-byte check and be decodable.
_WAV_MINIMAL = base64.b64decode(
    "UklGRnQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YVAAAACAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgA=="
)

# --- Auth --------------------------------------------------------------


# A tunnel or reverse proxy on this machine connects from loopback on behalf of a
# remote caller and says so with one of these.
_PROXY_HEADERS = ("forwarded", "x-forwarded-for", "x-real-ip", "cf-connecting-ip")


def _is_local_request(request: Request) -> bool:
    if any(name in request.headers for name in _PROXY_HEADERS):
        return False
    host = request.client.host if request.client else ""
    return host in {"127.0.0.1", "::1", "localhost"}


async def require_bearer(request: Request) -> None:
    """Bearer-token enforcement. Callers on this machine bypass; otherwise the
    configured ``LOOVIE_API_TOKEN`` must match. **Fail-closed when no
    token is configured.**"""
    if _is_local_request(request):
        return
    token = os.environ.get("LOOVIE_API_TOKEN", "").strip()
    if not token:
        raise HTTPException(
            status_code=401,
            detail={
                "code": 401,
                "msg": ("Server has no LOOVIE_API_TOKEN configured; remote requests are refused."),
            },
        )
    header = request.headers.get("Authorization", "")
    if header != f"Bearer {token}":
        raise HTTPException(status_code=401, detail={"code": 401, "msg": "Unauthorized"})


# --- Capability manifest ----------------------------------------------

CAPABILITIES: dict[str, Any] = {
    "schemaVersion": SCHEMA_VERSION,
    "version": VERSION,
    "models": {
        "images": [
            {
                "id": "placeholder-image",
                "label": "Placeholder Image",
                "default": True,
                "capabilities": ["t2i", "i2i"],
                "referenceCount": 4,
                "resolution": ["720p", "1K", "2K"],
                "variants": [
                    {"id": "default", "label": "Default", "default": True},
                ],
                "aspectRatios": ["auto", "1:1", "16:9", "9:16", "4:3"],
                "promptCharLimit": PROMPT_CHAR_LIMIT,
            }
        ],
        "ss_videos": [
            {
                "id": "placeholder-video",
                "label": "Placeholder Video",
                "default": True,
                "capabilities": ["t2v", "i2v", "fl2v"],
                "referenceCount": 1,
                "maxReferenceImages": 0,
                "maxReferenceAudios": 0,
                "maxReferenceVideos": 0,
                "resolution": ["720p", "1080p"],
                "variants": [
                    {"id": "fast", "label": "Fast", "default": True},
                    {"id": "pro", "label": "Pro"},
                ],
                "aspectRatios": ["auto", "16:9", "9:16", "1:1"],
                "durations": [1, 2, 3, 4, 5, 6, 7, 8],
                "audio": "optional",
                "promptCharLimit": PROMPT_CHAR_LIMIT,
            }
        ],
        "music": [
            {
                "id": "placeholder-music",
                "label": "Placeholder Music",
                "default": True,
                "capabilities": ["t2m"],
                "variants": [
                    {"id": "default", "label": "Default", "default": True},
                ],
                "maxDurationSeconds": 240,
                "supportsVocals": True,
                "supportsInstrumental": True,
                "promptCharLimit": 2000,
            }
        ],
        "sfx": [
            {
                "id": "placeholder-sfx",
                "label": "Placeholder SFX",
                "default": True,
                "capabilities": ["t2s"],
                "variants": [
                    {"id": "default", "label": "Default", "default": True},
                ],
                "maxDurationSeconds": 60,
                "supportsNegativePrompt": True,
                "promptCharLimit": 2000,
            }
        ],
        "speech": [
            {
                "id": "placeholder-speech",
                "label": "Placeholder Speech",
                "default": True,
                "capabilities": ["t2sp"],
                "variants": [
                    {"id": "design", "label": "Voice design", "default": True},
                    {"id": "clone", "label": "Voice clone"},
                ],
                "maxDurationSeconds": 120,
                "supportsVoiceDesign": True,
                "supportsVoiceClone": True,
                "maxReferenceAudioSeconds": 60,
                "promptCharLimit": 2000,
            }
        ],
        "stories": [
            {
                "id": "placeholder-story",
                "label": "Placeholder Story",
                "default": True,
                "capabilities": ["t2v"],
                "resolution": ["480p"],
                "aspectRatios": ["16:9", "9:16", "1:1"],
                "maxDurationSeconds": 120,
                "minDurationSeconds": 5,
                "variants": [
                    {"id": "default", "label": "Default", "default": True},
                ],
                "promptCharLimit": PROMPT_CHAR_LIMIT,
            }
        ],
    },
    # v1 compatibility view: released app builds read these.
    "images": {
        "capabilities": ["t2i", "i2i"],
        "referenceCount": 4,
        "resolution": ["720p", "1K", "2K"],
        "variants": ["fast", "pro"],
        "aspectRatios": ["auto", "1:1", "16:9", "9:16", "4:3"],
        "promptCharLimit": PROMPT_CHAR_LIMIT,
    },
    "ss_videos": {
        "capabilities": ["t2v", "i2v", "fl2v"],
        "referenceCount": 1,
        "resolution": ["720p", "1080p"],
        "variants": ["fast", "pro"],
        "aspectRatios": ["auto", "16:9", "9:16", "1:1"],
        "durations": [1, 2, 3, 4, 5, 6, 7, 8],
        "supportsAudio": True,
        "promptCharLimit": PROMPT_CHAR_LIMIT,
    },
    "music": {
        "capabilities": ["t2m"],
        "maxDurationSeconds": 240,
        "supportsVocals": True,
        "supportsInstrumental": True,
        "promptCharLimit": 2000,
    },
    "sfx": {
        "capabilities": ["t2s"],
        "maxDurationSeconds": 60,
        "supportsNegativePrompt": True,
        "promptCharLimit": 2000,
    },
    "speech": {
        "capabilities": ["t2sp"],
        "maxDurationSeconds": 120,
        "supportsVoiceDesign": True,
        "supportsVoiceClone": True,
        "maxReferenceAudioSeconds": 60,
        "promptCharLimit": 2000,
    },
}


# --- Task store -------------------------------------------------------


class _Task(BaseModel):
    task_id: str
    kind: Literal["image", "video", "music", "sfx", "speech", "stories"]
    state: Literal["pending", "processing", "success", "failed"] = "pending"
    created_at: float
    elapsed_seconds: float = 0.0
    progress: int = 0
    result_url: str | None = None
    fail_code: str | None = None
    fail_msg: str | None = None


TASKS: dict[str, _Task] = {}


def _make_task_id() -> str:
    return f"task_loovie_{uuid.uuid4().hex[:12]}"


def _advance(task: _Task) -> None:
    """Synthetic progression: pending -> processing -> success in a few
    quick steps, with progress bumping up. Real implementations replace
    this with their generation pipeline state."""
    age = time.monotonic() - task.created_at
    task.elapsed_seconds = age
    if task.state in {"success", "failed"}:
        return
    if age < 0.5:
        task.state = "pending"
        task.progress = max(task.progress, 5)
    elif age < 2.0:
        task.state = "processing"
        task.progress = min(95, int(age / 2.0 * 95))
    else:
        task.state = "success"
        task.progress = 100
        task.result_url = (
            "data:image/png;base64," + base64.b64encode(_PNG_1X1_TRANSPARENT).decode("ascii")
            if task.kind == "image"
            else (
                "data:audio/wav;base64," + base64.b64encode(_WAV_MINIMAL).decode("ascii")
                if task.kind in {"music", "sfx", "speech"}
                else "data:video/mp4;base64," + base64.b64encode(_MP4_MINIMAL).decode("ascii")
            )
        )


# --- Lifespan ---------------------------------------------------------


@asynccontextmanager
async def _lifespan(_: FastAPI) -> AsyncIterator[None]:
    # No background workers here; tasks advance lazily inside /status.
    yield


# --- FastAPI app ------------------------------------------------------

app = FastAPI(
    title="Loovie BYO Reference Server (minimal)",
    version=VERSION,
    description=(
        "Framework-agnostic reference for the Loovie BYO HTTP contract. "
        "Implements every endpoint with placeholder outputs."
    ),
    lifespan=_lifespan,
)


@app.exception_handler(RequestValidationError)
async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    """Mirror the contract's Envelope on 422 instead of FastAPI's `detail`."""
    return JSONResponse(
        {"code": 422, "msg": "Validation failed", "details": exc.errors()},
        status_code=422,
    )


# Treat unhandled ValueError (incl. binascii.Error) as a 400.
#
# CAUTION: this catch-all is convenient for a reference server but it
# is intentionally too broad to copy-paste into production. A real
# generation server should:
#   1. Raise a typed `BadInput` (or per-endpoint Pydantic validator)
#      from its own code paths, and only handle THAT here.
#   2. Catch only the unexpected `ValueError`/`binascii.Error` cases
#      coming from the standard library at request-deserialisation
#      boundaries.
#   3. NEVER echo the raw exception string back to the client (the
#      message field below is a sanitised string, not f"{exc}", because
#      stdlib exceptions sometimes leak paths or internal field names).
#
# We also log the exception with full detail so an operator can debug
# server-side without exposing internals to the caller.
@app.exception_handler(ValueError)
async def _value_error_handler(request: Request, exc: ValueError) -> JSONResponse:
    # Log full detail server-side for the operator. Use logging, not print,
    # so structured loggers can attach trace context.
    import logging

    logging.getLogger("loovie.minimal-server").warning(
        "ValueError on %s %s: %s",
        request.method,
        request.url.path,
        exc,
    )
    # Sanitised, generic message to the client. Do not interpolate `exc`.
    return JSONResponse(
        status_code=400,
        content={
            "code": 400,
            "msg": (
                "Bad request: the server could not decode the input. "
                "Check that body fields are correctly encoded "
                "(e.g. base64, ASCII-only where required)."
            ),
        },
    )


# --- Public probes ----------------------------------------------------


@app.get("/loovie/health", tags=["System"])
async def get_health() -> JSONResponse:
    return JSONResponse(
        {"code": 200, "data": {"version": VERSION, "status": "ok", "phase": "ready", "detail": ""}}
    )


@app.get("/loovie/capabilities", tags=["System"])
async def get_capabilities() -> JSONResponse:
    return JSONResponse({**CAPABILITIES})


# --- Image ------------------------------------------------------------


class ImageCreateRequest(BaseModel):
    prompt: str = Field(..., max_length=PROMPT_CHAR_LIMIT)
    mode: Literal["t2i", "i2i"] | None = None
    variant: Literal["fast", "pro"] | None = None
    aspect_ratio: Literal["auto", "1:1", "4:3", "3:4", "2:3", "3:2", "16:9", "9:16"] | None = None
    image_urls: list[str] | None = None
    mask_url: str | None = None
    seed: int = -1
    negative_prompt: str | None = None
    workflow: str | None = None
    loras: list[dict[str, Any]] | None = None


@app.post("/images/create", tags=["Image"], dependencies=[Depends(require_bearer)])
async def create_image(body: ImageCreateRequest) -> JSONResponse:
    task_id = _make_task_id()
    TASKS[task_id] = _Task(task_id=task_id, kind="image", created_at=time.monotonic())
    return JSONResponse({"code": 200, "data": {"taskId": task_id}})


@app.get("/images/status", tags=["Image"], dependencies=[Depends(require_bearer)])
async def get_image_status(taskId: str) -> JSONResponse:
    task = TASKS.get(taskId)
    if not task or task.kind != "image":
        return JSONResponse({"code": 404, "msg": "Task not found"}, status_code=404)
    _advance(task)
    return JSONResponse({"code": 200, "data": _task_to_payload(task)})


# --- Video ------------------------------------------------------------


class VideoCreateRequest(BaseModel):
    prompt: str = Field(..., max_length=PROMPT_CHAR_LIMIT)
    mode: Literal["t2v", "i2v", "fl2v", "ref2v"] | None = None
    variant: Literal["fast", "pro"] | None = None
    aspect_ratio: Literal["auto", "16:9", "9:16", "1:1", "4:3", "3:4"] | None = None
    resolution: (
        Literal["360p", "384p", "480p", "540p", "580p", "720p", "768p", "1080p", "2K", "4K"] | None
    ) = None
    duration: int | None = Field(default=None, ge=1)
    start_frame_url: str | None = None
    end_frame_url: str | None = None
    reference_image_urls: list[str] | None = None
    with_audio: bool | None = None
    seed: int = -1


@app.post("/videos/create", tags=["Video"], dependencies=[Depends(require_bearer)])
async def create_video(body: VideoCreateRequest) -> JSONResponse:
    if body.end_frame_url and not body.start_frame_url:
        return JSONResponse(
            {"code": 400, "msg": "end_frame_url requires start_frame_url"}, status_code=400
        )
    task_id = _make_task_id()
    TASKS[task_id] = _Task(task_id=task_id, kind="video", created_at=time.monotonic())
    return JSONResponse({"code": 200, "data": {"taskId": task_id}})


@app.get("/videos/status", tags=["Video"], dependencies=[Depends(require_bearer)])
async def get_video_status(taskId: str) -> JSONResponse:
    task = TASKS.get(taskId)
    if not task or task.kind != "video":
        return JSONResponse({"code": 404, "msg": "Task not found"}, status_code=404)
    _advance(task)
    return JSONResponse({"code": 200, "data": _task_to_payload(task)})


# --- Music ------------------------------------------------------------


class MusicCreateRequest(BaseModel):
    prompt: str = Field(..., max_length=2000)
    mode: Literal["t2m"] | None = None
    lyrics: str | None = None
    instrumental: bool | None = None
    duration: int | None = Field(default=None, ge=1)
    seed: int = -1
    workflow: str | None = None


@app.post("/music/create", tags=["Music"], dependencies=[Depends(require_bearer)])
async def create_music(body: MusicCreateRequest) -> JSONResponse:
    task_id = _make_task_id()
    TASKS[task_id] = _Task(task_id=task_id, kind="music", created_at=time.monotonic())
    return JSONResponse({"code": 200, "data": {"taskId": task_id}})


@app.get("/music/status", tags=["Music"], dependencies=[Depends(require_bearer)])
async def get_music_status(taskId: str) -> JSONResponse:
    task = TASKS.get(taskId)
    if not task or task.kind != "music":
        return JSONResponse({"code": 404, "msg": "Task not found"}, status_code=404)
    _advance(task)
    return JSONResponse({"code": 200, "data": _task_to_payload(task)})


# --- Sound effects ----------------------------------------------------


class SfxCreateRequest(BaseModel):
    prompt: str = Field(..., max_length=2000)
    negative_prompt: str | None = None
    model: str | None = None
    mode: Literal["t2s"] | None = None
    variant: str | None = None
    duration: int | None = Field(default=None, ge=1, le=60)
    seed: int = -1
    workflow: str | None = None


@app.post("/sfx/create", tags=["SFX"], dependencies=[Depends(require_bearer)])
async def create_sfx(body: SfxCreateRequest) -> JSONResponse:
    task_id = _make_task_id()
    TASKS[task_id] = _Task(task_id=task_id, kind="sfx", created_at=time.monotonic())
    return JSONResponse({"code": 200, "data": {"taskId": task_id}})


@app.get("/sfx/status", tags=["SFX"], dependencies=[Depends(require_bearer)])
async def get_sfx_status(taskId: str) -> JSONResponse:
    task = TASKS.get(taskId)
    if not task or task.kind != "sfx":
        return JSONResponse({"code": 404, "msg": "Task not found"}, status_code=404)
    _advance(task)
    return JSONResponse({"code": 200, "data": _task_to_payload(task)})


# --- Speech -----------------------------------------------------------


class SpeechCreateRequest(BaseModel):
    prompt: str = Field(..., max_length=4000)
    voice: str | None = Field(default=None, max_length=1000)
    reference_audio_urls: list[str] | None = None
    model: str | None = None
    mode: Literal["t2sp"] | None = None
    variant: str | None = None
    duration: int | None = Field(default=None, ge=1)
    seed: int = -1
    workflow: str | None = None


@app.post("/speech/create", tags=["Speech"], dependencies=[Depends(require_bearer)])
async def create_speech(body: SpeechCreateRequest) -> JSONResponse:
    task_id = _make_task_id()
    TASKS[task_id] = _Task(task_id=task_id, kind="speech", created_at=time.monotonic())
    return JSONResponse({"code": 200, "data": {"taskId": task_id}})


@app.get("/speech/status", tags=["Speech"], dependencies=[Depends(require_bearer)])
async def get_speech_status(taskId: str) -> JSONResponse:
    task = TASKS.get(taskId)
    if not task or task.kind != "speech":
        return JSONResponse({"code": 404, "msg": "Task not found"}, status_code=404)
    _advance(task)
    return JSONResponse({"code": 200, "data": _task_to_payload(task)})


# --- Story (optional extension) ---------------------------------------


class StoryCreateRequest(BaseModel):
    prompt: str = Field(..., max_length=3000)
    model: str | None = None
    mode: str | None = None
    variant: str | None = None
    aspect_ratio: str | None = None
    resolution: str | None = None
    duration: int | None = Field(default=None, ge=1)
    seed: int = -1


@app.post("/stories/create", tags=["Story"], dependencies=[Depends(require_bearer)])
async def create_story(body: StoryCreateRequest) -> JSONResponse:
    task_id = _make_task_id()
    TASKS[task_id] = _Task(task_id=task_id, kind="stories", created_at=time.monotonic())
    return JSONResponse({"code": 200, "data": {"taskId": task_id}})


@app.get("/stories/status", tags=["Story"], dependencies=[Depends(require_bearer)])
async def get_story_status(taskId: str) -> JSONResponse:
    task = TASKS.get(taskId)
    if not task or task.kind != "stories":
        return JSONResponse({"code": 404, "msg": "Task not found"}, status_code=404)
    _advance(task)
    return JSONResponse({"code": 200, "data": _task_to_payload(task)})


# --- Upload -----------------------------------------------------------


@app.post("/loovie/upload", tags=["Upload"], dependencies=[Depends(require_bearer)])
async def upload(
    request: Request,
    file: Annotated[UploadFile | None, File()] = None,
    filename: Annotated[str | None, Form()] = None,
    data_base64: Annotated[str | None, Form()] = None,
) -> JSONResponse:
    if file is not None:
        contents = await file.read()
        stored_name = file.filename or "upload"
    elif filename and data_base64:
        try:
            contents = base64.b64decode(data_base64, validate=True)
        except (ValueError, TypeError) as exc:
            raise HTTPException(
                status_code=400, detail={"code": 400, "msg": f"invalid base64: {exc}"}
            ) from exc
        stored_name = filename
    else:
        body = await request.body()
        try:
            data = json.loads(body)
            stored_name = data["filename"]
            contents = base64.b64decode(data["data_base64"], validate=True)
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise HTTPException(
                status_code=400,
                detail={
                    "code": 400,
                    "msg": "expected multipart 'file' or JSON {filename,data_base64}",
                },
            ) from exc

    size = len(contents)
    # Reference servers would persist to an input store and mint a URL
    # the workflow can fetch. We return a synthetic identifier that is
    # safely opaque to the caller.
    handle = f"loovie_upload_{secrets.token_hex(6)}_{stored_name}"
    url = f"/view?filename={handle}&type=input"
    return JSONResponse({"code": 200, "data": {"filename": handle, "url": url, "sizeBytes": size}})


# --- Helpers ----------------------------------------------------------


def _task_to_payload(task: _Task) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "taskId": task.task_id,
        "state": task.state,
        "progress": task.progress,
        "elapsedSeconds": round(task.elapsed_seconds, 3),
    }
    if task.state == "success":
        payload["resultJson"] = json.dumps({"resultUrls": [task.result_url]})
        payload["totalSeconds"] = round(task.elapsed_seconds, 3)
    elif task.state == "failed":
        payload["failCode"] = task.fail_code or "EXECUTION_ERROR"
        payload["failMsg"] = task.fail_msg or "unknown error"
    return payload

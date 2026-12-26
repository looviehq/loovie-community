"""Optional H3 Motion Context Story adapter.

Drives the externally installed ``ComfyUI-H3-Motion-Context`` custom node
through ComfyUI's own HTTP API. The custom node is GPL-3.0 and is intentionally
not vendored here: this module only talks to its HTTP surface and the stock
ComfyUI ``/prompt`` + ``/history`` endpoints.

One story task is a sequence of chained MiniMax-H3 clips written by an LLM
through Nexus's Story mode, followed by a simple movie assembled from the
delivered clip files.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import shlex
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Mapping
from typing import Any

from .helpers.aspect_ratio import video_dimensions
from .task_store import TaskState, TaskStore

logger = logging.getLogger("comfyui_loovie.h3_story")

STORY_MODEL_ID = "h3-motion-story"
STORY_MODEL_LABEL = "H3 Motion Context Story"
STORY_PROMPT_CHAR_LIMIT = 3000
STORY_NODE_CLASS = "MiniMaxH3MotionContextNexus"
STORY_RESOLUTIONS = ("480p",)
STORY_ASPECT_RATIOS = ("16:9", "9:16", "4:3", "3:4", "1:1")

_DEFAULT_VARIANTS: dict[str, dict[str, Any]] = {
    "official": {
        "label": "Official",
        "description": "Pika H3 Flex official 6-step adapter; best quality.",
        "lora_file": "pika_h3_flex_fl2va_comfy_bf16.safetensors",
        "steps": 6,
        "shift_video": 12.0,
        "shift_audio": 3.0,
    },
    "turbo": {
        "label": "Turbo",
        "description": "Pika H3 Flex Turbo 4-step adapter; faster draft quality.",
        "lora_file": "pika_h3_flex_turbo_4step_fl2va.safetensors",
        "steps": 4,
        "shift_video": 6.0,
        "shift_audio": 3.0,
        "draft": True,
    },
}

_DEFAULTS: dict[str, Any] = {
    "enabled": False,
    "comfy_api_url": "",
    "llm_mode": "external",
    "llm_url": "",
    "llm_model": "qwen4-35b-a3b",
    "llm_model_path": "",
    "llm_mmproj_path": "",
    "llm_host": "127.0.0.1",
    "llm_port": 8091,
    "llm_ctx": 32768,
    "llm_startup_timeout_seconds": 300,
    "llm_stop_when_done": True,
    "chain_prefix": "story",
    "model_file": "minimax_h3_fl2va_pruned_fp8_scaled.safetensors",
    "clip_file": "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors",
    "vae_file": "minimax_h3_video_vae_fp16.safetensors",
    "audio_vae_file": "minimax_h3_audio_vae_fp32.safetensors",
    "width": 864,
    "height": 480,
    "frames": 124,
    "context_length": 22,
    "audio_context_length": 18,
    "sound_release": 12,
    "low_res_refine": True,
    "lr_start_noise": 63.0,
    "lr_refine_steps": 4,
    "min_duration_seconds": 5,
    "max_duration_seconds": 120,
    "max_clips": 40,
    "max_wait_seconds": 7200,
    "poll_interval_seconds": 3,
    "crf": 16,
    "encoder_speed": "slow",
}


class StoryError(RuntimeError):
    """A story task failed with a message safe to show in ``failMsg``."""


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)


def _as_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _as_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _env_value(name: str) -> str:
    return (os.environ.get(name) or "").strip()


def story_settings(config: Mapping[str, Any] | None) -> dict[str, Any]:
    """Normalised story adapter settings from ``config.yaml`` + env overrides."""
    raw: Mapping[str, Any] = {}
    if isinstance(config, Mapping):
        section = config.get("h3_story")
        if isinstance(section, Mapping):
            raw = section

    out: dict[str, Any] = dict(_DEFAULTS)
    for key in _DEFAULTS:
        if key not in raw:
            continue
        default = _DEFAULTS[key]
        value = raw[key]
        if isinstance(default, bool):
            out[key] = _as_bool(value)
        elif isinstance(default, int):
            out[key] = _as_int(value, default)
        elif isinstance(default, float):
            out[key] = _as_float(value, default)
        else:
            out[key] = str(value or "").strip()

    command_raw = raw.get("llm_command")
    command: list[str] = []
    if isinstance(command_raw, str):
        command = shlex.split(command_raw)
    elif isinstance(command_raw, (list, tuple)):
        command = [str(part) for part in command_raw]
    out["llm_command"] = command

    env_enabled = _env_value("LOOVIE_H3_STORY_ENABLED")
    if env_enabled:
        out["enabled"] = _as_bool(env_enabled)
    if _env_value("LOOVIE_H3_STORY_COMFY_URL"):
        out["comfy_api_url"] = _env_value("LOOVIE_H3_STORY_COMFY_URL").rstrip("/")
    if _env_value("LOOVIE_H3_STORY_LLM_MODE"):
        out["llm_mode"] = _env_value("LOOVIE_H3_STORY_LLM_MODE").lower()
    if _env_value("LOOVIE_H3_STORY_LLM_URL"):
        out["llm_url"] = _env_value("LOOVIE_H3_STORY_LLM_URL").rstrip("/")
    if _env_value("LOOVIE_H3_STORY_LLM_MODEL"):
        out["llm_model"] = _env_value("LOOVIE_H3_STORY_LLM_MODEL")
    if _env_value("LOOVIE_H3_STORY_CHAIN_PREFIX"):
        out["chain_prefix"] = _env_value("LOOVIE_H3_STORY_CHAIN_PREFIX")

    mode = str(out.get("llm_mode") or "external").strip().lower()
    out["llm_mode"] = mode if mode in ("external", "managed") else "external"
    out["llm_url"] = str(out["llm_url"]).rstrip("/")
    out["llm_model_path"] = str(out["llm_model_path"] or "").strip()
    out["llm_mmproj_path"] = str(out["llm_mmproj_path"] or "").strip()
    out["llm_host"] = str(out["llm_host"] or "127.0.0.1").strip() or "127.0.0.1"
    out["llm_port"] = max(1, min(65535, int(out["llm_port"])))
    out["llm_ctx"] = max(1024, int(out["llm_ctx"]))
    out["llm_startup_timeout_seconds"] = max(1, int(out["llm_startup_timeout_seconds"]))
    out["comfy_api_url"] = str(out["comfy_api_url"]).rstrip("/")
    out["chain_prefix"] = (
        "".join(
            c if (c.isalnum() or c in "_-") else "_" for c in str(out["chain_prefix"] or "story")
        )
        or "story"
    )
    out["min_duration_seconds"] = max(1, int(out["min_duration_seconds"]))
    out["max_duration_seconds"] = max(out["min_duration_seconds"], int(out["max_duration_seconds"]))
    out["max_clips"] = max(1, int(out["max_clips"]))
    out["max_wait_seconds"] = max(60, int(out["max_wait_seconds"]))
    out["poll_interval_seconds"] = max(1, int(out["poll_interval_seconds"]))

    variants_raw = raw.get("variants")
    variants: dict[str, dict[str, Any]] = {}
    if isinstance(variants_raw, Mapping):
        for vid, item in variants_raw.items():
            if not isinstance(item, Mapping):
                continue
            base = dict(_DEFAULT_VARIANTS.get(str(vid), {}))
            base.update(item)
            if base.get("lora_file") and base.get("steps"):
                variants[str(vid)] = _clean_variant(str(vid), base)
    if not variants:
        variants = {vid: _clean_variant(vid, spec) for vid, spec in _DEFAULT_VARIANTS.items()}
    out["variants"] = variants
    out["default_variant"] = next(iter(variants))
    return out


def _clean_variant(variant_id: str, spec: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "id": variant_id,
        "label": str(spec.get("label") or variant_id.title()),
        "description": str(spec.get("description") or ""),
        "lora_file": str(spec.get("lora_file") or "").strip(),
        "steps": max(1, _as_int(spec.get("steps"), 6)),
        "shift_video": _as_float(spec.get("shift_video"), 12.0),
        "shift_audio": _as_float(spec.get("shift_audio"), 3.0),
        "draft": _as_bool(spec.get("draft", False)),
    }


def story_enabled(config: Mapping[str, Any] | None) -> bool:
    return bool(story_settings(config)["enabled"])


def story_model_descriptor(config: Mapping[str, Any] | None) -> dict[str, Any]:
    settings = story_settings(config)
    variants = [
        {
            "id": vid,
            "label": str(v.get("label") or vid.title()),
            "description": str(v.get("description") or ""),
            "default": i == 0,
            **({"draft": True} if v.get("draft") else {}),
        }
        for i, (vid, v) in enumerate(settings["variants"].items())
    ]
    return {
        "id": STORY_MODEL_ID,
        "label": STORY_MODEL_LABEL,
        "description": (
            "Long-form chained MiniMax-H3 story: a local LLM plans the film and writes "
            "each clip, Nexus continues motion and sound across cuts, and the server "
            "joins the finished movie."
        ),
        "default": True,
        "capabilities": ["t2v"],
        "resolution": list(STORY_RESOLUTIONS),
        "aspectRatios": list(STORY_ASPECT_RATIOS),
        "maxDurationSeconds": int(settings["max_duration_seconds"]),
        "minDurationSeconds": int(settings["min_duration_seconds"]),
        "promptCharLimit": STORY_PROMPT_CHAR_LIMIT,
        "variants": variants,
    }


def clips_for_duration(duration: int, frames: int, context_length: int, max_clips: int) -> int:
    """How many chained clips cover ``duration`` seconds.

    Clip 1 delivers ``frames``; each later clip keeps its delivered length
    after the held head from the clip before it is trimmed off.
    """
    fps = 24.0
    first = frames / fps
    later = max(1, frames - context_length) / fps
    want = max(1.0, float(duration))
    if want <= first:
        return 1
    remaining = want - first
    clips = 1 + int(-(-remaining // later))
    return max(1, min(max_clips, clips))


def dimensions_for(aspect_ratio: str, resolution: str) -> tuple[int, int]:
    width, height = video_dimensions(aspect_ratio, resolution)
    if width <= 0 or height <= 0:
        return 864, 480
    return width, height


def build_clip_state(
    settings: Mapping[str, Any],
    variant: Mapping[str, Any],
    *,
    chain: str,
    clip: int,
    clips_total: int,
    idea: str,
    aspect_ratio: str,
    resolution: str,
    seed: int,
) -> dict[str, Any]:
    """The Nexus panel state for one clip of a Story run."""
    width, height = dimensions_for(aspect_ratio, resolution)
    frames = int(settings["frames"])
    return {
        "mode": "t2v",
        "source_type": "diffusion",
        "model_file": settings["model_file"],
        "clip_file": settings["clip_file"],
        "vae_file": settings["vae_file"],
        "vae_audio_file": settings["audio_vae_file"],
        "loras": [
            {
                "name": variant["lora_file"],
                "strength_model": 1.0,
                "strength_clip": 1.0,
                "enabled": True,
                "trigger_words": "",
            }
        ],
        "patches": {
            "sigma_shift": {
                "enabled": True,
                "custom": True,
                "shift_video": float(variant["shift_video"]),
                "shift_audio": float(variant["shift_audio"]),
            }
        },
        "plugins": {},
        "user_prompt": "",
        "prompt_mode": "story",
        "story": {
            "idea": idea,
            "dialogue": "",
            "clips": int(clips_total),
            "ahead": min(6, max(1, int(clips_total))),
            "steer": "",
            "steer_clip": 1,
            "think": False,
            "seed": 1,
        },
        "width": width,
        "height": height,
        "aspect_lock": "",
        "frames": frames,
        "steps": int(variant["steps"]),
        "sampler_name": "res_multistep",
        "scheduler": "simple",
        "custom_sigmas": False,
        "sigmas": "",
        "seed": int(seed) + int(clip) - 1,
        "seed_control": "fixed",
        "chain_folder": chain,
        "clip_index": int(clip),
        "segments": 0,
        "context_length": int(settings["context_length"]),
        "audio_context_length": int(settings["audio_context_length"]),
        "sound_release": int(settings["sound_release"]),
        "geiru_drop": False,
        "dense_after": 12,
        "song": "",
        "song_start": 0,
        "song_end": 0,
        "start_image": "",
        "end_image": "",
        "ref_images": [],
        "ref_videos": [],
        "ref_audios": [],
        "ref_image_size": "match",
        "refmods": [],
        "start_note": "",
        "end_note": "",
        "enhanced": "",
        "enhanced_versions": [],
        "enhanced_index": 0,
        "use_enhanced": False,
        "sys_prompts": {},
        "llm_auto_describe": True,
        "lr_refine": bool(settings["low_res_refine"]),
        "lr_start_noise": float(settings["lr_start_noise"]),
        "lr_refine_steps": int(settings["lr_refine_steps"]),
        "auto_upscale": "off",
        "upscale_model": "",
        "scale": "2x",
        "custom_scale": 2.0,
        "frame_rate": "24",
        "smooth_model": "",
        "refine": True,
        "start_noise": 63,
        "upscale_steps": 4,
        "token_budget": 59900,
        "memory": "auto",
        "custom_budget": False,
        "codec": "H.264",
        "crf": int(settings["crf"]),
        "encoder_speed": str(settings["encoder_speed"]),
        "keep_frames": False,
        "up_output": "",
        "sharpen": False,
        "sharpen_amount": 0.35,
    }


def _request_json(
    url: str,
    *,
    method: str = "GET",
    payload: Mapping[str, Any] | None = None,
    headers: Mapping[str, str] | None = None,
    timeout: float = 30.0,
) -> Any:
    body = None
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
    req_headers = {"Accept": "application/json"}
    if body is not None:
        req_headers["Content-Type"] = "application/json"
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=body, method=method, headers=req_headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = ""
        with contextlib.suppress(Exception):
            detail = exc.read().decode("utf-8")[:1000]
        raise StoryError(f"HTTP {exc.code} from {url}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise StoryError(f"Could not reach {url}: {exc.reason}") from exc
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except ValueError as exc:
        raise StoryError(f"Invalid JSON from {url}") from exc


def _llm_url(settings: Mapping[str, Any]) -> str:
    host = str(settings.get("llm_host") or "127.0.0.1")
    if host in ("0.0.0.0", "::"):
        host = "127.0.0.1"
    return f"http://{host}:{int(settings.get('llm_port') or 8091)}"


def render_llm_command(settings: Mapping[str, Any]) -> list[str]:
    """Expand the configured managed LLM command template."""
    template = settings.get("llm_command") or []
    if not template:
        raise StoryError(
            "h3_story.llm_mode is managed but h3_story.llm_command is empty. "
            "Set the llama-server/docker command in config.yaml."
        )
    joined = " ".join(str(p) for p in template)
    values = {
        "port": str(int(settings.get("llm_port") or 8091)),
        "ctx": str(int(settings.get("llm_ctx") or 32768)),
        "model": str(settings.get("llm_model_path") or ""),
        "mmproj": str(settings.get("llm_mmproj_path") or ""),
        "alias": str(settings.get("llm_model") or "qwen4-35b-a3b"),
    }
    for key in ("model", "mmproj"):
        if "{" + key + "}" in joined:
            path_key = "llm_model_path" if key == "model" else "llm_mmproj_path"
            path = str(settings.get(path_key) or "")
            if not path:
                raise StoryError(f"h3_story.{path_key} is required by the managed LLM command")
            if not os.path.isfile(path):
                raise StoryError(f"Managed LLM file not found: {path}")
    out: list[str] = []
    for part in template:
        item = str(part)
        for key, value in values.items():
            item = item.replace("{" + key + "}", value)
        out.append(item)
    return out


def _llm_healthy(url: str) -> bool:
    try:
        req = urllib.request.Request(url.rstrip("/") + "/health", method="GET")
        with urllib.request.urlopen(req, timeout=2) as resp:
            return int(getattr(resp, "status", 200)) == 200
    except Exception:
        return False


def _log_tail(path: str, limit: int = 2000) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            data = handle.read()
        return data[-limit:].strip()
    except OSError:
        return ""


class ManagedLLM:
    """Starts the configured Story LLM for a story run and stops it afterwards."""

    def __init__(self, settings: Mapping[str, Any]) -> None:
        self.settings = dict(settings)
        self.key = (
            tuple(settings.get("llm_command") or []),
            settings.get("llm_model_path"),
            settings.get("llm_mmproj_path"),
            settings.get("llm_host"),
            settings.get("llm_port"),
            settings.get("llm_ctx"),
            settings.get("llm_model"),
        )
        self.lock = threading.Lock()
        self.proc: subprocess.Popen[bytes] | None = None
        self.log_path = os.path.join(
            tempfile.gettempdir(),
            f"loovie-h3-story-llm-{os.getpid()}-{int(settings.get('llm_port') or 8091)}.log",
        )
        self.users = 0

    def _stop_locked(self) -> None:
        proc = self.proc
        self.proc = None
        if proc is not None and proc.poll() is None:
            with contextlib.suppress(OSError):
                proc.terminate()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                with contextlib.suppress(OSError):
                    proc.kill()
                with contextlib.suppress(Exception):
                    proc.wait(timeout=5)

    def _start_locked(self) -> str:
        url = _llm_url(self.settings)
        if self.proc is not None and self.proc.poll() is None and _llm_healthy(url):
            return url
        self._stop_locked()
        cmd = render_llm_command(self.settings)
        log_dir = os.path.dirname(self.log_path) or tempfile.gettempdir()
        os.makedirs(log_dir, exist_ok=True)
        try:
            with open(self.log_path, "ab") as log_file:
                self.proc = subprocess.Popen(
                    cmd,
                    stdout=log_file,
                    stderr=subprocess.STDOUT,
                )
        except OSError as exc:
            self._stop_locked()
            raise StoryError(f"Could not start the managed Story LLM: {exc}") from exc
        timeout = float(self.settings.get("llm_startup_timeout_seconds") or 300)
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.proc.poll() is not None:
                code = self.proc.returncode
                tail = _log_tail(self.log_path)
                self._stop_locked()
                raise StoryError(
                    f"Managed Story LLM exited with code {code} during startup: {tail}"
                )
            if _llm_healthy(url):
                logger.info("[Nexus] Managed Story LLM ready at %s", url)
                return url
            time.sleep(1)
        tail = _log_tail(self.log_path)
        self._stop_locked()
        raise StoryError(f"Managed Story LLM did not become healthy within {int(timeout)}s: {tail}")

    def acquire(self) -> str:
        with self.lock:
            url = self._start_locked()
            self.users += 1
            return url

    def release(self) -> None:
        with self.lock:
            self.users = max(0, self.users - 1)
            if self.users == 0 and bool(self.settings.get("llm_stop_when_done", True)):
                self._stop_locked()

    def stop(self) -> None:
        with self.lock:
            self._stop_locked()


_MANAGED_LLM: ManagedLLM | None = None
_MANAGED_LLM_LOCK = threading.Lock()


def managed_llm(settings: Mapping[str, Any]) -> ManagedLLM:
    global _MANAGED_LLM
    candidate = ManagedLLM(settings)
    with _MANAGED_LLM_LOCK:
        if _MANAGED_LLM is None or _MANAGED_LLM.key != candidate.key:
            if _MANAGED_LLM is not None:
                _MANAGED_LLM.stop()
            _MANAGED_LLM = candidate
        return _MANAGED_LLM


def read_nexus_prefs(comfy_url: str) -> dict[str, Any] | None:
    try:
        data = _request_json(f"{comfy_url}/h3_motion_context/nexus/prefs", timeout=15.0)
    except StoryError:
        return None
    if isinstance(data, dict) and isinstance(data.get("llm"), dict):
        return dict(data["llm"])
    return None


def restore_nexus_llm_prefs(comfy_url: str, llm: Mapping[str, Any] | None) -> None:
    if not llm:
        return
    try:
        _request_json(
            f"{comfy_url}/h3_motion_context/nexus/prefs",
            method="POST",
            payload={"llm": dict(llm)},
            headers={"Origin": comfy_url},
            timeout=15.0,
        )
    except StoryError as exc:
        logger.warning("Could not restore Nexus LLM prefs after story: %s", exc)


def configure_nexus_prefs(comfy_url: str, settings: Mapping[str, Any]) -> None:
    """Point Nexus's enhancer/Story LLM at the configured own-server URL."""
    llm_url = str(settings.get("llm_url") or "").strip()
    if not llm_url:
        return
    llm = {
        "own_server": True,
        "url": llm_url,
        "model": str(settings.get("llm_model") or ""),
        "caption_model": "",
        "mmproj": "",
        "ctx": int(settings.get("llm_ctx") or 32768),
        "gpu_layers": "auto",
        "free_comfy": False,
        "thinking": False,
        "flags": "",
        "temperature": 0.7,
        "top_p": 0.8,
        "top_k": 20,
        "min_p": 0,
        "presence_penalty": 1.5,
        "repeat_penalty": 1.0,
    }
    _request_json(
        f"{comfy_url}/h3_motion_context/nexus/prefs",
        method="POST",
        payload={"llm": llm},
        headers={"Origin": comfy_url},
        timeout=15.0,
    )


def submit_clip(comfy_url: str, payload_json: str, clip: int) -> str:
    request_id = f"loovie-story-{clip}-{uuid_hex()}"
    ui = {
        "io_id": "",
        "execState": json.loads(payload_json),
        "job": {"kind": "clip", "clip": int(clip), "request_id": request_id},
    }
    prompt = {
        "1": {
            "class_type": STORY_NODE_CLASS,
            "inputs": {"nexus_ui": json.dumps(ui, separators=(",", ":"))},
        }
    }
    result = _request_json(
        f"{comfy_url}/prompt",
        method="POST",
        payload={"prompt": prompt, "client_id": "loovie-h3-story"},
        timeout=60.0,
    )
    if not isinstance(result, dict):
        raise StoryError("ComfyUI returned an invalid /prompt response")
    node_errors = result.get("node_errors")
    if node_errors:
        raise StoryError(f"ComfyUI rejected the story prompt: {json.dumps(node_errors)[:800]}")
    error = result.get("error")
    if isinstance(error, dict) and error.get("message"):
        raise StoryError(f"ComfyUI rejected the story prompt: {error['message']}")
    if isinstance(error, str) and error:
        raise StoryError(f"ComfyUI rejected the story prompt: {error}")
    prompt_id = result.get("prompt_id")
    if not isinstance(prompt_id, str) or not prompt_id:
        raise StoryError("ComfyUI accepted the story prompt but returned no prompt_id")
    return prompt_id


def uuid_hex() -> str:
    import uuid

    return uuid.uuid4().hex[:12]


def wait_for_prompt(
    comfy_url: str,
    prompt_id: str,
    *,
    timeout: float,
    poll_interval: float = 3.0,
) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            history = _request_json(
                f"{comfy_url}/history/{urllib.parse.quote(prompt_id)}",
                timeout=20.0,
            )
        except StoryError:
            time.sleep(poll_interval)
            continue
        if isinstance(history, dict) and prompt_id in history:
            entry = history.get(prompt_id) or {}
            status = entry.get("status") if isinstance(entry, dict) else {}
            status_str = status.get("status_str") if isinstance(status, dict) else None
            if status_str == "success":
                return
            if status_str == "error":
                message = "story clip failed"
                for msg_type, msg_data in status.get("messages", []) if status else []:
                    if msg_type == "execution_error" and isinstance(msg_data, dict):
                        message = (
                            f"{msg_data.get('node_type', 'node')}: "
                            f"{msg_data.get('exception_message', message)}"
                        )
                        break
                raise StoryError(message)
        time.sleep(poll_interval)
    raise StoryError(f"Timed out waiting for ComfyUI prompt {prompt_id}")


def clip_video_file(output_dir: str, chain: str, clip: int) -> str:
    return os.path.join(
        output_dir,
        "Nexus",
        *chain.split("/"),
        "video",
        "takes",
        f"clip_{clip:05d}",
        "take_001.mp4",
    )


def view_url(
    base_url: str,
    filename: str,
    subfolder: str,
    *,
    item_type: str = "output",
) -> str:
    query = urllib.parse.urlencode(
        {"filename": filename, "subfolder": subfolder, "type": item_type}
    )
    return f"{base_url.rstrip('/')}/view?{query}"


def assemble_movie(clips: list[str], dst: str) -> None:
    """Join delivered clip files into one movie with ffmpeg."""
    if not clips:
        raise StoryError("No clips were produced")
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise StoryError("ffmpeg is required to assemble the story movie")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    list_path = dst + ".concat.txt"
    with open(list_path, "w", encoding="utf-8") as handle:
        for clip in clips:
            escaped = clip.replace("'", "'\\''")
            handle.write(f"file '{escaped}'\n")
    try:
        copy_cmd = [
            ffmpeg,
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            list_path,
            "-c",
            "copy",
            dst,
        ]
        result = subprocess.run(copy_cmd, capture_output=True, text=True, timeout=300)
        if result.returncode != 0 or not os.path.isfile(dst):
            reencode_cmd = [
                ffmpeg,
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                list_path,
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "18",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                dst,
            ]
            result = subprocess.run(reencode_cmd, capture_output=True, text=True, timeout=900)
            if result.returncode != 0:
                raise StoryError(
                    f"ffmpeg could not assemble the story movie: {result.stderr[-500:]}"
                )
    finally:
        with contextlib.suppress(OSError):
            os.remove(list_path)


def default_output_dir() -> str:
    try:
        import folder_paths

        getter = getattr(folder_paths, "get_output_directory", None)
        if callable(getter):
            value = getter()
            if value:
                return str(value)
    except Exception:
        pass
    return os.environ.get("LOOVIE_OUTPUT_DIR") or os.path.join(os.getcwd(), "output")


def _story_title(chain_dir: str) -> str:
    path = os.path.join(chain_dir, "clip_story.json")
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        for line in str(data.get("plan_header") or "").splitlines():
            if line.strip().upper().startswith("TITLE:"):
                return line.split(":", 1)[1].strip()
    except Exception:
        pass
    return ""


def run_story_task(
    task_id: str,
    settings: Mapping[str, Any],
    *,
    chain: str,
    idea: str,
    clips_total: int,
    variant_id: str,
    aspect_ratio: str,
    resolution: str,
    seed: int,
    comfy_url: str,
    output_base_url: str,
    output_dir: str | None = None,
) -> None:
    store = TaskStore.get_instance()
    variant = settings["variants"][variant_id]
    out_dir = output_dir or default_output_dir()
    started = time.time()
    clip_files: list[str] = []
    clip_urls: list[str] = []
    clip_items: list[dict[str, Any]] = []
    deadline = started + float(settings["max_wait_seconds"])

    def set_progress(step: int, node: str) -> None:
        store.update_task(
            task_id,
            state=TaskState.PROCESSING,
            progress=min(99, int(step * 100 / max(1, clips_total))),
            progress_step=step,
            progress_total=clips_total,
            current_node=node,
        )

    managed: ManagedLLM | None = None
    old_llm: dict[str, Any] | None = None
    effective_settings = dict(settings)
    try:
        if settings.get("llm_mode") == "managed":
            set_progress(0, "starting Story LLM")
            managed = managed_llm(settings)
            effective_settings["llm_url"] = managed.acquire()
            old_llm = read_nexus_prefs(comfy_url)
        configure_nexus_prefs(comfy_url, effective_settings)
        for clip in range(1, int(clips_total) + 1):
            set_progress(clip - 1, f"writing and rendering clip {clip}/{clips_total}")
            state = build_clip_state(
                settings,
                variant,
                chain=chain,
                clip=clip,
                clips_total=clips_total,
                idea=idea,
                aspect_ratio=aspect_ratio,
                resolution=resolution,
                seed=seed,
            )
            prompt_id = submit_clip(comfy_url, json.dumps(state), clip)
            remaining = deadline - time.time()
            if remaining <= 0:
                raise StoryError("Story task timed out")
            wait_for_prompt(
                comfy_url,
                prompt_id,
                timeout=remaining,
                poll_interval=float(settings["poll_interval_seconds"]),
            )
            clip_file = clip_video_file(out_dir, chain, clip)
            if not os.path.isfile(clip_file):
                raise StoryError(f"Clip {clip} finished but its video file is missing")
            clip_files.append(clip_file)
            subfolder = f"Nexus/{chain}/video/takes/clip_{clip:05d}"
            clip_url = view_url(output_base_url, "take_001.mp4", subfolder)
            clip_urls.append(clip_url)
            clip_items.append(
                {
                    "clip": clip,
                    "url": clip_url,
                    "filename": "take_001.mp4",
                    "subfolder": subfolder,
                }
            )
            store.update_task(task_id, story_clips=list(clip_items))
            set_progress(clip, f"clip {clip}/{clips_total} ready")

        set_progress(clips_total, "assembling movie")
        chain_dir = os.path.join(out_dir, "Nexus", *chain.split("/"))
        movie_name = "story_movie.mp4"
        movie_path = os.path.join(chain_dir, movie_name)
        assemble_movie(clip_files, movie_path)
        movie_url = view_url(output_base_url, movie_name, f"Nexus/{chain}")
        result_payload = {
            "resultUrls": [movie_url],
            "clips": clip_urls,
            "storyTitle": _story_title(chain_dir),
            "clipCount": len(clip_urls),
        }
        store.update_task(
            task_id,
            state=TaskState.SUCCESS,
            result_url=movie_url,
            result_json=json.dumps(result_payload),
            completed_at=time.time(),
            progress=100,
            progress_step=clips_total,
            progress_total=clips_total,
            current_node=None,
        )
        logger.info(
            "Story task %s succeeded: %d clips in %.1fs, movie=%s",
            task_id,
            len(clip_urls),
            time.time() - started,
            movie_url,
        )
    except Exception as exc:
        message = str(exc) or exc.__class__.__name__
        store.update_task(
            task_id,
            state=TaskState.FAILED,
            fail_code="STORY_ERROR",
            error_message=message,
            completed_at=time.time(),
            progress=100,
        )
        logger.exception("Story task %s failed: %s", task_id, message)
    finally:
        if managed is not None:
            if old_llm is not None:
                restore_nexus_llm_prefs(comfy_url, old_llm)
            managed.release()


def start_story_task(
    task_id: str,
    settings: Mapping[str, Any],
    **kwargs: Any,
) -> None:
    thread = threading.Thread(
        target=run_story_task,
        args=(task_id, settings),
        kwargs=kwargs,
        daemon=True,
        name=f"loovie-story-{task_id}",
    )
    thread.start()

"""`LoovieCoverAudio` node: load one source song for a cover.

The music route injects `audio_url` (a public http(s) URL the user's own
server can fetch) into this node before submitting the graph. The node
downloads and decodes the clip into a single ComfyUI AUDIO dict, which feeds
`SheetSage2AudioToABC` to transcribe the song into an ABC score before ACE
Music v1 Flash renders the cover.

This is a remote-URL fetch on the operator's machine, so it is deliberately
stricter than a plain ``urlopen``:

* only http(s) URLs with a public DNS target (hostnames are resolved and
  private / loopback / link-local / reserved / multicast addresses refused);
* redirects are re-validated with the same rule;
* the download is capped at ``_MAX_BYTES`` (honouring and enforcing
  Content-Length while streaming);
* cached files are validated again on reuse;
* decoded audio is trimmed to ``_MAX_SOURCE_SECONDS`` so an oversized source
  cannot pin the transcription step indefinitely.

ComfyUI's own ``/view?...&type=input`` links are resolved locally through
``resolve_own_file`` before any network validation (the same path the image
and reference-audio adapters use).
"""

from __future__ import annotations

import ipaddress
import socket
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from ..helpers.own_files import resolve_own_file
from .loovie_audio_input import _cache_dir, _load_audio, _url_to_filename

_MAX_BYTES = 64 * 1024 * 1024
_MAX_SOURCE_SECONDS = 600.0


def _validate_public_http_url(url: str) -> None:
    """Raise ValueError unless `url` is an http(s) URL to a public address."""

    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"URL scheme '{parsed.scheme}' not allowed; must be http or https")
    hostname = parsed.hostname
    if not hostname:
        raise ValueError("URL has no hostname")
    if parsed.username or parsed.password:
        raise ValueError("URL must not contain credentials")
    try:
        infos = socket.getaddrinfo(hostname, parsed.port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ValueError(f"Could not resolve audio URL host {hostname!r}") from exc
    if not infos:
        raise ValueError(f"Could not resolve audio URL host {hostname!r}")
    for info in infos:
        address = ipaddress.ip_address(info[4][0])
        if not address.is_global:
            raise ValueError(f"URL points to a non-public address: {hostname}")


class _ValidatingRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        _validate_public_http_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _download_public_audio(url: str) -> Path:
    own_file = resolve_own_file(url)
    if own_file is not None:
        return own_file

    _validate_public_http_url(url)
    filepath = _cache_dir() / _url_to_filename(url)
    if filepath.exists():
        if 0 < filepath.stat().st_size <= _MAX_BYTES:
            return filepath
        filepath.unlink(missing_ok=True)

    request = urllib.request.Request(url, method="GET")
    request.add_header("User-Agent", "comfyui-loovie/0.1")
    opener = urllib.request.build_opener(_ValidatingRedirectHandler())
    tmp = filepath.with_name(filepath.name + ".part")
    try:
        with opener.open(request, timeout=120) as response:
            declared = response.headers.get("Content-Length")
            declared_bytes: int | None = None
            if declared is not None:
                try:
                    declared_bytes = int(declared)
                except ValueError:
                    declared_bytes = None
            if declared_bytes is not None and declared_bytes > _MAX_BYTES:
                raise ValueError(f"Source audio is larger than {_MAX_BYTES // (1024 * 1024)} MB")
            total = 0
            with open(tmp, "wb") as handle:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > _MAX_BYTES:
                        raise ValueError(
                            f"Source audio is larger than {_MAX_BYTES // (1024 * 1024)} MB"
                        )
                    handle.write(chunk)
        if total == 0:
            raise ValueError("Downloaded source audio is empty")
        tmp.replace(filepath)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    return filepath


def _load_bounded_audio(path: Path) -> dict[str, Any]:
    audio = _load_audio(path)
    waveform = audio.get("waveform")
    sample_rate = int(audio.get("sample_rate") or 0)
    if waveform is not None and sample_rate > 0:
        max_samples = int(sample_rate * _MAX_SOURCE_SECONDS)
        if waveform.shape[-1] > max_samples:
            waveform = waveform[..., :max_samples]
            audio["waveform"] = waveform
    return audio


class LoovieCoverAudio:
    @classmethod
    def INPUT_TYPES(cls) -> dict[str, Any]:
        return {
            "optional": {
                "audio_url": ("STRING", {"default": ""}),
            },
        }

    RETURN_TYPES = ("AUDIO",)
    RETURN_NAMES = ("audio",)
    FUNCTION = "process"
    CATEGORY = "loovie"

    def process(self, audio_url: str = "") -> tuple[dict[str, Any]]:
        url = str(audio_url or "").strip()
        if not url:
            raise ValueError("audio_url is required for a cover")
        return (_load_bounded_audio(_download_public_audio(url)),)


__all__ = ["LoovieCoverAudio", "_validate_public_http_url"]

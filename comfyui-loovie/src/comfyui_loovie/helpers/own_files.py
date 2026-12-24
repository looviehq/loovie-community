"""Resolve this server's own `/view` URLs to files on disk.

Results and uploads are served from ComfyUI's `/view` route, and a caller may
pass such a URL straight back as an input. Its host is usually loopback or a
LAN address, which the SSRF guard refuses, and fetching it over HTTP would be a
round trip to ourselves anyway. The route layer records every base URL it hands
out; only URLs on one of those are resolved, so a `/view` URL of a different
ComfyUI is never mistaken for a local file with the same name.
"""

from __future__ import annotations

import urllib.parse
from collections import OrderedDict
from pathlib import Path

# Enough for every address a server is reached by, while bounding what a caller
# sending arbitrary Host headers can make us keep.
_MAX_BASE_URLS = 32

_own_hosts: OrderedDict[tuple[str, int], None] = OrderedDict()


def _host_key(url: str) -> tuple[str, int] | None:
    try:
        parsed = urllib.parse.urlparse(url)
        port = parsed.port
    except ValueError:
        return None
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return None
    return parsed.hostname.lower(), port or (443 if parsed.scheme == "https" else 80)


def remember_base_url(base_url: str) -> None:
    """Record a base URL this server uses in the links it returns."""
    key = _host_key(base_url)
    if key is None:
        return
    _own_hosts[key] = None
    _own_hosts.move_to_end(key)
    while len(_own_hosts) > _MAX_BASE_URLS:
        _own_hosts.popitem(last=False)


def _root(item_type: str) -> Path | None:
    try:
        import folder_paths
    except ImportError:
        return None
    if item_type == "output":
        return Path(folder_paths.get_output_directory())
    if item_type == "input":
        return Path(folder_paths.get_input_directory())
    return None


def resolve_own_file(url: str) -> Path | None:
    """Return the local file behind one of our own `/view` URLs, else None."""
    if _host_key(url) not in _own_hosts:
        return None
    parsed = urllib.parse.urlparse(url)
    if not parsed.path.endswith("/view"):
        return None
    query = urllib.parse.parse_qs(parsed.query)
    filename = query.get("filename", [""])[0]
    root = _root(query.get("type", ["output"])[0])
    if not filename or root is None:
        return None
    root = root.resolve()
    path = (root / query.get("subfolder", [""])[0] / filename).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        return None
    return path


__all__ = ["remember_base_url", "resolve_own_file"]

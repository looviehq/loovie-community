"""Result links: the address they carry, and reading them back as inputs."""

from __future__ import annotations

import sys
import types
from collections.abc import Iterator
from pathlib import Path

import pytest

from comfyui_loovie.helpers import own_files
from comfyui_loovie.helpers.image_cache import cache_image
from comfyui_loovie.helpers.own_files import remember_base_url, resolve_own_file
from comfyui_loovie.server.routes import _resolve_output_base_url
from comfyui_loovie.workflow_manager import WorkflowManager

BASE = "http://192.168.1.20:8199"


@pytest.fixture(autouse=True)
def _folders(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    for name in ("input", "output"):
        (tmp_path / name).mkdir()
    folder_paths = sys.modules["folder_paths"]
    monkeypatch.setattr(folder_paths, "get_input_directory", lambda: str(tmp_path / "input"))
    monkeypatch.setattr(
        folder_paths, "get_output_directory", lambda: str(tmp_path / "output"), raising=False
    )
    for name in ("RUNPOD_POD_ID", "LOOVIE_PUBLIC_URL", "LOOVIE_COMFY_INTERNAL_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("COMFYUI_PORT", "8199")
    WorkflowManager.reset()
    own_files._own_hosts.clear()
    yield
    own_files._own_hosts.clear()


def _base_url(host: str, forwarded_host: str | None = None) -> str:
    headers = {"X-Forwarded-Host": forwarded_host} if forwarded_host else {}
    request = types.SimpleNamespace(host=host, scheme="http", headers=headers)
    return _resolve_output_base_url(request)  # type: ignore[arg-type]


def test_forwarded_host_becomes_the_result_address() -> None:
    assert _base_url("127.0.0.1:8199", "192.168.1.20:8199") == BASE


def test_public_url_wins_over_the_forwarded_host(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOOVIE_PUBLIC_URL", "https://studio.example.com/")
    assert _base_url("127.0.0.1:8199", "192.168.1.20:8199") == "https://studio.example.com"


def test_local_caller_gets_the_real_port() -> None:
    assert _base_url("127.0.0.1:8199") == "http://127.0.0.1:8199"


def test_result_link_resolves_to_the_output_file(tmp_path: Path) -> None:
    _base_url("192.168.1.20:8199")
    (tmp_path / "output" / "loovie").mkdir()
    result = tmp_path / "output" / "loovie" / "clip.mp4"
    result.write_bytes(b"clip")
    query = "/view?filename=clip.mp4&subfolder=loovie&type=output"
    assert resolve_own_file(BASE + query) == result.resolve()
    assert resolve_own_file("http://127.0.0.1:8199" + query) == result.resolve()


def test_another_server_is_never_read_locally(tmp_path: Path) -> None:
    remember_base_url(BASE)
    (tmp_path / "output" / "a.png").write_bytes(b"local")
    query = "/view?filename=a.png&type=output"
    assert resolve_own_file("http://192.168.1.99:8199" + query) is None
    assert resolve_own_file("http://192.168.1.20:8188" + query) is None


@pytest.mark.parametrize(
    "query",
    [
        "filename=../secret.png&type=output",
        "filename=secret.png&subfolder=..&type=output",
        "filename=/etc/passwd&type=output",
        "filename=missing.png&type=output",
        "filename=secret.png&type=temp",
        "type=output",
    ],
)
def test_paths_outside_the_folder_are_refused(tmp_path: Path, query: str) -> None:
    remember_base_url(BASE)
    (tmp_path / "secret.png").write_bytes(b"secret")
    assert resolve_own_file(f"{BASE}/view?{query}") is None


def test_generated_image_is_accepted_as_an_input(tmp_path: Path, png_bytes: bytes) -> None:
    remember_base_url(BASE)
    result = tmp_path / "output" / "a.png"
    url = f"{BASE}/view?filename=a.png&subfolder=&type=output"

    result.write_bytes(png_bytes)
    assert (tmp_path / "input" / cache_image(url)).read_bytes() == png_bytes

    # The same name later holds a different picture.
    result.write_bytes(png_bytes + b"new")
    assert (tmp_path / "input" / cache_image(url)).read_bytes() == png_bytes + b"new"


def test_unknown_private_address_is_still_refused() -> None:
    with pytest.raises(ValueError, match="private"):
        cache_image("http://192.168.1.99:8199/view?filename=a.png&type=output")


def test_remembered_addresses_are_bounded() -> None:
    for port in range(9000, 9100):
        remember_base_url(f"http://192.168.1.20:{port}")
    assert len(own_files._own_hosts) == own_files._MAX_BASE_URLS

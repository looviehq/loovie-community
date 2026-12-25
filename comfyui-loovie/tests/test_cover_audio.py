"""Safety checks for the song-cover source-audio node."""

from __future__ import annotations

import pytest

from comfyui_loovie.nodes.loovie_cover_audio import (
    LoovieCoverAudio,
    _validate_public_http_url,
)


def test_cover_audio_refuses_empty_url() -> None:
    with pytest.raises(ValueError, match="audio_url"):
        LoovieCoverAudio().process("")


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "ftp://example.com/song.mp3",
        "http://127.0.0.1/song.mp3",
        "http://[::1]/song.mp3",
        "http://localhost/song.mp3",
        "http://user:pass@example.com/song.mp3",
        "not a url",
    ],
)
def test_cover_audio_refuses_non_public_or_malformed_urls(url: str) -> None:
    with pytest.raises(ValueError):
        _validate_public_http_url(url)

"""`LoovieCoverAudio` node: load one source song for a cover.

The music route injects `audio_url` (a public http(s) URL the user's own
server can fetch) into this node before submitting the graph. The node reuses
`LoovieAudioInput`'s download + decode helpers and returns a single ComfyUI
AUDIO dict, which feeds `SheetSage2AudioToABC` to transcribe the song into an
ABC score before ACE Music v1 Flash renders the cover.

Empty URLs are refused here as a second line of defence; the route already
validates that an audio cover carries one.
"""

from __future__ import annotations

from typing import Any

from .loovie_audio_input import _download, _load_audio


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
        return (_load_audio(_download(url)),)


__all__ = ["LoovieCoverAudio"]

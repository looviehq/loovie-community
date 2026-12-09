"""First speech clip for LongCat-Video-Avatar 1.6.

The Loovie audio input collects up to three clips as a `LOOVIE_AUDIO_LIST`, but
the LongCat Avatar node takes one `AUDIO` (the speech it lip-syncs and muxes
into the video). This adapter hands over exactly the first clip the request
carried, and fails loudly when the request had none.
"""

from __future__ import annotations

from typing import Any


class LoovieAvatarAudio:
    """Pick the first reference audio clip as the avatar's speech track."""

    @classmethod
    def INPUT_TYPES(cls) -> dict[str, Any]:
        return {
            "optional": {
                "audios": ("LOOVIE_AUDIO_LIST",),
                "audio_count": ("INT", {"default": 0, "min": 0, "max": 3}),
            },
        }

    RETURN_TYPES = ("AUDIO",)
    RETURN_NAMES = ("AUDIO",)
    FUNCTION = "pick"
    CATEGORY = "loovie"

    def pick(
        self,
        audios: list[dict[str, Any]] | None = None,
        audio_count: int = 0,
    ) -> tuple[dict[str, Any],]:
        items = list(audios or [])
        count = max(0, min(int(audio_count), len(items), 3))
        if count == 0 or not items:
            raise ValueError(
                "LongCat Avatar needs a speech clip: send one reference_audio_urls entry"
            )
        return (items[0],)


__all__ = ["LoovieAvatarAudio"]

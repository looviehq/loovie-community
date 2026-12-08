"""Loovie H3 reference node for the CodecOPSD ref2v accel path.

CodecOPSD (On-Policy Codec Distillation, Wang et al., arXiv 2611.31184) runs a
video codec over each reference, drops the condition tokens the codec spends
neither motion nor residual on, and adapts the model to the pruned pattern with
a small LoRA.  The upstream ComfyUI pack replaces two nodes of the stock
``MiniMaxH3ReferenceToVideo`` graph:

  - ``MiniMax H3 Reference to Video with CodecOPSD`` (node id
    ``CodecOPSDRef2VAEncode``) for the reference encode + codec pruning,
  - ``CodecOPSD LoRA`` (node id ``CodecOPSDLoRA``) for the LoRA and the token
    drop in the DiT.

This adapter keeps Loovie's dynamic reference transport.  ``LoovieImageInput``,
``LoovieAudioInput`` and ``LoovieReferenceVideoInput`` hand over stacked
batches and counts, and the adapter turns exactly the supplied references into
the numbered ``ref_images`` / ``ref_videos`` / ``ref_audios`` maps the
CodecOPSD encode node expects, then delegates to it.

The CodecOPSD node is registered by its own custom-node pack through ComfyUI's
V3 ``comfy_entrypoint`` path, so it lives in ``NODE_CLASS_MAPPINGS`` under its
``node_id``.  We look it up lazily: a server without ``ComfyUI-CodecOPSD``
still loads every other workflow, and this one fails with an actionable error
instead of an ``ImportError`` at extension load.
"""

from __future__ import annotations

from typing import Any

_MAX_REFERENCE_AUDIOS = 3
_MAX_REFERENCE_VIDEOS = 3

_CODECOPSD_NODE_ID = "CodecOPSDRef2VAEncode"
_INSTALL_HINT = (
    "the CodecOPSD ref2v workflow needs the ComfyUI-CodecOPSD custom-node pack: "
    "copy https://github.com/Kiteretsu77/CodecOPSD/tree/main/comfyui into "
    "ComfyUI/custom_nodes/ComfyUI-CodecOPSD, install its requirements.txt, and "
    "restart ComfyUI"
)


def _codecopsd_encode_node() -> Any:
    """Return the CodecOPSD reference-encode class, or explain what is missing."""

    try:
        import nodes as comfy_nodes
    except ImportError as exc:  # pragma: no cover - outside a ComfyUI process
        raise RuntimeError(f"CodecOPSD ref2v needs {_INSTALL_HINT}") from exc

    node = comfy_nodes.NODE_CLASS_MAPPINGS.get(_CODECOPSD_NODE_ID)
    if node is None:
        raise RuntimeError(f"CodecOPSD ref2v needs {_INSTALL_HINT}")
    return node


class LoovieH3ReferenceToVideoCodecOPSD:
    """Dynamic reference-count adapter for the CodecOPSD H3 Ref2VA encode."""

    @classmethod
    def INPUT_TYPES(cls) -> dict[str, Any]:
        return {
            "required": {
                "clip": ("CLIP",),
                "vae": ("VAE",),
                "audio_vae": ("VAE",),
                "prompt": ("STRING", {"default": "", "multiline": True}),
                "width": ("INT", {"default": 1344, "min": 32, "max": 16384, "step": 32}),
                "height": ("INT", {"default": 768, "min": 32, "max": 16384, "step": 32}),
                "length": ("INT", {"default": 124, "min": 5, "max": 3600, "step": 17}),
                "images": ("IMAGE",),
                "image_count": ("INT", {"default": 0, "min": 0, "max": 9}),
                # Mirrors the upstream combos. The codec pruning mode defaults
                # to the content-adaptive `default` (66 % of each video at
                # 480p, 70 % at 768p, more where the codec finds redundancy).
                "codec_pruning": (
                    ["default", "priority", "threshold", "off"],
                    {"default": "default"},
                ),
                "drop_rate": ("INT", {"default": 66, "min": 5, "max": 95, "step": 1}),
                "vlm_drop": ("BOOLEAN", {"default": True}),
            },
            "optional": {
                "audios": ("LOOVIE_AUDIO_LIST",),
                "audio_count": ("INT", {"default": 0, "min": 0, "max": 3}),
                "videos": ("LOOVIE_VIDEO_LIST",),
                "video_count": ("INT", {"default": 0, "min": 0, "max": 3}),
                # Reference sizing exactly as CodecOPSD trained it: pictures
                # keep a short edge of 1024-2048, videos follow the output size.
                "picture_size": (
                    ["Adjusted (CodecOPSD)", "Official setting", "Exact input size"],
                    {"default": "Adjusted (CodecOPSD)"},
                ),
                "video_size": (
                    ["Adjusted (CodecOPSD)", "Official setting", "Exact input size"],
                    {"default": "Adjusted (CodecOPSD)"},
                ),
                "vlm_precision": (["bf16", "fp32"], {"default": "bf16"}),
            },
        }

    RETURN_TYPES = ("CONDITIONING", "LATENT")
    RETURN_NAMES = ("positive", "LATENT")
    FUNCTION = "build"
    CATEGORY = "loovie"

    def build(
        self,
        clip: Any,
        vae: Any,
        audio_vae: Any,
        prompt: str,
        width: int,
        height: int,
        length: int,
        images: Any,
        image_count: int,
        codec_pruning: str = "default",
        drop_rate: int = 66,
        vlm_drop: bool = True,
        audios: list[dict[str, Any]] | None = None,
        audio_count: int = 0,
        videos: list[Any] | None = None,
        video_count: int = 0,
        picture_size: str = "Adjusted (CodecOPSD)",
        video_size: str = "Adjusted (CodecOPSD)",
        vlm_precision: str = "bf16",
    ) -> tuple[Any, Any]:
        node = _codecopsd_encode_node()

        count = max(0, min(int(image_count), int(images.shape[0]), 9))
        ref_images = {f"ref_image_{index}": images[index : index + 1] for index in range(count)}

        audio_list = list(audios or [])
        audio_total = max(0, min(int(audio_count), len(audio_list), _MAX_REFERENCE_AUDIOS))
        ref_audios = {f"ref_audio_{index + 1}": audio_list[index] for index in range(audio_total)}

        video_list = list(videos or [])
        video_total = max(0, min(int(video_count), len(video_list), _MAX_REFERENCE_VIDEOS))
        ref_videos = {f"ref_video_{index + 1}": video_list[index] for index in range(video_total)}

        output = node.execute(
            clip=clip,
            vae=vae,
            audio_vae=audio_vae,
            prompt=prompt,
            width=int(width),
            height=int(height),
            length=int(length),
            codec_pruning=codec_pruning,
            drop_rate=int(drop_rate),
            vlm_drop=bool(vlm_drop),
            picture_size=picture_size,
            video_size=video_size,
            vlm_precision=vlm_precision,
            ref_images=ref_images,
            ref_videos=ref_videos,
            ref_audios=ref_audios,
        )
        result = getattr(output, "result", output)
        if not isinstance(result, tuple) or len(result) < 2:
            raise RuntimeError("CodecOPSDRef2VAEncode returned no conditioning/latent")
        return (result[0], result[1])


__all__ = ["LoovieH3ReferenceToVideoCodecOPSD"]

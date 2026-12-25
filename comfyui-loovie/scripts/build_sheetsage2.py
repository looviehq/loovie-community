#!/usr/bin/env python3
"""Build the single-file SheetSage2 audio encoder ComfyUI loads.

ComfyUI's `AudioEncoderLoader` expects one checkpoint containing the MERT2
encoder (with SheetSage2's LoRA adapter merged in) and the SheetSage2 decoder,
under the keys `comfy/audio_encoders/sheetsage2.py` reads. The downloader gets
this merged file from Comfy-Org's YuE2 repack
(`Comfy-Org/YuE2/audio_encoders/sheetsage2_bf16.safetensors`), so most installs
do not need this script. Use it to build the same checkpoint from the two
upstream `m-a-p` HuggingFace repositories instead: it downloads both, merges
the adapter at `lora_alpha / lora_rank` (128 / 64), ties the output projection
to the token embedding, and writes `sheetsage2_bf16.safetensors` into
`ComfyUI/models/audio_encoders/`.

Licences: `m-a-p/MERT-v2-FullSong` and `m-a-p/SheetSage2` are both
**CC BY-NC 4.0** (non-commercial). See docs/MODELS.md before using the cover
workflow commercially.

Usage:
    python scripts/build_sheetsage2.py
    python scripts/build_sheetsage2.py --models-root /path/to/ComfyUI/models
    python scripts/build_sheetsage2.py --dtype fp32 --output /tmp/sheetsage2.safetensors
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

BASE_REPO = "m-a-p/MERT-v2-FullSong"
BASE_FILE = "model.safetensors"
ADAPTER_REPO = "m-a-p/SheetSage2"
ADAPTER_FILE = "model.safetensors"
OUTPUT_NAME = "sheetsage2_bf16.safetensors"

# Upstream config: lora_alpha = 128.0, lora_rank = 64.
LORA_SCALE = 128.0 / 64.0


def _load_module(name: str, path: Path):
    import importlib.util

    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _default_models_root() -> Path:
    root = Path(__file__).resolve().parents[3]
    for candidate in (root / "models", Path.cwd() / "models", Path("/models")):
        if candidate.is_dir():
            return candidate
    return root / "models"


def _download(repo: str, filename: str, dest: Path) -> Path:
    """Fetch one file from HuggingFace, reusing a local copy when present."""

    dest.mkdir(parents=True, exist_ok=True)
    target = dest / filename
    if target.is_file() and target.stat().st_size > 0:
        return target
    try:
        from huggingface_hub import hf_hub_download
    except ImportError:
        hf_hub_download = None
    if hf_hub_download is not None:
        cached = hf_hub_download(repo_id=repo, filename=filename)
        shutil.copyfile(cached, target)
        return target

    import urllib.request

    url = f"https://huggingface.co/{repo}/resolve/main/{filename}"
    print(f"[sheetsage2] downloading {url}")
    with urllib.request.urlopen(url, timeout=600) as response, open(target, "wb") as handle:
        shutil.copyfileobj(response, handle)
    return target


def _merge(base_path: Path, adapter_path: Path, output: Path, dtype: str) -> None:
    try:
        import torch
        from safetensors.torch import load_file, save_file
    except ImportError as exc:  # pragma: no cover - depends on runtime env
        raise SystemExit(
            "torch and safetensors are required. Run this with ComfyUI's Python environment."
        ) from exc

    base = load_file(str(base_path))
    adapter = load_file(str(adapter_path))

    merged: dict[str, torch.Tensor] = {}
    # MERT2 encoder weights: upstream saves them without the `encoder.` prefix
    # ComfyUI's SheetSage2 module expects.
    for key, tensor in base.items():
        merged[f"encoder.{key}"] = tensor

    lora_pairs: dict[str, dict[str, torch.Tensor]] = {}
    for key, tensor in adapter.items():
        if key.startswith("adapter."):
            rest = key[len("adapter.") :]
            if rest.endswith(".lora_A.weight"):
                lora_pairs.setdefault(rest[: -len(".lora_A.weight")], {})["A"] = tensor
            elif rest.endswith(".lora_B.weight"):
                lora_pairs.setdefault(rest[: -len(".lora_B.weight")], {})["B"] = tensor
            else:
                raise SystemExit(f"Unexpected adapter tensor: {key}")
        else:
            merged[key] = tensor

    for target, pair in lora_pairs.items():
        if "A" not in pair or "B" not in pair:
            raise SystemExit(f"Incomplete LoRA pair for {target}")
        base_key = f"encoder.{target}.weight"
        if base_key not in merged:
            raise SystemExit(f"LoRA target missing from base encoder: {base_key}")
        delta = pair["B"].float() @ pair["A"].float()
        merged[base_key] = merged[base_key].float() + LORA_SCALE * delta

    # The decoder's output projection is tied to the token embedding.
    if "token_embedding.weight" in merged:
        merged["output_projection.weight"] = merged["token_embedding.weight"]

    target_dtype = torch.bfloat16 if dtype == "bf16" else torch.float32
    final = {key: tensor.to(target_dtype).contiguous() for key, tensor in merged.items()}

    output.parent.mkdir(parents=True, exist_ok=True)
    save_file(final, str(output))
    size_gb = output.stat().st_size / 1e9
    print(f"[sheetsage2] wrote {output} ({len(final)} tensors, {size_gb:.2f} GB)")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models-root", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--dtype", choices=("bf16", "fp32"), default="bf16")
    parser.add_argument(
        "--keep-sources",
        action="store_true",
        help="keep the downloaded upstream files next to the output",
    )
    args = parser.parse_args()

    models_root = (args.models_root or _default_models_root()).expanduser()
    output = args.output or models_root / "audio_encoders" / OUTPUT_NAME
    source_dir = output.parent / ".sheetsage2_sources"
    source_dir.mkdir(parents=True, exist_ok=True)

    print(f"[sheetsage2] base:    {BASE_REPO}/{BASE_FILE}")
    print(f"[sheetsage2] adapter: {ADAPTER_REPO}/{ADAPTER_FILE}")
    base_path = _download(BASE_REPO, BASE_FILE, source_dir / "mert2")
    adapter_path = _download(ADAPTER_REPO, ADAPTER_FILE, source_dir / "sheetsage2")
    _merge(base_path, adapter_path, output, args.dtype)

    if not args.keep_sources:
        shutil.rmtree(source_dir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

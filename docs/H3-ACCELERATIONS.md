# H3 accelerations

MiniMax H3 is the video/image stack behind the `pika-flex`, `hyperflow-h3-flash`
and `minimax-h3-image` entries in [`MODELS.md`](MODELS.md). This page tracks the
ways to make it faster, what each one costs in quality, and which of them the
reference server ships. It is research notes, not a contract: the only promise
the server makes is that a registered workflow's inputs and outputs match
[`90-the-contract.md`](90-the-contract.md).

> Last reviewed: 2026-12-08. Speeds below are the vendors' published numbers,
> not measurements on this repo's hardware; see each source for the card and
> settings.

## The six layers of H3 acceleration

H3 is slow for three reasons: a 31B DiT denoised over many steps, a 32B
Qwen3-VL text encoder, and a condition sequence that grows with every
reference. The published accelerations attack each layer separately.

| Layer | What it does | Where it ships |
|---|---|---|
| Few-step adapters | Replace a 50-step base schedule with 2-8 distilled steps | Pika H3 Flex (6/4/8), HyperFlow H3 Flash (4/6/8), pi-H3 (2) |
| Weight quantisation | FP8 scaled, INT8 convrot, GGUF Q4_K_M | `pika-flex` (fp8), `pika-flex-ref2v-codecopsd` (int8), `hyperflow-h3-flash` (Q4_K_M) |
| Condition token pruning | Drop redundant reference tokens before the DiT | CodecOPSD (this branch) |
| Faster text encoder | BF16 VLM, FP8 VLM, VLM-side pruning | CodecOPSD encode node, `--text-encoder fp8` upstream |
| Faster VAE / attention | TAEH3 encode, Sol-H3-VAE decode, Sol-Attn, SageAttention2 | CodecOPSD Extra Acceleration |
| Decoder-free last step | Predict pixels from the transformer, skip the VAE decode | Qwen-Image 2.1 DWD (this branch) |
| Optimised image model | Pruna's INT8/4-bit compression of H3 image | P-Image-OSS (this branch) |
| Faster I/O | GPU-side video encode, pinned offload | CodecOPSD Save Video (fast), upstream `--offload` |

They compose. The upstream CodecOPSD "Extreme Acceleration" example stacks a
2-step adapter, INT8 weights, token pruning, TAEH3, Sol-Attn, SageAttention and
NVENC, and reports roughly **10-25 s end to end** for a 480p multi-reference
clip on an RTX 5080.

## CodecOPSD: on-policy codec distillation

**Paper:** *On-Policy Codec Distillation for Efficient All-in-One Video
Generation*, Wang, Blackburn-Matzen, Saha, Gadelha, Cheng (Adobe Research /
University of Virginia), [arXiv 2611.31184](https://arxiv.org/abs/2611.31184).
Code: <https://github.com/Kiteretsu77/CodecOPSD>. Project page:
<https://kiteretsu77.github.io/CodecOPSD_website/>.

### The idea

Sequence-wise generators such as H3 Ref2VA append every reference picture and
video to the input token sequence, so conditioning, not the noisy video, comes
to dominate the cost. Most of those condition tokens carry no new information
between one frame and the next. To find them, CodecOPSD runs **H.264/x264** over
each reference and drops the tokens the codec spends neither motion nor
residual on. Pruning is training-free, reads pixels only, and runs on the CPU
while the GPU encodes the same references with the VAE, so it adds no wall-clock
time.

Pruning alone degrades quality at high drop rates. The **OPSD** half fixes
that: a small LoRA (rank/alpha 128, ~2.6 GB) is distilled on the student's own
rollouts, while the teacher always sees every token. The LoRA acts only on the
reference rows of the attention and feed-forward layers, in the DiT and in the
VLM, so the generated video and audio tokens are untouched.

### Published results

On MiniMax-H3 Ref2VA, ~70 % of condition tokens are dropped on average at
roughly the dense model's quality, for ~1.9x faster denoising. The gain grows
with more conditions, higher resolution and more frames:

| Case | Conditions | Denoising | Tokens |
|---|---|---|---|
| Silver wolf, 768p, 243 frames | 2 pictures + 3 videos | 1013 s -> 121 s (8.4x) | 232k -> 24k (-90 %) |
| Banner text, 768p, 124 frames | 3 pictures + 3 videos | 662 s -> 74.7 s (8.9x) | 126k -> 11k (-91 %) |
| Greybox dolly zoom, 345 frames | 5 pictures + 1 video | 867.8 s -> 373.7 s (2.3x) | 109k -> 29k (-74 %) |
| H3-Image, 16 references | 16 pictures | 302.9 s -> 39.6 s (7.6x) | 98.6k -> 17.1k (-83 %) |

Consumer-GPU recipe (smaller card, 480p): a 5 s clip in about **31 s end to end
on an RTX 5090**. In ComfyUI on a 12 GB RTX 5070 Ti laptop, the shipped example
graph runs **5.6x** faster than the stock ComfyUI Ref2VA template with Extra
Acceleration (141 s vs 796 s), and 9.5x with Extreme.

### Recommended settings

The defaults are already the stable ones; nothing needs tuning.

| Condition | Mode | Setting |
|---|---|---|
| Pictures | threshold | `--picture-thresholds 4.0 1.5`; the VLM uses 0.25x the thresholds and keeps more of each picture |
| General RGB videos | priority drop | drop 70 % (`66 %` at 480p), 66-75 % works; lower for strong camera motion or busy scenes |
| Condition videos (depth, pose, edge, ...) | threshold | a shared setting, with lower thresholds for sparse marks (motion tracks, boxes) |

In the ComfyUI node these surface as `codec_pruning`
(`default` / `priority` / `threshold` / `off`), `drop_rate`, `vlm_drop`,
`picture_size`, `video_size` and `vlm_precision`. `default` is adaptive: 66 % of
each video at 480p, 70 % at 768p, more where the codec finds more redundancy.

## What this branch wires

The reference server now ships CodecOPSD as a **Pika H3 Flex variant**, not a
separate model, because it is an acceleration of the same base model and only
the reference encode changes.

- **Model:** `pika-flex`, three ref2v-only variants:
  - `codecopsd` (standard, the safe default),
  - `codecopsd-extra` (TAEH3 encode, Sol-H3-VAE decode, Sol-Attn, SageAttention,
    `lcm` sampler, fast GPU save),
  - `codecopsd-video` (priority pruning at 90 % for reference videos, draft).
- **Workflows:** `pika-flex-ref2v-codecopsd{,-extra,-video}.json`.
  All three swap in the INT8 convrot Ref2VA checkpoint and
  `LoovieH3ReferenceToVideoCodecOPSD` for the reference encode, with the
  CodecOPSD LoRA after the Pika adapter. Extra adds `BlockSparseAttention`
  (`sol-attn`), `sage_attention: true`, TAEH3 as the encode VAE, Sol-H3-VAE as
  the decode VAE and `FastSaveVideoCodecOPSD`. Video changes the encode preset to
  `priority` / 90 %.
- **Adapter:** `comfyui-loovie/src/comfyui_loovie/nodes/loovie_h3_reference_codecopsd.py`.
  It resolves the upstream node from ComfyUI's `NODE_CLASS_MAPPINGS` at call
  time, so a server without the pack still loads every other workflow, and this
  one fails with an install hint instead of an import error.
- **Weights:** `docker/models.manifest` adds the INT8 convrot Ref2VA checkpoint,
  the CodecOPSD LoRA, `taeh3.safetensors` (`vae_approx/`) and
  `minimax_h3_sol_vae_fp16.safetensors` (`vae/`) under `pika-flex`; the shared
  Qwen3-VL encoder and both VAEs are reused.

### Enable it

```sh
# 1. Install the node pack into ComfyUI (not into this repo's venv).
COMFYUI=/path/to/ComfyUI
git clone https://github.com/Kiteretsu77/CodecOPSD.git
cp -r CodecOPSD/comfyui "$COMFYUI/custom_nodes/ComfyUI-CodecOPSD"
cd "$COMFYUI/custom_nodes/ComfyUI-CodecOPSD" && python -m pip install -r requirements.txt
# restart ComfyUI; the log shows "[CodecOPSD] codec pruning ready"

# 2. Fetch the CodecOPSD/pika files (the rest of pika-flex is shared).
LOOVIE_KIND=videos LOOVIE_MODELS=pika-flex bash docker/download_models.sh
```

Then pick a **Pika H3 Flex -> CodecOPSD*** variant in reference-to-video mode.
If the node pack is missing the run fails with `CodecOPSD ref2v needs the
ComfyUI-CodecOPSD custom-node pack`, which is the intended behaviour.

- `codecopsd` is the **standard** build: H3 video VAE for encode and decode,
  6 steps.
- `codecopsd-extra` is the Extra Acceleration build: TAEH3 encode,
  Sol-H3-VAE decode, Sol-Attn, SageAttention, `lcm` sampler and the fast GPU
  save. Sol-Attn/SageAttention fall back to dense attention if their kernels are
  absent; install `sageattention` for the full gain.
- `codecopsd-video` uses priority pruning at 90 % for reference videos (the
  website's headline setting), for drafting.

### Requirements and caveats

- **ComfyUI:** the standard build runs on v0.37.0+; Extra Acceleration needs
  v0.44.0+, Extreme (pi-H3 via ComfyUI-piFlow) v0.45.0+. This repo's pin is
  `v0.46.4`.
- **GPU:** NVIDIA RTX 30/40/50 and RTX PRO, 12 GB or more. CodecOPSD lowers
  activation memory as well as time, so the same card can often take one more
  reference.
- **CPU:** 32 GB. Codec pruning uses x264 threads; `imageio-ffmpeg` is pinned by
  the pack.
- **Conflicts:** other packs that patch the same H3 blocks or attention may
  clash.
- **Reference sizing differs from the stock node:** pictures keep a short edge
  of 1024-2048 and videos follow the output size. That is what the LoRA was
  trained on. `Official setting` restores ComfyUI's behaviour if you are
  comparing.

## Pruna: H3 image and Qwen-Image 2.1 DWD

Two more accelerations are wired for the **image** side.

### P-Image-OSS (Pruna's H3 image)

[`PrunaAI/P-Image-OSS-Comfy`](https://huggingface.co/PrunaAI/P-Image-OSS-Comfy)
is an optimized MiniMax-H3 image model: 8-step text-to-image and editing with up
to 8 pictures, no CFG, and native ComfyUI nodes (`PH3ImageConditioning`,
`MiniMaxH3SigmaShift`). Every component has bf16, INT8 and 4-bit forms; the
reference server ships the INT8 set (21.2 + 5.1 + 3.1 GB) as the `p-image-oss`
model, because it peaks at ~31 GB of VRAM at 8 MP instead of 143 GB of H3
weights.

- Shipped graphs: `p-image-oss_t2i_int8.json`, `p-image-oss_i2i_int8.json`.
- 8-step sigma grid `1.0, 0.984753, ..., 0.528718, 0.0`, `euler`, `cfg 1`.
- Optional prompt upsampler (Qwen3.5-9B, 6.7-19.3 GB) is **not** wired; it
  improves short prompts a lot. Add it before relying on one-line requests.
- Licence: MiniMax H3 Community License, including the territory limits and the
  required **"Powered by MiniMax H3"** attribution.

### Qwen-Image 2.1 DWD (Pruna)

[`PrunaAI/P-Q-Image-2.1-DWD-Comfy`](https://huggingface.co/PrunaAI/P-Q-Image-2.1-DWD-Comfy)
implements *Decoding Without a Decoder*: steps 1-7 are the stock Qwen-Image 2.1
Turbo model, and step 8 runs a 1.95 GB head that writes pixels straight out of
the transformer, with no VAE decode. The reference benchmark reports only
~1.1x end-to-end speed (the VAE decode was already cheap) but a large
**activation-memory** cut: 7.06 GB -> 0.69 GB at 1024² and 28.2 GB -> 2.7 GB at
2048².

- Shipped as the `dwd` variant of `qwen-image-2.1`
  (`qwen-image-2-1-{t2i,i2i}-dwd`), on the same Turbo checkpoint the turbo
  variant already uses, plus the DWD head.
- 8-step Turbo sigmas split at step 7, `euler`, `cfg 1`. Keep the schedule: the
  head is trained on the last sigma.
- Needs the `pruna_dwd` custom node and **ComfyUI 0.46+** (the repo pin is
  `v0.46.4`).
- Licence: the **head** is Qwen Research License (non-commercial); the base
  checkpoint stays Apache-2.0, and the node/workflows are Apache-2.0.

## Licensing

Two separate licences apply, and both matter for a hosted product.

- **CodecOPSD code** is free for research, including at companies, but
  **commercial use needs a licence from the authors**. Read
  [`LICENSE`](https://github.com/Kiteretsu77/CodecOPSD/blob/main/LICENSE) and
  contact them before shipping it in a paid service.
- **The LoRA weights** are a derivative of MiniMax H3, distributed under the
  **MiniMax H3 Community License**: the same territorial limits (not
  EU/UK/South Korea/US without authorization) and commercial conditions as the
  base model. The INT8 checkpoint is likewise H3.

## Other H3 accelerations worth watching

- **Few-step adapters:** Pika H3 Flex (official 6-step, 4-step turbo, 8-step
  HD) and HyperFlow H3 Flash (4/6/8) are the shipped recipes; Lakonik's
  **pi-H3** 2-step adapter is what CodecOPSD Extreme uses.
- **Quantisation:** Comfy-Org's FP8 scaled and INT8 convrot H3 checkpoints;
  Video Rebirth's Q4_K_M GGUF Flash. Lower precision trades a little fidelity
  for a much smaller resident model.
- **Attention:** **Sol-Attn** (ComfyUI sparse attention) and **SageAttention2**
  are the two the CodecOPSD authors measured; both are per-GPU wins with no
  retraining.
- **VAE:** **TAEH3** for reference encode and **Sol-H3-VAE** for decode are
  roughly 6-9x and 3x faster than the stock H3 VAEs respectively.
- **Text encoder:** BF16 instead of FP32 is ~4-5x on the VLM with no visible
  change; FP8 is what the upstream demos ship.

## Sources

- CodecOPSD project page: <https://kiteretsu77.github.io/CodecOPSD_website/>
- CodecOPSD repository and ComfyUI README:
  <https://github.com/Kiteretsu77/CodecOPSD>
- CodecOPSD ComfyUI nodes (`CodecOPSDRef2VAEncode`, `CodecOPSDLoRA`):
  `comfyui/nodes.py` in that repository.
- LoRA weights: <https://huggingface.co/HikariDawn/CodecOPSD-H3-Ref2VA>
- Pika H3 Flex: <https://huggingface.co/Pika-Labs/Pika-H3-Flex>
- HyperFlow H3 Flash: <https://huggingface.co/VideoRebirthAI/hyperflow-h3-flash>
- pi-H3: <https://huggingface.co/Lakonik/pi-H3>

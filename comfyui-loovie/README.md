# comfyui-loovie

Reference ComfyUI implementation of the Loovie BYO server contract.

This package is a ComfyUI custom-node extension that registers the BYO HTTP
routes (`/loovie/health`, `/loovie/capabilities`, `/images/*`, `/videos/*`,
`/music/*`, `/sfx/*`, `/speech/*`, the optional `/stories/*` extension and
`/loovie/upload`) on ComfyUI's built-in aiohttp server. The Loovie mobile app
talks to these routes directly; the contract is defined by
[`openapi/loovie-server.openapi.yaml`](../openapi/loovie-server.openapi.yaml).

You do not have to use this implementation. Any server that implements the
OpenAPI contract is valid. This one is provided as a working starting point.

## What's in the box

| Endpoint | Auth | Notes |
| --- | --- | --- |
| `GET  /loovie/health` | public | Liveness + readiness phase. |
| `GET  /loovie/capabilities` | public | Manifest derived from installed workflows. |
| `POST /images/create` | bearer | An image model (Qwen-Image 2.1 by default). Returns a `taskId`. |
| `GET  /images/status` | bearer | Polls a task by id. |
| `POST /videos/create` | bearer | Single-shot video (LTX 2.5 / Pika H3 Flex / etc.). Returns a `taskId`. |
| `GET  /videos/status` | bearer | Polls a task by id. |
| `POST /music/create` | bearer | Text-to-music (YuE2 / ACE Music v1 Flash). |
| `GET  /music/status` | bearer | Polls a task by id. |
| `POST /sfx/create` | bearer | Text-to-sound-effect (Stable Audio 3 / MOSS SoundEffect v2). |
| `GET  /sfx/status` | bearer | Polls a task by id. |
| `POST /speech/create` | bearer | Text-to-speech (VoxCPM2 design/clone). |
| `GET  /speech/status` | bearer | Polls a task by id. |
| `POST /stories/create` | bearer | Optional H3 Motion Context Story extension. Advertised only when `h3_story.enabled` is true. |
| `GET  /stories/status` | bearer | Polls a story task by id; `resultJson` carries the movie and clip URLs. |
| `POST /loovie/upload` | bearer | Operator helper for staging reference files. |

Workflows shipped (one JSON per file under `workflows/`):

| Family | Workflow | Modes |
| --- | --- | --- |
| Image | `qwen-image-2.1` | t2i, i2i (up to 10 reference images) |
| Image | `ideogram-4.6-dev` | t2i, i2i (up to 4 reference images, bbox captions) |
| Image | `qwen-image-2-1-{t2i,i2i}-dwd` | Qwen-Image 2.1 Turbo with the Pruna DWD head (needs `pruna_dwd`) |
| Image | `p-image-oss-{t2i,i2i}-int8` | Pruna's optimized H3 image, 8-step |
| Video | `ltx25-t2v-{fast,pro}` | text-to-video |
| Video | `ltx25-i2v-{fast,pro}` | image-to-video |
| Video | `ltx25-fl2v-{fast,pro}` | first+last frame to video |
| Video | `ltx25-ref2v-fast` | ingredient references to video |
| Video | `ltx25-edit-fast` | full-clip video edit/restyle |
| Video | `ltx25-retake-fast` | regenerate a time window of a source clip |
| Video | `ltx25-extend-fast` | continue a source clip at the start or end |
| Video | `ltx25-motion-fast` | follow a reference clip from a start frame |
| Video | `ltx25-upscale-fast` | 2× latent upscale plus a short refine pass |
| Video | `hyperflow-h3-flash-{t2v,i2v,fl2v,ref2v}-{fast,flash,hq}` | HyperFlow H3 Flash (needs ComfyUI-GGUF) |
| Video | `singularity-v3-{t2v,ref2v}-turbo-fusion` | Singularity V3 × 10ErosMax H3 merge with baked TurboFusion 8-step |
| Video | `pika-flex-ref2v-codecopsd{,-extra,-video}` | Pika H3 Flex reference-to-video with CodecOPSD token pruning (needs ComfyUI-CodecOPSD) |
| Video | `pika-flex-extend-{official,turbo,hd}`, `pika-flex-extend-ref2v-{official,turbo,hd}` | Pika H3 Flex extend with audio context, optionally with image references |
| Video | `longcat-avatar-1-6-distilled` | LongCat Video Avatar 1.6 audio-driven talking video (needs ComfyUI-LongCat-Avatar) |

The capabilities manifest is built dynamically from the workflows you
register in `config.yaml`. Remove an entry to hide that capability from the
app; add a new one to extend the surface.

### H3 Motion Context Story (optional extension)

`h3_story` in `config.yaml` enables a long-form extension: a local vision LLM
plans a story and writes each clip, the external
[`ComfyUI-H3-Motion-Context`](https://github.com/NikoDemon80/ComfyUI-H3-Motion-Context)
custom node renders a chain of MiniMax-H3 clips in Story mode, and the adapter
joins them into one movie with `ffmpeg`. When enabled, `/loovie/capabilities`
adds `models.stories` (id `h3-motion-story`) and the `/stories/*` routes are
active. It is **not required** by the single-shot BYO contract; disable it if
the custom node or LLM server is absent.

- Defaults in the shipped `config.yaml`: `enabled: true`,
  `low_res_refine: false`, Pika H3 Flex official 6-step adapter as the default
  variant, Turbo 4-step as the draft variant, and `llm_mode: managed` running
  official Qwen4-35B-A3B GGUF via `llama.cpp` when a story task starts.
- Requires ComfyUI 0.48.0+, the external custom node (GPL-3.0, not vendored
  here), the Pika/MiniMax weights already used by the Pika workflows, a local
  OpenAI-compatible vision LLM (official Qwen4-35B-A3B recommended), and
  `ffmpeg` on `PATH`.
- Full setup — including downloading the official Qwen4-35B-A3B GGUF + mmproj,
  the llama.cpp Docker image or native `llama-server` command, verification,
  external-LLM mode, request/response shape, performance notes and licensing:
  [`docs/H3-STORY.md`](../docs/H3-STORY.md).

`/mcp` is mounted on the same port when `loovie-byo-mcp` is installed; it
derives its tools from `/loovie/capabilities`, including `generate_story` when
`models.stories` is advertised. See [`docs/95-mcp.md`](../docs/95-mcp.md).

## Install

```bash
# 1. From your ComfyUI checkout (clone the repo beside custom_nodes/, not inside it)
cd /path/to/ComfyUI
git clone https://github.com/looviehq/loovie-community.git
ln -s ../loovie-community/comfyui-loovie custom_nodes/loovie

# 2. Install Python deps (into ComfyUI's venv)
pip install -r loovie-community/comfyui-loovie/requirements.txt

# 3. Configure the bearer token
export LOOVIE_API_TOKEN="$(openssl rand -hex 32)"

# 4. Download the weights the enabled workflows use
LOOVIE_KIND=all bash loovie-community/docker/download_models.sh
python loovie-community/comfyui-loovie/scripts/check_models.py --models-root ./models

# 5. Start ComfyUI as usual
python main.py --listen 0.0.0.0 --port 8188
```

Or, from a checkout of this repo, run `scripts/install.sh` to symlink the
package into `ComfyUI/custom_nodes/loovie` and (optionally) seed the model
weights the shipped workflows require.

## Security

- Set `LOOVIE_API_TOKEN` to a long random string. If the token is unset,
  the server refuses remote requests (`401 Unauthorized`) and only serves
  loopback callers. `/loovie/health` and `/loovie/capabilities` are
  intentionally public so the app can probe before authenticating. With
  `make start`, put `LOOVIE_API_TOKEN` in `.byo-server.env`; the Makefile
  exports it to the server process.
- **Reverse proxies and tunnels:** auth intentionally skips local callers, but
  a request carrying `Forwarded`, `X-Forwarded-For`, `X-Real-IP`, or
  `CF-Connecting-IP` is treated as remote even when the peer is loopback, so
  these proxies must present the bearer token. A plain TCP forward such as
  `ssh -L` adds no forwarding header and still counts as local. The token
  covers the Loovie routes and `/mcp` only; ComfyUI's own UI/API (including
  `/view`) has no token of its own.
- Run ComfyUI behind your own tunnel (Cloudflare Tunnel, Tailscale, RunPod
  proxy, etc.). The app and the server share a bearer token chosen by you.
  The Loovie app on the user's device stores the URL and token so it can
  call your server; **they are never sent to Loovie's backend servers and
  are not accessible to Loovie staff.**
- Reference images are downloaded over HTTPS. Private/loopback IPs and
  non-HTTP(S) schemes are refused; downloaded payloads are sniffed for
  PNG/JPEG/WebP magic bytes before being handed to the graph.

## Models

The reference workflows expect the following weights to be present in
`ComfyUI/models/`. Install them once; the workflows reference them by
filename. The exact weights are listed in [`docs/MODELS.md`](../docs/MODELS.md).
Run [`docker/download_models.sh`](../docker/download_models.sh) before starting
the server; a missing file makes that model fail with
`BYO_MODEL_FILES_MISSING`. `scripts/check_models.py` (and `make start`) print
the exact files that are still missing.

| Workflow | Required model files |
| --- | --- |
| `ideogram-4.6-dev` | Ideogram 4.6 INT8 UNet, Qwen3-VL-8B INT8 text encoder, FLUX.2 VAE |
| `ltx23-*-fast` | LTX 2.3 distilled checkpoint, Gemma-3-12B text encoder |
| `ltx23-*-pro` | LTX 2.3 checkpoint + spatial upscaler, Gemma-3-12B text encoder |
| `minimax-h3-image-*` | MiniMax H3 Image INT8 DiT + image VAE, Qwen3-VL-32B H3 text encoder |
| `p-image-oss-*-int8` | P-Image-OSS INT8 DiT + text encoder + VAE |
| `qwen-image-2-1-*-dwd` | Qwen-Image 2.1 Turbo + Qwen3-VL-8B + Qwen VAE (editing), plus the DWD head in `models/dwd/` |
| `singularity-v3-*-turbo-fusion` | Singularity V3 × 10ErosMax INT8 TurboFusion merge, Qwen3-VL-32B H3 text encoder, video + audio VAE |
| `pika-flex-ref2v-codecopsd*` | INT8 convrot Ref2VA + CodecOPSD LoRA; Extra also TAEH3 (`vae_approx/`) and Sol-H3-VAE (`vae/`) |
| `longcat-avatar-1-6-distilled` | LongCat Avatar INT8 transformer + DMD/OPSD LoRAs + Whisper encoder, UMT5 and Wan 2.1 VAE |
| `ace-music-flash-cover-audio` | ACE Music v1 Flash checkpoint + SheetSage2 encoder (`audio_encoders/sheetsage2_bf16.safetensors`) |
| `ltx25-{t2v,i2v,fl2v}-fast` | LTX 2.5 distilled transformer, Gemma-4-12B text encoder, video + audio VAE |
| `ltx25-{edit,retake,extend,motion}-fast` | the same LTX 2.5 base weights; source clips are downloaded at request time |
| `ltx25-ref2v-fast` | the LTX 2.5 base weights plus the Ingredients IC-LoRA (`ltx-2.3-22b-ic-lora-ingredients-0.9.safetensors`, gated) |

`hyperflow-h3-flash-*` additionally needs the
[`ComfyUI-GGUF`](https://github.com/city96/ComfyUI-GGUF) and
[`ComfyUI-HyperFlow-Flash`](https://github.com/Video-Rebirth/ComfyUI-HyperFlow-Flash)
custom-node packs in `custom_nodes/`. The Docker image installs both at pinned
refs; bare-metal installs must clone them next to `loovie`.

`minimax-h3-image-*` runs entirely on core ComfyUI nodes, but needs **ComfyUI
0.45.0** or newer for `MiniMaxH3ImageConditioning`; the Docker image and the
quickstart pin the commit `35415aed` (just after `v0.48.2`) because the ACE
Music Flash nodes are newer than the last tag (Pruna's DWD nodes need 0.46).

`pika-flex-ref2v-codecopsd*` additionally needs the
[`ComfyUI-CodecOPSD`](https://github.com/Kiteretsu77/CodecOPSD) pack in
`custom_nodes/` (copy `CodecOPSD/comfyui` there and install its
`requirements.txt`). It is a reference-to-video accelerant for Pika H3 Flex:
codec pruning drops redundant condition tokens and a small LoRA keeps quality.
The `-extra` variant adds TAEH3 + Sol-H3-VAE + Sol-Attn + SageAttention (install
`sageattention` for the last; it falls back to dense attention without it), and
`-video` uses priority pruning at 90 %. See
[`docs/H3-ACCELERATIONS.md`](../docs/H3-ACCELERATIONS.md) for the method,
numbers and licensing.

`qwen-image-2-1-*-dwd` additionally needs the
[`pruna_dwd`](https://huggingface.co/PrunaAI/P-Q-Image-2.1-DWD-Comfy) node
pack in `custom_nodes/` and the DWD head in `models/dwd/`. It requires
**ComfyUI 0.46.0** or newer. It keeps the 8-step Turbo schedule and skips the
VAE decode; the head is under the Qwen Research License (non-commercial).

`p-image-oss-*-int8` runs on core ComfyUI nodes (0.45.0+). P-Image-OSS is
Pruna's optimized MiniMax H3 image model and keeps the H3 community licence,
including the "Powered by MiniMax H3" attribution.

`longcat-avatar-1-6-distilled` additionally needs the
[`ComfyUI-LongCat-Avatar`](https://github.com/PedroMarinhoDev/ComfyUI-LongCat-Avatar)
pack in `custom_nodes/` (no extra packages). It takes one start picture and one
speech clip (`ref2v`), and writes a lip-synced video as long as the speech.

## Extending

- Add a workflow: export from ComfyUI as API-format JSON, drop it under
  `workflows/`, register it in `config.yaml`.
- Add a node: subclass under `src/comfyui_loovie/nodes/`, register it in
  `src/comfyui_loovie/nodes/__init__.py`.
- Optional long-form stories are built on the external H3 Motion Context
  custom node; see [`docs/H3-STORY.md`](../docs/H3-STORY.md).
- LLM-based prompt routing and vision routing for the single-shot paths, and
  SAM-3 cutout tooling, are planned for a follow-up release.

## Contributing

See [`CONTRIBUTING.md`](../CONTRIBUTING.md) in the repository root.

Licensed under Apache-2.0. See [`LICENSE`](LICENSE).

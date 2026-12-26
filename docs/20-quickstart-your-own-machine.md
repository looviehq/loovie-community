# Run a Loovie-compatible server on your own machine

This guide walks through the **ComfyUI reference implementation** ([`comfyui-loovie/`](../comfyui-loovie/)). ComfyUI is one ready-to-run option. If you would rather implement the [contract](90-the-contract.md) in a different stack (Diffusers, SD-Next, your own server), skip to [`90-the-contract.md`](90-the-contract.md) and stand up your own endpoints; the Loovie app does not care what is behind the URL as long as the responses match.

## Prerequisites

- **GPU.** NVIDIA, 24 GB VRAM or more (see [GPU compatibility in `30-runpod.md`](30-runpod.md#gpu-compatibility-tested-at-launch); image works on 4090/5090, video tested only on 5090).
- **Disk.** Plan on **at least 410 GB free** for the full reference model set (`LOOVIE_KIND=all` is roughly 378 GB), plus headroom for intermediate decoded outputs, swap files, and ComfyUI's own cache. `LOOVIE_KIND=images` is roughly 124 GB, `LOOVIE_KIND=videos` roughly 244 GB, and `LOOVIE_KIND=music` roughly 11 GB. See [`MODELS.md`](MODELS.md) for the per-model breakdown.
- **Python.** 3.10, 3.11, or 3.12.
- **git.**
- **A HuggingFace account and read token**: [`25-huggingface-and-gated-models.md`](25-huggingface-and-gated-models.md). You will need to accept a gated licence for at least one model. Do this first; the download will fail loudly if you skip it.

## Steps

### 1. Install ComfyUI

We pin to the same upstream ref the Docker image uses (currently the commit `35415aed`, just after `v0.48.2`; ACE Music v1 Flash needs its ACE Music Flash nodes, and MiniMax H3 Image and Pruna's Qwen DWD variant still need 0.45/0.46 features). Move back to a tag once one includes the ACE Music Flash nodes.

```sh
git clone https://github.com/comfyanonymous/ComfyUI.git
cd ComfyUI && git checkout 35415aed11de69d5aee991790e29648e3dabfacd

python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install --extra-index-url https://download.pytorch.org/whl/cu124 torch torchvision torchaudio
pip install -r requirements.txt
```

Sanity-check that the shipped graphs match this ComfyUI build (start the server
first; it prints the port):

```sh
python comfyui-loovie/scripts/validate_workflows.py http://127.0.0.1:8188
```

### 2. Install the Loovie reference custom-node pack

**Do not clone the whole repo into `custom_nodes/`.** ComfyUI tries to import every folder there as a custom node. The git repo root is docs, Docker, OpenAPI, etc. Only [`comfyui-loovie/`](../comfyui-loovie/) is the node pack.

Git cannot clone a single subfolder to a flat directory with normal `git pull` updates. Sparse checkout still leaves a `comfyui-loovie/` prefix inside the clone. Use one of these instead:

#### Option A (recommended): clone beside ComfyUI, run the installer

The repo lives at `ComfyUI/loovie-community/`. Only `custom_nodes/loovie` is the node (symlink or copy, your choice).

```sh
# Still in the ComfyUI directory from step 1
git clone https://github.com/looviehq/loovie-community.git
COMFY_DIR=. ./loovie-community/comfyui-loovie/scripts/install.sh
pip install -r loovie-community/comfyui-loovie/requirements.txt
```

Symlink is the default (easy `git pull` in the repo). No symlinks? Pass `--copy`:

```sh
COMFY_DIR=. ./loovie-community/comfyui-loovie/scripts/install.sh --copy
```

Re-run `install.sh --copy` after pulling big pack updates if you use copy mode.

#### Option B: manual symlink (same layout, no installer script)

```sh
git clone https://github.com/looviehq/loovie-community.git
ln -s ../loovie-community/comfyui-loovie custom_nodes/loovie
pip install -r loovie-community/comfyui-loovie/requirements.txt
```

You also need the ComfyUI-LTXVideo node pack for LTX-2.3 single-shot video:

```sh
cd custom_nodes
git clone https://github.com/Lightricks/ComfyUI-LTXVideo.git
cd ComfyUI-LTXVideo
git checkout 229437c6b65796d6a7a63ae34be2bd5ba31fa543
pip install -r requirements.txt
cd ..
```

HyperFlow H3 Flash additionally needs ComfyUI-GGUF and the HyperFlow nodes. Use
the same pins as the Docker image:

```sh
# Still in ComfyUI/custom_nodes
git clone https://github.com/city96/ComfyUI-GGUF.git
git -C ComfyUI-GGUF checkout 6ea2651e7df66d7585f6ffee804b20e92fb38b8a
pip install -r ComfyUI-GGUF/requirements.txt

git clone https://github.com/Video-Rebirth/ComfyUI-HyperFlow-Flash.git
git -C ComfyUI-HyperFlow-Flash checkout 20a22ab2b075f3c948eb5dba62637ff89fc0f363
pip install -r ComfyUI-HyperFlow-Flash/requirements.txt
```

The acceleration variants need three more packs (same pins as the Docker image):

```sh
# Still in ComfyUI/custom_nodes
# CodecOPSD: the Pika H3 Flex codecopsd, -extra and -video ref2v variants.
git clone https://github.com/Kiteretsu77/CodecOPSD.git /tmp/CodecOPSD
git -C /tmp/CodecOPSD checkout bae7954c77f23c68a7d07f569b9525136d8341bb
cp -r /tmp/CodecOPSD/comfyui ComfyUI-CodecOPSD
pip install -r ComfyUI-CodecOPSD/requirements.txt
rm -rf /tmp/CodecOPSD

# Pruna's DWD nodes: the Qwen-Image 2.1 `dwd` variant. No extra packages.
git clone https://huggingface.co/PrunaAI/P-Q-Image-2.1-DWD-Comfy /tmp/pruna-dwd
git -C /tmp/pruna-dwd checkout 7803e78f9e3ece36d10605d569aea937be193905
cp -r /tmp/pruna-dwd/pruna_dwd ./pruna_dwd
rm -rf /tmp/pruna-dwd

# LongCat Video Avatar 1.6 (audio-driven talking video). No extra packages.
git clone https://github.com/PedroMarinhoDev/ComfyUI-LongCat-Avatar.git
git -C ComfyUI-LongCat-Avatar checkout 31fbd2209aeaa4c81534a23266f635832336d211
```

### 3. Download the models

Run the downloader from the **ComfyUI directory** (same place as steps 1–2). It reads [`docker/models.manifest`](../docker/models.manifest) and downloads the weights for the reference workflows you enable: Qwen-Image 2.1 (Turbo + DWD head), Ideogram 4.6 Dev, FLUX 3 Klein, MiniMax H3 Image, P-Image-OSS, LTX 2.3 / 2.5, Pika H3 Flex / HD / CodecOPSD (standard, extra, video), HyperFlow H3 Flash, LongCat Video Avatar 1.6, YuE2 and Stable Audio 3.

**This step is not optional.** A server can start with no models, but the first generation for a missing model fails with `BYO_MODEL_FILES_MISSING`. The start-up check and [`comfyui-loovie/scripts/check_models.py`](../comfyui-loovie/scripts/check_models.py) name the exact files to download.

#### Environment variables

| Variable | Required | Default when unset | Override example |
|---|---|---|---|
| `HF_TOKEN` | **yes** for gated models | none (script warns and downloads may fail) | `export HF_TOKEN=hf_...` |
| `LOOVIE_MODELS_ROOT` | no | **Auto-detected** (see order below) | `export LOOVIE_MODELS_ROOT="$PWD/../models"` |
| `LOOVIE_KIND` | no | `images` | `export LOOVIE_KIND=all` |
| `LOOVIE_MODELS_MANIFEST` | no | `docker/models.manifest` next to the script | rarely needed |
| `HUGGING_FACE_HUB_TOKEN` | no | same as `HF_TOKEN` if `HF_TOKEN` unset | alias for `HF_TOKEN` |

**`LOOVIE_MODELS_ROOT` auto-detection order** (first match wins):

1. **`LOOVIE_MODELS_ROOT`** if you set it explicitly (always wins).
2. **`ComfyUI/models`** when the script can find a ComfyUI tree relative to itself (typical bare-metal path: repo at `ComfyUI/loovie-community/`).
3. **`/runpod-volume/models`** when `/runpod-volume` exists (RunPod pod or container with a mounted network volume).
4. **`/workspace/models`** when `/workspace` exists (some RunPod images).
5. Fallback **`/runpod-volume/models`** with a log hint to set `LOOVIE_MODELS_ROOT`.

On a **bare-metal ComfyUI install**, even inside a Docker dev container that also has `/runpod-volume`, the script now prefers **`ComfyUI/models`** unless you override. If you intentionally want the RunPod volume, set `LOOVIE_MODELS_ROOT=/runpod-volume/models`.

The script prints the resolved path and source at startup, for example:

```text
[loovie-download-models] Models root: /ComfyUI/models
[loovie-download-models]   source: auto-detected ComfyUI at /ComfyUI
```

#### Which models to download

`LOOVIE_KIND` selects which rows from the manifest to pull:

- `images`: Qwen-Image 2.1 (Turbo + DWD), Ideogram 4.6 Dev, P-Image-OSS, FLUX 3 Klein, MiniMax H3 Image and their encoders/VAEs (~119 GB).
- `videos`: LTX 2.3, LTX 2.5, Pika H3 Flex / HD / CodecOPSD (standard, extra, video), HyperFlow H3 Flash and LongCat Avatar 1.6, including the shared H3 encoders/VAEs (~244 GB).
- `music`: YuE2, ACE Music v1 Flash, Stable Audio 3, the shared text encoder and the SheetSage2 cover encoder (~13 GB total). This also covers sound effects and the `audio_url` song-cover stage (SheetSage2 is CC BY-NC 4.0, ~1.4 GB). The manifest fetches SheetSage2 from `Comfy-Org/YuE2`; to build it from the upstream `m-a-p` weights instead, run `python comfyui-loovie/scripts/build_sheetsage2.py --models-root <ComfyUI>/models`.
- `all`: every row (~378 GB).

Pick the smallest set you need. Add `LOOVIE_MODELS=` to limit a run to individual model ids, for example `LOOVIE_MODELS=hyperflow-h3-flash`. The downloader skips files that are already present, so it is safe to re-run after enabling another model.

`/loovie/capabilities` reflects the models **enabled in `config.yaml`**, not what happens to be on disk. A model you advertise but have not downloaded still shows in the app and only fails at request time with `BYO_MODEL_FILES_MISSING`, so keep the two in sync.

#### Choose the models you support

Two places in `comfyui-loovie/config.yaml` decide the surface:

- **`models.enabled`** lists the model ids per modality. Remove an id and that model disappears from `/loovie/capabilities`; the app never offers it. `models.defaults` must point at an enabled model.
- **`workflows:`** decides modes and variants. Every registered workflow is exposed; remove one entry (for example `pika-flex-ref2v-codecopsd-video`) to hide that variant while keeping the rest of the model.

```yaml
models:
  enabled:
    image: [qwen-image-2.1, ideogram-4.6-dev]
    video: [ltx-2.5, longcat-avatar-1.6]
    music: [yue2]
  defaults:
    image: qwen-image-2.1
    video: ltx-2.5
    music: yue2
```

Then fetch only those ids with `LOOVIE_MODELS=` (above), and install only the custom-node packs their workflows need (step 2). `python loovie-community/comfyui-loovie/scripts/models.py recommend --vram <GB>` prints what fits your card, including the new CodecOPSD/Pruna/LongCat variants.

#### Command

From the **ComfyUI directory**:

```sh
export HF_TOKEN=hf_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
export LOOVIE_KIND=all                       # or images / videos / music

# Optional: force a specific models directory (overrides auto-detection)
# export LOOVIE_MODELS_ROOT="$PWD/models"

bash loovie-community/docker/download_models.sh

# Name any file an enabled workflow still needs (also runs on make start):
python loovie-community/comfyui-loovie/scripts/check_models.py --models-root "$PWD/models"
```

If the check reports a missing file, copy the `LOOVIE_MODELS=...` command it prints, re-run the downloader, then start the server.

Accept gated licences first: [`25-huggingface-and-gated-models.md`](25-huggingface-and-gated-models.md).

If downloads fail with `Repository not found` on repos like `Comfy-Org/flux2`, your checkout is on an **old manifest**. `git pull` in `loovie-community` (or re-clone) so `docker/models.manifest` lists the current HuggingFace repos.

If you see `401 Unauthorized`, you have not accepted a gated licence yet. Open the repo URL from the error while logged in, click *Agree and access repository*, and re-run.

### 4. Generate a strong bearer token

```sh
TOKEN=$(bash loovie-community/scripts/new-token.sh)
echo "$TOKEN"   # copy this; you'll paste it into the Loovie app
export LOOVIE_API_TOKEN="$TOKEN"
```

Keep the token private. Treat it like a password.

### 5. Start ComfyUI

From the ComfyUI directory:

```sh
python main.py --listen 0.0.0.0 --port 8188
```

`--listen 0.0.0.0` makes it reachable from your phone on the same network. **The server is configured to fail closed when `LOOVIE_API_TOKEN` is unset and the bind host is non-loopback**, so this is safe, but make sure the token is exported in the same shell.

If you used the layout from step 2 (the `loovie-community` clone lives inside ComfyUI), you can also let the repo run ComfyUI for you. From the repo root:

```sh
cd loovie-community
cp .byo-server.env.example .byo-server.env   # first time only; see "Managing the server"
make start
```

`make start` launches the same `python main.py` command in the background, logs to `/tmp/loovie-comfy-<port>.log`, and waits until `/loovie/health` is ready. Before launching it checks the enabled workflows for missing model files and prints the downloader command if anything is absent. See [Managing the server](#managing-the-server) for the full set of targets and configuration.

### 6. Verify it works

In another terminal:

```sh
curl -s http://localhost:8188/loovie/health | jq .
curl -s http://localhost:8188/loovie/capabilities | jq .
```

You should see the health endpoint return `{"code": 200, "data": {"status": "ok", "phase": "ready", ...}}` and the capabilities endpoint return an `images` and/or `ss_videos` section.

### 7. Connect from your phone

You have two reasonable options:

- **Same Wi-Fi**: find the machine's LAN IP (`ifconfig` on macOS/Linux, `ipconfig` on Windows) and use `http://192.168.x.y:8188` in the Loovie app. The app will ask you to tick a checkbox accepting that *plain HTTP is OK only on networks you trust*. Use this on your own home Wi-Fi only.
- **From anywhere (cellular, café, hotel)**: set up [Cloudflare Tunnel](40-cloudflare-tunnel.md). You get HTTPS automatically.

Then follow [`60-configure-the-app.md`](60-configure-the-app.md) to paste URL and token into the Loovie app.

## Managing the server

ComfyUI imports `comfyui-loovie` once at startup, so **new or edited plugin code only takes effect after a restart**. The repo ships Make targets that wrap start/stop/status around the same ComfyUI checkout, optionally detached from your terminal. Run them from the `loovie-community` repo root:

| Command | What it does |
|---|---|
| `make start` | Starts ComfyUI in the background and waits for `/loovie/health`. Does nothing if something is already listening on the port. |
| `make stop` | Sends `SIGTERM`, waits for the process to exit, then falls back to `SIGKILL`. |
| `make restart` | `stop` then `start`. This is the command to run after `git pull` or editing `comfyui-loovie/`. |
| `make status` | Prints the listening PID and the `/loovie/health` response. |
| `make logs` | Follows the server log (`tail -f`). |

### Configuration

The targets read `.byo-server.env` at the repo root if it exists. Copy the example once and edit it:

```sh
cp .byo-server.env.example .byo-server.env
```

| Variable | Default | Purpose |
|---|---|---|
| `COMFY_DIR` | Auto-detected: the repo's parent if it contains `main.py` (the layout from step 2), then `../ComfyUI` beside the repo. | ComfyUI checkout to run. |
| `COMFY_PYTHON` | `$COMFY_DIR/.venv/bin/python`, then `python3`. | Interpreter with ComfyUI's dependencies installed. |
| `HOST` | `0.0.0.0` | Bind address passed to `--listen`. |
| `PORT` | `8188` | Port passed to `--port`; also used to find the running process. |
| `LOG` | `/tmp/loovie-comfy-$PORT.log` | Append-only server output. |
| `START_TIMEOUT` | `90` | Seconds `make start` waits for `/loovie/health` before failing. |
| `LOOVIE_API_TOKEN` | unset | Bearer token for remote BYO and MCP callers. Required when `HOST=0.0.0.0` or the server is behind a tunnel; `make start` exports it to ComfyUI. |
| `LOOVIE_PUBLIC_URL` | unset | Base URL used in result links when the caller's connected address is not one result files open from (for example a remote MCP client). |

Every value can also be overridden for a single run, which is handy if you keep ComfyUI elsewhere or run more than one server:

```sh
make restart COMFY_DIR=/models/ComfyUI COMFY_PYTHON=/models/.comfy-venv/bin/python PORT=8199
```

The same actions are available without Make as `scripts/byo-server.sh start|stop|restart|status|logs`; it reads the same environment variables (export them, or inherit them from Make).

### What a restart does to in-flight work

Restarting kills the ComfyUI process, and the task store is intentionally in-memory. Any generation that was running (or queued) is lost, and the app reports `BYO_HISTORY_MISSING`, which is safe to retry. Restart when the server is idle. `make status` is the quickest way to confirm the plugin actually loaded: a healthy `/loovie/health` plus `comfyui-loovie routes registered` in `make logs`.

## macOS or Apple Silicon

ComfyUI runs on macOS, but LTX-2.3 and Ideogram 4.6 Dev are heavy. CPU and MPS are slow enough that video is impractical. For image generation on a high-end M-series Mac, expect roughly the speed of a low-end NVIDIA card. For video, use [RunPod](30-runpod.md).

## Troubleshooting

See [`70-troubleshooting.md`](70-troubleshooting.md). The most common stumbles:

- `Models root: /runpod-volume/models` on a bare ComfyUI install → set `export LOOVIE_MODELS_ROOT="$PWD/../models"`, or pull the latest script (ComfyUI is preferred over `/runpod-volume` when both exist). Check the `source:` line in the log.
- `Repository not found` for `Comfy-Org/flux2` → old `models.manifest`; `git pull` in `loovie-community`.
- `Manifest not found` from `download_models.sh` → run from the ComfyUI directory, or set `LOOVIE_MODELS_MANIFEST`.
- `401` from `download_models.sh` → revisit [`25-huggingface-and-gated-models.md`](25-huggingface-and-gated-models.md).
- The Loovie app shows "Server reachable" but generation fails with `BYO server access denied` → your bearer token in the app does not match the `LOOVIE_API_TOKEN` you exported.
- The `Your server (BYO)` option does not appear in the picker → you have not joined the beta yet (see [`10-create-a-loovie-account.md`](10-create-a-loovie-account.md)) or your server did not advertise that section in `/loovie/capabilities` (check the curl output in step 6).

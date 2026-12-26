# H3 Motion Context Story (optional extension)

`comfyui-loovie` can expose long-form chained MiniMax-H3 stories through the
optional **H3 Motion Context Story** adapter. It is an extension of the BYO
server, not part of the single-shot contract every BYO server must implement.

## What it does

A story request is one prompt/idea plus a target duration. The adapter:

1. sets the Nexus Story LLM preference (when `h3_story.llm_url` is configured),
2. drives the external `ComfyUI-H3-Motion-Context` custom node in Story mode
   through ComfyUI's `/prompt` + `/history` API,
3. writes and renders the chained clips sequentially (each continues motion
   and sound from the previous clip),
4. joins the delivered clip files into one movie with `ffmpeg` (stream-copy
   first, re-encoding to H.264/AAC if the clips are not concat-compatible), and
5. returns the task id; polling `/stories/status` reports progress and the
   finished movie URL in `resultJson`.

The custom node is **GPL-3.0** and is not vendored into this Apache-2.0
repository. Install it separately in `ComfyUI/custom_nodes/ComfyUI-H3-Motion-Context`
(v1.0.0 or newer).

## Prerequisites

- ComfyUI 0.48.0 or newer with the `ComfyUI-H3-Motion-Context` custom node.
- The MiniMax-H3 FL2VA weights and Pika H3 Flex LoRA files used by the shipped
  Pika workflows (`minimax_h3_fl2va_pruned_fp8_scaled.safetensors`,
  `qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors`, the video/audio VAEs, and the
  Pika adapters).
- An OpenAI-compatible story LLM with vision (official Qwen4 35B A3B
  recommended). `llm_mode: managed` starts it via `llm_command`; `external`
  points `h3_story.llm_url` at an existing server. If `llm_url` is empty in
  external mode, Nexus's existing Enhancer preferences are used.
- `ffmpeg` on `PATH` on the BYO server.
- `loovie-byo-mcp` installed if agents should call the story through MCP.

## Setting up the managed Story LLM (official Qwen4-35B-A3B)

The shipped `llm_mode: managed` configuration runs the **official**
[`Qwen/Qwen4-35B-A3B`](https://huggingface.co/Qwen/Qwen4-35B-A3B) GGUF with
llama.cpp. It uses the official `ggml-org/Qwen4-35B-A3B-GGUF` conversion and
its matching vision projector. Do not use the older Heretic/uncensored
experiment or a community 27B REAP prune for the default setup.

### 1. Disk and memory

- About **32 GiB free disk** for the Q4_K_M shards (~30.6 GiB) plus the
  Q8_0 mmproj (~0.6 GiB).
- The Q4_K_M model is ~30.6 GiB in system/unified memory when all layers are on
  the GPU (`--n-gpu-layers 999` in the shipped command). On a discrete GPU
  with limited VRAM, lower `--n-gpu-layers` or leave `llm_mode: external` and
  run the LLM on another machine. On a GB10/unified-memory host it fits
  alongside the H3 models.
- The Story LLM starts once per story run and is stopped after the movie is
  assembled (`llm_stop_when_done: true`), so it does not sit in GPU memory
  while you are only doing image/single-shot generations.

### 2. Install `hf` and download the official model

```sh
# HuggingFace CLI (any recent version; skip if `hf` is already on PATH)
pip install -U huggingface_hub

mkdir -p /models/llm/Qwen4-35B-A3B-GGUF
hf download ggml-org/Qwen4-35B-A3B-GGUF \
  Qwen4-35B-A3B-Q4_K_M-00001-of-00003.gguf \
  Qwen4-35B-A3B-Q4_K_M-00002-of-00003.gguf \
  Qwen4-35B-A3B-Q4_K_M-00003-of-00003.gguf \
  mmproj-Qwen4-35B-A3B-Q8_0.gguf \
  --local-dir /models/llm/Qwen4-35B-A3B-GGUF
```

Expected files under `/models/llm/Qwen4-35B-A3B-GGUF/`:

```text
Qwen4-35B-A3B-Q4_K_M-00001-of-00003.gguf
Qwen4-35B-A3B-Q4_K_M-00002-of-00003.gguf
Qwen4-35B-A3B-Q4_K_M-00003-of-00003.gguf   # keep all three shards together
mmproj-Qwen4-35B-A3B-Q8_0.gguf             # vision projector for clip endings
```

A quick sanity check — all three shards must exist, including the tiny 11 MB
first shard:

```sh
ls -lh /models/llm/Qwen4-35B-A3B-GGUF/
```

The official Qwen4-35B-A3B weights are Apache-2.0; see the model card and
[`MODELS.md`](MODELS.md).

### 3. Get llama.cpp

The shipped config uses the official CUDA server image:

```sh
docker pull ghcr.io/ggml-org/llama.cpp:server-cuda
# Verify the host can see the GPU through Docker:
docker run --rm --gpus all ghcr.io/ggml-org/llama.cpp:server-cuda --version
```

If you have a native `llama-server` binary instead of Docker, change
`h3_story.llm_command` to point at it. The placeholder contract is the same:

```yaml
llm_command:
  - /path/to/llama-server
  - --model
  - "{model}"
  - --mmproj
  - "{mmproj}"
  - --alias
  - "{alias}"
  - --host
  - "127.0.0.1"
  - --port
  - "{port}"
  - --ctx-size
  - "{ctx}"
  - --n-gpu-layers
  - "999"
  - --flash-attn
  - "on"
  - --jinja
```

If your model files live somewhere other than `/models/llm`, update
`llm_model_path`, `llm_mmproj_path`, and the `-v` mount in `llm_command`
together. The paths inside the Docker command must be the container paths.

### 4. Verify the full managed path

Restart ComfyUI after editing `config.yaml`, then check:

```sh
make restart
curl -s http://127.0.0.1:8188/loovie/health
curl -s -H 'x-loovie-byo-contract: 3' http://127.0.0.1:8188/loovie/capabilities \
  | python3 -c 'import sys,json; print(json.load(sys.stdin)["models"]["stories"])'
```

Create a short test story (5–7 seconds is enough to exercise planning, one or
two clips, and movie assembly):

```sh
TOKEN="$(grep '^LOOVIE_API_TOKEN=' .byo-server.env | cut -d= -f2-)"
BASE=http://127.0.0.1:8188

TASK_ID=$(curl -s -X POST "$BASE/stories/create" \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"prompt":"A small robot finds a glowing seed in a ruined greenhouse.","duration":5,"variant":"official"}' \
  | python3 -c 'import sys,json; print(json.load(sys.stdin)["data"]["taskId"])')

watch -n 5 "curl -s '$BASE/stories/status?taskId=$TASK_ID' \
  -H 'Authorization: Bearer $TOKEN' | python3 -m json.tool | head -30"
```

The first startup may take ~30–90 seconds to load the 30 GiB model before the
task progresses to clip writing/rendering. Container/process output is written
to `/tmp/loovie-h3-story-llm-<pid>-<port>.log` (Linux temp directory; check
`python -c 'import tempfile; print(tempfile.gettempdir())'`).

### 5. External LLM mode (already-running server)

If you already run Qwen4-35B-A3B under SGLang, vLLM, or a shared llama-server,
skip Docker/model downloads above and use:

```yaml
h3_story:
  enabled: true
  llm_mode: "external"
  llm_url: "http://127.0.0.1:8008"   # include scheme; /v1 is added by the client
  llm_model: "qwen4-35b-a3b"
  # llm_command / llm_model_path / llm_mmproj_path are unused in external mode
```

The external server must expose an OpenAI-compatible chat endpoint with vision
support (the Story writer sends five ending-frame images per continuation
clip). It stays resident while running and is not stopped by the adapter.

## Configuration

In `comfyui-loovie/config.yaml`:

```yaml
h3_story:
  enabled: true
  # managed: start the official Qwen4 GGUF with llm_command for each story run
  # external: use an already-running OpenAI-compatible server at llm_url
  llm_mode: "managed"
  llm_url: "http://127.0.0.1:8091"
  llm_model: "qwen4-35b-a3b"
  llm_host: "127.0.0.1"
  llm_port: 8091
  llm_ctx: 32768
  llm_startup_timeout_seconds: 300
  llm_stop_when_done: true
  llm_model_path: "/models/llm/Qwen4-35B-A3B-GGUF/Qwen4-35B-A3B-Q4_K_M-00001-of-00003.gguf"
  llm_mmproj_path: "/models/llm/Qwen4-35B-A3B-GGUF/mmproj-Qwen4-35B-A3B-Q8_0.gguf"
  llm_command:
    - docker
    - run
    - --rm
    - --gpus
    - all
    - -p
    - "127.0.0.1:{port}:{port}"
    - -v
    - "/models/llm:/models/llm:ro"
    - "ghcr.io/ggml-org/llama.cpp:server-cuda"
    - --model
    - "{model}"
    - --mmproj
    - "{mmproj}"
    - --alias
    - "{alias}"
    - --host
    - "0.0.0.0"
    - --port
    - "{port}"
    - --ctx-size
    - "{ctx}"
    - --n-gpu-layers
    - "999"
    - --flash-attn
    - "on"
    - --jinja
  chain_prefix: "story"
  model_file: "minimax_h3_fl2va_pruned_fp8_scaled.safetensors"
  clip_file: "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors"
  vae_file: "minimax_h3_video_vae_fp16.safetensors"
  audio_vae_file: "minimax_h3_audio_vae_fp32.safetensors"
  frames: 124
  context_length: 22
  low_res_refine: false
  lr_start_noise: 63.0
  lr_refine_steps: 4
  min_duration_seconds: 5
  max_duration_seconds: 120
  max_clips: 40
  max_wait_seconds: 7200
  poll_interval_seconds: 3
  variants:
    official:   # Pika H3 Flex official 6-step adapter (default)
      lora_file: "pika_h3_flex_fl2va_comfy_bf16.safetensors"
      steps: 6
      shift_video: 12.0
      shift_audio: 3.0
    turbo:      # Pika H3 Flex Turbo 4-step adapter (draft / fast)
      lora_file: "pika_h3_flex_turbo_4step_fl2va.safetensors"
      steps: 4
      shift_video: 6.0
      shift_audio: 3.0
      draft: true
```

- `enabled: true` in the shipped config. Set it to `false` when the custom node
  or LLM server is not installed; the story group and routes then disappear.
- `low_res_refine: false` in the shipped config. Set it to `true` to add
  Nexus's extra 4-step refinement pass (sharper, but roughly 10 model
  evaluations per clip instead of 6).
- `llm_mode: managed` starts `llm_command` before the first clip, waits for
  `/health` on `llm_host:llm_port`, points Nexus at it, and stops it after the
  story finishes (`llm_stop_when_done: true`). The command template supports
  `{port}`, `{ctx}`, `{model}`, `{mmproj}`, and `{alias}`. Swap `docker ...`
  for a host `llama-server` command if you do not use Docker.
- `llm_mode: external` uses an already-running OpenAI-compatible server at
  `llm_url`; it stays resident on the GPU. Leave `llm_url` empty to use
  Nexus's existing Enhancer preferences instead.
- The shipped model is **official Qwen4-35B-A3B** (GGUF + mmproj), not a
  community uncensored/Heretic variant. See
  [Setting up the managed Story LLM](#setting-up-the-managed-story-llm-official-qwen4-35b-a3b)
  above for the exact download, Docker, and verification commands.

Environment overrides: `LOOVIE_H3_STORY_ENABLED`,
`LOOVIE_H3_STORY_COMFY_URL`, `LOOVIE_H3_STORY_LLM_MODE`,
`LOOVIE_H3_STORY_LLM_URL`, `LOOVIE_H3_STORY_LLM_MODEL`,
`LOOVIE_H3_STORY_CHAIN_PREFIX`.

When enabled, `/loovie/capabilities` (with contract header `3`) adds
`models.stories` with model id `h3-motion-story`, `capabilities: ["t2v"]`,
resolution `480p`, aspect ratios `16:9`, `9:16`, `4:3`, `3:4`, `1:1`,
duration limits and the configured variants. Old contract-version callers do
not receive this extension.

## HTTP surface

`POST /stories/create` (Bearer auth):

```json
{
  "prompt": "A red fox crosses a frozen stream and finds a glowing lantern.",
  "duration": 60,
  "aspect_ratio": "16:9",
  "resolution": "480p",
  "variant": "official",
  "seed": -1
}
```

- `prompt` (required): story idea up to 3000 characters. The server's LLM
  plans the beats, dialogue and every clip's prompt.
- `duration` (optional, default 15): target total seconds; must be within
  `min_duration_seconds..max_duration_seconds` (5–120 by default). The server
  computes the chained clip count.
- `variant` (optional): defaults to the first configured variant (`official`).
- `aspect_ratio`, `resolution`, `model`, `mode`, `seed` (all optional) are
  validated against `models.stories`.

Returns `{"code": 200, "data": {"taskId": "task_loovie_..."}}`.

`GET /stories/status?taskId=...` uses the standard task status envelope. While
running, `progress`, `step`/`totalSteps` and `currentNode` show which clip is
being written/rendered, and **`clips` lists every clip already completed** so a
client can download it immediately:

```json
"clips": [
  {
    "clip": 1,
    "url": "http://host:8188/view?filename=take_001.mp4&subfolder=Nexus%2Fstory_task_...%2Fvideo%2Ftakes%2Fclip_00001&type=output",
    "filename": "take_001.mp4",
    "subfolder": "Nexus/story_task_.../video/takes/clip_00001"
  }
]
```

The array starts empty and grows after each clip is saved, including on
failure (completed clips stay listed). On success, `resultJson` contains the
movie URL in `resultUrls` plus `clips` (URLs), `storyTitle`, and `clipCount`:

```json
{
  "resultUrls": ["http://host:8188/view?filename=story_movie.mp4&subfolder=Nexus%2Fstory_task_...&type=output"],
  "clips": ["http://host:8188/view?filename=take_001.mp4&subfolder=..."],
  "storyTitle": "The Last Seed",
  "clipCount": 2
}
```

Failures use the standard task failure envelope. Validation errors use the
usual codes (`MODEL_NOT_ENABLED`, `VARIANT_UNSUPPORTED`,
`RESOLUTION_UNSUPPORTED`, `ASPECT_RATIO_UNSUPPORTED`,
`DURATION_UNSUPPORTED`, `PROMPT_TOO_LONG`); a clip/render/ffmpeg failure ends
the task with `failCode: "STORY_ERROR"` and the message in `failMsg`.

Clip timing: with the defaults (124 sampled frames, 22-frame held head), clip 1
delivers 5.17s and each later clip delivers 4.25s. A one-minute target
therefore produces 14 clips (~60.4s); a 7-second target produces 2 clips.

## Agent use and skill loading

`packages/byo-mcp` registers `generate_story` whenever `models.stories` is
advertised by `GET /loovie/capabilities` (sent with
`x-loovie-byo-contract: 3`). Story jobs take many minutes: pass `wait=false`,
then poll `wait_for_task(task_id=..., kind="stories", timeout_seconds=300)`
until terminal. The server's task store keeps story progress and results the
same way as other modalities.

MCP surfaces completed clips live:

- `get_task_status` output includes the `clips` URLs listed so far.
- `wait_for_task` progress notifications include the clip count and latest clip
  URL, and a timeout response lists every clip ready so far.
- On success the result includes the movie URL and each clip URL as resource
  links.

An agent can therefore download/share each clip as soon as it appears without
waiting for the whole story to finish.

MCP exposes **tools**, not skills. The agent client must load the skill file
separately:

- Skill source: `loovie-mcp/skills/making-a-long-form-story/SKILL.md`.
- Claude Code: either load it as a standalone skill from
  `~/.claude/skills/making-a-long-form-story/`, or install the `loovie-mcp`
  plugin from this repo (which bundles the skills, but its bundled MCP entry
  points at the hosted `api.loovie.app` endpoint). For the local BYO server,
  add the local MCP endpoint with `claude mcp add --transport http loovie-byo
  https://<your-host>/mcp --header "Authorization: Bearer $LOOVIE_API_TOKEN"`.
- OpenCode: symlink/copy the skill directory into
  `~/.config/opencode/skills/making-a-long-form-story/` or project
  `.opencode/skills/making-a-long-form-story/`, and add the local MCP server
  under `mcp.servers.loovie-byo` in `opencode.jsonc` (V2 shape) with
  `type: "remote"`, `url: "https://<your-host>/mcp"`, `oauth: false`, and
  `headers: {"Authorization": "Bearer {env:LOOVIE_API_TOKEN}"}` when
  connecting remotely.

Full client setup and authentication details are in
[`95-mcp.md`](95-mcp.md). The MCP endpoint is `http://<host>:<port>/mcp` when
the embedded route is installed, or a standalone `loovie-byo-mcp-http`
process. Loopback callers (for example OpenCode running on the same machine)
may connect without a token; remote callers must send
`Authorization: Bearer $LOOVIE_API_TOKEN`, and the server refuses remote
requests when `LOOVIE_API_TOKEN` is unset. Requests carrying a proxy
forwarding header (`Forwarded`, `X-Forwarded-For`, `X-Real-IP`,
`CF-Connecting-IP`) count as remote even from a loopback tunnel; a plain TCP
forward such as `ssh -L` still counts as local. See the security section in
[`95-mcp.md`](95-mcp.md).

## Performance notes

- With `low_res_refine: false` and the official Pika H3 Flex adapter, each clip
  is 6 main sampling steps at 864×480 plus text encoding, VAE decode and
  encoding. Enabling `low_res_refine` adds a second 4-step pass at 63% noise
  (~10 model evaluations total) and takes noticeably longer.
- Story LLM writing is additional per-clip time before each render. In
  `managed` mode it starts once for the story and stops after the movie is
  built; in `external` mode it stays resident. On unified-memory boxes make
  sure the H3 models + LLM fit together.
- Managed mode needs the GGUF shards and mmproj on disk plus the configured
  container image/host `llama-server`. The first start pays model load time
  (allow up to `llm_startup_timeout_seconds`).
- If the managed command exits or never becomes healthy, the task fails with
  `STORY_ERROR`. Check `/tmp/loovie-h3-story-llm-<pid>-<port>.log`; common
  causes are missing model shards, a missing image (`docker pull`), no
  NVIDIA container runtime (`docker run --gpus all ...` test fails), or port
  `llm_port` already in use.
- `llm_stop_when_done: false` keeps the managed process/container alive after
  the first story so later stories reuse it; default `true` frees GPU memory
  when the movie is finished.
- A 7-second, 2-clip official test on a GB10 took ~280s total including story
  writing, clip renders, and movie assembly.

## Licensing

`ComfyUI-H3-Motion-Context` is GPL-3.0 and is installed separately. The Pika
H3 Flex adapters and MiniMax H3 weights carry the MiniMax H3 Community License
(territorial and commercial conditions apply; see [`MODELS.md`](MODELS.md)).

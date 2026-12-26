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
- An OpenAI-compatible story LLM with vision (Qwen4 35B A3B recommended).
  Point `h3_story.llm_url` at it. If left empty, Nexus's existing Enhancer
  preferences are used.
- `ffmpeg` on `PATH` on the BYO server.
- `loovie-byo-mcp` installed if agents should call the story through MCP.

## Configuration

In `comfyui-loovie/config.yaml`:

```yaml
h3_story:
  enabled: true
  llm_url: "http://127.0.0.1:8008"
  llm_model: "qwen4-35b-a3b-heretic-v3"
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
- `llm_url` must point at the OpenAI-compatible chat server. With an external
  always-on server, that server stays resident on the GPU. Leave `llm_url`
  empty to use Nexus's existing Enhancer preferences instead.

Environment overrides: `LOOVIE_H3_STORY_ENABLED`,
`LOOVIE_H3_STORY_COMFY_URL`, `LOOVIE_H3_STORY_LLM_URL`,
`LOOVIE_H3_STORY_LLM_MODEL`, `LOOVIE_H3_STORY_CHAIN_PREFIX`.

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
being written/rendered. On success, `resultJson` contains the movie URL in
`resultUrls` plus `clips`, `storyTitle`, and `clipCount`:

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
- Story LLM writing is additional per-clip time before each render; the LLM
  stays resident when `llm_url` is an external always-on server. On
  unified-memory boxes ensure the H3 models + LLM fit together; otherwise let
  Nexus manage `llama-server` instead.
- A 7-second, 2-clip official test on a GB10 took ~280s total including story
  writing, clip renders, and movie assembly.

## Licensing

`ComfyUI-H3-Motion-Context` is GPL-3.0 and is installed separately. The Pika
H3 Flex adapters and MiniMax H3 weights carry the MiniMax H3 Community License
(territorial and commercial conditions apply; see [`MODELS.md`](MODELS.md)).

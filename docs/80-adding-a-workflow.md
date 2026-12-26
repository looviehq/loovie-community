# Adding a workflow

This is the contribution recipe for adding a new ComfyUI workflow to [`comfyui-loovie/`](../comfyui-loovie/). For example: a different sampler config, a new LoRA stack, or **a different model entirely** (WAN, HunyuanVideo, CogVideoX, SDXL, SD3.5, Stable Cascade, your own fine-tune, anything that runs in ComfyUI). The reference workflows we ship use Qwen-Image 2.1, Ideogram 4.6 Dev, LTX-2.3, and YuE2 because that's what we've tested at launch, but the contract has no opinion on which model your workflow uses, only on the request/response shape.

For implementing the contract in a stack other than ComfyUI (Wan2GP, a hand-rolled FastAPI / Express / Go server, etc.), see [`90-the-contract.md`](90-the-contract.md) instead.

The technical details of editing the workflow JSON live in [`85-editing-api-workflows.md`](85-editing-api-workflows.md). This page is the contributor checklist.

## Before you start

- Read [`90-the-contract.md`](90-the-contract.md) so you know what the server must advertise + accept.
- Read [`85-editing-api-workflows.md`](85-editing-api-workflows.md), short, covers exporting API-format JSON and the required Loovie node `class_type`s.
- Read [`MODELS.md`](MODELS.md) for the model-licence rules. If your workflow introduces a new model, you are also adding a licence row.

## Adding a new capability (not just a new workflow)

A new *workflow* inside an existing capability (another LTX variant, a
different image model) only needs the recipe below. A new *capability* — a
different modality the app must gate on, the way music did — needs three more
things: a section in `capabilities.py` (with its own closed-enum modes),
`create`/`status` routes gated by that section, and a matching condition in
the OpenAPI `Capabilities` schema. The YuE2 music capability is the worked
example: `music` mode `t2m`, `/music/create` + `/music/status`, and the
`LoovieMusicInput` injection node.

## Before you bump ComfyUI

`comfyui-loovie/scripts/validate_workflows.py` loads every JSON in
`comfyui-loovie/workflows/` against a running ComfyUI and checks that each node
class, input and link still exists. Run it against the release you plan to pin
before touching `COMFYUI_REF` in `docker/Dockerfile`:

```sh
python comfyui-loovie/scripts/validate_workflows.py http://127.0.0.1:8188
```

Node renames land in core and in the custom-node packs alike; a graph that still
references the old name fails only when a user hits it. The 0.45.0 bump also
required moving `COMFYUI_LTX_REF` forward, because the previous LTXVideo pin
imported `interleaved_freqs_cis`, which core removed.

## Model catalogue and variants

A server advertises **models**, not workflows. The built-in catalogue lives in
[`src/comfyui_loovie/models.py`](../comfyui-loovie/src/comfyui_loovie/models.py)
and already describes the models we have validated in ComfyUI:

| Model | Modality | Modes | Variants | Planning VRAM |
|---|---|---|---|---|
| `qwen-image-2.1` | image | t2i, i2i | turbo, base, dwd | 12 / 24 GB |
| `ideogram-4.6-dev` | image | t2i, i2i | int8 | 24 / 32 GB |
| `flux-3-klein` | image | t2i, i2i | distilled, base | 12 / 16 GB |
| `minimax-h3-image` | image | t2i, i2i | default | 36 / 64 GB |
| `moss-image` | image | t2i, i2i | sft, base | 8 / 16 GB |
| `ltx-2.3` (legacy) | video | t2v, i2v, fl2v | fast, pro | 24 / 32 GB |
| `stable-audio-3` | sfx | t2s | small | 4 / 8 GB |
| `ltx-2.5` (**default**) | video | t2v, i2v, fl2v, ref2v, edit, retake, extend, motion, upscale | fast | 24 / 32 GB |
| `pika-flex` | video | t2v, i2v, fl2v, ref2v | official, turbo, hd | 24 / 32 GB |
| `pika-flex` ref2v | video | reference-to-video | official, turbo | 24 / 32 GB |
| `hyperflow-h3-flash` | video | t2v, i2v, fl2v, ref2v | fast, flash, hq | 24 / 32 GB |
| `singularity-v3` | video | t2v, ref2v | turbo-fusion | 24 / 32 GB |
| `yue2` | music | t2m | fast | 4 / 8 GB |
| `ace-music-flash` | music | t2m | flash, cover | 8 / 16 GB |

A model is advertised only when **its workflows are registered and it is
enabled**:

```yaml
models:
  enabled:
    image: [qwen-image-2.1, ideogram-4.6-dev]
    video: [ltx-2.5]
    music: [yue2, ace-music-flash]
  defaults:
    image: qwen-image-2.1
    video: ltx-2.5
    music: yue2
  switch_policy: auto
```

Image models render at the legacy 768 px table by default. A model that
advertises 1K/2K/4K *and* is trained for large canvases sets
`resolution_scales_canvas=True`; the route layer then injects the request's
`resolution` into `LoovieSettings`, which sizes the canvas to 1/4/16 megapixels
on the 32 px grid (`1K`, `2K`, `4K`; `auto` keeps the legacy table). Your
workflow needs a `resolution` input on `LoovieSettings` for that to reach the
graph — every shipped graph carries one.

The registry resolves `(model, mode, variant)` to a workflow through the
catalogue's `workflows` map. The conventional names are
`<model-id>-<mode>-<variant>` (for example `pika-flex-t2v-official`,
`qwen-image-2-1-i2i-turbo`, `ltx25-fl2v-pro`). You can override individual
mappings under `models.workflows` in `config.yaml` without patching Python:

```yaml
models:
  workflows:
    pika-flex:
      t2v-official: my-pika-t2v-graph
```

Partial installs are safe: register only `ltx25-t2v-fast` and the model
advertises only `t2v` + `fast`. The app never offers the missing pieces.

When you add a model to the catalogue, also add its weights, licence and VRAM
notes to [`MODELS.md`](MODELS.md), and add the workflow files + downloader
entries. Do **not** advertise a model whose weights or required nodes are
missing; the server's startup check and the workflow-fixture tests exist to
catch that before a user taps Generate.

Also declare its **prompt profile**, two fields on the `ModelSpec`:

```python
reference_dialect="minimax-h3",   # how the graph hands references to the model
dialogue_syntax="h3",             # how the model wants spoken lines written
```

`reference_dialect` is what makes `@Maya` arrive as the spelling your model was
trained on instead of raw text: `minimax-h3` for numbered `<Picture N>`
references (any H3 `ref2va` graph), `seedance-2`, `wan-3-0`, `kling-o3`, or
`none` for a graph that composites its references into one picture. Both
fields default to `none`, which sends the prompt exactly as the user wrote it,
so a model that declares nothing keeps working. Declare `h3` only where the
graph feeds an H3 checkpoint, and `language-hints` for an audio model that does
not use `<d>` blocks. [`90-the-contract.md`](90-the-contract.md#prompt-profile)
has the values and the two rules that follow from them.

## Recipe

### 1. Author the workflow in ComfyUI

Open ComfyUI on your dev machine. Build the workflow in the editor. Save it under a name you'll recognise. Test it end-to-end with the inputs the Loovie app will send: a prompt, an aspect ratio, optional reference images.

### 2. Include the required Loovie node `class_type`s

The route layer injects request values into the workflow by `class_type`. **No param maps, no `LOOVIE:` titles, no path-driven config.** Your workflow must include the relevant nodes:

| If your workflow needs | Include a node with `class_type` |
|---|---|
| Prompt + negative prompt | `LoovieTextInput` |
| Aspect ratio → width/height + seed (image) | `LoovieSettings` |
| Aspect ratio → width/height + duration/audio (video) | `LoovieVideoSettings` |
| Reference images for i2i | `LoovieImageInput` |
| Start frame for i2v or fl2v | `LoovieImageInput` (frame 1) |
| LoRA stack | `LoovieLoraStack` |
| Reference video (advanced cases) | `LoovieVideoInput` |
| Audio toggle for LTX | `LoovieAudioGate` |

The full input/output reference is in [`comfyui-loovie/README.md`](../comfyui-loovie/README.md).

### 3. Export in API format

Settings → enable *Dev mode options* → ⋯ menu → **Save (API Format)**. The exported JSON has numeric node IDs at the top level and per-node `class_type` + `inputs` keys. We do **not** ship UI format (`workflows/ui/`), see [`85-editing-api-workflows.md`](85-editing-api-workflows.md).

Place the JSON at `comfyui-loovie/workflows/<your-workflow-name>.json`.

### 4. Register the workflow in `config.yaml`

Add an entry under `workflows:` with a `max_wait_seconds` budget:

```yaml
workflows:
  # ...
  my-new-workflow:
    file: my-new-workflow.json
    max_wait_seconds: 1800
```

### 5. Update capabilities if you advertise new modes/variants/resolutions

`src/comfyui_loovie/capabilities.py` is what generates the `/loovie/capabilities` response. If your workflow introduces a new mode (e.g. a new variant string), make sure it's already in the OpenAPI's closed enums in [`openapi/loovie-server.openapi.yaml`](../openapi/loovie-server.openapi.yaml). If it isn't, you're proposing a spec change, open a separate issue using the **[Spec change](https://github.com/looviehq/loovie-community/issues/new?template=spec_change.yml)** template, and bump `info.version` and `schemaVersion`. See [the beta API stability section of the README](../README.md#beta-api-stability--read-this-before-you-depend-on-the-contract).

### 6. Test locally

Run the server locally per [`20-quickstart-your-own-machine.md`](20-quickstart-your-own-machine.md). Verify:

- `curl http://localhost:8188/loovie/capabilities | jq .` includes your workflow's parameters in `variants` / `aspectRatios` / `durations` / etc.
- A test request (against the minimal example: `curl -X POST http://localhost:8188/images/create -H "Authorization: Bearer $LOOVIE_API_TOKEN" -d '{"prompt":"test", "mode":"t2i", "variant":"<your-variant>"}'`) returns a `taskId` and polling that taskId eventually returns `state: success`.

### 7. Open a PR

Use the **[Workflow contribution](https://github.com/looviehq/loovie-community/issues/new?template=workflow_contribution.yml)** issue template to discuss first if it's a substantial addition, or open a PR directly for a small change.

In your PR description include:

- **What the workflow does** in one sentence.
- **Which models it uses** with HuggingFace repos and licence names. New entries should also be added to [`MODELS.md`](MODELS.md).
- **A test prompt + expected qualitative output.** "A red bicycle in front of a Parisian café → a sharp 1024x576 PNG with the right composition" is fine; we are not asking you to ship reference images.
- **DCO sign-off** on every commit (`git commit -s`). The `dco` status check blocks merges without it.
- **Conventional Commits** on the subject (`feat(comfyui-loovie): add <your-workflow-name>`).

## Support boundary

- **Workflows that ship in `comfyui-loovie/workflows/`** are reviewed and supported by the project (community-supported, best effort, no SLA, see [`CONTRIBUTING.md`](../CONTRIBUTING.md#status-community-supported-beta-no-sla)).
- **Custom workflows you keep locally** are entirely yours. The Discord can help; project maintainers cannot. This is the same boundary as any other ComfyUI custom node.

## Model licence obligations

Every model you add ships with a licence. **You are responsible for confirming the licence permits the use case** before opening the PR. Common landmines:

- "Research only" or "non-commercial" terms on some weights. We do not accept these in `comfyui-loovie/` because BYO users may be commercial.
- Gated HuggingFace repos that require account-level acceptance, those are fine, but document the gating in `MODELS.md` and the downloader manifest.

When in doubt, ask in `#byo-workflows` on Discord before doing the engineering work.

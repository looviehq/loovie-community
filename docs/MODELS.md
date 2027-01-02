# Models

This page lists every model the **reference implementation** ([`comfyui-loovie/`](../comfyui-loovie/)) ships with, along with its upstream source and licence. Loovie does **not** relicense these models. **You are responsible for accepting each upstream licence before downloading and for honouring its terms when using the model.**

> **You are not required to use these models.** They are the ones we tested and currently ship workflows for. BYO is model-agnostic at the contract level: as long as your workflow's input shape matches what `/images/create`, `/videos/create`, or `/music/create` sends, and its output shape matches what `/{images,videos,music}/status` returns, you can run **any** image, video, or music model you have rights to run. Examples people have used or asked about: WAN 2.x, HunyuanVideo, CogVideoX, Mochi, AnimateDiff variants for video; SDXL, SD3.5, Stable Cascade, Lumina, HiDream for image; ACE-Step, YuE2, MusicGen for music; Stable Audio 3, AudioGen for sound effects. We don't promise to test all of them, but the contract doesn't care which one you use.

## Licence summary

Every model below is third-party work. This table is a convenience index, not a
substitute for the licence text you accept on HuggingFace; the sections that
follow carry the detail and the links.

| Model | Modality | Licence | Gated | Commercial notes |
|---|---|---|---|---|
| Ideogram 4.6 Dev (9.3B) | image | Ideogram 4.6 Non-Commercial | yes (official) | Non-commercial; the mirror only redistributes the INT8 build. |
| Qwen-Image 2.1 | image | Apache-2.0 | no | Permissive; keep the notice. |
| Qwen-Image 2.1 DWD head (Pruna) | image (accelerator) | Qwen Research License | no | **Research/non-commercial**; the base Qwen checkpoint is Apache-2.0 but this head is not. |
| P-Image-OSS (Pruna H3 image) | image | MiniMax H3 Community License | no | Territory-limited (not EU/UK/KR/US); outputs must show "Powered by MiniMax H3". |
| FLUX 3 Image Klein | image | FLUX Kommunity License | yes | Community licence with its own commercial terms; read it. |
| MiniMax H3 Image | image | MiniMax H3 Image Community License | no | **Territory-limited** (not EU/UK/KR/US). Hosted service to third parties or >$1M revenue needs MiniMax's written authorization. |
| MOSS-Image | image | Apache-2.0 | no | Permissive. |
| LTX-2.3 (22B) | video | Lightricks LTX community licence | no | Commercial restrictions depend on the variant; read the terms. |
| LTX-2.5 (22B) | video | LTX-2.x Community License | yes | Free under $10M annual revenue; paid licence above that. |
| Pika H3 Flex (+ HD) | video | MiniMax H3 Community License + Pika adapters | yes (adapters) | Territory-limited (not EU/UK/KR/US) and commercial conditions; read it. |
| CodecOPSD H3 Ref2VA (LoRA) | video (accelerator) | CodecOPSD research licence + MiniMax H3 Community License | no | **Code is research-only**; commercial use needs a licence from the CodecOPSD authors. The LoRA is an H3 derivative, so the territory limits apply too. |
| LongCat Video Avatar 1.6 | video | MIT (weights) | no | Permissive; keep the notice. |
| HyperFlow H3 Flash | video | MiniMax H3 Community License | no | Same territory and commercial conditions as H3. |
| Singularity V3 × 10ErosMax | video | MiniMax H3 Community License | no | Same territory and commercial conditions as H3; merge of two H3 community checkpoints. |
| Gemma-3 12B encoder (LTX-2.3) | video (encoder) | Google Gemma Terms of Use | yes | Gemma acceptable-use policy applies. |
| RealESRGAN x2plus | video (upscaler) | BSD-3-Clause | no | Permissive. |
| Stable Audio 3 Small SFX | sfx | Stability AI community licence | no | Check the current Stability terms for your revenue band. |
| MOSS SoundEffect v2 | sfx | Apache-2.0 | no | Optional dependency, not installed by default; weights download on first use. |
| VoxCPM2 | speech | Apache-2.0 | no | Optional dependency, not installed by default; weights download on first use. |
| YuE2 3B | music | CC BY-NC 4.0 + individual-creator permission | no | **Non-commercial**: fine for a person on their own machine, not for a company-operated service. |
| ACE Music v1 Flash | music | ACE Music v1 Flash Community License | no | Commercial use allowed, but a music-generation service needs a separate written licence; attribution to acemusic.ai is required. |
| SheetSage2 + MERT-v2-FullSong | music (audio-to-ABC stage) | CC BY-NC 4.0 | no | **Non-commercial only.** Used by the `audio_url` song-cover workflow; no individual-creator waiver like YuE2. |

The downloader (`docker/download_models.sh`) reads [`docker/models.manifest`](../docker/models.manifest) and pulls the files from the HuggingFace repos below. Some of these are **gated**, meaning HuggingFace requires you to accept the licence on the web UI while logged in before the download will succeed. See [`25-huggingface-and-gated-models.md`](25-huggingface-and-gated-models.md).

Download a whole modality or a single model before starting the server:

```sh
# images | videos | music | all
LOOVIE_KIND=videos bash docker/download_models.sh

# Limit that to one model id from models.manifest:
LOOVIE_MODELS=hyperflow-h3-flash bash docker/download_models.sh
```

The downloader skips files that are already present, so it is safe to re-run after enabling another model. `make start` and `python comfyui-loovie/scripts/check_models.py --models-root /path/to/ComfyUI/models` print any file an enabled workflow still needs.

> **This list reflects the current `v0.1.x-beta` line.** Adding a model in a PR also means adding it here. If you want to add a new reference workflow built on a different model, see [`80-adding-a-workflow.md`](80-adding-a-workflow.md).

## Image generation

### Ideogram 4.6 Dev (9.3B)

- **Purpose:** typography-first text-to-image and one-instruction image editing, with optional bounding-box layout captions.
- **HuggingFace repos:** the official [`ideogram-ai/Ideogram-4.6-dev-Comfy`](https://huggingface.co/ideogram-ai/Ideogram-4.6-dev-Comfy) is gated; the reference manifest downloads the same INT8 convrot single-file build from the community mirror [`AI-Joe-git/Ideogram-4.6-dev-ComfyUI-INT8`](https://huggingface.co/AI-Joe-git/Ideogram-4.6-dev-ComfyUI-INT8). The encoder comes from [`Comfy-Org/Qwen3-VL`](https://huggingface.co/Comfy-Org/Qwen3-VL); the VAE is the FLUX.2 VAE from [`Comfy-Org/flux2-dev`](https://huggingface.co/Comfy-Org/flux2-dev).
- **Upstream:** [ideogram-oss/ideogram4.6](https://github.com/ideogram-oss/ideogram4.6).
- **Licence:** Ideogram 4.6 Non-Commercial. Accept the terms on the official repo before downloading from it.
- **Files:** `ideogram46_dev_int8_convrot.safetensors` (~9.3 GB), `qwen3vl_8b_int8_convrot.safetensors` (~8.8 GB), `flux2-vae.safetensors` (~0.3 GB).
- **Modes:** t2i and i2i. Output is 1024 px / ~1 MP or ~2048 px / ~4 MP depending on the requested `1K` / `2K` cell, with 16:9, 9:16, 4:3, 3:4, 3:2, 2:3 and 1:1.
- **Variants:** one `int8` recipe: 12 steps, `euler`, `mu 1.25`, `std 2.25`.
- **Bounding-box layout:** prompts may be a JSON caption with `compositional_deconstruction.elements[].bbox` in `[y_min, x_min, y_max, x_max]` 0..1000 coordinates. The server advertises `bbox: true` and `bboxFormat: "ideogram-4.6"`; Loovie compiles drawn regions into that caption. Reference images can be sent alongside it — verified on the reference GB10: the same cat reference rendered bottom-right with `[550,500,950,950]` and top-left with `[0,0,420,420]`. The prose "instruction caption" is what the magic-prompt rewriter emits for edits, not a model restriction.
- **ComfyUI:** `ideogram_4_6_dev_t2i.json` and `ideogram_4_6_dev_i2i.json`. The graphs use the core 0.45 nodes (`Ideogram4Scheduler`, `ReferenceMultiLatent`); the optional magic-prompt and Snapback nodes from 0.48 are not required.

### Qwen-Image 2.1 (7B)

- **HuggingFace:** `Comfy-Org/Qwen-Image-2.1` (ComfyUI repack).
- **Licence:** Apache-2.0 (Qwen).
- **Modes:** t2i, i2i, up to 10 references.
- **Planning VRAM:** 12 GB minimum, 24 GB recommended for 2K/reference work.
- **ComfyUI:** native since 0.37.0.

### Qwen-Image 2.1 DWD (Pruna, decoder-free last step)

- **Purpose:** the `dwd` variant of `qwen-image-2.1`. Steps 1-7 run the stock
  Turbo model; the last step runs a 1.95 GB head that writes pixels directly,
  so the VAE decode is skipped. It is a small speed-up (~1.1x) but a large
  activation-memory cut: 7.06 GB -> 0.69 GB at 1024² and 28.2 GB -> 2.7 GB at
  2048² in the reference benchmark.
- **Paper / code:** *Decoding Without a Decoder* (Chen et al.,
  [arXiv 2611.22287](https://arxiv.org/abs/2611.22287)) via
  [`PrunaAI/P-Q-Image-2.1-DWD-Comfy`](https://huggingface.co/PrunaAI/P-Q-Image-2.1-DWD-Comfy).
- **Licence:** the DWD head is under the **Qwen Research License** (review its
  use restrictions; it is not the Apache-2.0 of the base checkpoint). The
  `pruna_dwd` node and workflows are Apache-2.0.
- **Files:** `p_q_image_2.1_dwd_comfyui_bf16.safetensors` in `models/dwd/`,
  plus the `qwen-image-2.1` Turbo checkpoint, `qwen3vl_8b` text encoder and
  (editing only) the Qwen VAE.
- **Recipe:** 8-step Turbo `ManualSigmas`, `SplitSigmas` at step 7, `euler`,
  `cfg 1`, no negative prompt. The head only works with that last sigma; keep
  the schedule.
- **ComfyUI:** needs **0.46.0** or newer and the `pruna_dwd` custom node (no
  extra packages). Shipped graphs: `qwen_image_2_1_t2i_dwd.json` and
  `qwen_image_2_1_i2i_dwd.json`.
- **Download:** `LOOVIE_KIND=images LOOVIE_MODELS=qwen-image-2.1 bash docker/download_models.sh`
  fetches the Turbo base files and the DWD head into `models/dwd/`. For the
  node pack:

  ```sh
  cd ComfyUI/custom_nodes
  git clone https://huggingface.co/PrunaAI/P-Q-Image-2.1-DWD-Comfy /tmp/pruna-dwd
  git -C /tmp/pruna-dwd checkout 7803e78f9e3ece36d10605d569aea937be193905
  cp -r /tmp/pruna-dwd/pruna_dwd ./pruna_dwd
  rm -rf /tmp/pruna-dwd
  ```

### FLUX 3 Image Klein (5.6B)

- **HuggingFace:** `black-forest-labs/flux-3-image-klein-comfy` (gated).
- **Licence:** FLUX Kommunity License. Accept it on that exact HF repo.
- **Modes:** t2i, i2i, up to 10 references (`LoovieImageInput` slots 1-10; the
  15-step distilled graph chains ten `ReferenceLatent` nodes).
- **Planning VRAM:** int8 fits an 8–12 GB card; 16 GB recommended.
- **ComfyUI:** native since 0.41.0.

### MOSS-Image (5B)

- **HuggingFace:** OpenMOSS MOSS-Image / Comfy-Org repack.
- **Licence:** Apache-2.0.
- **Modes:** t2i, i2i, layout control, strong text rendering.
- **Planning VRAM:** 8–12 GB minimum, 16 GB recommended.
- **ComfyUI:** native.

### MiniMax H3 Image (33B)

- **Purpose:** the high-fidelity image model. One checkpoint covers text-to-image
  and reference-driven editing, native from 1 MP up to ~16 MP (4096x4096,
  5472x3072 for 16:9, 6272x2688 for 21:9).
- **HuggingFace:** [`Comfy-Org/MiniMax-H3-Image`](https://huggingface.co/Comfy-Org/MiniMax-H3-Image)
  (INT8 DiT + image VAE) and [`MiniMaxAI/MiniMax-H3-Image`](https://huggingface.co/MiniMaxAI/MiniMax-H3-Image)
  (upstream BF16 release and model card). The Qwen3-VL-32B text encoder is the
  one the H3 video models already use (`Comfy-Org/MiniMax-H3`).
- **Upstream:** [MiniMax AI](https://github.com/MiniMax-AI/MiniMax-H3).
- **Licence:** **MiniMax H3 Image Community License**, which differs from the H3
  video licence. It is limited to the Applicable Territory, defined as worldwide
  **excluding the European Union, the United Kingdom, the Republic of Korea and
  the United States**; outputs may not be used outside it. You must obtain
  MiniMax's **prior written authorization** if you provide a Hosted Service to
  third parties or if your annualized revenue exceeds $1M, and you must bind
  users to equivalent terms with safeguards and a violation-reporting channel.
  Read the [LICENSE](https://huggingface.co/MiniMaxAI/MiniMax-H3-Image/blob/main/LICENSE)
  before operating it for anyone else.
- **Files:** `minimax_h3_image_pruned_int8_convrot.safetensors` (21 GB),
  `minimax_h3_image_vae_fp16.safetensors` (1.2 GB), plus the shared
  `qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors` (15.7 GB). The BF16 DiT (40 GB)
  and the int8 encoder (27 GB) are optional; the `w4a8` DiT (12.5 GB) trades
  quality for a smaller footprint.
- **Modes:** `t2i` and `i2i`. Images are addressed as `<Picture 1>`,
  `<Picture 2>`, ... in the prompt, with **image 1 being the picture to edit**.
  The model accepts up to 16 references and the shipped graph wires all
  sixteen (`LoovieImageInput` exposes `IMAGE_1..16`).
- **Recipe:** 6 distilled steps, `cfg = 1`, euler, simple scheduler, denoise 1.
  **No negative prompt** — write every exclusion into the positive prompt.
- **Resolutions:** the Loovie workflow honours `resolution` as a canvas size —
  `1K` = 1024x1024 (1 MP), `2K` = 2048x2048 (4 MP, the default), `4K` =
  4096x4096 (16 MP) — always on the 32 px grid, at every aspect ratio in the
  image enum. Below 4 MP the model is noticeably softer; 16 MP is where the
  detail is.
- **Measured on a GB10 (INT8 DiT + nvfp4 encoder):** 15 s for 4 MP, 84 s for
  16 MP, ~36 GB resident, with 6 steps in both cases. Same seed reproduces the
  same pixels. Reference pictures ride through every sampling step, so they
  dominate latency: one reference at 1K is ~90 s, three references ~6 min.
- **ComfyUI:** needs **0.45.0** or newer (`MiniMaxH3ImageConditioning`, the
  `minimax_h3_image` model type and the PDD sigma grid that ships in the
  checkpoint metadata). The shipped graphs are `minimax_h3_image_t2i.json` and
  `minimax_h3_image_i2i.json`; `LoovieImageInput` uses `latent_type: "h3image"`
  so the edit lane samples the conditioning node's latent instead of an encoded
  copy of the first picture.

### P-Image-OSS (Pruna's H3 image)

- **Purpose:** Pruna's optimized MiniMax H3 image model. 8-step text-to-image
  and editing with up to 8 pictures, no CFG, INT8 weights, native ComfyUI nodes
  (no custom node). The smallest set is a 20 GB download / 21 GB peak VRAM at
  8 MP, against 143 GB of H3 weights.
- **HuggingFace:** [`PrunaAI/P-Image-OSS-Comfy`](https://huggingface.co/PrunaAI/P-Image-OSS-Comfy).
- **Licence:** **MiniMax H3 Community License**, including the territory limits
  (not EU/UK/South Korea/US without authorization) and the requirement that
  products built on it show **"Powered by MiniMax H3"**. The Qwen3-VL-4B text
  encoder parts and the prompt upsampler are Apache-2.0.
- **Files (INT8 set):** `p-h3-image_int8_convrot.safetensors` (~21.2 GB),
  `p-h3-image_text_encoder_int8_convrot.safetensors` (~5.1 GB),
  `p-h3-image_vae_int8_convrot.safetensors` (~3.1 GB). The optional prompt
  upsampler (`p-h3-image_prompt_upsampler_*`, 6.7-19.3 GB) is **not** wired by
  the shipped graphs; P-Image is sensitive to prompting, so a detailed prompt
  helps.
- **Modes:** t2i and i2i (`image_1` is the picture to edit, up to 7 more
  references), 2K/4K cells, 8 steps, no negative prompt.
- **Planning VRAM:** ~31 GB at 8 MP for the INT8 set; 48 GB recommended for
  headroom. Loovie's 2K cell is 4 MP and 4K is 16 MP, so pick 2K for edits and
  4K only if memory allows.
- **ComfyUI:** native from 0.45.0 (`PH3ImageConditioning`,
  `MiniMaxH3SigmaShift`). Shipped graphs: `p-image-oss_t2i_int8.json` and
  `p-image-oss_i2i_int8.json`.
- **Download:** `LOOVIE_KIND=images LOOVIE_MODELS=p-image-oss bash docker/download_models.sh`.

## Video generation (single-shot)

### LTX-2.3 22B (legacy, fast + pro)

- **Purpose:** primary text-to-video / image-to-video / first-and-last-frame-to-video model for the `loovie-custom` video tier.
- **HuggingFace repos:** [`Lightricks/LTX-2.3-fp8`](https://huggingface.co/Lightricks/LTX-2.3-fp8) (main fp8 checkpoint), [`Lightricks/LTX-2.3`](https://huggingface.co/Lightricks/LTX-2.3) (distilled LoRA and spatial upscaler).
- **Licence:** Lightricks LTX community licence. Read the terms, there are restrictions on commercial use depending on the variant. Loovie's `comfyui-loovie/` repo only ships workflows; **your generations are your responsibility** under the LTX licence.
- **Files:** `ltx-2.3-22b-dev-fp8.safetensors` (main fp8 checkpoint), `ltx-2.3-22b-distilled-lora-384.safetensors` (rank-384 distilled LoRA used by the `pro` variant).
- **Approx size:** ~57 GB combined. The main fp8 checkpoint is roughly 22 GB on its own; the distilled LoRA at rank 384 is substantially larger than a typical LoRA because it carries enough capacity to materially change the model's output (closer to a model delta than a stylistic adapter).

### LTX-2.5 22B (default, fast)

- **HuggingFace:** `Lightricks/LTX-2.5` (gated; split pack).
- **Licence:** LTX-2.x Community License. Free for commercial use under $10M
  annual revenue; a paid licence is required above that. Read the terms.
- **Files:** `diffusion_models/ltx-2.5-22b-distilled-transformer-nvfp4.safetensors`,
  `text_encoders/gemma4-12b-with-proj-ltx-2.5-bf16.safetensors`, the conv video
  VAE and audio VAE, and `latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors`.
  These are the exact names in `comfyui-loovie/workflows/ltx25_*.json` and
  `docker/models.manifest`.
- **Modes:** t2v, i2v, fl2v, ref2v (ingredients), edit, retake, extend,
  motion and upscale, with synchronized audio and camera-move prompt
  conditioning; pro is
  still served by the LTX 2.3 legacy workflows until a 2.5 pro graph lands.
- **Advanced modes:** the shipped `ltx25-{edit,retake,extend,motion}-fast`
  graphs condition on a source clip with ComfyUI's core `LTXVAddGuide` node.
  `ref2v` composes up to four ingredient images into one reference sheet with
  `LoovieReferenceSheet`, repeats the sheet across the clip and applies the
  Ingredients IC-LoRA (`ltx-2.3-22b-ic-lora-ingredients-0.9.safetensors`,
  strength 1.3) through `LoraLoaderModelOnly`. The 2.5 adapter is preferred
  when your HuggingFace account has access to
  `Lightricks/LTX-2.5-22b-IC-LoRA-Ingredients`; swap the `lora_name` in the
  graph. An installed LTXVideo IC-LoRA (union control, ingredients,
  colourisation, …) can also be added through `LoovieLoraStack` for stronger
  identity or structure control on the other modes.
- **Planning VRAM:** 24 GB minimum, 32 GB recommended.
- **ComfyUI:** native LTX 2.5 templates; the shipped `ltx25_*` graphs are
  API-format with the Loovie node injection and were validated on a GB10.

### Pika H3 Flex (MiniMax H3)

- **HuggingFace:** `Pika-Labs/Pika-H3-Flex` adapters + `Comfy-Org/MiniMax-H3`
  base files. Gated/community licence applies to the adapters.
- **Licence:** MiniMax H3 Community License. It has territorial and
  commercial-use conditions; read it before selling outputs.
- **Files:** `minimax_h3_fl2va_pruned_fp8_scaled.safetensors` and
  `minimax_h3_ref2va_pruned_fp8_scaled.safetensors` (20 GB each),
  `qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors` (15.7 GB),
  `minimax_h3_video_vae_fp16.safetensors`,
  `minimax_h3_audio_vae_fp32.safetensors`, and the Pika adapters
  (`pika_h3_flex_fl2va/ref2va_comfy_bf16`, turbo 4-step, HD 8-step; ~2–4 GB).
- **Modes:** t2v, i2v, fl2v, ref2v (up to 9 images, 3 videos, 3 audio clips),
  and extend. Extend continues a source clip before its start or after its end,
  with the nearest frames and their audio anchored through `MiniMaxH3AddGuide`.
  Sources of any frame rate are resampled to 24 fps. Up to 3 s of context can be
  requested; the model reads at most 56 frames (2.33 s). The context is trimmed
  from the result, so the file holds only the new footage. Its length is rounded
  to whole 17-frame steps (5 s becomes 4.96 s). Extend also takes up to 9
  reference images on the Ref2VA checkpoint, so a referenced character can enter
  in the continuation.
  Local output is 384p / 480p / 540p / 768p (16:9, 9:16, 4:3, 3:4, 1:1),
  5–15 s, 24 fps, `17n + 5` frames, with audio.
- **Variants:** Pika's official 6-step, a 4-step turbo distill (draft quality),
  and an 8-step HD recipe (an FL2VA adapter, also used by the ref2v and
  extend-with-references graphs). The reference graphs use
  `MiniMaxH3ImageToVideo` + `LoraLoaderModelOnly`; `ref2v` uses
  `MiniMaxH3ReferenceToVideo` through the `LoovieH3ReferenceToVideo` adapter
  so the graph carries exactly the references the request supplied (0–9).
- **Planning VRAM:** 24 GB minimum with the low-VRAM attention nodes, 32 GB
  recommended; Pika's own reference run used ~66–69 GB on an H100 for a 5 s
  480p clip, and 9 references add several GB.
- **ComfyUI:** shipped `pika-flex-{t2v,i2v,fl2v,ref2v}-{official,turbo}.json`
  and `pika-flex-{t2v,i2v,fl2v,ref2v}-hd.json`, plus
  `pika-flex-extend-{official,turbo,hd}.json` (FL2VA) and
  `pika-flex-extend-ref2v-{official,turbo,hd}.json` (Ref2VA with reference
  images). The official adapters come from
  `Comfy-Org/MiniMax-H3`; the turbo/HD adapters come from
  `Pika-Labs/Pika-H3-Flex-Turbo-LoRA`.

### CodecOPSD H3 Ref2VA (Pika H3 Flex acceleration)

- **Purpose:** reference-to-video acceleration for `pika-flex`. CodecOPSD
  prunes redundant condition tokens with an H.264 pass and adapts the model to
  the pruned pattern with a small LoRA, for roughly 1.9x faster denoising on
  average and up to 8.4x with many references. See
  [`H3-ACCELERATIONS.md`](H3-ACCELERATIONS.md) for the method and numbers.
- **HuggingFace:** [`HikariDawn/CodecOPSD-H3-Ref2VA`](https://huggingface.co/HikariDawn/CodecOPSD-H3-Ref2VA)
  (LoRA) + `Comfy-Org/MiniMax-H3` (INT8 convrot Ref2VA checkpoint, shared text
  encoder and VAEs).
- **Licence:** the **CodecOPSD code is research-only**; commercial use needs a
  licence from its authors. The LoRA weights and the INT8 checkpoint are
  MiniMax H3 derivatives under the **MiniMax H3 Community License**, including
  its territory limits (not EU/UK/South Korea/US without authorization). Read
  both before selling outputs.
- **Files:** `minimax_h3_ref2va_pruned_int8_convrot.safetensors` (~21 GB),
  `codecopsd_minimax_h3_ref2va.safetensors` (~2.6 GB), plus the shared
  `qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors`,
  `minimax_h3_video_vae_fp16.safetensors` and
  `minimax_h3_audio_vae_fp32.safetensors` already pulled by `pika-flex`.
- **Modes:** reference-to-video only (up to 9 images, 3 videos, 3 audio clips).
  Same 384p / 480p / 540p / 768p, 5-15 s, 24 fps, `17n + 5` frames, with audio.
- **Variants:**
  - **CodecOPSD** (standard): Pika 6-step adapter plus CodecOPSD LoRA, codec
    pruning `default` (adaptive drop), VLM drop on, references sized as
    CodecOPSD trained. Graph `pika-flex-ref2v-codecopsd.json`.
  - **CodecOPSD Extra:** the standard graph plus **TAEH3** reference encode,
    **Sol-H3-VAE** decode, **Sol-Attn** block-sparse attention and
    **SageAttention** (when the `sageattention` package is installed), with an
    `lcm` sampler on the 6-step CodecOPSD sigmas and the fast GPU save. Graph
    `pika-flex-ref2v-codecopsd-extra.json`.
  - **CodecOPSD Video:** the standard graph with **priority pruning at 90 %**
    for reference videos, the setting behind the website's 8.4-8.9x demos.
    Fastest, but more drift; meant for drafting. Graph
    `pika-flex-ref2v-codecopsd-video.json`.
- **Planning VRAM:** same as `pika-flex`, 24 GB minimum / 32 GB recommended;
  token pruning lowers activation memory, so a reference-heavy request may fit
  where the stock graph would not.
- **Download:** `LOOVIE_KIND=videos LOOVIE_MODELS=pika-flex bash docker/download_models.sh`.
  Extra adds `taeh3.safetensors` (23 MB, `vae_approx/`, from `Kijai/MiniMax-H3-TAE`)
  and `minimax_h3_sol_vae_fp16.safetensors` (~3.6 GB, `vae/`).
- **ComfyUI:** requires the
  [`ComfyUI-CodecOPSD`](https://github.com/Kiteretsu77/CodecOPSD) custom-node
  pack in `custom_nodes/`. Without the pack, the CodecOPSD variants fail with an
  install hint while every other workflow keeps loading. Extra's Sol-Attn and
  SageAttention fall back to dense attention when the kernel/package is absent;
  install `sageattention` for the full speed-up.

  ```sh
  cd ComfyUI/custom_nodes
  git clone https://github.com/Kiteretsu77/CodecOPSD.git /tmp/CodecOPSD
  git -C /tmp/CodecOPSD checkout bae7954c77f23c68a7d07f569b9525136d8341bb
  cp -r /tmp/CodecOPSD/comfyui ComfyUI-CodecOPSD
  pip install -r ComfyUI-CodecOPSD/requirements.txt
  rm -rf /tmp/CodecOPSD
  ```

### LongCat Video Avatar 1.6 (Meituan)

- **Purpose:** audio-driven talking video. One start picture plus one clean
  speech clip produce a lip-synced video **as long as the speech**; the speech
  is muxed into the mp4. There is also a no-picture mode upstream, but the
  reference graph always takes the start picture.
- **HuggingFace:** [`PedroMarinhoDev/LongCat-Video-Avatar-1.6-ComfyUI`](https://huggingface.co/PedroMarinhoDev/LongCat-Video-Avatar-1.6-ComfyUI)
  (INT8 transformer, DMD + OPSD LoRAs, Whisper encoder) + `Comfy-Org/LongCat-Video-Avatar`
  (UMT5 XXL text encoder, Wan 2.1 VAE). Upstream:
  [`meituan-longcat/LongCat-Video-Avatar-1.6`](https://huggingface.co/meituan-longcat/LongCat-Video-Avatar-1.6).
- **Licence:** MIT for the weights per the ComfyUI repack. The upstream release
  may add its own terms; read its model card before commercial use.
- **Files:** `longcat_video_avatar_1.6_int8_convrot.safetensors` (~15 GB),
  `longcat_video_avatar_1.6_{dmd,opsd}_lora_bf16.safetensors` (~1.6 GB each),
  `whisper_large_v3_encoder_fp16.safetensors` (~1.2 GB),
  `umt5_xxl_int8_convrot.safetensors` (~5.3 GB) and `wan_2.1_vae.safetensors`
  (~0.24 GB). Wan 2.1 UMT5/VAE files you already have are byte-identical.
- **Modes:** reference-to-video only (`ref2v`): one reference picture (the
  person) and one reference audio (the speech). The graph ignores the request's
  duration; the speech length decides the clip length.
- **Duration:** the manifest advertises a nominal **4-30 s** window because the
  contract requires a non-empty list. The floor is one 93-frame (3.72 s)
  segment; 30 s is about ten segments at 480p, which fits the 30-minute task
  budget on the reference GPU. Longer speech still renders segment by segment,
  but can outrun that timeout.
- **Recipe:** distilled 8 steps with the DMD + OPSD LoRA mix, cfg 1, `euler`,
  25 fps, 93-frame segments that each continue from the last 13 frames.
- **Planning VRAM:** 16 GB minimum, 24 GB recommended for 480p. Long videos
  stream segment by segment, so length costs disk rather than RAM.
- **Download:** `LOOVIE_KIND=videos LOOVIE_MODELS=longcat-avatar-1.6 bash docker/download_models.sh`.
- **ComfyUI:** requires the
  [`ComfyUI-LongCat-Avatar`](https://github.com/PedroMarinhoDev/ComfyUI-LongCat-Avatar)
  custom-node pack (no extra Python packages) and ComfyUI 0.44+ with
  `AudioEncoderLoader`. The shipped graph is
  `longcat-avatar-1-6-distilled.json`. Install:

  ```sh
  cd ComfyUI/custom_nodes
  git clone https://github.com/PedroMarinhoDev/ComfyUI-LongCat-Avatar.git
  git -C ComfyUI-LongCat-Avatar checkout 31fbd2209aeaa4c81534a23266f635832336d211
  ```

### HyperFlow H3 Flash (MiniMax H3 distill)

- **HuggingFace:** [`VideoRebirthAI/hyperflow-h3-flash`](https://huggingface.co/VideoRebirthAI/hyperflow-h3-flash)
  (GGUF transforms) + `Comfy-Org/MiniMax-H3` for the shared text encoder and
  VAEs. The **full 8-step HyperFlow LoRA** on the 31B base H3 is a separate
  model (`VideoRebirthAI/hyperflow`) and runs on the official diffusers
  pipeline, **not** in ComfyUI; this catalogue entry is the compressed 14B
  Flash model only.
- **Licence:** MiniMax H3 Community License. It has territorial and
  commercial-use conditions; read it before selling outputs. The licence
  excludes the EU, UK, South Korea and the US without MiniMax's prior
  authorization.
- **Files:** `minimax_h3_fl2va_hyperflow_flash_14b-Q4_K_M.gguf` (~9.1 GB),
  `minimax_h3_ref2va_hyperflow_flash_14b-Q4_K_M.gguf` (~9.2 GB), plus the
  shared `qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors` (15.7 GB),
  `minimax_h3_video_vae_fp16.safetensors` and
  `minimax_h3_audio_vae_fp32.safetensors` from `Comfy-Org/MiniMax-H3`.
- **Modes:** t2v, i2v, fl2v, ref2v (up to 9 images, 3 videos, 3 audio clips).
  384p / 480p / 540p / 768p, 5–15 s, 24 fps, `17n + 5` frames, with audio.
- **Recipe:** three variants sharing one checkpoint: **Fast** (4-step,
  draft), **Flash** (6-step, default) and **HQ** (8-step). No CFG
  (`cfg = 1`).
- **Planning VRAM:** 24 GB minimum, 32 GB recommended. The Q4_K_M Flash
  transformer is ~9 GB instead of the ~20 GB full H3 DiT, but the shared
  text encoder/VAEs dominate the footprint.
- **Download:** `LOOVIE_KIND=videos LOOVIE_MODELS=hyperflow-h3-flash bash docker/download_models.sh`
  fetches both GGUFs and the shared H3 encoder/VAEs. A missing GGUF is the
  usual cause of `BYO_MODEL_FILES_MISSING` on the `ref2v` or `fl2v` modes.
- **ComfyUI:** needs `ComfyUI-GGUF` and
  [`ComfyUI-HyperFlow-Flash`](https://github.com/Video-Rebirth/ComfyUI-HyperFlow-Flash)
  (`HyperFlowGGUFLoader` + `HyperFlowSigmas`). The shipped
  `hyperflow-h3-flash-{t2v,i2v,fl2v,ref2v}-{fast,flash,hq}.json` graphs use
  the same `Loovie*` nodes as the Pika H3 workflows. Requires ComfyUI >= 0.43.0;
  the repo's Docker/quickstart pin is now `v0.46.4`, which covers both H3
  families (0.45.0 is the floor for MiniMax H3 Image) and Pruna's Qwen DWD
  nodes (0.46 floor).

### Singularity V3 × 10ErosMax (MiniMax H3 PRISM merge)

- **Purpose:** a community merge of DataifyResearch's
  `Minimax-h3_Singularity_V3` and TenStrip's `10Eros-Max` H3 ref2va
  checkpoints, baked with LightX2V TurboFusion 8-step. It ships as a
  single INT8 convrot diffusion model with no adapter to stack.
- **HuggingFace:** [`OliviaRossi/Minimax-H3-SingularityV3-x-10ErosMax-Ref2VA`](https://huggingface.co/OliviaRossi/Minimax-H3-SingularityV3-x-10ErosMax-Ref2VA)
  and `Comfy-Org/MiniMax-H3` for the shared text encoder and VAEs.
- **Licence:** MiniMax H3 Community License. It inherits the same territory
  limits (not EU/UK/South Korea/US without authorization) and commercial
  conditions as H3; check the upstream model card before use.
- **Files:** `Minimax-h3_SingularityV3_x_10ErosMaxRaw_ref2va_TurboFusion8s_pruned_int8_convrot.safetensors`
  (~21 GB), plus the shared `qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors`,
  `minimax_h3_video_vae_fp16.safetensors` and
  `minimax_h3_audio_vae_fp32.safetensors` from `Comfy-Org/MiniMax-H3`.
- **Modes:** t2v and ref2v (up to 9 images, 3 videos, 3 audio clips). 384p /
  480p / 540p / 768p, 5–15 s, 24 fps, `17n + 5` frames, with audio.
- **Recipe:** one `turbo-fusion` variant: 8 steps, `euler`, simple scheduler,
  video/audio shift 12/3, no extra LoRA. Do not stack Pika Flex or other
  Turbo LoRAs on top; TurboFusion is already baked in.
- **Planning VRAM:** 24 GB minimum, 32 GB recommended.
- **Download:** `LOOVIE_KIND=videos LOOVIE_MODELS=singularity-v3 bash docker/download_models.sh`
  fetches the INT8 merge and the shared H3 encoder/VAEs.
- **ComfyUI:** core H3 nodes (0.43.0+), no extra custom-node pack. The shipped
  `singularity-v3-{t2v,ref2v}-turbo-fusion.json` graphs use the same
  `Loovie*` nodes as the Pika H3 workflows.

### Gemma-3 12B text encoder (fp8 scaled)

- **Purpose:** text encoder used by LTX-2.3. Without it, the video model cannot tokenise prompts.
- **HuggingFace repo:** [`Comfy-Org/ltx-2`](https://huggingface.co/Comfy-Org/ltx-2) (`split_files/text_encoders/...` path in the manifest).
- **Upstream:** [Google Gemma](https://huggingface.co/google/gemma-3-12b-it).
- **Licence:** Google [Gemma Terms of Use](https://ai.google.dev/gemma/terms). **Gated on HuggingFace**, accept on the upstream repo page while logged in before downloading. Read the terms; Gemma has its own acceptable-use policy.
- **Approx size:** ~12 GB.

### LTX-2.3 spatial upscaler (pro tier)

- **Purpose:** spatial upscaling stage used by the LTX-2.3 pro variants.
- **HuggingFace repo:** [`Lightricks/LTX-2.3`](https://huggingface.co/Lightricks/LTX-2.3).
- **Licence:** Lightricks LTX community licence (same as the main LTX checkpoint).
- **Approx size:** ~1 GB.

### RealESRGAN x2plus

- **Purpose:** ESRGAN-class pixel-space 2× refiner used at the end of the LTX-2.3 pro pipeline.
- **HuggingFace repo:** [`2kpr/Real-ESRGAN`](https://huggingface.co/2kpr/Real-ESRGAN).
- **Licence:** BSD-3-Clause (academic-friendly, broad commercial reuse allowed).
- **Approx size:** ~64 MB.

## Sound effects

### Stable Audio 3 Small SFX

- **Role:** short text-to-sound-effect and ambience renders (`t2s`, 1–60
  seconds) from a single prompt and optional negative prompt.
- **Files:** `checkpoints/stable_audio_3_small_sfx.safetensors` plus
  `text_encoders/t5gemma_b_b_ul2.safetensors`.
- **Workflow:** `workflows/stable_audio_3_sfx_small.json` (8-step LCM, MP3
  320 kbps output).
- **Planning VRAM:** 4 GB minimum, 8 GB recommended.

### MOSS SoundEffect v2

- **Role:** alternative text-to-sound-effect model (`t2s`, 1–30 seconds at
  48 kHz) for the same SFX endpoints. Optional: Stable Audio 3 stays the
  default.
- **Upstream:** [OpenMOSS/MOSS-TTS](https://github.com/OpenMOSS/MOSS-TTS)
  (`moss_soundeffect_v2`), weights
  [`OpenMOSS-Team/MOSS-SoundEffect-v2.0`](https://huggingface.co/OpenMOSS-Team/MOSS-SoundEffect-v2.0)
  (downloaded on first use, ~1.4B parameters).
- **Licence:** Apache-2.0.
- **Install:** not on PyPI. `pip install -e /path/to/MOSS-TTS/moss_soundeffect_v2`
  inside the ComfyUI environment. Its pinned `transformers`/`diffusers` can
  conflict with ComfyUI's own stack, so install it only if you want this model.
  Until it is installed the model is left out of `/loovie/capabilities`.
- **Workflow:** `workflows/moss_soundeffect_v2_sfx.json` (20-step flow
  matching, MP3 320 kbps output).
- **Planning VRAM:** 6 GB minimum, 12 GB recommended.

## Music generation

### YuE2 3B

- **Purpose:** text-to-music for the `t2m` capability. Renders a full song
  (vocals + accompaniment) from a style prompt and optional lyric sheet, or
  instrumental, up to `maxDurationSeconds`.
- **HuggingFace repo:** [`Comfy-Org/YuE2`](https://huggingface.co/Comfy-Org/YuE2)
  (`checkpoints/yue2_3b_int8_convrot.safetensors` path in the manifest).
- **Upstream:** [Multimodal Art Projection / YuE](https://github.com/multimodal-art-projection/YuE).
- **Licence:** **CC BY-NC 4.0** with an additional individual-creator
  permission. Read the [MODEL_LICENSE](https://github.com/multimodal-art-projection/YuE/blob/main/MODEL_LICENSE).
  **This model is a deliberate exception to the "free for commercial use" bar
  below.** The individual-creator permission lets a person generating on their
  own machine use the model and monetise their own outputs; it does **not**
  grant commercial use by a company. This is why YuE2 ships as a **reference
  workflow for the user's own BYO server** and is not served from
  Loovie-operated infrastructure.
- **Files:** `yue2_3b_int8_convrot.safetensors`.
- **Approx size:** ~3.7 GB.
- **Instrumental is best effort.** YuE2 is a song model: it writes a vocal
  melody whether or not the lyric sheet has words, so an instrumental render
  can still come back with wordless (or invented) vocals. The reference graph
  does what upstream's own instrumental recipe does
  ([`skills/yue2-music/instrumental`](https://github.com/multimodal-art-projection/YuE/tree/main/skills/yue2-music/instrumental)):
  it drops the lyric sheet, skips the ABC plan (off mode) and folds
  `Instrumental, …, no vocals, no singing, no choir, no spoken words` into the
  style. Upstream's own summary records `absence_of_vocals_checked: false` for
  that path. A render that must be reliably wordless needs an instrumental
  LoRA (for example Mothersuperior's 279 MB YuE2 adapter) loaded in front of
  the checkpoint, which this reference workflow does not ship.
- **Duration is a cap, not a target.** `maxDurationSeconds` bounds the sampling
  budget (25 semantic tokens per second); sampling stops as soon as the model
  writes the song's end token, so a song whose structure finishes early ends
  well before the requested length.

### ACE Music v1 Flash

- **Purpose:** text-to-music for the `t2m` capability. Writes a full song with
  vocals or an instrumental from a caption and optional lyric sheet, up to
  600 s (10 minutes) of 48 kHz stereo, in 30 languages.
- **HuggingFace repo:** [`Comfy-Org/ACE-Music-V1-Flash`](https://huggingface.co/Comfy-Org/ACE-Music-V1-Flash)
  (`checkpoints/ace_music_v1_flash_int8_convrot.safetensors` path in the
  manifest; the upstream weights are
  [`ACE-Music/ACE-Music-V1-Flash`](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash)).
- **Upstream:** [ACE Music / TimeDomain](https://github.com/ACE-Music/ACE-Music-V1-Flash),
  [project page](https://acemusic.ai/acemusic-v1-flash/).
- **Licence:** [ACE Music v1 Flash Community License Agreement](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash/blob/main/LICENSE)
  (Copyright © 2026 TimeDomain, Inc.). Commercial use is permitted, but: a
  service whose main purpose is generating music needs a **separate written
  licence**; annual revenue above **USD 500,000** must be reported within 30
  days; and any product or service that uses the model must show an
  **"ACE Music" link to <https://acemusic.ai>**. The language model derives from
  Qwen3.5-2B-Base (Apache-2.0); the rest is under the community licence. Read
  the agreement before operating it for others.
- **Files:** `ace_music_v1_flash_int8_convrot.safetensors` (one checkpoint that
  carries the language model, DiT and audio decoder; `CheckpointLoaderSimple`
  exposes it as MODEL + CLIP + VAE).
- **Approx size:** ~6.9 GB.
- **Capabilities:** vocals + accompaniment or instrumental, 30 languages,
  editable ABC score and YAML plan (bpm / key / metre / language), and a
  15-step `ab3` sampling recipe. The ComfyUI graph generates the score with
  `AceMusicFlashGenerateABC`, turns it into music tokens + conditioning with
  `TextEncodeAceMusicFlash`, then samples and decodes. An empty lyric sheet is
  the instrumental path.
- **Score-driven cover:** the `cover` variant skips the ABC writer and feeds a
  caller-supplied ABC score straight into `TextEncodeAceMusicFlash`, so the
  model follows that melody and chords (the `score` field on
  `/music/create`, advertised as `supportsScore`).
- **Song cover (`audio_url`):** when the SheetSage2 audio-cover workflow is
  registered, the model also advertises `supportsCover`. A request carrying an
  `audio_url` (a public http(s) link to the source song) runs the
  `ace-music-flash-cover-audio` graph: `LoovieCoverAudio` downloads the song,
  SheetSage2 transcribes it into a full ABC score, and ACE Music follows that
  score while the style prompt and lyrics describe the new arrangement. The
  source recording is only transcribed to notation; no vocal timbre or
  reference-audio embedding is reused.
- **Not available here:** reference-audio / timbre cover, retake, section
  repaint, stem separation and voice clone. The upstream `acemusic` program can
  cover from a song and retake, but it is a separate runtime; these ComfyUI
  nodes expose none of those inputs, and the open Flash model documents no
  repaint, stems or voice cloning.
- **Planning VRAM:** 8 GB minimum, 16 GB recommended.
- **ComfyUI requirement:** the `AceMusicFlash*` nodes landed after
  `v0.48.2`; the Docker image and quickstart pin the support commit until a
  tagged release includes them.

### SheetSage2 (audio → ABC, cover stage)

- **Purpose:** transcribe a source recording into an ABC lead sheet that ACE
  Music v1 Flash can follow for a cover. It is an audio encoder node
  (`SheetSage2AudioToABC`), not a standalone model selector in the app.
- **HuggingFace repos:** [`m-a-p/MERT-v2-FullSong`](https://huggingface.co/m-a-p/MERT-v2-FullSong)
  (encoder) + [`m-a-p/SheetSage2`](https://huggingface.co/m-a-p/SheetSage2)
  (LoRA adapter + decoder).
- **Licence:** **CC BY-NC 4.0** for both weight sets. Non-commercial only; no
  individual-creator waiver. See SheetSage2's `LICENSE` and
  `THIRD_PARTY_NOTICES.md`.
- **Files:** `sheetsage2_bf16.safetensors` under `audio_encoders/` (~1.4 GB).
  ComfyUI loads it through `AudioEncoderLoader`. The manifest downloads the
  merged single-file checkpoint from Comfy-Org's YuE2 repack
  (`Comfy-Org/YuE2/audio_encoders/sheetsage2_bf16.safetensors`), because
  upstream `m-a-p` publishes the encoder and LoRA/decoder as two separate
  repos. To build the same file yourself from the `m-a-p` sources instead, run
  `comfyui-loovie/scripts/build_sheetsage2.py` with ComfyUI's Python
  environment (needs `torch` and `safetensors`):

  ```sh
  python comfyui-loovie/scripts/build_sheetsage2.py --models-root /path/to/ComfyUI/models
  ```

- **Graph wiring:** `LoovieCoverAudio` (downloads `audio_url`) →
  `SheetSage2AudioToABC` (`mode: "full"`) → `TextEncodeAceMusicFlash.abc` in
  `workflows/ace_music_flash_cover_audio.json`.

## Speech generation

### VoxCPM2

- **Role:** text-to-speech for the `t2sp` capability, with two variants:
  `design` (build a voice from a written description) and `clone` (copy the
  timbre of one reference clip, with an optional style note).
- **Upstream:** [OpenBMB/VoxCPM](https://github.com/OpenBMB/VoxCPM), weights
  [`openbmb/VoxCPM2`](https://huggingface.co/openbmb/VoxCPM2).
- **Licence:** Apache-2.0 (code and weights). Permissive; keep the notice.
- **Install:** not part of the base image. `pip install voxcpm` inside the
  ComfyUI environment; the weights download on first use. The node imports it
  lazily, so a server without it still boots and serves every other model, and
  speech is left out of `/loovie/capabilities` until it is installed.
- **Workflows:** `workflows/voxcpm2_tts_design.json` and
  `workflows/voxcpm2_tts_clone.json`, fed by `LoovieSpeechInput` and rendered by
  `LoovieVoxCPMTTS`.
- **Request fields:** `prompt` (the text to read), `voice` (a description for
  design, a style note for clone), `reference_audio_urls` (exactly one clip for
  the `clone` variant, refused for `design`), `duration` and `seed`.
- **Consent:** clone only a voice the caller owns or has permission to use, and
  handle the reference clip as personal data.
- **Planning VRAM:** 8 GB minimum, 12 GB recommended (~2B parameters).

## Disk budget

These are **downloaded sizes**. Add roughly 5 to 10 GB of headroom for ComfyUI's cache, intermediate decoded outputs, swap files, and OS overhead. Plan a real disk budget that's higher than the downloaded total, especially on cloud-rented disks where you can't grow the volume on demand.

| `LOOVIE_KIND` | Downloaded | Plan for at least |
|---|---|---|
| `images` (Qwen-Image + Ideogram bundles) | ~119 GB | 130 GB |
| `images` + MiniMax H3 Image (shares the H3 encoder) | ~61 GB | 70 GB |
| `videos` (LTX-2.3 main + LoRA + Gemma encoder + upscaler + ESRGAN) | ~70 GB | 80 GB |
| `videos` + Pika H3 Flex + HD | ~166 GB | 180 GB |
| `videos` + Pika H3 Flex + HD + HyperFlow H3 Flash | ~191 GB | 210 GB |
| `music` (YuE2 3B int8 + ACE Music v1 Flash + SheetSage2 encoder) | ~13 GB | 18 GB |
| `sfx` (Stable Audio 3 Small SFX + T5Gemma) | ~3.4 GB | 8 GB |
| `all` (current video manifest + image + audio) | ~269 GB | 292 GB |

Per-file approximate sizes used above: Ideogram 4.6 INT8 bundle ~19 GB (backbone + Qwen3-VL encoder + VAE), LTX-2.3 22B main fp8 ~22 GB, LTX-2.3 22B distilled LoRA ~35 GB, Gemma-3 12B fp8 ~12 GB, LTX-2.3 spatial upscaler ~1 GB, RealESRGAN ~64 MB, Pika H3 base + adapters ~46 GB, HyperFlow H3 Flash Q4_K_M transformers ~18 GB plus the shared 15.7 GB text encoder and ~10 GB of VAEs, MiniMax H3 Image INT8 DiT + image VAE ~22 GB (the Qwen3-VL encoder is the shared 15.7 GB H3 one), YuE2 3B int8 ~3.7 GB, ACE Music v1 Flash INT8 ~6.9 GB, SheetSage2 encoder ~1.4 GB. These are rough figures from Comfy-Org's published builds; the exact bytes on disk depend on which point release of each repo you fetch. The truthful source of truth is what HuggingFace serves to your token; treat the numbers above as planning aids, not contracts.

## Adding a new model in a PR

If your workflow contribution ([`80-adding-a-workflow.md`](80-adding-a-workflow.md)) introduces a new model:

1. **Add a row to this file** with: purpose, HuggingFace repo, upstream link, licence name, gated yes/no, approx size.
2. **Add the manifest entry** in [`docker/models.manifest`](../docker/models.manifest) so the downloader picks it up.
3. **Update the disk budget table above.**
4. **Read the upstream licence yourself** and confirm it is OK for inclusion. The bar is roughly: free for commercial use, no "research only" or "non-commercial" clauses, HuggingFace gating is OK as long as the model is publicly accessible after acceptance. **Non-commercial exceptions** ship as BYO reference workflows only, because the user runs them on their own machine: YuE2 (CC BY-NC 4.0 + individual-creator permission, which does not authorise company-operated serving) and the optional SheetSage2/MERT-v2-FullSong song-cover stage (CC BY-NC 4.0, no individual waiver).
5. **Open a [Workflow contribution](https://github.com/looviehq/loovie-community/issues/new?template=workflow_contribution.yml)** so a maintainer can sign off on the licence interpretation before you do the engineering.

## Common questions

**Why are the models packaged under `Comfy-Org/*` instead of their upstream repos?**

Because Comfy-Org ships single-file fp8-scaled variants that ComfyUI can load directly. The upstream repos publish sharded `.safetensors.index.json` sets that need a merge step before they work in ComfyUI's `CLIPLoader`. Pulling from `Comfy-Org/*` skips that step.

**Can I swap in different weights without changing the workflow?**

Sometimes. If the architecture is the same (e.g. another fp8-scaled Gemma-3 12B variant), drop it into the same target subdir and ComfyUI will pick it up. If the architecture differs, you also need to edit the workflow JSON to match.

**Does Loovie cache or proxy these models?**

No. Every download goes directly from your server to HuggingFace. Loovie has nothing to do with the bandwidth or the timing.

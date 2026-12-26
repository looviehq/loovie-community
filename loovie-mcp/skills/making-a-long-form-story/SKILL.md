---
name: making-a-long-form-story
description: "Use when the user wants a multi-clip or one-minute story video from their own Loovie BYO server (Pika H3 Motion Context Story). Covers checking capabilities, submitting generate_story, polling long-running story tasks, and showing the finished movie."
---

# Making a long-form story on a BYO server

This skill handles a **self-hosted Loovie BYO server** whose MCP tools come
from `loovie-byo-mcp` and whose capabilities include a `models.stories` group
with the `generate_story` tool. It is not for the hosted Loovie MCP tools.
If `generate_story` is not in the tool list, tell the user their BYO server
does not advertise H3 Motion Context Story and fall back to `generate_video`
only if they want a single shot instead.

## Hard rules

1. **Check the tool exists first.** Call `refresh_capabilities` when the
   server may have just been upgraded, then confirm `generate_story` is
   available. Never invent a story model id, variant, resolution or
   duration; use what `loovie_capabilities` / the tool schema advertises.
2. **Story tasks are long.** Never wait synchronously for a one-minute story
   with a short timeout. Call `generate_story(..., wait=false)` to get a
   `taskId`, then poll `wait_for_task(task_id, kind="stories",
   timeout_seconds=300)` repeatedly until `state` is `success` or `failed`.
   A timeout is not failure: keep polling the same `taskId`.
3. **Never start a duplicate while one is running.** If a previous story
   task is still processing, wait for it or ask before starting another.
4. **Surface clips as they land.** `get_task_status` and `wait_for_task`
   responses list completed clips with URLs in `clips`. When a new clip URL
   appears, share it (or download it if the user asked for local files) without
   waiting for the whole story; a `wait_for_task` timeout still returns the
   clips ready so far.
5. **Quote the server's words.** Report the `failMsg` and `fail_code` on
   failure; do not guess. On success surface the returned movie URL and the
   individual clip URLs as clickable links.
6. **Keep the user oriented during long runs.** After each wait cycle say
   which task is running, progress if reported, which clip URLs are now ready,
   and that clips are being written and rendered; do not spam every poll.
7. **No credits.** BYO generation is free at the Loovie layer. Never quote
   or mention credit costs for BYO tools.

## Playbook

1. **Confirm capability.**
   - Refresh if needed: `refresh_capabilities()`.
   - If `generate_story` is missing, explain the server has no story
     capability enabled (check `h3_story.enabled` in `config.yaml` on the
     server) and stop.

2. **Turn the user's request into arguments.**
   - `prompt`: the story idea or premise in the user's words, enriched only
     with useful tone/genre detail. This is an idea, not a shot prompt; the
     server's LLM plans beats, dialogue and each clip's prompt.
   - `duration`: total seconds. "One minute" = `60`; "30 seconds" = `30`.
     Stay within the tool schema's `minimum`/`maximum`; clamp only if the
     user accepts a shorter maximum or mention the limit.
   - `aspect_ratio`: default to `16:9` for landscape unless the user asks
     vertical (`9:16`) or another advertised ratio.
   - `variant`: omit to use the server default (normally `official` for best
     quality). Use `turbo` only when the user explicitly asks for speed or a
     draft.
   - `resolution`: omit unless the user asks or the schema requires it.
   - `seed`: omit / `-1` unless the user wants reproducibility.

3. **Start it without blocking.**
   Call `generate_story` with `wait=false`. Capture the returned `taskId`.
   Tell the user the story is running and roughly how many minutes it may
   take for the requested duration on a local GPU.

4. **Poll until terminal.**
   Loop `wait_for_task(task_id=..., kind="stories", timeout_seconds=300)`.
   On a timeout result, share any newly listed clip URLs and call
   `wait_for_task` again with the same id. On `success`, the result includes
   the movie URL plus each clip URL as resource links. On `failed`, report
   `failCode` / `failMsg` (and any completed clips listed) and suggest
   checking the server's logs and that the managed/external Story LLM and
   Nexus nodes are healthy.

5. **Deliver.**
   Present the finished movie URL and individual clip URLs as markdown links
   (and inline preview if your client supports it). Mention the duration
   requested and that the movie joins the chained clips.

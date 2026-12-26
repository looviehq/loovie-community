# Loovie BYO MCP

An MCP server in front of the [Loovie BYO server contract](../../openapi/loovie-server.openapi.yaml). It turns a self-hosted generation server (ComfyUI reference, the minimal FastAPI example, or your own implementation) into MCP tools an agent can drive.

`/loovie/capabilities` is the source of truth: only the tools for advertised modalities are registered, and each tool's fields (models, modes, variants, resolutions, durations, reference limits, camera motions, audio support) are derived from the models the server reports.

## Quick start

```sh
# stdio, pointed at a local BYO server
uvx --from loovie-byo-mcp loovie-byo-mcp --url http://127.0.0.1:8188

# or Streamable HTTP on 127.0.0.1:8189/mcp
uvx --from loovie-byo-mcp loovie-byo-mcp-http --url http://127.0.0.1:8188
```

Environment variables: `LOOVIE_BYO_URL` (default `http://127.0.0.1:8188`), `LOOVIE_API_TOKEN` (optional on loopback; required for remote servers), `LOOVIE_BYO_JOB_TIMEOUT` (default 900s; story runs often need the non-blocking `wait=false` + `wait_for_task` flow), `LOOVIE_BYO_MCP_PORT` (HTTP mode). CLI flags mirror these: `--url`, `--token`, `--job-timeout`, `--poll-interval`, `--timeout`.

## Client setup

Full per-client instructions live in [docs/95-mcp.md](../../docs/95-mcp.md). The common entries:

```sh
# Claude Code (stdio)
claude mcp add loovie-byo -- uvx --from loovie-byo-mcp loovie-byo-mcp --url http://127.0.0.1:8188

# Claude Code (Streamable HTTP)
claude mcp add --transport http loovie-byo http://127.0.0.1:8188/mcp
```

Claude Desktop (`claude_desktop_config.json`, stdio only):

```json
{
  "mcpServers": {
    "loovie-byo": {
      "command": "uvx",
      "args": ["--from", "loovie-byo-mcp", "loovie-byo-mcp", "--url", "http://127.0.0.1:8188"]
    }
  }
}
```

OpenCode (`~/.config/opencode/opencode.jsonc`, V2 uses `mcp.servers`):

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      "loovie-byo": { "type": "remote", "url": "http://127.0.0.1:8188/mcp" }
    }
  }
}
```

Remote HTTPS endpoints need the bearer token in a header (loopback callers do
not). Set `oauth: false` so OpenCode uses the static header instead of OAuth:

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      "loovie-byo": {
        "type": "remote",
        "url": "https://your-host/mcp",
        "oauth": false,
        "headers": { "Authorization": "Bearer {env:LOOVIE_API_TOKEN}" }
      }
    }
  }
}
```

Older OpenCode versions use `mcp.loovie-byo` directly with `enabled: true`.

For a self-hosted H3 Motion Context Story agent workflow, load the skill
`loovie-mcp/skills/making-a-long-form-story/SKILL.md` on the client side; MCP
only supplies the `generate_story` tool when the server advertises
`models.stories`. The hosted `npx @loovie/mcp` installer does not configure a
custom BYO endpoint or static token.

## Tools

Always available: `loovie_health`, `loovie_capabilities`, `refresh_capabilities`, `get_task_status`, `wait_for_task`, `upload_file`.

Registered when advertised by the server:

| Tool | Required capability |
|---|---|
| `generate_image` | `models.images` |
| `generate_video` | `models.ss_videos` |
| `generate_music` | `models.music` |
| `generate_sfx` | `models.sfx` |
| `generate_speech` | `models.speech` |
| `generate_story` | `models.stories` (optional H3 Motion Context Story extension) |

Generation tools block until the job finishes and stream MCP progress notifications. Pass `wait=false` to return a `taskId` immediately and resume with `wait_for_task`. Results come back as inline media for `data:` URIs, and as markdown plus a resource link for served URLs.

`generate_story` is long-running (one LLM write + clip render per story clip,
then movie assembly). Prefer `wait=false` followed by repeated
`wait_for_task(task_id=..., kind="stories", timeout_seconds=300)` calls until
terminal; a timeout just means the task is still processing. The result's
`resultJson` carries the final movie in `resultUrls` plus `clips`,
`storyTitle`, and `clipCount`. See [`docs/H3-STORY.md`](../../docs/H3-STORY.md) for the server extension.

## Embedded in ComfyUI

`comfyui-loovie` mounts the same server at `/mcp` when this package is installed:

```sh
pip install loovie-byo-mcp
```

The route shares the BYO server's bearer token (`LOOVIE_API_TOKEN`) and lifecycle. Result links use the address the client connected to, unless the server sets `LOOVIE_PUBLIC_URL`. Loopback callers may connect without a token; remote callers must send `Authorization: Bearer $LOOVIE_API_TOKEN` (and are refused when no token is configured on the server).

## Development

```sh
uv venv
uv pip install -e '.[dev]'
uv run pytest
```

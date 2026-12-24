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

Environment variables: `LOOVIE_BYO_URL` (default `http://127.0.0.1:8188`), `LOOVIE_API_TOKEN` (optional on loopback), `LOOVIE_BYO_JOB_TIMEOUT` (default 900s), `LOOVIE_BYO_MCP_PORT` (HTTP mode).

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

OpenCode (`~/.config/opencode/opencode.json`):

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "loovie-byo": { "type": "remote", "url": "http://127.0.0.1:8188/mcp", "enabled": true }
  }
}
```

## Tools

Always available: `loovie_health`, `loovie_capabilities`, `refresh_capabilities`, `get_task_status`, `wait_for_task`, `upload_file`.

Registered when advertised by the server:

| Tool | Required capability |
|---|---|
| `generate_image` | `models.images` |
| `generate_video` | `models.ss_videos` |
| `generate_music` | `models.music` |
| `generate_sfx` | `models.sfx` |

Generation tools block until the job finishes and stream MCP progress notifications. Pass `wait=false` to return a `taskId` immediately and resume with `wait_for_task`. Results come back as inline media for `data:` URIs, and as markdown plus a resource link for served URLs.

## Embedded in ComfyUI

`comfyui-loovie` mounts the same server at `/mcp` when this package is installed:

```sh
pip install loovie-byo-mcp
```

The route shares the BYO server's bearer token (`LOOVIE_API_TOKEN`) and lifecycle. Result links use the address the client connected to, unless the server sets `LOOVIE_PUBLIC_URL`.

## Development

```sh
uv venv
uv pip install -e '.[dev]'
uv run pytest
```

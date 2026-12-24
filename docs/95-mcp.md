# MCP in front of your BYO server

The MCP adapter turns the [BYO contract](90-the-contract.md) into tools an agent can call: `generate_image`, `generate_video`, `generate_music`, `generate_sfx`, plus task and upload helpers. It lives in [`packages/byo-mcp/`](../packages/byo-mcp/) and speaks the standard Model Context Protocol over stdio or Streamable HTTP.

It is optional. The Loovie app drives your server directly over HTTP; MCP is for agents (Claude Code, Claude Desktop, Cursor, VS Code, OpenCode, ...).

## Capabilities drive the tools

The adapter reads `GET /loovie/capabilities` with `x-loovie-byo-contract: 3` and registers only what your server advertises:

- a server with no `music` section gets no `generate_music` tool;
- a model's `capabilities`, `variants`, `resolution`, `aspectRatios`, `durations`, reference counts, `cameraMotions`, audio policy and prompt limit become that tool's enums, bounds and descriptions;
- `referencesExcludeFrames`, source-video modes, retake/extend limits and `supportsKeepOriginalAudio` become pre-flight validation rules.

Requests are validated locally against the selected model before they are sent, using the contract's own `fail_code` vocabulary. The server validates them again; it is the final authority.

## Run it

The embedded route is the simplest path: install the package next to `comfyui-loovie` and restart the server. It mounts at `/mcp` on the same port, with the same bearer token and lifecycle.

```sh
pip install loovie-byo-mcp
```

For a standalone process:

```sh
# stdio (most local clients)
uvx --from loovie-byo-mcp loovie-byo-mcp --url http://127.0.0.1:8188

# Streamable HTTP at http://127.0.0.1:8189/mcp
uvx --from loovie-byo-mcp loovie-byo-mcp-http --url http://127.0.0.1:8188
```

Configuration: `--url` / `LOOVIE_BYO_URL` (default `http://127.0.0.1:8188`), `--token` / `LOOVIE_API_TOKEN`, `--job-timeout` / `LOOVIE_BYO_JOB_TIMEOUT` (default 900s), `--poll-interval`, `--timeout`.

## Set up in your client

Two connection styles:

- **stdio**: the client launches `loovie-byo-mcp` as a subprocess. Works everywhere, including Claude Desktop.
- **Streamable HTTP**: the client connects to a URL, either `http://127.0.0.1:8188/mcp` (embedded route) or the standalone `loovie-byo-mcp-http` URL. Supported by Claude Code, Cursor, OpenCode, VS Code, Continue and others.

The examples assume `uvx` is on PATH. Without uv, `pipx install loovie-byo-mcp` (or `pip install loovie-byo-mcp`) and use `loovie-byo-mcp` as the command instead of `uvx --from loovie-byo-mcp loovie-byo-mcp`.

### Claude Code

```sh
# stdio
claude mcp add loovie-byo -- uvx --from loovie-byo-mcp loovie-byo-mcp --url http://127.0.0.1:8188

# or Streamable HTTP
claude mcp add --transport http loovie-byo http://127.0.0.1:8188/mcp
```

Add `--scope user` to make it available in every project. Verify with `/mcp` inside a session.

### Claude Desktop

Config file: macOS `~/Library/Application Support/Claude/claude_desktop_config.json`, Windows `%APPDATA%\Claude\claude_desktop_config.json`, Linux `~/.config/Claude/claude_desktop_config.json`. Claude Desktop only speaks stdio:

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

Restart Claude Desktop afterwards.

### OpenCode

`~/.config/opencode/opencode.json` (or a project `opencode.json`). stdio:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "loovie-byo": {
      "type": "local",
      "command": ["uvx", "--from", "loovie-byo-mcp", "loovie-byo-mcp", "--url", "http://127.0.0.1:8188"],
      "enabled": true
    }
  }
}
```

or Streamable HTTP:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "loovie-byo": { "type": "remote", "url": "http://127.0.0.1:8188/mcp", "enabled": true }
  }
}
```

### Cursor

`~/.cursor/mcp.json` (global) or `.cursor/mcp.json` (project). The stdio entry uses the same `mcpServers` shape as Claude Desktop; Cursor also accepts a remote URL:

```json
{
  "mcpServers": {
    "loovie-byo": { "url": "http://127.0.0.1:8188/mcp" }
  }
}
```

### VS Code (Copilot Chat)

`.vscode/mcp.json` in the workspace. VS Code reads a top-level `servers` key:

```json
{
  "servers": {
    "loovie-byo": {
      "type": "stdio",
      "command": "uvx",
      "args": ["--from", "loovie-byo-mcp", "loovie-byo-mcp", "--url", "http://127.0.0.1:8188"]
    }
  }
}
```

For HTTP use `{ "type": "http", "url": "http://127.0.0.1:8188/mcp" }`.

### Continue

`~/.continue/config.yaml`:

```yaml
mcpServers:
  - name: loovie-byo
    command: uvx
    args: ["--from", "loovie-byo-mcp", "loovie-byo-mcp", "--url", "http://127.0.0.1:8188"]
```

Legacy `config.json` uses `experimental.modelContextProtocolServers` with `{ name, url }` for HTTP.

### Cline

Cline panel → MCP Servers → Configure (edits `cline_mcp_settings.json`):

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

### Any other MCP client

Use the stdio command above, or `http://127.0.0.1:8188/mcp` when the client supports Streamable HTTP and the embedded route is installed.

## What a generation call does

`generate_*` creates the task, polls its status endpoint, streams MCP progress notifications (`progress`, elapsed, current node), and returns the result when it finishes. Pass `wait=false` to get the `taskId` immediately and resume with `wait_for_task`. `get_task_status` checks a task at any time; `kind` is remembered for tasks this process created, and required after a restart.

Results: `data:` URIs come back as native image/audio content; served URLs come back as markdown plus a resource link.

Links use the address your MCP client connected to when it uses the embedded `/mcp` route, so a client on another machine gets links it can open. If you connect through a proxy or tunnel, it must also route `/view`. A stdio or standalone HTTP adapter uses the address in `--url`; when that is loopback, set `LOOVIE_PUBLIC_URL` on the BYO server (for example `http://192.168.1.20:8188`) to get links for other devices. `LOOVIE_PUBLIC_URL` always wins when set.

A result link can be passed straight back as an input, for example a generated image as a video's start frame.

Failures return the server's `failCode`/`failMsg` with an actionable hint (for example `MODEL_FILES_MISSING` tells you to download the model on the server).

## Security

The MCP endpoint mirrors the contract's auth model: callers on the same machine may connect without a token, remote callers (including those arriving through a tunnel or reverse proxy) must present `Authorization: Bearer $LOOVIE_API_TOKEN`, and remote requests are refused when no token is configured (fail closed). The token is read from the environment or a CLI flag; it is never a tool parameter, so it does not end up in a conversation transcript.

## Troubleshooting

| Symptom | Fix |
|---|---|
| Tools missing after enabling a model | Call `refresh_capabilities` (or restart the client) - the tool list is rebuilt from the manifest. |
| `Cannot reach the Loovie BYO server` | The BYO server is not running or the URL is wrong; check `curl $LOOVIE_BYO_URL/loovie/health`. |
| `401 Unauthorized` | Set `LOOVIE_API_TOKEN` (or `--token`) to the server's token when connecting remotely. |
| Generation times out in the client | The job keeps running server-side. Use `wait_for_task` with the returned task id, or raise `--job-timeout`. |
| Result links point at `127.0.0.1` | Connect to `/mcp` by the server's network address, or set `LOOVIE_PUBLIC_URL` on the BYO server and restart it. |
| `MODEL_FILES_MISSING` | Download the checkpoint on the BYO server; see [`25-huggingface-and-gated-models.md`](25-huggingface-and-gated-models.md). |

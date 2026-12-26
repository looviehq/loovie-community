# Loovie MCP

Create AI characters, generate images and videos, and edit Loovie projects from your AI agent — Claude Code, Cursor, Claude Desktop, VS Code, Continue, Cline, OpenCode, or any spec-compliant MCP client.

[![npm](https://img.shields.io/npm/v/@loovie/mcp?label=%40loovie%2Fmcp&color=brightgreen)](https://www.npmjs.com/package/@loovie/mcp)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](../LICENSE)

The plugin connects your client to the hosted Loovie MCP server at `https://api.loovie.app/v1/mcp`. Auth is OAuth — the first time you call a tool, your browser opens to sign you in and your client remembers the token.

> **Using a self-hosted Loovie BYO server?** The `@loovie/mcp` installer and this plugin's bundled MCP entry point at the hosted `api.loovie.app` endpoint. For a local BYO server (including the optional H3 Motion Context Story / `generate_story` tool), configure the `loovie-byo` MCP server manually with your endpoint and bearer token, and load the `making-a-long-form-story` skill from this repo. See [Self-hosted BYO server](#self-hosted-byo-server) below and [`docs/95-mcp.md`](../docs/95-mcp.md).

## Quickstart

Pick the install path for your client:

```bash
# Cross-client interactive installer (handles all clients in one go)
npx -y @loovie/mcp
```

That's it. The installer detects which clients you have installed, asks which to wire Loovie into, and writes the right config files. Re-run to add more clients later, or run `npx -y @loovie/mcp doctor` to see what's wired.

Prefer per-client instructions? Jump to your client below.

## Support tiers

We test the endpoint end-to-end against four clients. Everything else uses the same standard transport (Streamable HTTP + OAuth/DCR) and should work, but the integration hasn't been formally verified.

| Tier | Clients | What it means |
|---|---|---|
| **Officially supported** | Cursor, Claude Code, Claude Desktop, Claude.ai (web) | Smoke-tested end-to-end. Bugs get fixed. Surface won't break without a deprecation window. |
| **Compatible (community-supported)** | VS Code Copilot Chat, Continue, Cline, OpenCode, ChatGPT MCP, any other Streamable HTTP MCP client | Spec-compliant — should work. File issues at [looviehq/loovie-community](https://github.com/looviehq/loovie-community/issues); no SLA. Promoted to "officially supported" as we verify each. |

## Install per client

### Cursor (officially supported)

[![Install in Cursor](https://cursor.com/deeplink/mcp-install-dark.svg)](cursor://anysphere.cursor-deeplink/mcp/install?name=loovie&config=eyJ1cmwiOiJodHRwczovL2FwaS5sb292aWUuYXBwL3YxL21jcCJ9)

One-click via the button above, or paste into `~/.cursor/mcp.json` (global) or `<project>/.cursor/mcp.json` (per-project):

```json
{
  "mcpServers": {
    "loovie": {
      "url": "https://api.loovie.app/v1/mcp"
    }
  }
}
```

### Claude Code (officially supported)

```bash
claude plugin marketplace add looviehq/loovie-community
claude plugin install loovie-mcp@loovie
```

Then run `/mcp` in any session to sign in. The plugin also bundles workflow skills (`making-a-loovie-video`, `creating-a-character-from-photo`, `editing-an-existing-project`, `exporting-and-sharing`) and slash commands (`/loovie-new-project`, `/loovie-status`, `/loovie-credits`).

### Claude Desktop (officially supported)

**One-click bundle** (`.dxt` / `.mcpb`):

Download [`loovie-mcp.dxt`](https://github.com/looviehq/loovie-community/releases/latest/download/loovie-mcp.dxt) and open it in Claude Desktop — Settings → Extensions → Install from file.

**Or manually**: Settings → Connectors → Add custom connector → URL `https://api.loovie.app/v1/mcp`, transport HTTP. Sign in when prompted.

### VS Code Copilot Chat (compatible)

Add to `.vscode/mcp.json` in your repo root:

```json
{
  "mcpServers": {
    "loovie": {
      "url": "https://api.loovie.app/v1/mcp"
    }
  }
}
```

### Continue (compatible)

Continue's MCP config shape varies by version. Paste one of these into your Continue config:

`config.yaml`:

```yaml
mcpServers:
  - name: loovie
    url: https://api.loovie.app/v1/mcp
```

`config.json` (legacy):

```json
{
  "experimental": {
    "modelContextProtocolServers": [
      { "name": "loovie", "url": "https://api.loovie.app/v1/mcp" }
    ]
  }
}
```

### Cline (compatible)

Open the Cline panel in VS Code → MCP Servers → paste:

```json
{
  "mcpServers": {
    "loovie": {
      "url": "https://api.loovie.app/v1/mcp"
    }
  }
}
```

### OpenCode (compatible)

Add to `~/.config/opencode/opencode.jsonc` (OpenCode V2 nests servers under
`mcp.servers`; older builds use `mcp.loovie` with `enabled: true`):

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      "loovie": {
        "type": "remote",
        "url": "https://api.loovie.app/v1/mcp"
      }
    }
  }
}
```

### Smithery directory (compatible)

```bash
npx -y @smithery/cli install looviehq/loovie-mcp --client cursor
```

Replace `cursor` with `claude` / `vscode` / etc. — Smithery handles the per-client config dispatch.

### Any other MCP client (compatible)

The endpoint is a standard Streamable HTTP MCP server with OAuth 2.0 + DCR. Any spec-compliant client works — point it at `https://api.loovie.app/v1/mcp`.

## Self-hosted BYO server

The hosted Loovie MCP endpoint (`api.loovie.app`) and the BYO server's own MCP
endpoint (`<your-byo-server>/mcp`, served by `packages/byo-mcp`) are separate
servers. The bundled plugin skills are client-side files: to use the BYO tools
and the long-form story skill together, connect the BYO MCP server and load the
skill.

### Claude Code

```bash
# Load the skill (standalone, or install the plugin for the other skills)
mkdir -p ~/.claude/skills
ln -sfn ~/git/loovie-community/loovie-mcp/skills/making-a-long-form-story \
  ~/.claude/skills/making-a-long-form-story

# Connect the BYO server. Loopback needs no token; remote requires the bearer token.
claude mcp add --transport http loovie-byo https://your-byo-host/mcp \
  --header "Authorization: Bearer $LOOVIE_API_TOKEN" --scope user
```

Verify with `/mcp` in Claude Code; `generate_story` appears only when the BYO
server's `GET /loovie/capabilities` advertises `models.stories` (the H3 Motion
Context Story extension must be enabled in `comfyui-loovie/config.yaml`).

### OpenCode

Add the BYO MCP server to `~/.config/opencode/opencode.jsonc` (OpenCode V2
uses `mcp.servers`; set `oauth: false` when using a static bearer header):

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      "loovie-byo": {
        "type": "remote",
        "url": "https://your-byo-host/mcp",
        "oauth": false,
        "headers": { "Authorization": "Bearer {env:LOOVIE_API_TOKEN}" }
      }
    }
  }
}
```

Older OpenCode builds use `mcp.loovie-byo` directly with `enabled: true`.

Load the skill from the client side:

```bash
mkdir -p ~/.config/opencode/skills
ln -sfn ~/git/loovie-community/loovie-mcp/skills/making-a-long-form-story \
  ~/.config/opencode/skills/making-a-long-form-story
```

Use `http://127.0.0.1:8188/mcp` (no auth header needed) when OpenCode runs on
the same machine as the BYO server. The skill description triggers the agent;
MCP itself only supplies the tools (`generate_story`, `wait_for_task`, etc.).
`npx @loovie/mcp` does not support custom endpoints or static tokens; use the
manual config above for self-hosted servers.

## What it does

The hosted Loovie MCP server exposes 100+ tools and 20+ resources covering the creative core of Loovie. Story-mode flows, the app's sketch canvas, keyframe animation, and applying LUTs aren't in the hosted MCP yet (first and last-frame generation do accept a sketch or layered composition as an input image). For self-hosted BYO servers, `loovie-byo-mcp` exposes the `generate_story` tool when the optional H3 Motion Context Story extension is enabled (see [`docs/H3-STORY.md`](../docs/H3-STORY.md)). What's in the hosted MCP:

- **Characters** — create from a photo or a prompt, generate optional character sheets, edit the primary image, manage and reorder variations.
- **Generation** — text-to-image, image-to-video, first and last frame, swap (face/character), motion control, AI VFX, storyboard grids, and reference-driven video with `@tag` handles.
- **Editing** — clips, trims, captions, picture-in-picture, transitions, music, color grading, speed curves, clip extension, subject cutouts, alternate takes.
- **Library** — backgrounds, music, sound effects, style presets, transitions, caption presets, the LUT catalogue, motion references, prompts, starter characters, and saved assets.
- **Lifecycle** — projects, exports and export history, generation history, credits, spend approvals.

All spend tools follow a two-step pattern: `estimate_*` returns a credit cost and an approval token; `execute_*` consumes the token and starts the job. Your client confirms with you before each spend.

## What you'll see in each client

Loovie's output is media: images, videos, audio. The server returns markdown image syntax in tool results so chat clients render images inline in the assistant's reply. How it actually looks:

| Client | Images | Video / audio |
|---|---|---|
| Cursor | Rendered inline in chat, auto-saved to `assets/` | Clickable markdown link — opens in browser |
| Claude Desktop / Claude.ai web | Inline **only if the asset host is allowlisted** (see below); otherwise a clickable link | Clickable markdown link |
| Claude Code (CLI) | Clickable URL (`cmd+click` in iTerm2, `ctrl+click` in others) | Clickable URL |
| Other Streamable HTTP clients | Markdown-dependent — most render `![]()` inline | Clickable URL |

Every result also includes the plain URL on a second line as a fallback, so it works in every client even when inline rendering doesn't.

### Sandboxed clients: allowlist the asset host

Claude.ai web and Claude Desktop run tool calls in a sandbox with a **network allowlist**. Both inline image rendering *and* any agent-side asset fetch (download, preview, image-to-image edits) only work if the asset host is reachable from that sandbox. When it isn't, the agent can't fetch the bytes — it falls back to handing you the plain asset URL to open in a browser.

**Add `api.loovie.app` to your client's allowlist** so generated assets preview inline instead of degrading to a link:

- **Claude.ai web / Claude Desktop**: Settings → Connectors → the Loovie connector → allowed domains / network access → add `api.loovie.app`.
- **Self-hosted or dev server**: also allowlist whatever host your server serves asset URLs from, since those may differ from `api.loovie.app`.

## Uploads — direct to R2

Loovie stores assets in Cloudflare R2 and uses presigned URLs so the client uploads **straight to R2** with no server proxy.

- **Local file + you have shell access**: `request_image_upload_url` (or `request_video_upload_url`) returns a presigned PUT URL plus an exact `curl` command. Run the curl. Then call `finalize_image_upload` (or `finalize_video_upload`). Bytes never transit the MCP server.
- **Remote URL the user shared**: the agent downloads the file locally first (`curl -L -o /tmp/...`), then uploads via the same presigned-PUT flow above. The MCP server doesn't fetch URLs on the agent's behalf for normal flows.
- **No shell access (rare)**: fallback only — `upload_image_for_reference({ url })` (server fetches once) or `upload_image_for_reference({ dataBase64 })` for small inline bytes.
- **Reads**: every asset URL the MCP returns is a presigned R2 URL — your client / browser fetches directly from R2, not through the API.

### Image size: upload originals where you can, downsize only for the fallback

On the **presigned-PUT path** (the primary upload path, available whenever the agent has shell access), bytes go straight from the agent's machine to R2. Wire cost is identical whether the source is 150 KB or 50 MB, and Loovie keeps the original in R2 at full quality for downstream variations, character sheets, and re-generations. **Upload the original.**

The exception is the **`dataBase64` fallback** path, used only when the runtime can't reach R2 directly (some sandboxed runtimes don't allow R2 SigV4 hosts on their network allowlist). That path carries bytes through MCP tool params, which enter conversation context. A 2 MB photo would consume ~25% of a typical context window per upload. The bundled `creating-a-character-from-photo` skill instructs the agent to downsize to 1024px JPEG q80 in that scenario only — a typical phone photo becomes ~150 KB, fitting comfortably in transport. Quality loss is the price of being able to upload at all in restricted runtimes; on the primary path nobody pays it.

## What's bundled in the Claude Code plugin

- **Skills** — auto-invoked workflow guides for common tasks:
  - `making-a-loovie-video` — full happy path from idea to exported MP4, including reference-driven video (`@tag` references for characters, assets, backgrounds, images and clips) and multi-shot
  - `creating-a-character-from-photo` — turn a reference image into a reusable character
  - `editing-an-existing-project` — modify clips, captions, music, transitions
  - `exporting-and-sharing` — render and download
  - `making-a-long-form-story` — long-form H3 Motion Context Story on a self-hosted Loovie BYO server (uses `loovie-byo-mcp`'s `generate_story`; requires the BYO MCP server connected as `loovie-byo`, not the hosted MCP)
- **Slash commands** — `/loovie-new-project`, `/loovie-status`, `/loovie-credits`.

These ship inside the Claude Code plugin specifically (Claude Code has first-class plugin support for skills + commands). Other clients still get the tools and resources — they just don't get the bundled workflow guides.

## Credits and approvals

Loovie generations are paid for in credits. Every spend shows the credit cost up front and needs your approval: clients that support MCP confirmation prompts show one with the cost, and otherwise the agent asks you in chat. If no prompt can be shown, the spend is escalated for approval in the Loovie mobile app (or you can approve in chat), and the agent waits for it. Set an `autoApproveBelow` threshold via the `set_mcp_spend_preferences` tool to skip prompts for small spends. Spend limits are yours to change; the agent never raises them to get past a refusal.

## CLI reference

The `@loovie/mcp` package is the cross-client installer.

```bash
npx -y @loovie/mcp                                # interactive: detect + ask
npx -y @loovie/mcp install --all                  # non-interactive: install to every detected client
npx -y @loovie/mcp install --client cursor        # specific client
npx -y @loovie/mcp install --client cursor --project  # project-scoped .cursor/mcp.json
npx -y @loovie/mcp update --all                   # refresh installed clients to latest
npx -y @loovie/mcp uninstall --all                # remove from every client
npx -y @loovie/mcp doctor                         # report which clients are wired
```

All JSON file mutations are atomic (temp file + rename) and back up the prior config once per run. Re-running install when already installed is a no-op.

## Sign up

You need a Loovie account to sign in. Get one at [loovie.app](https://loovie.app).

## Issues

File at [looviehq/loovie-community/issues](https://github.com/looviehq/loovie-community/issues). Officially-supported clients get fixed first; compatible clients are best-effort.

## License

Apache-2.0. See [LICENSE](../LICENSE).

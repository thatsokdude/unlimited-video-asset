# AI Agent Integrations & 14-Tool MCP Setup (Triple A Studio v4.0)

Triple A Studio works automatically across **10+ AI agents** as either a **zero-dependency `SKILL.md` skill** (auto-triggered on user intent — no need to name the tool!) or a **14-tool stdio MCP server**.

## One-Command Installer

```bash
# Auto-detect installed agents
curl -fsSL https://raw.githubusercontent.com/thatsokdude/unlimited-video-asset/main/install.sh | bash

# Target a specific agent (or 'all')
./install.sh --agent claude
./install.sh --agent antigravity
./install.sh --agent cursor
./install.sh --agent codex
./install.sh --agent windsurf
./install.sh --agent cline
./install.sh --agent roo
./install.sh --agent opencode
./install.sh --agent copilot
./install.sh --agent openclaw
./install.sh --agent all
```

Windows PowerShell:
```powershell
.\install.ps1 -Agent all
```

For **Cursor / Windsurf** automatic activation without naming the tool, copy [cursor-rule.mdc](cursor-rule.mdc) into `.cursor/rules/unlimited-video-asset.mdc` (or your Windsurf rules folder).

## MCP Server Configuration (14 Tools)

Print ready-to-paste config:
```bash
./install.sh --print-mcp-config
```

Paste into Claude Code, Claude Desktop, Cursor, Windsurf, Cline, or Antigravity MCP settings:
```json
{
  "mcpServers": {
    "unlimited-video-asset": {
      "command": "python3",
      "args": ["/path/to/unlimited-video-asset/scripts/mcp_server.py"]
    }
  }
}
```

### Exposed MCP Tools (14)

| Tool | Purpose |
|---|---|
| `doctor` | Check Python, `yt-dlp`, `ffmpeg`, `ffprobe`, `aria2c`, Studio UI, cache & all 15 sources (optional live `--network` probes) |
| `list_sources` | List all 15 free asset sources (10 zero-key + 5 optional keyed) and supported types |
| `search_assets` | Ranked, interleaved parallel search across `video`, `photo`, `audio`, `music`, `icon` with optional `commercial_only` |
| `download_asset` | Download a cached asset by ID with SHA-256 deduplication and `SOURCES.json` tracking |
| `batch_download_assets` | Parallel download of multiple cached asset IDs |
| `fetch_direct_url` | Download any direct media URL with HTML rejection and SHA-256 verification |
| `build_asset_pack` | One-command topic or shot-list pack builder (`videos/`, `photos/`, `audio/`, `music/`, `icons/`, `CREDITS.txt`, `PACK.json`) |
| `download_social_or_url` | Smart router for asset IDs, direct URLs, YouTube (chapters, SponsorBlock, 9:16), IG, TikTok, X, Reddit, Vimeo, SoundCloud & 1,000+ sites |
| `ytdlp_search` | Search YouTube with optional `--cc-only`, sort order, and duration bucket |
| `ytdlp_info` | Inspect metadata, chapters, platform, and license info |
| `ytdlp_formats` | Inspect all available resolutions, codecs, FPS, and container sizes |
| `ytdlp_transcript` | Fetch timestamped subtitles/transcripts and filter lines by keyword |
| `ytdlp_batch` | Parallel mixed batch downloader (social/web links + direct media URLs) |
| `audit_and_credits` | Audit asset file integrity & license safety + export `youtube` / `markdown` / `json` credits |

# AI Agent & MCP Integrations Guide

Unlimited Video Asset v2.0 works with **every major AI agent workflow**:
1. **Skill files (`SKILL.md` / `AGENTS.md`)** — for skill-aware coding agents
2. **MCP stdio server (`scripts/mcp_server.py`)** — zero-dependency JSON-RPC 2.0 server with 12 typed tools
3. **Unified CLI (`uva` / `python3 scripts/uva.py`)** — for any shell-capable agent or human

---

## 1. Skill Installations (`SKILL.md`)

Run the universal installer (auto-detects installed agents):

```bash
curl -fsSL https://raw.githubusercontent.com/thatsokdude/unlimited-video-asset/main/install.sh | bash
```

Or target a specific agent:

| Agent | Install Command | Default Path |
|---|---|---|
| **Claude Code** | `./install.sh --agent claude` | `~/.claude/skills/unlimited-video-asset` |
| **Antigravity / Gemini** | `./install.sh --agent antigravity` | `~/.gemini/antigravity/skills/unlimited-video-asset` |
| **Cursor** | `./install.sh --agent cursor` | `~/.cursor/skills/unlimited-video-asset` |
| **OpenAI Codex** | `./install.sh --agent codex` | `~/.codex/skills/unlimited-video-asset` |
| **Windsurf** | `./install.sh --agent windsurf` | `~/.codeium/windsurf/skills/unlimited-video-asset` |
| **Cline** | `./install.sh --agent cline` | `~/.cline/skills/unlimited-video-asset` |
| **Roo Code** | `./install.sh --agent roo` | `~/.roo/skills/unlimited-video-asset` |
| **OpenCode** | `./install.sh --agent opencode` | `~/.config/opencode/skills/unlimited-video-asset` |
| **GitHub Copilot** | `./install.sh --agent copilot` | `~/.copilot/skills/unlimited-video-asset` |
| **OpenClaw** | `./install.sh --agent openclaw` | `~/.openclaw/skills/unlimited-video-asset` |
| **All of the above** | `./install.sh --agent all` | All paths above |

On Windows (PowerShell):

```powershell
.\install.ps1 -Agent all
```

### Uninstall Safely

```bash
./install.sh --agent claude --uninstall
```

---

## 2. MCP Server Setup (12 Typed Tools, Zero Dependencies)

Print the exact config for your installed path:

```bash
./install.sh --print-mcp-config
```

Or copy-paste into your MCP client:

### Claude Desktop / Cursor / Windsurf / Antigravity / Continue
```json
{
  "mcpServers": {
    "unlimited-video-asset": {
      "command": "python3",
      "args": ["/ABS/PATH/TO/unlimited-video-asset/scripts/mcp_server.py"]
    }
  }
}
```

### VS Code (`.vscode/mcp.json` for GitHub Copilot)
```json
{
  "servers": {
    "unlimited-video-asset": {
      "type": "stdio",
      "command": "python3",
      "args": ["/ABS/PATH/TO/unlimited-video-asset/scripts/mcp_server.py"]
    }
  }
}
```

### Zed (`settings.json`)
```json
{
  "context_servers": {
    "unlimited-video-asset": {
      "command": {
        "path": "python3",
        "args": ["/ABS/PATH/TO/unlimited-video-asset/scripts/mcp_server.py"]
      }
    }
  }
}
```

### Available MCP Tools (20)
- `doctor_checkup` — verify `ffmpeg`, `ffprobe`, `yt-dlp`, `aria2c`, HW H.264 encoder, Studio UI, filters, cache & all 5 zero-key APIs
- `analyze_video` — probe dimensions/rotation/FPS/duration, scene cuts, silences, storyboard sheet & skeleton manifest
- `list_asset_sources` — list all 10 sources (5 zero-key + 5 optional keyed) and readiness
- `search_assets` — parallel search across Wikimedia, NASA, Archive, ArtIC, Cleveland Art, Pexels, Pixabay, Unsplash, Freesound, Giphy
- `preview_asset` — fetch lightweight thumbnail before full download
- `download_asset` — download chosen asset + log attribution
- `fetch_direct_url` — download direct media URL with HTML rejection + attribution logging
- `universal_download` — smart router for direct media URLs and YouTube/Instagram/TikTok/X/Reddit/Vimeo/etc.
- `ytdlp_search` — search YouTube (supports `cc_only`, `sort`, `duration`)
- `ytdlp_info` — inspect metadata, platform, chapters & license for URL or `ytdlp:VIDEO_ID`
- `ytdlp_formats` — inspect available resolutions, codecs, FPS, and stream sizes
- `ytdlp_transcript` — clean, deduplicated timestamped transcript with `find` keyword search
- `ytdlp_download` — download YouTube (chapters, SponsorBlock, playlists), Instagram (carousels), TikTok, or web clips + reframing + `-N` concurrent fragments + `--fast`
- `ytdlp_batch` — resilient parallel multi-URL download (`workers`, `concurrent_fragments`, `fast`)
- `assemble_cutaways` — render cutaways (Ken Burns, PiP, split, grades, credits, mirror, vignette, opacity, letterbox, music bed, loudnorm, draft, HW accel)
- `export_nle_timeline` — export manifest to Final Cut / DaVinci (`fcpxml`), Premiere / AE (`xmeml`), `edl`, `markers`, or `all`
- `generate_proxies` — parallel ProRes 422 Proxy (`.mov`) or fast 720p H.264 (`.mp4`) editing proxies
- `build_moodboard` — stitch a folder of videos & photos into a single visual contact sheet
- `detect_audio_beats` — detect audio energy peaks / beat drops & estimate BPM
- `format_credits` — compile `SOURCES.json` into `youtube`, `markdown`, or `json` credits

---

## 3. Unified CLI & Python Package

```bash
# Directly from repo
python3 scripts/uva.py --help

# Or install globally with pip (zero external dependencies)
pip install git+https://github.com/thatsokdude/unlimited-video-asset.git
uva doctor --json
uva-mcp
```

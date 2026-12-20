<div align="center">
  <img src="assets/banner.svg" alt="Triple A Studio — Unlimited Free Video Assets" width="100%" />

  <br />

  [![CI](https://github.com/thatsokdude/unlimited-video-asset/actions/workflows/ci.yml/badge.svg)](https://github.com/thatsokdude/unlimited-video-asset/actions/workflows/ci.yml)
  [![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-38bdf8?style=flat-square)](https://www.python.org/)
  [![Zero Python Deps](https://img.shields.io/badge/python%20deps-ZERO-22c55e?style=flat-square)](#why-triple-a-studio)
  [![15 Asset Sources](https://img.shields.io/badge/free%20sources-15%20(10%20zero--key)-f59e0b?style=flat-square)](#15-free-asset-sources)
  [![MCP Server](https://img.shields.io/badge/MCP-14%20tools-a78bfa?style=flat-square)](#ai-agent-integration--mcp-server)
  [![License: MIT](https://img.shields.io/badge/license-MIT-94a3b8?style=flat-square)](LICENSE)

  **The autonomous, zero-dependency asset engine for video creators & AI agents.**<br />
  Search, verify, deduplicate, audit, and download **unlimited free B-roll videos, photos, 2K/4K textures, HDRI backdrops, sound effects, music, SVG icons, and social media clips** from **15 free libraries** and **1,000+ sites** — in one command or automatically through your AI agent.
</div>

---

## Why Triple A Studio?

Stop hopping between 12 tabs, paying monthly stock fees, or manually downloading clips. **Triple A Studio (`unlimited-video-asset` v4.0)** turns both your terminal and your AI agent into an instant, unlimited asset vault:

- **100% Focused on Unlimited Asset Downloading** — Zero bloated NLE or editing clutter. Pure speed, coverage, licensing clarity, and reliability for getting assets onto your machine.
- **Autonomous AI Agent Skill** — Install once and just speak naturally (*"grab me 5 B-roll shots of Tokyo rain, ambient music, and a thunder SFX"*). Your AI agent triggers the skill automatically — **no need to mention the tool name**.
- **10 Zero-Key Sources Out of the Box (+ 5 Keyed)** — Works the second you clone it. Zero API keys, zero credit cards, zero watermarks.
- **One-Command Asset Packs (`uva pack`)** — Turn a single `--topic` or a shot-list into clean `videos/`, `photos/`, `audio/`, `music/`, and `icons/` folders with fallback retries, SHA-256 deduplication, `PACK.json`, `SOURCES.json`, and YouTube-ready `CREDITS.txt`.
- **Social & Web Super-Downloader (`yt-dlp`)** — YouTube (Shorts, playlists, chapters, SponsorBlock, format inspection, transcript keyword search), Instagram Reels & carousels, TikTok, X/Twitter, Reddit, Vimeo, Twitch, SoundCloud, Facebook, Dailymotion, Pinterest, Bilibili, LinkedIn, Threads, Bluesky, Rumble, Odysee, direct media URLs, and 1,000+ more sites.
- **Commercial-Safe Ranking & License Audit (`uva audit`)** — Scores every hit by license safety, orientation, resolution, and duration; interleaves results across sources; detects duplicate files via SHA-256; and classifies your vault into Public Domain/CC0, Attribution Required, Needs Review, and Missing/Empty.
- **Dark-Cinema Local Web Studio (`uva studio`)** — Built-in zero-build browser UI for searching all 15 sources, downloading social URLs, building Asset Packs, auditing licenses, and copying MCP config.
- **Zero Python Dependencies** — Pure Python 3.9+ stdlib only. External tools: `yt-dlp`, `ffmpeg`/`ffprobe`, and optional `aria2c`.

---

## 15 Free Asset Sources

### 10 Zero-Key Sources (Ready Immediately)

| Source | Types | What You Get |
|---|---|---|
| **Wikimedia Commons** | `video` `photo` `audio` `music` | Millions of CC & Public Domain clips, images, and audio |
| **NASA Library** | `video` `photo` `audio` | Public-domain space, Earth, aeronautics, and mission media |
| **Internet Archive** | `video` `photo` `audio` `music` | CC/PD vintage footage, archival audio, music, and imagery |
| **PeerTube (SepiaSearch)** | `video` | Federated CC0 / CC-BY / CC-BY-SA MP4 videos |
| **Art Institute of Chicago** | `photo` | High-res CC0 fine art & historical visuals via IIIF |
| **Cleveland Museum of Art** | `photo` | CC0 museum-grade photography and prints |
| **iNaturalist** | `photo` `audio` | CC0/CC-BY nature photography & wildlife field recordings |
| **Poly Haven** | `photo` | 100% CC0 2K/4K HDRI backdrops & PBR diffuse textures |
| **ccMixter** | `music` `audio` | Creative Commons (`lic=by`) background music & stems |
| **Iconify** | `icon` | 200,000+ open-source scalable SVG icons (512px) |

### 5 Optional Keyed Sources (Auto-Enabled via Env Vars)

| Source | Env Var | Types |
|---|---|---|
| **Pexels** | `PEXELS_API_KEY` | `video` `photo` |
| **Pixabay** | `PIXABAY_API_KEY` | `video` `photo` |
| **Unsplash** | `UNSPLASH_ACCESS_KEY` | `photo` |
| **Freesound** | `FREESOUND_API_KEY` | `audio` `music` |
| **Giphy** | `GIPHY_API_KEY` | `video` |

---

## Quick Start

### 1. Install for Your AI Agent (10+ Supported)
```bash
# Auto-detect Claude Code, Antigravity, Cursor, Codex, Windsurf, Cline, Roo, OpenCode, Copilot, OpenClaw
curl -fsSL https://raw.githubusercontent.com/thatsokdude/unlimited-video-asset/main/install.sh | bash
```

Or install the unified CLI (`uva`, `aaa`, `uva-mcp`, `uva-studio`) via pip:
```bash
git clone https://github.com/thatsokdude/unlimited-video-asset.git
cd unlimited-video-asset
python3 -m pip install --no-deps .
```

### 2. Verify Tools & All 10 Zero-Key APIs
```bash
uva doctor --network
```

### 3. Download Anything in Seconds

```bash
# One-command balanced creator starter pack (videos, photos, music, SFX, icons + CREDITS.txt)
uva pack --topic "space exploration" --out-dir ./space-pack --commercial-only

# Custom shot-list pack from inline spec or file
uva pack "ocean sunset:video, rain thunder:audio, ambient:music, map:photo, camera:icon" --out-dir ./my-pack
uva pack @examples/shotlist-documentary.txt --out-dir ./doc-pack --commercial-only

# Parallel ranked search across 15 sources & 5 types
uva search "ocean waves" --type video --orientation landscape --commercial-only --n 6 --pretty
uva search "ambient" --type music --commercial-only --pretty
uva search "bird" --type audio --pretty
uva search "wood" --type photo --source polyhaven,inaturalist --pretty
uva search "camera" --type icon --n 8 --pretty

# Smart universal downloader (asset IDs, direct URLs, YouTube, IG, TikTok, X, Reddit, etc.)
uva download nasa:NHQ_001 --out-dir ./broll
uva download "https://www.youtube.com/watch?v=VIDEO_ID" --chapter 2 --skip-sponsors --reframe 9:16 --out-dir ./broll
uva yt batch @examples/batch-urls.txt --out-dir ./broll --workers 4

# Audit integrity + commercial license safety & copy-paste credits
uva audit ./space-pack
uva credits ./space-pack --format youtube

# Launch Dark-Cinema Local Web Studio UI
uva studio
```

---

## AI Agent Integration & MCP Server

Once installed, **just ask your AI agent naturally** — you do not need to say the tool name:

- *"Download a starter pack of commercial-safe B-roll, SFX, and music for a video about deep ocean exploration."*
- *"Find 5 free SVG icons of a camera and download them to `./icons`."*
- *"Grab chapter 2 of this YouTube video without sponsors in 9:16."*
- *"Find the exact timestamp in this podcast where they mention orbital mechanics."*
- *"Audit my `./broll` folder for license safety and give me YouTube description credits."*

Connect the **14-tool zero-dependency MCP server** (`./install.sh --print-mcp-config`):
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

See [references/agent-integrations.md](references/agent-integrations.md) and drop-in Cursor/Windsurf auto-trigger rule [references/cursor-rule.mdc](references/cursor-rule.mdc).

---

## Documentation

- [SKILL.md](SKILL.md) — Autonomous AI agent skill definition & Intent → Command table
- [AGENTS.md](AGENTS.md) — Quick reference for coding agents
- [references/sources-and-licensing.md](references/sources-and-licensing.md) — All 15 sources, license audit buckets & API keys
- [references/workflow-guide.md](references/workflow-guide.md) — Shot-list packs, search & social clipping workflows
- [references/agent-integrations.md](references/agent-integrations.md) — 10-agent install & 14-tool MCP setup
- [CHANGELOG.md](CHANGELOG.md) — Release history
- [CONTRIBUTING.md](CONTRIBUTING.md) — Contribution guidelines

> **Platform note:** Anonymous YouTube video stream downloads from cloud datacenter IPs may encounter HTTP `403` or bot-check prompts. Run locally or pass `--cookies` / `--cookies-from-browser chrome` when needed. Always respect copyright and platform terms of service.

## License

MIT — see [LICENSE](LICENSE).

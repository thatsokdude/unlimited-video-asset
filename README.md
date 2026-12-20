# Unlimited Video Asset (v2.0)

> **Source unlimited B-roll, stock footage, public-domain archives, photos, and `yt-dlp` web clips — search transcripts for exact moments, analyze video pacing, and assemble pro-grade cutaways over your original audio.**

An open-source, **zero-Python-dependency** AI Agent Skill (`SKILL.md` / `AGENTS.md`), **Unified CLI (`uva`)**, and **MCP stdio server (`uva-mcp`)** that works with **Claude Code**, **Claude Desktop**, **Antigravity / Gemini**, **Cursor**, **OpenAI Codex**, **Windsurf**, **Cline**, **Roo Code**, **OpenCode**, **GitHub Copilot**, **Zed**, **Continue**, and **OpenClaw**.

---

## Why Unlimited Video Asset?

| Capability | Basic Stock B-Roll Skills | **Unlimited Video Asset v2.0** |
|---|---|---|
| Works with **zero API keys** | No | **Yes** — Wikimedia Commons, NASA, Internet Archive + `yt-dlp` |
| Free Stock Libraries | Pixabay, Pexels, Unsplash | **All 3 + Wikimedia, NASA, Internet Archive (parallel search + auto-retry + 24h TTL cache)** |
| **`yt-dlp` Integration** | None | **Search (`--cc-only`), metadata, clean `transcript --find` keyword timestamps, exact `--start`/`--end` clip ranges** |
| Agent Compatibility | Single agent skill | **10 skill agents + zero-dep MCP stdio server (12 typed tools) + `AGENTS.md` + `uva` CLI + Windows installer** |
| Video Intelligence | Manual guessing | **`analyze.py`** — rotation-aware probing, scene cuts, silence detection, storyboard sheet, `--emit-manifest` |
| Still Photos & Visual Polish | Full-frame crop only | **Ken Burns motion, PiP, split-screen, blurred-BG `contain`, color `grade` presets, `credit` burn-in** |
| Audio & Music | Muted only | **Bit-exact `-c:a copy` OR mixed B-roll SFX + original audio ducking + looped `music` bed with fades** |
| Quality Control & Credits | Manual | **`--dry-run`, `--qc-dir` contact sheets, `doctor.py`, and `uva credits --format youtube\|markdown\|json`** |

---

## Quick Install

### One-Line Installer (macOS / Linux)

```bash
curl -fsSL https://raw.githubusercontent.com/thatsokdude/unlimited-video-asset/main/install.sh | bash
```

### Target a Specific Agent (or All)

```bash
git clone https://github.com/thatsokdude/unlimited-video-asset.git
cd unlimited-video-asset

./install.sh --agent claude        # claude | antigravity | cursor | codex | windsurf | cline | roo | opencode | copilot | openclaw | all
./install.sh --print-mcp-config    # Print ready-to-paste MCP server JSON config
./install.sh --agent claude --uninstall
```

### Windows (PowerShell)

```powershell
.\install.ps1 -Agent all
.\install.ps1 -PrintMcpConfig
```

### Python Package / Global CLI (Zero Python Dependencies)

```bash
pip install git+https://github.com/thatsokdude/unlimited-video-asset.git
uva doctor --json
uva-mcp
```

See [references/agent-integrations.md](references/agent-integrations.md) for copy-pasteable configs for Claude Desktop, Cursor MCP, Windsurf MCP, VS Code Copilot, Zed, and Continue.

---

## Prerequisites & Optional API Keys

- **Python 3.9+** (standard library only — zero `pip` runtime dependencies)
- **`ffmpeg` & `ffprobe`** (`brew install ffmpeg` / `sudo apt-get install ffmpeg`)
- **`yt-dlp`** (optional, for YouTube/web clipping — `pip install -U yt-dlp`)

Optional free stock API keys (zero-key sources work immediately without them):

```bash
export PEXELS_API_KEY="your-key"
export PIXABAY_API_KEY="your-key"
export UNSPLASH_ACCESS_KEY="your-key"
```

---

## Unified CLI Cheat Sheet (`uva` or `python3 scripts/uva.py`)

```bash
# 1. Health checkup (+ live endpoint test)
uva doctor --network

# 2. Analyze source video (honors vertical phone rotation) & generate starter manifest
uva analyze input.mp4 --pacing medium --contact-sheet work/storyboard.jpg --emit-manifest work/edit.json --json

# 3. Parallel search across zero-key archives + configured stock APIs
uva search "ocean waves sunset" --type video --orientation landscape --n 6 --pretty
uva preview wikimedia:123456 --out work/thumb.jpg
uva get wikimedia:123456 --out-dir broll/
uva cache --stats

# 4. yt-dlp search, inspect, transcript keyword finder & exact clip download
uva yt search "earth from space nasa" --cc-only --n 5
uva yt info ytdlp:iufG3-wrFHA --json
uva yt transcript ytdlp:iufG3-wrFHA --find orbit --json
uva yt get ytdlp:iufG3-wrFHA --start 00:00:26 --end 00:00:34 --max-height 1080 --out-dir broll/

# 5. Assemble cutaways (dry-run, auto-even odd sizes, QC contact sheet)
uva assemble work/edit.json --out output/final.mp4 --dry-run
uva assemble work/edit.json --out output/final.mp4 --auto-even --qc-dir work/qc/

# 6. Export ready-to-paste attribution credits
uva credits broll/ --format youtube
uva credits broll/ --format markdown

# 7. Start zero-dependency MCP stdio server (12 typed tools)
uva mcp
```

*(All individual v1 script paths like `scripts/assets.py`, `scripts/ytdlp_fetch.py`, `scripts/analyze.py`, `scripts/assemble.py`, and `scripts/doctor.py` remain 100% supported.)*

---

## Repository Layout

```text
unlimited-video-asset/
├── SKILL.md                            # AI Agent Skill entry point
├── AGENTS.md                           # Codex / Devin / Amp / Goose agent instructions
├── .claude-plugin/plugin.json          # Claude Code plugin manifest
├── pyproject.toml                      # Zero-dep package exposing `uva` and `uva-mcp`
├── install.sh / install.ps1            # Universal Linux/macOS & Windows installers (safe guards + uninstall)
├── scripts/
│   ├── _common.py                      # HTTP retry backoff, duration/rotation helpers, drawtext escaping, credits formatter
│   ├── uva.py                          # Unified CLI dispatcher
│   ├── mcp_server.py                   # Zero-dependency MCP stdio server (12 tools, JSON-RPC 2.0)
│   ├── doctor.py                       # Environment, filter, MCP & network health checkup
│   ├── analyze.py                      # Rotation-aware video analysis, storyboard & --emit-manifest
│   ├── assets.py                       # Parallel multi-source search, preview, TTL cache & download
│   ├── ytdlp_fetch.py                  # yt-dlp search, info, subs, transcript --find & clip-range fetch
│   └── assemble.py                     # Pro cutaway renderer (grades, credits, music bed, Ken Burns, PiP, split, QC)
├── references/
│   ├── workflow-guide.md               # Step-by-step creative workflow
│   ├── sources-and-licensing.md        # Sources, API keys & license rules
│   ├── manifest-schema.md              # Full JSON manifest schema & creative recipes
│   └── agent-integrations.md           # Setup guides for 10 skill agents & 7 MCP clients
└── tests/                              # Comprehensive automated test suite (real FFmpeg + MCP subprocess + unit tests)
```

---

## Testing

```bash
python3 -m pytest -v
```

---

## Licensing & Responsible Use

Released under the [MIT License](LICENSE). When sourcing external media via stock libraries or `yt-dlp`, review `SOURCES.md` (or run `uva credits broll/`) and verify licensing rights before commercial publishing.

# Unlimited Video Asset (v2.1)

> **Download videos from YouTube, Instagram, TikTok & 1,000+ sites (with chapters, SponsorBlock, transcripts, carousels & 9:16 reframing) — search 10 free internet asset sources (5 with zero API keys!) — analyze video pacing — and assemble pro-grade cutaways over your original audio.**

An open-source, **zero-Python-dependency** AI Agent Skill (`SKILL.md` / `AGENTS.md`), **Unified CLI (`uva`)**, and **MCP stdio server (`uva-mcp`, 16 typed tools)** built for **Claude Code**, **Claude Desktop**, **Antigravity / Gemini**, **Cursor**, **OpenAI Codex**, **Windsurf**, **Cline**, **Roo Code**, **OpenCode**, **GitHub Copilot**, **Zed**, **Continue**, and **OpenClaw**.

---

## What Makes v2.1 Better?

| Capability | Basic B-Roll / Downloader Skills | **Unlimited Video Asset v2.1** |
|---|---|---|
| **YouTube Super-Downloader** | Raw URL dump | **H.264/AAC `--compat editor` default, `--chapter`, `--split-chapters`, `--skip-sponsors` (SponsorBlock), `formats` inspector, `transcript --find`, `--sort date`, `--duration short\|medium\|long`, playlists & `@urls.txt` batch** |
| **Instagram & TikTok** | Often broken/incompatible | **Instagram carousel auto-download (all slides) + TikTok watermark-free H.264 MP4 preference + `--cookies` / `--cookies-from-browser` + actionable error hints** |
| **Social Reframing** | None | **Built-in `--reframe 9:16\|16:9\|1:1` (`contain` blurred-BG or `cover` crop) on downloads AND standalone `uva reframe`** |
| **10 Free Internet Asset Sources** | 2–3 keyed APIs | **5 zero-key (`wikimedia`, `nasa`, `archive` [video+photo+audio], `artic` CC0, `cleveland` CC0) + 5 optional keyed (`pexels`, `pixabay`, `unsplash`, `freesound`, `giphy`)** |
| **Direct URL & Batch Fetching** | None | **`uva fetch-url` (with HTML webpage rejection + content-type detection) + `uva batch-get` (parallel, thread-safe attribution)** |
| **AI Agent Compatibility** | Single skill | **10 skill agents + zero-dep MCP stdio server (16 typed tools) + `AGENTS.md` + `uva` CLI + Linux/macOS/Windows installers** |
| **Creative Editing & QC** | Full-frame crop only | **Ken Burns photos, PiP, split-screen, blurred-BG `contain`, color `grade`, `credit` burn-in, looped `music` bed, audio ducking, rotated mobile video fix, `--auto-even`, `--qc-dir` sheets & `uva credits`** |

---

## Quick Install

### One-Line Installer (macOS / Linux)
```bash
curl -fsSL https://raw.githubusercontent.com/thatsokdude/unlimited-video-asset/main/install.sh | bash
```

### Target Specific Agents / Print MCP Config / Uninstall
```bash
./install.sh --agent claude        # claude | antigravity | cursor | codex | windsurf | cline | roo | opencode | copilot | openclaw | all
./install.sh --print-mcp-config    # Ready-to-paste MCP server JSON config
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
uva doctor --network
uva-mcp
```

See [references/agent-integrations.md](references/agent-integrations.md) for copy-pasteable configs for Claude Desktop, Cursor MCP, Windsurf MCP, VS Code Copilot, Zed, and Continue.

---

## Prerequisites & Optional API Keys

- **Python 3.9+** (standard library only — zero `pip` runtime dependencies)
- **`ffmpeg` & `ffprobe`** (`brew install ffmpeg` / `sudo apt-get install ffmpeg`)
- **`yt-dlp`** (`pip install -U yt-dlp` — recommended for YouTube, Instagram, TikTok & 1,000+ sites)

All **5 zero-key archives** work immediately with zero setup. Export any optional free API keys to expand to all **10 sources**:

```bash
export PEXELS_API_KEY="your-key"
export PIXABAY_API_KEY="your-key"
export UNSPLASH_ACCESS_KEY="your-key"
export FREESOUND_API_KEY="your-key"   # SFX, foley & ambient audio
export GIPHY_API_KEY="your-key"       # MP4 reaction clips & loops
```

---

## Unified CLI Cheat Sheet (`uva` or `python3 scripts/uva.py`)

### Social Media & Universal Downloading
```bash
# Smart router: YouTube / Instagram / TikTok / X / Reddit / Vimeo / direct media URL
uva download ytdlp:iufG3-wrFHA --chapter 2 --skip-sponsors --reframe 9:16 --out-dir broll/ --json
uva download "https://www.instagram.com/p/CODE/" --out-dir broll/
uva download "https://www.tiktok.com/@user/video/123" --out-dir broll/
uva download "https://example.com/clip.mp4" --out-dir broll/

# YouTube search, formats, transcripts & resilient batch downloading
uva yt search "earth from space nasa" --cc-only --sort date --duration short --n 5
uva yt formats ytdlp:iufG3-wrFHA
uva yt transcript ytdlp:iufG3-wrFHA --find orbit --json
uva yt batch @urls.txt --out-dir broll/ --compat editor --skip-sponsors --json

# Reframe any local video for Reels/Shorts/TikTok (9:16), YouTube (16:9), or Square (1:1)
uva reframe input.mp4 --out vertical.mp4 --aspect 9:16 --fit contain
```

### 10-Source Free Internet Assets
```bash
uva sources
uva search "ocean waves" --type video --orientation landscape --n 6 --pretty
uva search "vintage ocean" --type photo --source artic,cleveland,archive --n 4 --pretty
uva search "rain ambience" --type audio --n 5 --pretty
uva preview wikimedia:65753450 --out work/thumb.jpg
uva batch-get nasa:NHQ_001 wikimedia:65753450 --out-dir broll/ --json
uva fetch-url "https://example.com/photo.jpg" --out-dir broll/ --license "CC0"
```

### Analyze, Assemble, QC & Export Credits
```bash
uva doctor --network
uva analyze input.mp4 --pacing medium --contact-sheet work/storyboard.jpg --emit-manifest work/edit.json --json
uva assemble work/edit.json --out output/final.mp4 --dry-run
uva assemble work/edit.json --out output/final.mp4 --auto-even --qc-dir work/qc/
uva credits broll/ --format youtube
uva mcp
```

---

## Testing & Verification

```bash
python3 -m pytest -v
```

Released under the [MIT License](LICENSE). Always inspect `SOURCES.md` / `uva credits broll/` and comply with creator licenses and platform terms before commercial publishing.

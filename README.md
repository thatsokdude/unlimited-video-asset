<p align="center">
  <img src="assets/banner.svg" alt="Unlimited Video Asset v3.0 — AAA Studio Edition" width="100%">
</p>

<p align="center">
  <a href="https://github.com/thatsokdude/unlimited-video-asset/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/thatsokdude/unlimited-video-asset/ci.yml?branch=main&label=CI&style=flat-square" alt="CI Status"></a>
  <img src="https://img.shields.io/badge/License-MIT-34d399?style=flat-square" alt="MIT License">
  <img src="https://img.shields.io/badge/Python-3.9%2B%20(Zero%20Deps)-22d3ee?style=flat-square" alt="Python Zero Deps">
  <img src="https://img.shields.io/badge/Free%20Sources-10%20(5%20Zero--Key)-f59e0b?style=flat-square" alt="10 Sources">
  <img src="https://img.shields.io/badge/MCP%20Tools-20-a78bfa?style=flat-square" alt="20 MCP Tools">
  <img src="https://img.shields.io/badge/NLE%20Export-FCPXML%20%7C%20XMEML%20%7C%20EDL-fb7185?style=flat-square" alt="NLE Export">
</p>

<p align="center">
  <strong>One open-source creative engine for Video Editors, Motion Designers, YouTubers &amp; AI Agents.</strong><br>
  Search 10 free asset libraries · Download YouTube / Instagram / TikTok / direct URLs · Reframe to 9:16 · Generate ProRes proxies &amp; moodboards · Export straight to Premiere Pro, DaVinci Resolve, Final Cut Pro &amp; After Effects.
</p>

---

## Built for Every Creator Workflow

| Persona | What You Get Out of the Box |
|---|---|
| **Video Editors** | Editable **Premiere Pro / AE (`XMEML v4`)**, **Final Cut Pro / DaVinci Resolve (`FCPXML v1.10`)**, **CMX 3600 `EDL`**, and **CSV Markers** — plus parallel **ProRes 422 Proxy** &amp; **720p H.264** proxy generation and EBU R128 **`-14 LUFS`** loudness normalization. |
| **Motion Designers** | Extract reference frames &amp; textures (`uva frames`), build visual moodboards (`uva moodboard`), blend alpha overlays (`opacity`), add `vignette`, `mirror`, cinema **`letterbox` (`2.39:1`)**, Ken Burns camera moves, and color grading presets. |
| **YouTubers &amp; Short-Form** | Smart `uva download` for **YouTube** (`--chapter`, `--skip-sponsors`, `formats`, `transcript --find`), **Instagram** (auto carousels), **TikTok** (H.264 MP4), **`--reframe 9:16`**, beat detection (`uva beats`), and copy-paste YouTube credits (`uva credits`). |
| **AI Agent Builders** | Zero-dependency **MCP stdio server (`uva-mcp`, 20 typed tools)**, `SKILL.md` for **10 AI coding agents**, `AGENTS.md`, `.claude-plugin/plugin.json`, and a **dark-cinema Local Web Studio UI (`uva studio`)**. |

---

## Quick Start (60 Seconds)

### Option 1 — Launch the Local Web Studio UI (`uva studio`)
```bash
git clone https://github.com/thatsokdude/unlimited-video-asset.git
cd unlimited-video-asset
python3 scripts/uva.py studio
```
Opens a dark-cinema browser studio at `http://127.0.0.1:8787` with **Asset Explorer (10 sources)**, **Social &amp; YouTube Downloader**, **Library &amp; NLE Timeline Exporter**, and **Doctor &amp; MCP Config**.

### Option 2 — One-Line AI Agent Skill Install (macOS / Linux)
```bash
curl -fsSL https://raw.githubusercontent.com/thatsokdude/unlimited-video-asset/main/install.sh | bash
```
Or install for a specific agent:
```bash
./install.sh --agent claude        # claude | antigravity | cursor | codex | windsurf | cline | roo | opencode | copilot | openclaw | all
./install.sh --print-mcp-config    # Ready-to-paste MCP config (20 tools)
```
Windows (PowerShell):
```powershell
.\install.ps1 -Agent all
```

### Option 3 — Global CLI &amp; MCP Server (`pip`, Zero Python Dependencies)
```bash
pip install git+https://github.com/thatsokdude/unlimited-video-asset.git
uva doctor --network
uva-studio
uva-mcp
```

---

## Why Creators Choose Unlimited Video Asset

| Feature | Paid Stock / Downloader Stacks (\$30–\$80/mo) | **Unlimited Video Asset v3.0 (Free, MIT)** |
|---|---|---|
| **Zero-Key Asset Archives** | None | **5 built-in** (Wikimedia, NASA, Internet Archive [V/P/A], ArtIC CC0, Cleveland CC0) |
| **Optional Free APIs** | Paid tiers | **5 more** (Pexels, Pixabay, Unsplash, Freesound SFX, Giphy) |
| **Social &amp; YouTube Speed** | Single-threaded, ad-filled sites | **`-N 8` concurrent fragments, optional `aria2c`, `--fast` single-pass, parallel `batch --workers N`** |
| **Editable NLE Timelines** | Flat MP4 only | **`FCPXML v1.10`, Premiere `XMEML v4`, `EDL`, Markers CSV &amp; Chapters TXT** |
| **Motion &amp; Audio Suite** | Separate apps | **ProRes Proxy, Moodboards, Frame Extractor, Beat Detector, `-14 LUFS` Loudnorm** |
| **Preview Speed** | Slow full renders | **`--draft` ultrafast 720p + auto GPU encoder probe (`VideoToolbox`/`NVENC`/`QSV`/`VAAPI`)** |
| **Local Studio UI + MCP** | Cloud lock-in | **Localhost Web Studio UI + 20-tool zero-dep MCP Server** |

---

## Unified CLI Cheat Sheet (`uva`)

### Social &amp; Universal Downloading
```bash
# Smart router: YouTube, Shorts, playlists, Instagram carousels, TikTok, X, Reddit, Vimeo, or direct media URL
uva download ytdlp:iufG3-wrFHA --chapter 2 --skip-sponsors --reframe 9:16 --out-dir broll/ --json
uva download "https://www.instagram.com/p/CODE/" --out-dir broll/
uva download "https://www.tiktok.com/@user/video/123" --out-dir broll/
uva download "https://example.com/footage.mp4" --out-dir broll/

# Speed-boosted batch download + transcript keyword finder + format inspector
uva yt formats ytdlp:iufG3-wrFHA
uva yt transcript ytdlp:iufG3-wrFHA --find orbit --json
uva yt batch @examples/batch-urls.txt --out-dir broll/ --workers 4 --concurrent-fragments 8 --skip-sponsors --json
```

### 10-Source Free Internet Assets (Parallel Metadata Engine)
```bash
uva sources
uva search "ocean waves" --type video --orientation landscape --n 6 --pretty
uva search "vintage ocean" --type photo --source artic,cleveland,archive --n 4 --pretty
uva search "rain ambience" --type audio --n 5 --pretty
uva batch-get nasa:NHQ_001 wikimedia:65753450 artic:889 --out-dir broll/ --json
uva fetch-url "https://example.com/asset.mp4" --out-dir broll/ --license "CC0"
```

### Motion-Graphics, Audio &amp; NLE Timeline Pipeline
```bash
# Fast preview render + GPU acceleration + EBU R128 loudness normalization
uva assemble examples/youtube-documentary.json --out draft.mp4 --draft --hwaccel auto
uva assemble examples/youtube-documentary.json --out final.mp4 --normalize-audio --qc-dir qc/

# Export editable timeline to Premiere Pro / DaVinci Resolve / Final Cut Pro / After Effects
uva export examples/youtube-documentary.json --format all --out nle_export/

# Pro creator utilities
uva proxy broll/ --out-dir proxies/ --codec prores --workers 4
uva frames input.mp4 --out-dir refs/ --every 2.0 --max-frames 16
uva moodboard broll/ --out work/moodboard.jpg --cols 4
uva loudnorm final.mp4 --out final_yt.mp4 --target -14
uva beats music.mp3 --json
uva credits broll/ --format youtube
```

---

## Optional Free API Keys

All 5 zero-key archives work immediately. Export any free key below to activate all 10 sources:

```bash
export PEXELS_API_KEY="..."
export PIXABAY_API_KEY="..."
export UNSPLASH_ACCESS_KEY="..."
export FREESOUND_API_KEY="..."   # SFX, foley & ambient audio
export GIPHY_API_KEY="..."       # MP4 reaction clips & loops
```

---

## Documentation &amp; Examples

- [SKILL.md](SKILL.md) — AI Agent Skill instructions
- [AGENTS.md](AGENTS.md) — Codex / Devin / Amp / Goose instructions
- [references/agent-integrations.md](references/agent-integrations.md) — 10 skill agents + 7 MCP client configs
- [references/manifest-schema.md](references/manifest-schema.md) — Full cutaway manifest schema (`grade`, `letterbox`, `opacity`, `vignette`, `mirror`, `music`, etc.)
- [references/sources-and-licensing.md](references/sources-and-licensing.md) — All 10 sources &amp; licensing guide
- [examples/](examples/) — Ready-to-use documentary, vertical 9:16 Reel, and batch URL templates
- [CHANGELOG.md](CHANGELOG.md) · [CONTRIBUTING.md](CONTRIBUTING.md) · [LICENSE](LICENSE)

---

## Testing

```bash
python3 -m pytest -v
```

Released under the [MIT License](LICENSE). Always verify licenses via `SOURCES.md` / `uva credits broll/` before commercial publication.

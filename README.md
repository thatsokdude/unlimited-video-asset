# Unlimited Video Asset

> **Find unlimited B-roll, stock footage, public-domain archives, photos, and `yt-dlp` web clips — analyze your video's pacing, and assemble pro-grade cutaways over your original audio.**

An open-source AI Agent Skill (`SKILL.md`) and standalone zero-dependency Python CLI toolkit that works with **Claude Code**, **Antigravity / Gemini**, **Cursor**, **Codex**, **Windsurf**, **Cline**, **OpenCode**, and any agent that reads `SKILL.md`.

---

## Why Unlimited Video Asset?

| Capability | Basic Stock B-Roll Skills | **Unlimited Video Asset** |
|---|---|---|
| Works with **zero API keys** | No (requires paid/keyed setup) | **Yes** — Wikimedia Commons, Internet Archive, NASA + `yt-dlp` |
| Free Stock Libraries | Pixabay, Pexels, Unsplash | **Pixabay, Pexels, Unsplash + Wikimedia, Internet Archive, NASA** |
| **`yt-dlp` Integration** | None | **Search (with `--cc-only`), metadata inspect, exact `--start`/`--end` section clipping, subtitle grab** |
| Video Intelligence | Manual guessing | **`analyze.py`** — probes video, detects scene cuts & silences, suggests cutaway slots, generates visual storyboard contact sheets |
| Still Photos as B-Roll | Not supported | **Ken Burns animation** (`zoom-in`, `zoom-out`, `pan-left`, `pan-right`, `static`) |
| Layouts & Aspect Ratios | Full-frame crop only | **Full-frame, Blurred-BG `contain` (9:16 friendly), Picture-in-Picture (`pip-*`), 50/50 Split-Screen (`split-*`)** |
| Transitions, Speed & Audio | Hard cut, muted only | **Crossfades, slow-mo/timelapse (`speed`), seamless `loop`, bit-exact audio copy OR B-roll mixing + ducking** |
| Visual QC & Checkup | Manual | **Built-in `--qc-dir` before/during/after contact sheets + `doctor.py` health check** |
| Attribution Tracking | Basic append | **Deduplicated `SOURCES.md` + machine-readable `SOURCES.json` with license warnings** |

---

## Quick Install for Your AI Agent

### One-Line Installer (Recommended)

```bash
curl -fsSL https://raw.githubusercontent.com/thatsokdude/unlimited-video-asset/main/install.sh | bash
```

Or clone and install for a specific AI agent:

```bash
git clone https://github.com/thatsokdude/unlimited-video-asset.git
cd unlimited-video-asset

# Pick your agent (claude | antigravity | cursor | codex | openclaw | all)
./install.sh --agent claude
./install.sh --agent antigravity
./install.sh --agent all
```

### Manual Install

Clone directly into your agent's skills directory:

- **Claude Code:** `git clone https://github.com/thatsokdude/unlimited-video-asset ~/.claude/skills/unlimited-video-asset`
- **Antigravity / Gemini:** `git clone https://github.com/thatsokdude/unlimited-video-asset ~/.gemini/antigravity/skills/unlimited-video-asset`
- **Cursor:** `git clone https://github.com/thatsokdude/unlimited-video-asset ~/.cursor/skills/unlimited-video-asset`
- **Codex:** `git clone https://github.com/thatsokdude/unlimited-video-asset ~/.codex/skills/unlimited-video-asset`

Then simply ask your AI agent:
> *"Use `unlimited-video-asset` to analyze `talk.mp4`, find matching B-roll clips, and cut them in with smooth fades."*

---

## Prerequisites & Optional API Keys

- **Python 3.9+** (standard library only — zero `pip` packages required for the scripts!)
- **`ffmpeg` & `ffprobe`** (required for video analysis and cutaway rendering)
  - macOS: `brew install ffmpeg`
  - Ubuntu/Debian: `sudo apt-get install ffmpeg`
- **`yt-dlp`** (optional, required for YouTube/web clip fetching)
  - `pip install -U yt-dlp` or `brew install yt-dlp`

### Optional Free Stock API Keys

The toolkit works immediately with **no keys** (via Wikimedia Commons, Internet Archive, NASA, and `yt-dlp`). To also search Pexels, Pixabay, and Unsplash, export any of these free keys:

```bash
export PEXELS_API_KEY="your-key"
export PIXABAY_API_KEY="your-key"
export UNSPLASH_ACCESS_KEY="your-key"
```

Run the built-in health checkup anytime:

```bash
python3 scripts/doctor.py
```

---

## CLI Cheat Sheet

### 1. Health Checkup (`scripts/doctor.py`)
```bash
python3 scripts/doctor.py               # Human-readable status report
python3 scripts/doctor.py --json        # Machine-readable JSON for AI agents
python3 scripts/doctor.py --network     # Also verify live endpoint reachability
```

### 2. Analyze Source Video (`scripts/analyze.py`)
```bash
python3 scripts/analyze.py input.mp4 --pacing medium --contact-sheet storyboard.jpg --json
```

### 3. Search & Download Free Assets (`scripts/assets.py`)
```bash
# Search keyless public-domain + any configured stock APIs
python3 scripts/assets.py search "ocean waves sunset" --type video --orientation landscape --n 6

# Filter by specific sources
python3 scripts/assets.py search "apollo moon landing" --source nasa,archive,wikimedia --type video

# Download a chosen result (logs credits to broll/SOURCES.md + broll/SOURCES.json)
python3 scripts/assets.py get nasa:NHQ_2019_0311_Go_Forward --out-dir broll/
```

### 4. Search & Clip Web Video via `yt-dlp` (`scripts/ytdlp_fetch.py`)
```bash
# Search YouTube Creative Commons videos
python3 scripts/ytdlp_fetch.py search "vintage synthesizer demo" --cc-only --n 5

# Inspect metadata before downloading
python3 scripts/ytdlp_fetch.py info "https://www.youtube.com/watch?v=dQw4w9WgXcQ"

# Download ONLY seconds 00:00:15 to 00:00:22 at <=1080p MP4
python3 scripts/ytdlp_fetch.py get "https://www.youtube.com/watch?v=VIDEO_ID" \
  --start 00:00:15 --end 00:00:22 --max-height 1080 --out-dir broll/

# Download audio-only (for SFX / ambient beds)
python3 scripts/ytdlp_fetch.py get "https://www.youtube.com/watch?v=VIDEO_ID" \
  --audio-only --start 00:00:05 --end 00:00:20 --out-dir broll/

# Grab subtitles/captions to find exact quote timestamps
python3 scripts/ytdlp_fetch.py subs "https://www.youtube.com/watch?v=VIDEO_ID" --out-dir work/
```

### 5. Assemble Cutaways (`scripts/assemble.py`)
```bash
# Validate manifest & preview ffmpeg plan without rendering
python3 scripts/assemble.py edit.json --out final.mp4 --dry-run

# Render with automatic before/mid/after QC contact sheet
python3 scripts/assemble.py edit.json --out final.mp4 --qc-dir qc/
```

See [references/manifest-schema.md](references/manifest-schema.md) for all layout, Ken Burns, transition, speed, looping, blurred-background `contain`, and audio ducking options.

---

## Repository Layout

```text
unlimited-video-asset/
├── SKILL.md                            # AI Agent Skill entry point
├── README.md                           # Quickstart & documentation
├── LICENSE                             # MIT License
├── install.sh                          # Universal multi-agent installer
├── scripts/
│   ├── doctor.py                       # Environment & dependency checkup
│   ├── analyze.py                      # Video probe, scene/silence detection, storyboard & slot planner
│   ├── assets.py                       # Unified search & download (Wikimedia, Archive, NASA, Pexels, Pixabay, Unsplash)
│   ├── ytdlp_fetch.py                  # yt-dlp search, metadata, clip-section download & subtitles
│   └── assemble.py                     # Pro cutaway renderer (video + Ken Burns photos, PiP, split, fade, ducking, QC)
├── references/
│   ├── workflow-guide.md               # Step-by-step AI agent creative workflow
│   ├── sources-and-licensing.md        # Source directory, API key setup & attribution rules
│   └── manifest-schema.md              # Complete JSON manifest specification & recipes
├── tests/
│   ├── test_assemble.py                # Real ffmpeg rendering & QC verification tests
│   ├── test_assets.py                  # Multi-source search, filter, cache & attribution tests
│   ├── test_ytdlp.py                   # yt-dlp CLI construction, time-range & metadata tests
│   └── test_analyze_and_doctor.py      # Video analysis, storyboard & health check tests
└── .github/workflows/ci.yml            # Automated CI running the full test suite
```

---

## Testing

```bash
python3 -m pytest -v
```

---

## Licensing & Responsible Use

This project is released under the [MIT License](LICENSE).

When sourcing footage from external libraries or `yt-dlp`, always check `SOURCES.md` and respect each creator's license terms, copyright law, and platform terms of service. Public-domain (NASA, Internet Archive PD) and Creative Commons (`--cc-only`, Wikimedia, Pexels, Pixabay, Unsplash) assets are recommended for commercial publishing.

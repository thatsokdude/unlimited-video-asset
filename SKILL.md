---
name: unlimited-video-asset
description: Source unlimited B-roll, stock footage, archival clips, photos, and yt-dlp web clips (Wikimedia Commons, Internet Archive, NASA, Pixabay, Pexels, Unsplash, YouTube & 1,000+ yt-dlp sites), search transcripts for exact quote timestamps, analyze source videos (including rotated mobile video), and assemble pro-grade cutaways (full-frame, blurred-background contain, Ken Burns photos, PiP, split-screen, fades, speed, color grading, credit burn-in, music beds, audio ducking) with zero Python dependencies. Works as a SKILL.md skill, unified CLI (uva), or MCP stdio server.
---

# Unlimited Video Asset (v2.0)

An all-in-one video asset sourcing, `yt-dlp` clip & transcript fetching, video analysis, and cutaway assembly toolkit for AI agents. Works **out of the box with zero API keys** via public-domain & Creative Commons libraries (**Wikimedia Commons, Internet Archive, NASA**) and **`yt-dlp`**, and unlocks stock catalogs when optional free API keys (`PEXELS_API_KEY`, `PIXABAY_API_KEY`, `UNSPLASH_ACCESS_KEY`) are set.

> `<SKILL_DIR>` refers to the folder where this skill is installed. You can invoke either individual scripts (`<SKILL_DIR>/scripts/<script>.py`), the unified CLI (`python3 <SKILL_DIR>/scripts/uva.py`), or the zero-dependency MCP server (`python3 <SKILL_DIR>/scripts/mcp_server.py` — see [references/agent-integrations.md](references/agent-integrations.md)).

## 0. Run an Environment Checkup First

```bash
python3 <SKILL_DIR>/scripts/uva.py doctor --json
```

Verifies `ffmpeg`, `ffprobe`, `yt-dlp`, required & optional filters (`drawtext`, `afade`, `eq`, `colorbalance`), cache writability, MCP readiness, and configured API sources.

## 1. Analyze the Source Video & Generate a Starter Plan

Read [references/workflow-guide.md](references/workflow-guide.md) for the complete creative workflow.

```bash
python3 <SKILL_DIR>/scripts/uva.py analyze path/to/video.mp4 \
  --pacing medium \
  --contact-sheet work/source-storyboard.jpg \
  --emit-manifest work/edit.json \
  --json
```

Honors mobile rotation metadata (vertical iPhone/Android clips), detects scene changes and silence intervals, suggests non-overlapping cutaway slots, and writes a ready-to-fill skeleton `work/edit.json`. Never fabricate footage claims or present stock/archival clips as filmed by the creator.

## 2. Source Video, Photo & Audio Assets

### A. Parallel Multi-Source Free Stock & Public-Domain Search

```bash
# Search keyless public-domain archives + any configured stock APIs in parallel
python3 <SKILL_DIR>/scripts/uva.py search "aerial city night skyline" \
  --type video \
  --orientation landscape \
  --min-duration 3 \
  --n 6 --pretty

# Optional: fetch only the lightweight preview thumbnail to inspect visually first
python3 <SKILL_DIR>/scripts/uva.py preview wikimedia:123456 --out work/thumb.jpg

# Download only chosen asset(s) — deduplicated attribution logged to broll/SOURCES.md & SOURCES.json
python3 <SKILL_DIR>/scripts/uva.py get pexels:123456 --out-dir broll/

# Inspect or clear the 24h search lookup cache
python3 <SKILL_DIR>/scripts/uva.py cache --stats
```

### B. Universal Web Video, Audio, Transcript & Clip-Range Fetching (`yt-dlp`)

Supports full URLs AND shorthand `ytdlp:VIDEO_ID` returned by `search`:

```bash
# Search YouTube (prefer --cc-only for Creative Commons reusable footage)
python3 <SKILL_DIR>/scripts/uva.py yt search "earth from space nasa" --cc-only --n 6 --json

# Inspect metadata (duration, license, chapters, resolution, available subtitles)
python3 <SKILL_DIR>/scripts/uva.py yt info ytdlp:iufG3-wrFHA --json

# Find exact spoken moments with clean, deduplicated timestamped transcript search
python3 <SKILL_DIR>/scripts/uva.py yt transcript ytdlp:iufG3-wrFHA --find earth --json

# Download ONLY the exact seconds you need (fast, tiny download!)
python3 <SKILL_DIR>/scripts/uva.py yt get ytdlp:iufG3-wrFHA \
  --start 00:00:26 --end 00:00:34 \
  --max-height 1080 \
  --out-dir broll/
```

See [references/sources-and-licensing.md](references/sources-and-licensing.md) for license guidance. Non-open licenses are automatically tagged `[REVIEW LICENSE]` in `SOURCES.md`.

## 3. Assemble Cutaways into the Video

Full schema and creative recipes are in [references/manifest-schema.md](references/manifest-schema.md).

Features supported in `edit.json`:
- **Video or Still Photo**: Still images (`.jpg`, `.png`, `.webp`) animate with Ken Burns `motion` (`zoom-in`, `zoom-out`, `pan-left`, `pan-right`, `static`).
- **Layouts (`layout`)**: `full`, `pip-tr`, `pip-tl`, `pip-br`, `pip-bl`, `split-left`, `split-right`, `split-top`, `split-bottom`.
- **Fit Modes (`fit`)**: `cover` (center-crop) or `contain` (letterbox over blurred background — ideal for 16:9 clips inside 9:16 vertical shorts).
- **Color Grading (`grade`)**: `none`, `cinematic`, `vintage`, `bw`, `vibrant`, `cool`.
- **Credit Burn-In (`credit`)**: Optional on-screen label pill (e.g. `"Footage: NASA"`, `"credit_position": "bl"`). Auto-skips cleanly if FFmpeg lacks `drawtext`.
- **Transitions & Timing**: `cut` or `fade` (`transition_duration`), `source_start`, `duration`, `speed`, `loop`. Back-to-back zero-gap cutaways are cleanly frame-isolated.
- **Audio & Music Bed**: When muted with no `music`, original audio is **bit-for-bit untouched** (`-c:a copy`). Enable `audio_volume` + `duck_original` on cutaways or add top-level `"music": {"file": "bgm.mp3", "volume": 0.12, "loop": true, "fade_in": 1.0, "fade_out": 2.0}` for automatic normalized mixing.
- **Mobile & Odd Sizes**: Honors mobile rotation metadata automatically; pass `--auto-even` (or `"auto_even": true`) to pad odd source dimensions by 1px for H.264 compatibility.

Validate first with `--dry-run`, then render and generate QC frames:

```bash
python3 <SKILL_DIR>/scripts/uva.py assemble work/edit.json --out output/final.mp4 --dry-run
python3 <SKILL_DIR>/scripts/uva.py assemble work/edit.json --out output/final.mp4 --qc-dir work/qc/
```

## 4. Visual QC & Export Credits

1. Inspect `work/qc/qc-sheet.jpg` (or individual before/mid/after frames) to verify framing, orientation, color grade, and credits.
2. Export copy-pasteable attribution credits for the creator's description:
   ```bash
   python3 <SKILL_DIR>/scripts/uva.py credits broll/ --format youtube
   ```

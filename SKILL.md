---
name: unlimited-video-asset
description: Source unlimited B-roll, stock footage, archival clips, photos, and yt-dlp web clips (Wikimedia Commons, Internet Archive, NASA, Pixabay, Pexels, Unsplash, YouTube & 1,000+ yt-dlp sites), analyze source videos for pacing and scene cuts, and assemble pro-grade cutaways (full-frame, blurred-background contain, Ken Burns photos, PiP, split-screen, fades, speed, audio ducking) while preserving original audio and tracking attribution. Use whenever the user wants B-roll, video assets, stock footage, yt-dlp clip downloads, or cutaways added to a video.
---

# Unlimited Video Asset

An all-in-one video asset sourcing, clip downloading (`yt-dlp`), video analysis, and cutaway assembly skill for AI agents. Works **out of the box with zero API keys** via public-domain & Creative Commons libraries (Wikimedia Commons, Internet Archive, NASA) and `yt-dlp`, and unlocks even larger stock catalogs when optional free API keys (`PEXELS_API_KEY`, `PIXABAY_API_KEY`, `UNSPLASH_ACCESS_KEY`) are set.

> `<SKILL_DIR>` refers to the folder where this skill is installed.

## 0. Run an Environment Checkup First

Before starting a large job, verify `ffmpeg`, `ffprobe`, `yt-dlp`, and configured sources:

```bash
python3 <SKILL_DIR>/scripts/doctor.py --json
```

If `yt-dlp` or `ffmpeg` is missing, tell the user how to install them (from `doctor.py` output) or proceed with the available tools.

## 1. Analyze the Source Video & Plan the Shot List

Read [references/workflow-guide.md](references/workflow-guide.md) for the complete creative workflow. Start by inspecting the source video so every cutaway matches its aspect ratio, pacing, and natural cut points:

```bash
python3 <SKILL_DIR>/scripts/analyze.py path/to/video.mp4 \
  --pacing medium \
  --contact-sheet work/source-storyboard.jpg \
  --json
```

This reports exact dimensions, FPS, orientation (`landscape` / `portrait` / `square`), duration, detected scene changes, silence intervals, and suggested non-overlapping cutaway slots. Build a timestamped shot list grounded in what is actually said or shown. Never fabricate footage claims or present stock/archival clips as filmed by the creator.

## 2. Source Video & Photo Assets

### A. Free Stock & Zero-Key Public Domain Libraries (`scripts/assets.py`)

Search across keyless public-domain/CC sources (`wikimedia`, `archive`, `nasa`) and any configured stock APIs (`pexels`, `pixabay`, `unsplash`) in a single command:

```bash
# Works with zero API keys (uses wikimedia, archive, nasa + any keyed stock APIs automatically)
python3 <SKILL_DIR>/scripts/assets.py search "aerial city night skyline" \
  --type video \
  --orientation landscape \
  --min-duration 3 \
  --n 6

# Download only the chosen clip(s) — logs attribution automatically to broll/SOURCES.md & SOURCES.json
python3 <SKILL_DIR>/scripts/assets.py get pexels:123456 --out-dir broll/
python3 <SKILL_DIR>/scripts/assets.py get nasa:NHQ_2019_0311_Go_Forward --out-dir broll/
```

Tips:
- Search using **concrete visual descriptions** ("close-up hands typing on mechanical keyboard warm lighting"), not raw transcript text.
- Match `--orientation` to the source video (or use `"fit": "contain"` in `assemble.py` to place landscape clips cleanly into 9:16 vertical videos over a blurred background).
- Avoid bulk downloading; inspect search results (and preview URLs) and download only the chosen assets.

### B. Universal Web Video, Audio & Clip-Range Fetching (`scripts/ytdlp_fetch.py`)

When the user provides a URL (YouTube, Vimeo, TikTok, X, archival streams, etc.) or asks to search YouTube for reference / Creative Commons footage:

```bash
# Search YouTube (prefer --cc-only for Creative Commons reusable footage)
python3 <SKILL_DIR>/scripts/ytdlp_fetch.py search "retro computer laboratory 1980s" \
  --cc-only --n 6 --json

# Inspect metadata (duration, license, chapters, resolution) before downloading
python3 <SKILL_DIR>/scripts/ytdlp_fetch.py info "https://www.youtube.com/watch?v=VIDEO_ID" --json

# Download ONLY the exact 6-second clip you need (fast, tiny download!)
python3 <SKILL_DIR>/scripts/ytdlp_fetch.py get "https://www.youtube.com/watch?v=VIDEO_ID" \
  --start 00:01:12 --end 00:01:18 \
  --max-height 1080 \
  --out-dir broll/

# Optional: grab subtitles/transcript to pinpoint exact timestamps first
python3 <SKILL_DIR>/scripts/ytdlp_fetch.py subs "https://www.youtube.com/watch?v=VIDEO_ID" --out-dir work/
```

Every download appends complete provenance (title, uploader, URL, license, clip range) to `<out-dir>/SOURCES.md` and `<out-dir>/SOURCES.json`. Review [references/sources-and-licensing.md](references/sources-and-licensing.md) and flag non-CC / Standard License web clips so the creator can verify permissions or fair-use compliance before publishing.

## 3. Assemble Cutaways into the Video (`scripts/assemble.py`)

Write a JSON manifest (full schema & creative recipes in [references/manifest-schema.md](references/manifest-schema.md)). All timestamps are in seconds; relative paths resolve against the manifest file's directory.

Supported features per cutaway:
- **Video or Still Photo**: Still images (`.jpg`, `.png`, `.webp`) automatically animate with Ken Burns `motion` (`zoom-in`, `zoom-out`, `pan-left`, `pan-right`, `static`).
- **Layouts (`layout`)**: `full` (default), `pip-tr`, `pip-tl`, `pip-br`, `pip-bl`, `split-left`, `split-right`, `split-top`, `split-bottom`.
- **Fit Modes (`fit`)**: `cover` (center-crop, default) or `contain` (letterbox over blurred background — great for landscape clips inside 9:16 vertical videos).
- **Transitions (`transition`)**: `cut` (default) or `fade` (`transition_duration` in seconds, default `0.35`).
- **Timing**: `source_start`, `duration`, `speed` (e.g. `0.5` slow-mo, `1.5` timelapse), `loop` (`true` to seamlessly loop short clips).
- **Audio**: Default `audio_volume: 0.0` keeps original audio **bit-for-bit untouched** (`-c:a copy`). Set `audio_volume` (e.g. `0.4`) and `duck_original` (e.g. `0.35`) when mixing B-roll sound or SFX.

Example manifest (`edit.json`):

```json
{
  "video": "original.mp4",
  "cutaways": [
    {
      "file": "broll/city-night.mp4",
      "at": 3.5,
      "source_start": 1.0,
      "duration": 3.0,
      "layout": "full",
      "fit": "cover",
      "transition": "fade",
      "transition_duration": 0.3
    },
    {
      "file": "broll/vintage-photo.jpg",
      "at": 9.0,
      "duration": 3.5,
      "motion": "zoom-in",
      "layout": "pip-tr",
      "pip_scale": 0.38
    }
  ]
}
```

Validate first with `--dry-run`, then render to a **new** path (existing files are never overwritten unless `--force` is passed) and generate QC frames:

```bash
python3 <SKILL_DIR>/scripts/assemble.py edit.json --out output/final.mp4 --dry-run
python3 <SKILL_DIR>/scripts/assemble.py edit.json --out output/final.mp4 --qc-dir work/qc/
```

## 4. Visual QC & Attribution Checkup

1. Inspect the generated QC contact sheet (`work/qc/qc-sheet.jpg` or per-cutaway before/mid/after frames) to verify framing, aspect ratio, and timing.
2. Confirm original audio sync and duration match the source video.
3. Deliver the final video along with the credits compiled from `broll/SOURCES.md` so the creator can paste attribution into their description.

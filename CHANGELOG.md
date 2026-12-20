# Changelog

All notable changes to **Unlimited Video Asset** are documented in this file.

## v3.0.0 — AAA Studio Edition (2026-12-19)
### Added
- **Local Web Studio UI (`uva studio` / `scripts/studio.py` + `studio/index.html`)** — zero-build, dark-cinema browser dashboard with 4 tabs (Asset Explorer, Social & YouTube Downloader, Library & NLE Export, Doctor & MCP).
- **Pro NLE Timeline Exporter (`scripts/export_nle.py` / `uva export`)** — export any cutaway manifest directly to **Final Cut Pro / DaVinci Resolve (`FCPXML v1.10`)**, **Adobe Premiere Pro / After Effects (`XMEML v4`)**, **CMX 3600 Broadcast (`EDL`)**, **Markers CSV**, and **YouTube Chapters TXT**.
- **Motion-Graphics & Creator Suite (`scripts/motion.py`)**:
  - `uva proxy` — parallel **Apple ProRes 422 Proxy** (`.mov`) and fast 720p H.264 editing proxies.
  - `uva frames` — extract reference stills/textures for After Effects, Blender, or moodboards.
  - `uva moodboard` — auto-generate a single visual contact sheet from any media folder.
  - `uva loudnorm` — EBU R128 broadcast/YouTube `-14 LUFS` loudness normalization.
  - `uva beats` — pure-FFmpeg audio beat/drop detector with BPM estimate.
- **Speed Overhaul**:
  - Parallel per-item metadata fetches inside `search_nasa()` and `search_archive()` (4x–6x faster).
  - `yt-dlp` `-N 8` concurrent fragments, optional `--use-aria2`, `--fast` single-pass mode, and parallel `batch --workers N`.
  - `assemble.py --draft` (fast max-720p `ultrafast` previews), `--hwaccel auto` (verified GPU H.264 encoder probe), and `--threads N`.
- **Creative Renderer Upgrades (`assemble.py`)**: `mirror`, `vignette`, `opacity`, cinema `letterbox` (`2.39:1` / `2.35:1` / `1.85:1`), and `--normalize-audio`.
- **MCP Server v3.0 (20 typed tools)** — added `export_nle_timeline`, `generate_proxies`, `build_moodboard`, and `detect_audio_beats`.
- **Thread-safe `record_source()`** inside `scripts/_common.py`.
- **AAA Presentation**: `assets/banner.svg`, `examples/`, `CONTRIBUTING.md`, and upgraded `README.md`.

## v2.1.0 — Social Downloader & 10-Source Engine (2026-12-19)
- Smart `uva download` router (YouTube, Shorts, playlists, Instagram carousels, TikTok H.264, X, Reddit, Vimeo, SoundCloud & direct media URLs).
- YouTube `--chapter`, `--split-chapters`, `--skip-sponsors`, `formats`, `search --sort date --duration`.
- Built-in `--reframe 9:16|16:9|1:1` (`contain` blurred-BG / `cover` crop) and `uva reframe`.
- Expanded to 10 asset sources (5 zero-key: Wikimedia, NASA, Internet Archive [video+photo+audio], ArtIC CC0, Cleveland Art CC0; 5 optional keyed: Pexels, Pixabay, Unsplash, Freesound, Giphy).
- Direct URL `fetch-url` (with HTML rejection) & parallel `batch-get`.
- Expanded MCP server to 16 typed tools.

## v2.0.0 — Universal AI Agent Toolkit (2026-12-19)
- Added `scripts/uva.py` unified CLI, zero-dep `scripts/mcp_server.py` (12 tools), `AGENTS.md`, `.claude-plugin/plugin.json`, `install.ps1`, HTTP retries, 24h TTL cache, rotated mobile video support, `--auto-even`, `grade`, `credit` burn-in, `music` bed, `transcript --find`, `preview`, and `credits` export.

## v1.0.0 — Initial Release (2026-12-12)
- Reverse-engineered & upgraded `free-b-roll` with zero-key sources, `yt-dlp`, `analyze.py`, `doctor.py`, Ken Burns photos, PiP, split-screen, fades, speed, loop, and audio ducking.

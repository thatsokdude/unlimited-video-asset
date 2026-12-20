# Changelog

## v4.0.0 — Triple A Studio: Unlimited Free Video Assets (2026-12-19)

A laser-focused reboot removing all Premiere Pro / NLE / motion-graphics / video-editing clutter to become the ultimate **unlimited free asset downloader** and **autonomous AI agent skill**.

### Added
- **5 new zero-key free internet asset sources (now 15 total: 10 zero-key + 5 keyed):**
  - `peertube` — Federated CC0/CC-BY/CC-BY-SA MP4 videos via SepiaSearch (parallel instance lookups)
  - `inaturalist` — CC0/CC-BY nature photography & wildlife field recordings
  - `polyhaven` — 100% CC0 2K/4K HDRI backdrops & PBR diffuse textures
  - `ccmixter` — Creative Commons (`lic=by`) music & stems
  - `iconify` — 200,000+ open-source scalable SVG icons
- **5 asset types:** `video`, `photo`, `audio`, `music`, and `icon` (`.svg` and `.flac` support included).
- **One-Command Asset Pack Builder (`scripts/pack.py`, `uva pack`, `build_asset_pack` MCP tool):**
  - Auto-expands `--topic` into a 5-bucket starter kit (`videos/`, `photos/`, `audio/`, `music/`, `icons/`) or parses inline shot-lists and `@file.txt`.
  - Automatic candidate fallback, pack-wide URL + SHA-256 deduplication, `PACK.json`, `SOURCES.json`, `SOURCES.md`, and `CREDITS.txt`.
- **Smart Quality Ranking & `--commercial-only` / `--safe`:**
  - `score_hit()` ranks by commercial license safety, orientation match, HD/4K resolution, sweet-spot duration, and preview availability with round-robin cross-source interleaving.
- **SHA-256 Deduplication & Integrity/License Auditor (`uva audit`, `audit_and_credits` MCP tool):**
  - Classifies tracked assets into `public_domain_cc0`, `attribution_required`, `needs_review`, and `missing_or_empty`.
- **Broader Social Media Coverage & Mixed Batch Routing (`scripts/ytdlp_fetch.py`):**
  - Explicit detection for `dailymotion`, `pinterest`, `bilibili`, `linkedin`, `threads`, `bluesky`, `rumble`, and `odysee`.
  - `uva yt batch` now routes direct media URLs automatically alongside social/web URLs in parallel.
- **Autonomous AI Agent Activation:**
  - Rewrote `SKILL.md` frontmatter and `AGENTS.md` to auto-trigger on user intent without requiring users to name the tool.
  - Added drop-in Cursor/Windsurf auto-trigger rule: `references/cursor-rule.mdc`.
  - Added `aaa` CLI alias alongside `uva`, `uva-mcp`, and `uva-studio`.
- **Triple A Studio Web UI Refresh (`studio/index.html`, `scripts/studio.py`):**
  - Focused 4-tab pure-asset dashboard with `/api/pack`, `/api/audit`, and commercial-safe filtering.
- **Parallel 10-API Doctor Probes (`scripts/doctor.py`):** Probes all 10 zero-key sources concurrently.
- **Example multi-type shot-list:** `examples/shotlist-documentary.txt`.

### Removed
- Removed all non-asset-downloading editing/NLE/motion-graphics modules (`export_nle.py`, `motion.py`, `assemble.py`, `analyze.py`, `manifest-schema.md`, editing example manifests, and related tests).

### Changed
- Streamlined MCP stdio server to **14 laser-focused asset-downloading tools**.
- Smart `uva download` router now handles asset IDs (`nasa:...`, `peertube:...`, `iconify:...`, etc.), direct media URLs, and social/web URLs seamlessly.
- Redesigned `assets/banner.svg` and `README.md` for Triple A Studio v4.0.

## v3.0.0 — AAA Studio Edition (2026-12-19)
- Added local Web Studio UI, parallel metadata lookups, faster `yt-dlp` downloads, and GitHub Actions CI across Python 3.10 and 3.12.

## v2.1.0 — Social Media Super-Downloader
- Added YouTube chapters, SponsorBlock, format inspection, transcript search, Instagram carousels, TikTok H.264, direct URL fetching, and 9:16/16:9/1:1 reframing.

## v2.0.0 — Unified CLI & MCP Server
- Added unified `uva` CLI, zero-dependency MCP stdio server, 10-agent installers, and thread-safe provenance tracking.

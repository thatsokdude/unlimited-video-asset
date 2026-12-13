# Asset Sources & Licensing Guide

Unlimited Video Asset combines **zero-key public-domain/CC archives**, **free stock APIs**, and **`yt-dlp`** into a single workflow with automatic provenance tracking (`SOURCES.md` and `SOURCES.json`).

---

## 1. Zero-Key Sources (Work Out of the Box)

| Source ID | Media Types | License | Best For |
|---|---|---|---|
| `wikimedia` | Video, Photo | Public Domain / Creative Commons (per-file license fetched from metadata) | Real places, historical landmarks, science, editorial visuals |
| `archive` | Video, Audio | Public Domain / CC0 / Creative Commons (filtered to open-license items) | Vintage film, retro tech, educational archives, historical footage |
| `nasa` | Video, Photo | Public Domain (NASA Media Usage Guidelines; credit NASA) | Space, rockets, Earth from orbit, aviation, engineering |

## 2. Optional Free Stock APIs

All three offer free developer keys with generous rate limits. Export whichever keys you have in your shell profile (`~/.bashrc`, `~/.zshrc`, or agent environment):

| Source ID | Environment Variable | Media Types | License Summary |
|---|---|---|---|
| `pexels` | `PEXELS_API_KEY` | Video, Photo | Free commercial use; credit Pexels & creator where practical |
| `pixabay` | `PIXABAY_API_KEY` | Video, Photo | Pixabay Content License; free commercial use, no attribution required (don't permanently cache raw search JSON) |
| `unsplash` | `UNSPLASH_ACCESS_KEY` | Photo | Unsplash License; free commercial use; photographer credit appreciated; script automatically pings `download_location` per API terms |

## 3. `yt-dlp` Web Sources (1,000+ Sites)

`scripts/ytdlp_fetch.py` wraps `yt-dlp` with creator-friendly defaults:
- **Creative Commons Search (`--cc-only`)**: Filters YouTube search results for Creative Commons licensed videos (`CC BY`).
- **Exact Clip Ranges (`--start` / `--end`)**: Uses `--download-sections` + `--force-keyframes-at-cuts` so only the requested seconds are downloaded and cleanly cut.
- **Metadata Inspection (`info`)**: Always inspect `license`, `uploader`, `duration`, and `chapters` before downloading.
- **Subtitle Extraction (`subs`)**: Pull `.vtt`/`.srt` captions to find exact quote timestamps before clipping.

### License & Attribution Responsibility

- Every download from `assets.py` or `ytdlp_fetch.py` writes a deduplicated entry to `<out-dir>/SOURCES.md` and `<out-dir>/SOURCES.json`.
- If a `yt-dlp` clip carries a **Standard YouTube License** (or unknown license), the logger marks it with `[REVIEW LICENSE]` so the creator remembers to confirm permission, transformativeness / fair use, or replace it with a CC/PD clip before monetized publication.
- Never claim stock, archival, or third-party footage was filmed by the creator.

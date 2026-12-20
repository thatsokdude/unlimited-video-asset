# Asset Sources & Licensing Guide (v2.0)

Unlimited Video Asset combines **zero-key public-domain/CC archives**, **free stock APIs**, and **`yt-dlp`** with automatic HTTP retries, 24-hour lookup caching, and provenance tracking (`SOURCES.md` + `SOURCES.json`).

---

## 1. Zero-Key Sources (Work Out of the Box)

| Source ID | Media Types | License | Best For |
|---|---|---|---|
| `wikimedia` | Video, Photo, Audio | Public Domain / Creative Commons (per-file metadata; pre-cap orientation filtering) | Real places, historical landmarks, science, editorial visuals |
| `archive` | Video, Audio | Public Domain / CC0 / Creative Commons (filtered to open-license items) | Vintage film, retro tech, educational archives, historical footage |
| `nasa` | Video, Photo, Audio | Public Domain (NASA Media Usage Guidelines; credit NASA) | Space, rockets, Earth from orbit, aviation, engineering |

## 2. Optional Free Stock APIs

| Source ID | Environment Variable | Media Types | License Summary |
|---|---|---|---|
| `pexels` | `PEXELS_API_KEY` | Video, Photo | Free commercial use; credit Pexels & creator where practical |
| `pixabay` | `PIXABAY_API_KEY` | Video, Photo | Pixabay Content License; free commercial use, no attribution required (search cache expires automatically after 24h) |
| `unsplash` | `UNSPLASH_ACCESS_KEY` | Photo | Unsplash License; free commercial use; photographer credit appreciated; script automatically pings `download_location` per API terms |

## 3. `yt-dlp` Web Sources (1,000+ Sites)

- **Creative Commons Search (`--cc-only`)**: Filters YouTube search results for Creative Commons licensed videos (`CC BY`).
- **Shorthand IDs**: Pass `ytdlp:VIDEO_ID` directly to `info`, `transcript`, `subs`, or `get`.
- **Transcript Keyword Finder (`transcript --find`)**: Deduplicates rolling auto-captions and finds exact spoken moments before clipping.
- **Exact Clip Ranges (`--start` / `--end`)**: Downloads only the requested seconds with `--download-sections` and `--force-keyframes-at-cuts`.

### Exporting Attribution Credits

Compile `SOURCES.json` into ready-to-paste credits anytime:

```bash
python3 <SKILL_DIR>/scripts/uva.py credits broll/ --format youtube
python3 <SKILL_DIR>/scripts/uva.py credits broll/ --format markdown
python3 <SKILL_DIR>/scripts/uva.py credits broll/ --format json
```

Items carrying a Standard or unspecified license are clearly flagged `[REVIEW LICENSE]` so the creator can verify permissions or fair-use compliance before publishing.

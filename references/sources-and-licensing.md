# Asset Sources & Licensing Guide (v2.1)

Unlimited Video Asset combines **5 zero-key open-access archives**, **5 optional free API libraries**, **direct URL fetching**, and **social/web video downloading via `yt-dlp`** — with automatic HTTP retries, 24-hour lookup caching, and deduplicated provenance tracking (`SOURCES.md` + `SOURCES.json`).

---

## 1. Zero-Key Sources (Work Out of the Box)

| Source ID | Media Types | License | Best For |
|---|---|---|---|
| `wikimedia` | Video, Photo, Audio | Public Domain / Creative Commons (pre-cap orientation filter) | Real places, historical landmarks, science, editorial visuals |
| `nasa` | Video, Photo, Audio | Public Domain (NASA Media Usage Guidelines; credit NASA) | Space, rockets, Earth from orbit, aviation, engineering |
| `archive` | Video, Photo, Audio | Public Domain / CC0 / Creative Commons | Vintage film, archival photos, retro tech, educational clips |
| `artic` | Photo | CC0 Public Domain (Art Institute of Chicago via IIIF) | High-res museum paintings, textures, historical art |
| `cleveland` | Photo | CC0 Public Domain (Cleveland Museum of Art) | High-res classical/historical artworks & illustrations |

## 2. Optional Free API Libraries

| Source ID | Environment Variable | Media Types | License Summary |
|---|---|---|---|
| `pexels` | `PEXELS_API_KEY` | Video, Photo | Free commercial use; credit Pexels & creator where practical |
| `pixabay` | `PIXABAY_API_KEY` | Video, Photo | Pixabay Content License; free commercial use, no attribution required (24h cache TTL) |
| `unsplash` | `UNSPLASH_ACCESS_KEY` | Photo | Unsplash License; free commercial use; script pings `download_location` per API terms |
| `freesound` | `FREESOUND_API_KEY` | Audio (SFX/foley) | Per-sound Creative Commons license (CC0 / CC BY) via high-quality MP3 preview |
| `giphy` | `GIPHY_API_KEY` | Video (MP4 loops) | Flagged `[REVIEW LICENSE]` — verify Giphy commercial terms before publishing |

## 3. Social Media & Web Downloading (`yt-dlp`)

Optimized for:
- **YouTube** (including Shorts, playlists, `--chapter`, `--split-chapters`, `--skip-sponsors` via SponsorBlock, `formats` stream inspector, `transcript --find`, `--sort date`, `--duration`)
- **Instagram** (Reels and automatic multi-slide carousel download; pass `--single` for one item)
- **TikTok** (prefers watermark-free H.264 MP4 streams)
- **X/Twitter, Reddit, Vimeo, Twitch, Facebook, SoundCloud & 1,000+ yt-dlp sites**
- **Direct Media URLs**: `uva download` and `uva fetch-url` download direct `.mp4`/`.jpg`/`.png`/`.mp3` files safely and reject HTML webpages.

Use `--compat editor` (default) for H.264 + AAC MP4 compatibility across Premiere, CapCut, DaVinci Resolve, Final Cut, QuickTime, mobile devices, and FFmpeg. Pass `--compat best` for maximum resolution (including 4K VP9/AV1).

### Exporting Attribution Credits

```bash
python3 <SKILL_DIR>/scripts/uva.py credits broll/ --format youtube
python3 <SKILL_DIR>/scripts/uva.py credits broll/ --format markdown
python3 <SKILL_DIR>/scripts/uva.py credits broll/ --format json
```

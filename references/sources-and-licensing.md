# Asset Sources & Licensing Reference (Triple A Studio v4.0)

Triple A Studio unifies **15 free internet asset sources** (10 zero-key + 5 optional keyed) plus **1,000+ social/web sites via `yt-dlp`**, automatically recording provenance, SHA-256 digests, and license classifications in `SOURCES.json` and `SOURCES.md`.

## 10 Zero-Key Sources (Work Immediately — No Signup)

| Source ID | Types | License Basis | Notes |
|---|---|---|---|
| `wikimedia` | `video`, `photo`, `audio`, `music` | CC / Public Domain (verified per file) | Massive multilingual commons archive |
| `nasa` | `video`, `photo`, `audio` | Public Domain (US Government) | Space, Earth, aeronautics, missions |
| `archive` | `video`, `photo`, `audio`, `music` | CC / Public Domain filtered query | Historical footage, audio, music, imagery |
| `peertube` | `video` | CC0 / CC BY / CC BY-SA | Federated open-video MP4s via SepiaSearch |
| `artic` | `photo` | CC0 Public Domain | Art Institute of Chicago Open Access (IIIF) |
| `cleveland` | `photo` | CC0 Public Domain | Cleveland Museum of Art Open Access |
| `inaturalist` | `photo`, `audio` | CC0 / CC-BY | Nature photography & wildlife field recordings |
| `polyhaven` | `photo` | CC0 1.0 Public Domain | 2K/4K HDRI backdrops & PBR diffuse textures |
| `ccmixter` | `music`, `audio` | CC BY (`lic=by`) | Royalty-free Creative Commons music & stems |
| `iconify` | `icon` | Open-source (MIT / Apache / CC / ISC) | 200,000+ scalable SVG icons |

## 5 Optional Keyed Sources (Auto-Enabled When Env Var Is Set)

| Source ID | Env Variable | Types | License |
|---|---|---|---|
| `pexels` | `PEXELS_API_KEY` | `video`, `photo` | Pexels License (free commercial) |
| `pixabay` | `PIXABAY_API_KEY` | `video`, `photo` | Pixabay Content License (free commercial) |
| `unsplash` | `UNSPLASH_ACCESS_KEY` | `photo` | Unsplash License (free commercial) |
| `freesound` | `FREESOUND_API_KEY` | `audio`, `music` | Per-item CC (checked automatically) |
| `giphy` | `GIPHY_API_KEY` | `video` | GIPHY Terms (flagged for review) |

## Social & Web Platforms (`yt-dlp`)

Explicit platform detection & optimized H.264/AAC MP4 defaults for:
`youtube`, `youtube_shorts`, `youtube_playlist`, `instagram` (Reels & carousels), `tiktok`, `twitter` (X), `reddit`, `vimeo`, `twitch`, `facebook`, `soundcloud`, `dailymotion`, `pinterest`, `bilibili`, `linkedin`, `threads`, `bluesky`, `rumble`, `odysee`, plus **1,000+ additional `yt-dlp` extractors**.

## License Audit Buckets (`uva audit`)

- **`public_domain_cc0`** — CC0, Public Domain, Unlicense, Pexels, Pixabay, Unsplash (commercial-safe, no attribution strictly required).
- **`attribution_required`** — CC BY / CC BY-SA / MIT / Apache / NASA / open-source icons (commercial-safe with credit; ready-to-paste `CREDITS.txt` generated automatically).
- **`needs_review`** — Non-commercial (`BY-NC`), Standard YouTube License, direct URLs without explicit open license, or unspecified licenses.
- **`missing_or_empty`** — Files listed in `SOURCES.json` that are missing or 0 bytes.

Always pass `--commercial-only` when building packs or searching for monetized/client projects.

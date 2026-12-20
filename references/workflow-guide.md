# Autonomous Asset Sourcing Workflows (Triple A Studio v4.0)

## 1. One-Command Topic Starter Kit
When a creator starts a new video on a topic, build a balanced, deduplicated starter pack in one command:
```bash
uva pack --topic "ocean conservation" --out-dir ./ocean-pack --per-shot 2 --commercial-only --json
```
Creates clean subfolders (`videos/`, `photos/`, `audio/`, `music/`, `icons/`), `PACK.json`, `SOURCES.json`, `SOURCES.md`, and YouTube-ready `CREDITS.txt`.

## 2. Custom Shot-List Pack (Documentaries, Reels, Explainers)
```bash
uva pack "aerial city night:video, rain thunder:audio, dark ambient:music, vintage map:photo, compass:icon" --out-dir ./pack
# Or from a file:
uva pack @examples/shotlist-documentary.txt --out-dir ./doc-pack --commercial-only --json
```
If any candidate URL fails or returns a 0-byte file, `uva pack` automatically falls back to the next ranked hit and deduplicates across the whole pack via URL and SHA-256.

## 3. Targeted Multi-Source Search & Download
```bash
# Search 5 asset types with quality ranking + cross-source interleaving
uva search "space launch" --type video --orientation landscape --commercial-only --n 6 --pretty
uva search "wood" --type photo --source polyhaven,inaturalist --n 4 --pretty
uva search "bird" --type audio --n 4 --pretty
uva search "ambient" --type music --commercial-only --n 4 --pretty
uva search "camera" --type icon --n 8 --pretty

# Smart download routes asset IDs, direct URLs, and social URLs automatically
uva download nasa:NHQ_001 --out-dir broll/ --json
uva download "https://example.com/clip.mp4" --out-dir broll/ --json
```

## 4. Surgical Social Media Clipping (YouTube, IG, TikTok, X, Reddit, etc.)
```bash
# 1. Search Creative Commons YouTube clips
uva yt search "earth from space nasa" --cc-only --duration short --n 5 --json

# 2. Check available codecs/resolutions or locate exact quote timestamps
uva yt formats ytdlp:VIDEO_ID --json
uva yt transcript ytdlp:VIDEO_ID --find orbit --json

# 3. Download exact chapter, skip sponsors, and optionally reframe 9:16
uva download ytdlp:VIDEO_ID --chapter 2 --skip-sponsors --reframe 9:16 --out-dir broll/ --json

# 4. Mixed batch download (social URLs + direct media URLs in parallel)
uva yt batch @examples/batch-urls.txt --out-dir broll/ --workers 4 --json
```

## 5. Verify Integrity & Export Credits
```bash
uva audit ./ocean-pack --json
uva credits ./ocean-pack --format youtube
uva credits ./ocean-pack --format markdown
```

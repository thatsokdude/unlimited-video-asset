---
name: unlimited-video-asset
description: Download social media & web videos (YouTube incl. Shorts/playlists/chapters/SponsorBlock/formats/transcripts, Instagram Reels & carousels, TikTok watermark-free H.264, X, Reddit, Vimeo, SoundCloud & 1,000+ yt-dlp sites) or direct media URLs; search 10 free asset sources (5 zero-key: Wikimedia, NASA, Internet Archive, Art Institute of Chicago, Cleveland Museum of Art; + 5 optional keyed: Pexels, Pixabay, Unsplash, Freesound, Giphy); export NLE timelines (FCPXML/XMEML/EDL/Markers); run motion-graphics tools (proxy/frames/moodboard/loudnorm/beats); launch the local Web Studio UI (uva studio); reframe to 9:16/16:9/1:1; analyze videos; and assemble pro-grade cutaways with zero Python dependencies. Works as a SKILL.md skill, unified CLI (uva), or MCP stdio server (20 tools).
---

# Unlimited Video Asset (v3.0 — AAA Studio Edition)

An all-in-one **social media video downloader**, **10-source free internet asset engine**, **motion-graphics & audio suite**, **NLE timeline exporter (`FCPXML` / `XMEML` / `EDL` / `Markers`)**, **local Web Studio UI**, and **cutaway assembler** for AI agents. Works **out of the box with zero API keys** via 5 open-access archives (**Wikimedia Commons, NASA, Internet Archive, Art Institute of Chicago, Cleveland Museum of Art**) plus **`yt-dlp`** and **direct URL fetching**, and unlocks 5 more catalogs when optional free API keys are set (`PEXELS_API_KEY`, `PIXABAY_API_KEY`, `UNSPLASH_ACCESS_KEY`, `FREESOUND_API_KEY`, `GIPHY_API_KEY`).

> `<SKILL_DIR>` refers to the folder where this skill is installed. Invoke via `python3 <SKILL_DIR>/scripts/uva.py`, individual scripts, the dark-cinema Local Web Studio (`uva studio`), or the zero-dependency MCP server (`python3 <SKILL_DIR>/scripts/mcp_server.py` — 20 tools; see [references/agent-integrations.md](references/agent-integrations.md)).

## 0. Run an Environment Checkup First

```bash
python3 <SKILL_DIR>/scripts/uva.py doctor --json
```

Verifies `ffmpeg`, `ffprobe`, `yt-dlp`, required & optional filters, cache writability, MCP readiness, and all 10 asset sources.

## 1. Universal Video & Social Media Downloader (`uva download` / `uva yt`)

### Smart Router (`uva download`)
Automatically detects whether the input is a **direct media URL** (`.mp4`, `.jpg`, `.png`, `.mp3`, etc. — downloaded safely with HTML rejection) or a **social/web video** (YouTube, Instagram, TikTok, X, Reddit, Vimeo, Twitch, SoundCloud, etc. — fetched via `yt-dlp` with **editor-friendly H.264/AAC MP4** defaults):

```bash
# YouTube: exact chapter, SponsorBlock sponsor removal, and 9:16 reframing for Shorts/Reels
python3 <SKILL_DIR>/scripts/uva.py download ytdlp:iufG3-wrFHA \
  --chapter 2 \
  --skip-sponsors \
  --reframe 9:16 --reframe-fit contain \
  --out-dir broll/ --json

# YouTube: inspect all resolutions/codecs first, or search transcripts for exact quote timestamps
python3 <SKILL_DIR>/scripts/uva.py yt search "earth from space nasa" --cc-only --sort date --duration short --n 5 --json
python3 <SKILL_DIR>/scripts/uva.py yt formats ytdlp:iufG3-wrFHA --json
python3 <SKILL_DIR>/scripts/uva.py yt transcript ytdlp:iufG3-wrFHA --find earth --json

# Instagram (auto-downloads multi-slide carousels; pass --single for one item)
python3 <SKILL_DIR>/scripts/uva.py download "https://www.instagram.com/p/CODE/" --out-dir broll/

# TikTok (prefers watermark-free H.264 MP4)
python3 <SKILL_DIR>/scripts/uva.py download "https://www.tiktok.com/@user/video/123" --out-dir broll/

# Direct media URL from anywhere on the internet (rejects HTML pages cleanly)
python3 <SKILL_DIR>/scripts/uva.py download "https://example.com/footage.mp4" --out-dir broll/ --json

# Resilient batch download from multiple URLs or a text file
python3 <SKILL_DIR>/scripts/uva.py yt batch @urls.txt --out-dir broll/ --compat editor --skip-sponsors --json

# Reframe any local video into 9:16, 16:9, or 1:1
python3 <SKILL_DIR>/scripts/uva.py reframe clip.mp4 --out clip-vertical.mp4 --aspect 9:16 --fit contain
```

If a platform requires authentication or hits rate limits, pass `--cookies-from-browser chrome` (or `firefox`/`safari`) or `--cookies cookies.txt`, and `--rate-limit 2M`.

## 2. Search & Batch-Download Free Internet Assets (10 Sources)

```bash
# Search 5 zero-key archives + any configured API keys in parallel
python3 <SKILL_DIR>/scripts/uva.py search "ocean waves" --type video --orientation landscape --n 6 --pretty
python3 <SKILL_DIR>/scripts/uva.py search "vintage ocean" --type photo --source artic,cleveland,archive --n 4 --pretty
python3 <SKILL_DIR>/scripts/uva.py search "rain ambience" --type audio --n 5 --pretty

# Preview thumbnail before full download, or download multiple IDs in parallel
python3 <SKILL_DIR>/scripts/uva.py preview wikimedia:123456 --out work/thumb.jpg
python3 <SKILL_DIR>/scripts/uva.py get nasa:NHQ_001 --out-dir broll/
python3 <SKILL_DIR>/scripts/uva.py batch-get nasa:NHQ_001 wikimedia:42 artic:889 --out-dir broll/ --json
```

See [references/sources-and-licensing.md](references/sources-and-licensing.md) for all 10 sources and attribution rules.

## 3. Analyze & Assemble Cutaways

Read [references/workflow-guide.md](references/workflow-guide.md) and [references/manifest-schema.md](references/manifest-schema.md) for full details.

```bash
python3 <SKILL_DIR>/scripts/uva.py analyze input.mp4 --pacing medium --contact-sheet work/storyboard.jpg --emit-manifest work/edit.json --json
python3 <SKILL_DIR>/scripts/uva.py assemble work/edit.json --out output/final.mp4 --dry-run
python3 <SKILL_DIR>/scripts/uva.py assemble work/edit.json --out output/draft.mp4 --draft --hwaccel auto
python3 <SKILL_DIR>/scripts/uva.py assemble work/edit.json --out output/final.mp4 --normalize-audio --qc-dir work/qc/
python3 <SKILL_DIR>/scripts/uva.py credits broll/ --format youtube
```

## 4. Pro NLE Timeline Export, Motion Suite & Local Studio

```bash
# Export editable timelines (Final Cut / Resolve / Premiere / After Effects)
python3 <SKILL_DIR>/scripts/uva.py export work/edit.json --format all --out nle_export/

# Parallel editing proxies, textures, moodboard, loudness normalization & beat detection
python3 <SKILL_DIR>/scripts/uva.py proxy broll/ --out-dir proxies/ --codec prores --workers 4
python3 <SKILL_DIR>/scripts/uva.py frames input.mp4 --out-dir refs/ --every 2.0 --max-frames 16
python3 <SKILL_DIR>/scripts/uva.py moodboard broll/ --out work/moodboard.jpg --cols 4
python3 <SKILL_DIR>/scripts/uva.py loudnorm output/final.mp4 --out output/final_yt.mp4 --target -14
python3 <SKILL_DIR>/scripts/uva.py beats audio/music.mp3 --json

# Launch local dark-cinema Web Studio UI
python3 <SKILL_DIR>/scripts/uva.py studio --port 8787
```

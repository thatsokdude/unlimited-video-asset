# AGENTS.md — Unlimited Video Asset (v3.0 — AAA Studio Edition)

This repository provides a **zero-Python-dependency** AI agent skill, unified CLI (`scripts/uva.py`), dark-cinema local Web Studio UI (`scripts/studio.py`), NLE timeline exporter (`scripts/export_nle.py`), motion-graphics & audio suite (`scripts/motion.py`), and 20-tool MCP stdio server (`scripts/mcp_server.py`) for sourcing video/photo/audio B-roll (10 sources: 5 zero-key + 5 optional keyed), downloading social media videos via `yt-dlp`, analyzing videos, and assembling pro-grade cutaways while preserving original audio and tracking licenses.

## Quick Commands

```bash
# Environment checkup (checks all 5 zero-key APIs, 5 optional keyed sources, hw_encoder, aria2c, Studio & MCP)
python3 scripts/uva.py doctor --json

# Launch local dark-cinema Web Studio UI
python3 scripts/uva.py studio --port 8787

# Smart universal download (YouTube chapters/SponsorBlock, IG carousels, TikTok H.264, or direct media URL)
python3 scripts/uva.py download ytdlp:iufG3-wrFHA --chapter 2 --skip-sponsors --reframe 9:16 --out-dir broll/ --json

# Analyze source video (honors mobile rotation) + emit starter manifest
python3 scripts/uva.py analyze input.mp4 --pacing medium --contact-sheet work/storyboard.jpg --emit-manifest work/edit.json --json

# Search 10 free asset sources (5 zero-key: wikimedia, nasa, archive, artic, cleveland)
python3 scripts/uva.py search "aerial city night" --type video --orientation landscape --n 6 --pretty
python3 scripts/uva.py search "vintage ocean" --type photo --source artic,cleveland,archive --n 4 --pretty
python3 scripts/uva.py batch-get nasa:NHQ_001 wikimedia:123456 --out-dir broll/ --json

# yt-dlp search, inspect, formats, transcript keyword finder, and parallel batch downloading
python3 scripts/uva.py yt search "earth from space nasa" --cc-only --sort date --duration short --n 5 --json
python3 scripts/uva.py yt formats ytdlp:VIDEO_ID --json
python3 scripts/uva.py yt transcript ytdlp:VIDEO_ID --find orbit --json
python3 scripts/uva.py yt batch @urls.txt --out-dir broll/ --compat editor --skip-sponsors --workers 4 --json

# Validate & assemble cutaways (grades, credits, music bed, Ken Burns, PiP, split, fades, mirror, vignette, opacity, letterbox, loudnorm)
python3 scripts/uva.py assemble work/edit.json --out output/preview.mp4 --draft --hwaccel auto
python3 scripts/uva.py assemble work/edit.json --out output/final.mp4 --hwaccel auto --normalize-audio --qc-dir work/qc/

# Export editable NLE timelines (Final Cut Pro, DaVinci Resolve, Premiere Pro, After Effects, EDL, Markers/Chapters)
python3 scripts/uva.py export work/edit.json --format all --out-dir work/nle/

# Motion-graphics & audio helpers
python3 scripts/uva.py proxy broll/ --codec prores --out-dir proxies/
python3 scripts/uva.py frames clip.mp4 --interval 1.0 --out-dir work/frames/
python3 scripts/uva.py moodboard broll/ --out work/moodboard.jpg
python3 scripts/uva.py loudnorm input.mp4 --out output/norm.mp4 --lufs -14
python3 scripts/uva.py beats audio.mp3 --json

# Export copy-pasteable credits
python3 scripts/uva.py credits broll/ --format youtube
```

## MCP Server

Start the 20-tool stdio MCP server (JSON-RPC 2.0, `protocolVersion: 2024-11-05`):

```bash
python3 scripts/mcp_server.py
```

## Conventions & Safety

- Keep all scripts strictly Python 3.9+ stdlib only (no third-party `pip` runtime dependencies).
- Always respect overwrite protection; never silently overwrite source videos or existing outputs.
- Always track provenance in `SOURCES.md` / `SOURCES.json` and flag non-open licenses for review.
- Run `python3 -m pytest -v` and `python3 scripts/doctor.py --json` after making changes.

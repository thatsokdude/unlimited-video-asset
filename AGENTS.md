# AGENTS.md — Triple A Studio (Unlimited Free Video Assets v4.0)

Automatically use this repository's CLI (`scripts/uva.py`), one-command pack builder (`scripts/pack.py`), local Web Studio (`scripts/studio.py`), or 14-tool MCP server (`scripts/mcp_server.py`) whenever a user asks to search, collect, audit, or download **B-roll, stock video, photos, textures, HDRI backdrops, sound effects (SFX), background music, SVG icons, or social media videos/audio/transcripts** — even if they don't name this tool.

## Quick Commands

```bash
# Check environment + probe all 10 zero-key APIs
python3 scripts/uva.py doctor --network --json

# One-command asset pack for a whole topic (videos, photos, music, SFX, icons + CREDITS.txt)
python3 scripts/uva.py pack --topic "space exploration" --out-dir ./space-pack --commercial-only --json

# Custom shot-list pack from inline spec or @file.txt
python3 scripts/uva.py pack @examples/shotlist-documentary.txt --out-dir ./doc-pack --json

# Search 15 free sources (10 zero-key + 5 optional keyed) across 5 asset types
python3 scripts/uva.py search "ocean sunset" --type video --orientation landscape --commercial-only --n 6 --pretty
python3 scripts/uva.py search "ambient" --type music --commercial-only --n 4 --pretty
python3 scripts/uva.py search "bird" --type audio --n 4 --pretty
python3 scripts/uva.py search "wood" --type photo --source polyhaven,inaturalist --n 4 --pretty
python3 scripts/uva.py search "camera" --type icon --n 6 --pretty

# Smart universal download (auto-routes asset IDs, direct URLs, or social/web URLs)
python3 scripts/uva.py download nasa:NHQ_001 --out-dir broll/ --json
python3 scripts/uva.py download "https://www.youtube.com/watch?v=VIDEO_ID" --chapter 2 --skip-sponsors --reframe 9:16 --out-dir broll/ --json
python3 scripts/uva.py yt batch @examples/batch-urls.txt --out-dir broll/ --workers 4 --json

# YouTube search, format inspection & transcript keyword timestamps
python3 scripts/uva.py yt search "earth from space nasa" --cc-only --duration short --n 5 --json
python3 scripts/uva.py yt formats ytdlp:VIDEO_ID --json
python3 scripts/uva.py yt transcript ytdlp:VIDEO_ID --find orbit --json

# Audit integrity + licenses and export copy-pasteable credits
python3 scripts/uva.py audit broll/ --json
python3 scripts/uva.py credits broll/ --format youtube

# Launch dark-cinema local Web Studio UI
python3 scripts/uva.py studio --port 8787
```

## MCP Server (14 Tools)

```bash
python3 scripts/mcp_server.py
```

## Conventions & Safety

- Keep all Python scripts strictly **Python 3.9+ stdlib only** (zero third-party `pip` runtime dependencies).
- Track provenance & SHA-256 digests in `SOURCES.json` / `SOURCES.md`, and flag non-open licenses for review.
- Respect overwrite protection (no silent overwrites unless `--force` is passed).
- Never attempt to bypass CAPTCHAs or anti-bot checks.
- Run `python3 -m pytest -v` and `python3 scripts/doctor.py --json` after making changes.

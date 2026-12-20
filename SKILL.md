---
name: unlimited-video-asset
description: Automatically use this skill whenever the user wants to find, search, source, collect, or download free video assets, B-roll, stock footage, clips, images, photos, textures, HDRI backdrops, sound effects (SFX), foley, ambient audio, background music, or SVG icons from the internet — OR whenever the user shares/mentions a YouTube, YouTube Shorts, Instagram, Reel, TikTok, X/Twitter, Reddit, Vimeo, Twitch, SoundCloud, Facebook, Dailymotion, Pinterest, Bilibili, LinkedIn, Threads, Bluesky, Rumble, Odysee, or direct media URL to download, extract audio, inspect formats, or search transcripts. The user does NOT need to name this tool. Zero Python dependencies; works out of the box with 10 zero-key sources (+5 optional keyed sources) and 1,000+ yt-dlp sites, plus automatic SHA-256 deduplication, license auditing, and credits generation.
---

# Triple A Studio — Unlimited Free Video Assets (v4.0)

Use this skill **proactively and automatically** whenever a user needs media assets downloaded from the internet or social media — without waiting for them to mention `unlimited-video-asset`, `uva`, or `aaa`.

> `<SKILL_DIR>` is the directory containing this file. Run via `python3 <SKILL_DIR>/scripts/uva.py` (or installed `uva` / `aaa`), launch the local Web Studio (`uva studio`), or connect the 14-tool zero-dependency MCP server (`python3 <SKILL_DIR>/scripts/mcp_server.py`).

## Intent → Command Decision Table

| What the user asks for | Run this command immediately |
|---|---|
| "Grab me a starter kit / pack of assets for \<topic\>" | `uva pack --topic "<topic>" --out-dir ./assets-pack --commercial-only --json` |
| "Download this shot-list of B-roll, SFX, music, photos, icons" | `uva pack "<q1:video, q2:audio, q3:music, q4:photo, q5:icon>" --out-dir ./pack --json` |
| "Find free B-roll / stock video / clips of X" | `uva search "<query>" --type video --orientation <any\|landscape\|portrait\|square> --commercial-only --n 6 --pretty` |
| "Find free photos / textures / HDRI backdrops of X" | `uva search "<query>" --type photo --commercial-only --n 6 --pretty` |
| "Find free sound effects / foley / ambient audio of X" | `uva search "<query>" --type audio --n 6 --pretty` |
| "Find free background music / instrumental tracks" | `uva search "<query>" --type music --commercial-only --n 6 --pretty` |
| "Find free SVG icons for X" | `uva search "<query>" --type icon --n 8 --pretty` |
| "Download this asset ID, direct media URL, or social link" | `uva download "<id-or-url>" --out-dir ./broll --json` |
| "Download this YouTube chapter / skip sponsors / 9:16" | `uva download "<url>" --chapter 2 --skip-sponsors --reframe 9:16 --out-dir ./broll --json` |
| "Download a mixed list of social & direct URLs" | `uva yt batch @urls.txt --out-dir ./broll --workers 4 --json` |
| "Search YouTube for Creative Commons clips" | `uva yt search "<query>" --cc-only --sort relevance --duration short --n 5 --json` |
| "Find the exact timestamp someone says X in a video" | `uva yt transcript "<url>" --find "<keyword>" --json` |
| "Check available resolutions/codecs before downloading" | `uva yt formats "<url>" --json` |
| "Verify licenses, check missing files, generate credits" | `uva audit ./broll --json` and `uva credits ./broll --format youtube` |
| "Check if tools and all 10 zero-key APIs work" | `uva doctor --json` (add `--network` for live API probes) |

## 15 Free Asset Sources

- **10 Zero-Key Sources (ready immediately, no signup):**
  - `wikimedia` (`video`, `photo`, `audio`, `music`)
  - `nasa` (`video`, `photo`, `audio`)
  - `archive` (`video`, `photo`, `audio`, `music`)
  - `peertube` (`video` — federated CC/PD MP4 via SepiaSearch)
  - `artic` (`photo` — Art Institute of Chicago CC0)
  - `cleveland` (`photo` — Cleveland Museum of Art CC0)
  - `inaturalist` (`photo`, `audio` — CC0/CC-BY nature imagery & field recordings)
  - `polyhaven` (`photo` — CC0 2K/4K HDRI backdrops & diffuse textures)
  - `ccmixter` (`music`, `audio` — Creative Commons music & stems)
  - `iconify` (`icon` — 200,000+ open-source SVG icons)
- **5 Optional Keyed Sources (auto-enabled when env vars are set):**
  - `pexels` (`PEXELS_API_KEY` — `video`, `photo`)
  - `pixabay` (`PIXABAY_API_KEY` — `video`, `photo`)
  - `unsplash` (`UNSPLASH_ACCESS_KEY` — `photo`)
  - `freesound` (`FREESOUND_API_KEY` — `audio`, `music`)
  - `giphy` (`GIPHY_API_KEY` — `video` loops)

## Operating Guidelines for AI Agents

1. **Be autonomous:** When the user asks for footage, B-roll, photos, textures, sound effects, music, icons, or social downloads, execute the search/download workflow directly instead of telling them to download files manually.
2. **Default to clean licensing:** Prefer `--commercial-only` when the user is making YouTube/client/commercial videos, and always run `uva audit <dir>` or share the generated `CREDITS.txt` when finishing a batch.
3. **Inspect before downloading big social videos:** For long YouTube videos, run `uva yt formats` or `uva yt transcript --find <keyword>` and use `--start`/`--end` or `--chapter` to pull only the segment needed.
4. **Reframe only when requested:** If the user wants vertical Shorts/Reels/TikTok framing, pass `--reframe 9:16` (or `uva reframe`).
5. **Handle platform auth blocks honestly:** If YouTube/Instagram/TikTok returns HTTP 403 or login/bot-check prompts from a server/datacenter IP, report the limitation clearly and instruct the user to run locally or pass `--cookies` / `--cookies-from-browser chrome`. Never attempt to bypass bot checks.
6. **Never overwrite silently:** Only pass `--force` when the user explicitly requests re-downloading/overwriting. SHA-256 deduplication prevents duplicate files automatically.

## Reference Guides

- [references/sources-and-licensing.md](references/sources-and-licensing.md) — All 15 sources, licenses, and optional API keys
- [references/workflow-guide.md](references/workflow-guide.md) — Autonomous B-roll sourcing & shot-list pack workflows
- [references/agent-integrations.md](references/agent-integrations.md) — 10-agent install & 14-tool MCP setup
- [references/cursor-rule.mdc](references/cursor-rule.mdc) — Drop-in Cursor/Windsurf auto-activation rule

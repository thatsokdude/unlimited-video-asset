#!/usr/bin/env python3
"""Zero-dependency MCP (Model Context Protocol) stdio server for Triple A Studio v4.0.

Speaks JSON-RPC 2.0 over newline-delimited stdin/stdout (protocolVersion 2024-11-05).
Exposes 14 laser-focused asset-downloading tools covering 15 free sources
(10 zero-key + 5 optional keyed), 5 asset types (video, photo, audio, music, icon),
one-command asset packs, social media & web video downloading (YouTube, Instagram,
TikTok, X, Reddit, Vimeo, SoundCloud & 1,000+ yt-dlp sites), direct URL fetching,
transcript keyword search, SHA-256 integrity checks, and license auditing.

Run:
  python3 scripts/mcp_server.py
  uva mcp
"""
from __future__ import annotations

import contextlib
import io
import json
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import assets as assets_mod
import doctor as doctor_mod
import pack as pack_mod
import ytdlp_fetch as ytdlp_mod
from _common import audit_sources, format_credits

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "unlimited-video-asset", "version": "4.0.0"}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "doctor",
        "description": "Check Python, yt-dlp, ffmpeg, ffprobe, aria2c, cache, Studio UI, and all 15 asset sources (10 zero-key + 5 keyed).",
        "inputSchema": {
            "type": "object",
            "properties": {"network": {"type": "boolean", "default": False}},
            "additionalProperties": False,
        },
    },
    {
        "name": "list_sources",
        "description": "List all 15 free asset sources (10 zero-key + 5 optional keyed), supported types (video, photo, audio, music, icon), and readiness.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "search_assets",
        "description": "Parallel search across 10 zero-key libraries (Wikimedia, NASA, Internet Archive, PeerTube, ArtIC, Cleveland Art, iNaturalist, Poly Haven, ccMixter, Iconify) plus configured Pexels, Pixabay, Unsplash, Freesound, and Giphy. Ranked by quality with cross-source interleaving.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "type": {"type": "string", "enum": ["video", "photo", "audio", "music", "icon"], "default": "video"},
                "source": {"type": "string", "default": "auto"},
                "orientation": {"type": "string", "enum": ["any", "landscape", "portrait", "square"], "default": "any"},
                "min_duration": {"type": "number"},
                "max_duration": {"type": "number"},
                "commercial_only": {"type": "boolean", "default": False},
                "n": {"type": "integer", "minimum": 1, "maximum": 30, "default": 6},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "download_asset",
        "description": "Download a cached asset by ID returned by search_assets with SHA-256 deduplication and SOURCES.json provenance tracking.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "id": {"type": "string"},
                "out_dir": {"type": "string"},
                "name": {"type": "string"},
                "force": {"type": "boolean", "default": False},
            },
            "required": ["id", "out_dir"],
            "additionalProperties": False,
        },
    },
    {
        "name": "batch_download_assets",
        "description": "Download multiple cached asset IDs in parallel with SHA-256 deduplication and thread-safe provenance tracking.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ids": {"type": "array", "items": {"type": "string"}, "minItems": 1},
                "out_dir": {"type": "string"},
                "force": {"type": "boolean", "default": False},
            },
            "required": ["ids", "out_dir"],
            "additionalProperties": False,
        },
    },
    {
        "name": "fetch_direct_url",
        "description": "Download a direct internet media URL (video/photo/audio/music/SVG) with HTML guard, SHA-256 hashing, and license tracking.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
                "out_dir": {"type": "string"},
                "name": {"type": "string"},
                "title": {"type": "string"},
                "author": {"type": "string"},
                "license": {"type": "string"},
                "force": {"type": "boolean", "default": False},
            },
            "required": ["url", "out_dir"],
            "additionalProperties": False,
        },
    },
    {
        "name": "build_asset_pack",
        "description": "One-command shot-list or topic asset pack builder. Downloads videos, photos, sound effects, music, and SVG icons into clean subfolders with fallback, SHA-256 dedup, PACK.json, SOURCES.json, and CREDITS.txt.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shots": {"type": "string", "description": "Inline shot-list ('ocean sunset:video, rain:audio, ambient:music') or @file.txt"},
                "topic": {"type": "string", "description": "Auto-expand a single topic into videos, photos, music, SFX & icons"},
                "out_dir": {"type": "string"},
                "per_shot": {"type": "integer", "minimum": 1, "maximum": 10, "default": 2},
                "source": {"type": "string", "default": "auto"},
                "orientation": {"type": "string", "enum": ["any", "landscape", "portrait", "square"], "default": "any"},
                "commercial_only": {"type": "boolean", "default": False},
                "workers": {"type": "integer", "minimum": 1, "maximum": 8, "default": 4},
                "force": {"type": "boolean", "default": False},
            },
            "required": ["out_dir"],
            "additionalProperties": False,
        },
    },
    {
        "name": "download_social_or_url",
        "description": "Smart universal downloader: automatically routes asset IDs, direct media URLs, or social/web URLs (YouTube incl. chapters/SponsorBlock, Instagram Reels & carousels, TikTok, X, Reddit, Vimeo, SoundCloud, Dailymotion, Pinterest, Bilibili, LinkedIn, Threads, Bluesky, Rumble, Odysee & 1,000+ yt-dlp sites).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
                "out_dir": {"type": "string"},
                "start": {"type": "string"},
                "end": {"type": "string"},
                "chapter": {"type": "string"},
                "quality": {"type": "string", "enum": ["2160p", "4k", "1440p", "1080p", "720p", "480p", "360p"]},
                "compat": {"type": "string", "enum": ["editor", "max"], "default": "editor"},
                "audio_only": {"type": "boolean", "default": False},
                "skip_sponsors": {"type": "boolean", "default": False},
                "reframe": {"type": "string", "enum": ["9:16", "16:9", "1:1"]},
                "concurrent_fragments": {"type": "integer", "minimum": 1, "maximum": 32, "default": 8},
                "fast": {"type": "boolean", "default": False},
                "cookies": {"type": "string"},
                "cookies_from_browser": {"type": "string"},
                "force": {"type": "boolean", "default": False},
            },
            "required": ["url", "out_dir"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ytdlp_search",
        "description": "Search YouTube via yt-dlp with optional Creative Commons filter, sort order, and duration bucket.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "n": {"type": "integer", "minimum": 1, "maximum": 25, "default": 6},
                "cc_only": {"type": "boolean", "default": False},
                "sort": {"type": "string", "enum": ["relevance", "date", "views"], "default": "relevance"},
                "duration": {"type": "string", "enum": ["any", "short", "medium", "long"], "default": "any"},
                "cookies": {"type": "string"},
                "cookies_from_browser": {"type": "string"},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ytdlp_info",
        "description": "Inspect metadata, chapters, platform, and license info for a social/web video URL or ytdlp:ID.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
                "cookies": {"type": "string"},
                "cookies_from_browser": {"type": "string"},
            },
            "required": ["url"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ytdlp_formats",
        "description": "List available resolutions, codecs, FPS, and container sizes for a video URL or ytdlp:ID.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
                "cookies": {"type": "string"},
                "cookies_from_browser": {"type": "string"},
            },
            "required": ["url"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ytdlp_transcript",
        "description": "Fetch timestamped subtitles/transcript for a video URL or ytdlp:ID and optionally filter lines by keyword.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
                "lang": {"type": "string", "default": "en"},
                "find": {"type": "string"},
                "cookies": {"type": "string"},
                "cookies_from_browser": {"type": "string"},
            },
            "required": ["url"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ytdlp_batch",
        "description": "Batch-download mixed social/web URLs and direct media URLs in parallel with resilient per-item error reporting.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "urls": {"type": "array", "items": {"type": "string"}, "minItems": 1},
                "out_dir": {"type": "string"},
                "quality": {"type": "string", "enum": ["2160p", "4k", "1440p", "1080p", "720p", "480p", "360p"]},
                "compat": {"type": "string", "enum": ["editor", "max"], "default": "editor"},
                "audio_only": {"type": "boolean", "default": False},
                "skip_sponsors": {"type": "boolean", "default": False},
                "reframe": {"type": "string", "enum": ["9:16", "16:9", "1:1"]},
                "workers": {"type": "integer", "minimum": 1, "maximum": 8, "default": 4},
                "concurrent_fragments": {"type": "integer", "minimum": 1, "maximum": 32, "default": 8},
                "fast": {"type": "boolean", "default": False},
                "force": {"type": "boolean", "default": False},
            },
            "required": ["urls", "out_dir"],
            "additionalProperties": False,
        },
    },
    {
        "name": "audit_and_credits",
        "description": "Audit downloaded asset integrity (exists, non-empty) and license classifications (CC0/PD, attribution, needs review), plus return formatted youtube/markdown/json credits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dir": {"type": "string"},
                "format": {"type": "string", "enum": ["youtube", "markdown", "json"], "default": "youtube"},
            },
            "required": ["dir"],
            "additionalProperties": False,
        },
    },
]


def _capture_main(fn, argv: list[str]) -> tuple[int, str, str]:
    out_buf = io.StringIO()
    err_buf = io.StringIO()
    with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
        rc = fn(argv)
    return rc, out_buf.getvalue(), err_buf.getvalue()


def _is_asset_id(target: str) -> bool:
    if ":" not in target or target.startswith(("http://", "https://", "ytdlp:")):
        return False
    prefix = target.split(":", 1)[0].strip().lower()
    return prefix in assets_mod.SOURCES


def _dispatch_tool(name: str, args: dict[str, Any]) -> Any:
    if name == "doctor":
        return doctor_mod.run_checkup(check_network=bool(args.get("network", False)))

    if name == "list_sources":
        _, out, _ = _capture_main(assets_mod.main, ["sources"])
        return json.loads(out)

    if name == "search_assets":
        return assets_mod.search_assets(
            str(args["query"]),
            kind=str(args.get("type", "video")),
            source=str(args.get("source", "auto")),
            orientation=str(args.get("orientation", "any")),
            min_duration=args.get("min_duration"),
            max_duration=args.get("max_duration"),
            commercial_only=bool(args.get("commercial_only", False)),
            n=int(args.get("n", 6)),
        )

    if name == "download_asset":
        return assets_mod.download_cached_asset(
            str(args["id"]),
            Path(args["out_dir"]),
            name=args.get("name"),
            force=bool(args.get("force", False)),
        )

    if name == "batch_download_assets":
        argv = ["batch-get", *[str(i) for i in args["ids"]], "--out-dir", str(args["out_dir"]), "--json"]
        if args.get("force"):
            argv.append("--force")
        rc, out, err = _capture_main(assets_mod.main, argv)
        if rc != 0 and not out.strip():
            raise RuntimeError(err.strip() or "batch_download_assets failed")
        return json.loads(out)

    if name == "fetch_direct_url":
        return assets_mod.fetch_direct_url(
            str(args["url"]),
            Path(args["out_dir"]),
            name=args.get("name"),
            title=args.get("title"),
            author=args.get("author"),
            license_text=args.get("license"),
            force=bool(args.get("force", False)),
        )

    if name == "build_asset_pack":
        shots: list[dict[str, Any]] = []
        per_shot = int(args.get("per_shot", 2))
        if args.get("topic"):
            shots.extend(pack_mod.expand_topic(str(args["topic"]), per_shot=per_shot))
        if args.get("shots"):
            shots.extend(pack_mod.parse_shotlist(str(args["shots"]), default_count=per_shot))
        if not shots:
            raise ValueError("Provide either 'shots' or 'topic'.")
        return pack_mod.build_pack(
            shots,
            Path(args["out_dir"]),
            source=str(args.get("source", "auto")),
            orientation=str(args.get("orientation", "any")),
            commercial_only=bool(args.get("commercial_only", False)),
            per_shot=per_shot,
            workers=int(args.get("workers", 4)),
            force=bool(args.get("force", False)),
        )

    if name == "download_social_or_url":
        url = str(args["url"]).strip()
        out_dir = Path(args["out_dir"])
        if _is_asset_id(url):
            return assets_mod.download_cached_asset(url, out_dir, force=bool(args.get("force", False)))
        if ytdlp_mod.is_direct_media_url(url):
            return assets_mod.fetch_direct_url(url, out_dir, force=bool(args.get("force", False)))
        argv = [
            "get", url, "--out-dir", str(out_dir),
            "--compat", str(args.get("compat", "editor")),
            "--concurrent-fragments", str(int(args.get("concurrent_fragments", 8))),
            "--json",
        ]
        for flag, key in (
            ("--start", "start"),
            ("--end", "end"),
            ("--chapter", "chapter"),
            ("--quality", "quality"),
            ("--reframe", "reframe"),
            ("--cookies", "cookies"),
            ("--cookies-from-browser", "cookies_from_browser"),
        ):
            if args.get(key):
                argv.extend([flag, str(args[key])])
        for flag, key in (
            ("--audio-only", "audio_only"),
            ("--skip-sponsors", "skip_sponsors"),
            ("--fast", "fast"),
            ("--force", "force"),
        ):
            if args.get(key):
                argv.append(flag)
        rc, out, err = _capture_main(ytdlp_mod.main, argv)
        if rc != 0:
            raise RuntimeError(err.strip() or out.strip() or "download_social_or_url failed")
        return json.loads(out)

    if name == "ytdlp_search":
        argv = [
            "search", str(args["query"]),
            "--n", str(int(args.get("n", 6))),
            "--sort", str(args.get("sort", "relevance")),
            "--duration", str(args.get("duration", "any")),
            "--json",
        ]
        if args.get("cc_only"):
            argv.append("--cc-only")
        if args.get("cookies"):
            argv.extend(["--cookies", str(args["cookies"])])
        if args.get("cookies_from_browser"):
            argv.extend(["--cookies-from-browser", str(args["cookies_from_browser"])])
        rc, out, err = _capture_main(ytdlp_mod.main, argv)
        if rc != 0:
            raise RuntimeError(err.strip() or out.strip() or "ytdlp_search failed")
        return json.loads(out)

    if name == "ytdlp_info":
        argv = ["info", str(args["url"]), "--json"]
        if args.get("cookies"):
            argv.extend(["--cookies", str(args["cookies"])])
        if args.get("cookies_from_browser"):
            argv.extend(["--cookies-from-browser", str(args["cookies_from_browser"])])
        rc, out, err = _capture_main(ytdlp_mod.main, argv)
        if rc != 0:
            raise RuntimeError(err.strip() or out.strip() or "ytdlp_info failed")
        return json.loads(out)

    if name == "ytdlp_formats":
        argv = ["formats", str(args["url"]), "--json"]
        if args.get("cookies"):
            argv.extend(["--cookies", str(args["cookies"])])
        if args.get("cookies_from_browser"):
            argv.extend(["--cookies-from-browser", str(args["cookies_from_browser"])])
        rc, out, err = _capture_main(ytdlp_mod.main, argv)
        if rc != 0:
            raise RuntimeError(err.strip() or out.strip() or "ytdlp_formats failed")
        return json.loads(out)

    if name == "ytdlp_transcript":
        argv = ["transcript", str(args["url"]), "--lang", str(args.get("lang", "en")), "--json"]
        if args.get("find"):
            argv.extend(["--find", str(args["find"])])
        if args.get("cookies"):
            argv.extend(["--cookies", str(args["cookies"])])
        if args.get("cookies_from_browser"):
            argv.extend(["--cookies-from-browser", str(args["cookies_from_browser"])])
        rc, out, err = _capture_main(ytdlp_mod.main, argv)
        if rc != 0:
            raise RuntimeError(err.strip() or out.strip() or "ytdlp_transcript failed")
        return json.loads(out)

    if name == "ytdlp_batch":
        argv = [
            "batch", *[str(u) for u in args["urls"]],
            "--out-dir", str(args["out_dir"]),
            "--compat", str(args.get("compat", "editor")),
            "--workers", str(int(args.get("workers", 4))),
            "--concurrent-fragments", str(int(args.get("concurrent_fragments", 8))),
            "--json",
        ]
        for flag, key in (("--quality", "quality"), ("--reframe", "reframe")):
            if args.get(key):
                argv.extend([flag, str(args[key])])
        for flag, key in (
            ("--audio-only", "audio_only"),
            ("--skip-sponsors", "skip_sponsors"),
            ("--fast", "fast"),
            ("--force", "force"),
        ):
            if args.get(key):
                argv.append(flag)
        rc, out, err = _capture_main(ytdlp_mod.main, argv)
        if rc != 0 and not out.strip():
            raise RuntimeError(err.strip() or "ytdlp_batch failed")
        return json.loads(out)

    if name == "audit_and_credits":
        target_dir = Path(args["dir"])
        audit = audit_sources(target_dir)
        fmt = str(args.get("format", "youtube"))
        credits_text = ""
        if (target_dir / "SOURCES.json").is_file():
            try:
                credits_text = format_credits(target_dir, fmt=fmt)
            except Exception:
                credits_text = audit.get("credits_youtube", "")
        else:
            credits_text = audit.get("credits_markdown" if fmt == "markdown" else "credits_youtube", "")
        return {"audit": audit, "credits_format": fmt, "credits": credits_text}

    raise ValueError(f"Unknown tool: {name}")


def handle_message(msg: dict[str, Any]) -> dict[str, Any] | None:
    msg_id = msg.get("id")
    method = msg.get("method")
    params = msg.get("params") or {}

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        }
    if method in ("notifications/initialized", "initialized"):
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        tool_name = params.get("name", "")
        tool_args = params.get("arguments") or {}
        try:
            data = _dispatch_tool(tool_name, tool_args)
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(data, indent=2)}],
                    "isError": False,
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": f"Error: {exc}"}],
                    "isError": True,
                },
            }

    if msg_id is None:
        return None
    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def main(_argv: list[str] | None = None) -> int:
    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        try:
            msg = json.loads(raw)
        except json.JSONDecodeError:
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}) + "\n")
            sys.stdout.flush()
            continue
        if not isinstance(msg, dict):
            continue
        resp = handle_message(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

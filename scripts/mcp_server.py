#!/usr/bin/env python3
"""Zero-dependency MCP (Model Context Protocol) stdio server for Unlimited Video Asset v3.0.

Speaks JSON-RPC 2.0 over newline-delimited stdin/stdout (protocolVersion 2024-11-05).
Exposes 20 typed tools covering 10 free asset sources, social media downloading
(YouTube, Instagram, TikTok, X, Reddit, Vimeo, SoundCloud), direct URL fetching,
transcript keyword search, video analysis, cutaway assembly, NLE timeline export
(FCPXML, Premiere XMEML, EDL, Markers), proxies, moodboards, and beat detection.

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

import analyze as analyze_mod
import assemble as assemble_mod
import assets as assets_mod
import doctor as doctor_mod
import export_nle as nle_mod
import motion as motion_mod
import ytdlp_fetch as ytdlp_mod
from _common import format_credits

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "unlimited-video-asset", "version": "3.0.0"}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "doctor_checkup",
        "description": "Check Python, ffmpeg, ffprobe, yt-dlp, aria2c, HW H.264 encoder, filters, Studio UI, cache, and all 10 asset sources.",
        "inputSchema": {
            "type": "object",
            "properties": {"network": {"type": "boolean", "default": False}},
            "additionalProperties": False,
        },
    },
    {
        "name": "analyze_video",
        "description": "Probe a source video (honoring mobile rotation), detect scene cuts & silences, suggest cutaway slots, and optionally create a storyboard sheet or starter manifest.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "video": {"type": "string"},
                "pacing": {"type": "string", "enum": ["fast", "medium", "cinematic"], "default": "medium"},
                "contact_sheet": {"type": "string"},
                "emit_manifest": {"type": "string"},
                "force": {"type": "boolean", "default": False},
            },
            "required": ["video"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_asset_sources",
        "description": "List all 10 free asset sources (5 zero-key + 5 optional keyed) and readiness.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "search_assets",
        "description": "Parallel search across Wikimedia, NASA, Internet Archive, ArtIC, Cleveland Art (zero-key) plus configured Pexels, Pixabay, Unsplash, Freesound, and Giphy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "type": {"type": "string", "enum": ["video", "photo", "audio"], "default": "video"},
                "source": {"type": "string", "default": "auto"},
                "orientation": {"type": "string", "enum": ["any", "landscape", "portrait", "square"], "default": "any"},
                "min_duration": {"type": "number"},
                "max_duration": {"type": "number"},
                "n": {"type": "integer", "minimum": 1, "maximum": 30, "default": 6},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "preview_asset",
        "description": "Download the lightweight preview thumbnail for a search result ID before downloading the full media file.",
        "inputSchema": {
            "type": "object",
            "properties": {"id": {"type": "string"}, "out": {"type": "string"}},
            "required": ["id", "out"],
            "additionalProperties": False,
        },
    },
    {
        "name": "download_asset",
        "description": "Download a selected asset by search result ID and record attribution in SOURCES.md and SOURCES.json.",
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
        "name": "fetch_direct_url",
        "description": "Download any direct internet media URL (rejecting HTML webpages) with content-type extension detection and attribution logging.",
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
        "name": "universal_download",
        "description": "Smart URL downloader: routes direct media URLs to fetch_direct_url and YouTube/Instagram/TikTok/X/Reddit/Vimeo/etc. to yt-dlp with editor-friendly H.264/AAC defaults.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
                "out_dir": {"type": "string"},
                "start": {"type": "string"},
                "end": {"type": "string"},
                "chapter": {"type": "string"},
                "max_height": {"type": "integer", "default": 1080},
                "compat": {"type": "string", "enum": ["editor", "best"], "default": "editor"},
                "skip_sponsors": {"type": "boolean", "default": False},
                "reframe": {"type": "string", "enum": ["9:16", "16:9", "1:1"]},
                "reframe_fit": {"type": "string", "enum": ["contain", "cover"], "default": "contain"},
                "audio_only": {"type": "boolean", "default": False},
                "concurrent_fragments": {"type": "integer", "default": 8},
                "fast": {"type": "boolean", "default": False},
                "cookies": {"type": "string"},
                "name": {"type": "string"},
                "force": {"type": "boolean", "default": False},
            },
            "required": ["url", "out_dir"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ytdlp_search",
        "description": "Search YouTube via yt-dlp (supports cc_only, sort, and duration bucket).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "n": {"type": "integer", "minimum": 1, "maximum": 25, "default": 6},
                "cc_only": {"type": "boolean", "default": False},
                "sort": {"type": "string", "enum": ["relevance", "date"], "default": "relevance"},
                "duration": {"type": "string", "enum": ["any", "short", "medium", "long"], "default": "any"},
                "min_duration": {"type": "number"},
                "max_duration": {"type": "number"},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ytdlp_info",
        "description": "Inspect metadata, platform, duration, resolution, license, and chapters for a URL or ytdlp:VIDEO_ID.",
        "inputSchema": {
            "type": "object",
            "properties": {"url": {"type": "string"}},
            "required": ["url"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ytdlp_formats",
        "description": "List available video/audio resolutions, codecs, FPS, and stream sizes for a URL or ytdlp:VIDEO_ID.",
        "inputSchema": {
            "type": "object",
            "properties": {"url": {"type": "string"}},
            "required": ["url"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ytdlp_transcript",
        "description": "Fetch a clean, deduplicated timestamped transcript for a URL or ytdlp:VIDEO_ID with optional keyword filtering.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
                "lang": {"type": "string", "default": "en"},
                "find": {"type": "string"},
                "context": {"type": "integer", "default": 1},
                "max_lines": {"type": "integer", "default": 120},
                "manual_only": {"type": "boolean", "default": False},
            },
            "required": ["url"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ytdlp_download",
        "description": "Download YouTube (chapters, SponsorBlock, playlists), Instagram (carousels), TikTok, or web clips with optional 9:16/16:9/1:1 reframing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
                "out_dir": {"type": "string"},
                "start": {"type": "string"},
                "end": {"type": "string"},
                "chapter": {"type": "string"},
                "max_height": {"type": "integer", "default": 1080},
                "compat": {"type": "string", "enum": ["editor", "best"], "default": "editor"},
                "skip_sponsors": {"type": "boolean", "default": False},
                "reframe": {"type": "string", "enum": ["9:16", "16:9", "1:1"]},
                "reframe_fit": {"type": "string", "enum": ["contain", "cover"], "default": "contain"},
                "playlist": {"type": "boolean", "default": False},
                "max_downloads": {"type": "integer"},
                "concurrent_fragments": {"type": "integer", "default": 8},
                "fast": {"type": "boolean", "default": False},
                "cookies": {"type": "string"},
                "audio_only": {"type": "boolean", "default": False},
                "audio_format": {"type": "string", "enum": ["mp3", "wav", "m4a", "opus"], "default": "mp3"},
                "no_audio": {"type": "boolean", "default": False},
                "name": {"type": "string"},
                "force": {"type": "boolean", "default": False},
            },
            "required": ["url", "out_dir"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ytdlp_batch",
        "description": "Resilient parallel batch download of multiple social/web URLs returning per-item succeeded and failed lists.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "urls": {"type": "array", "items": {"type": "string"}, "minItems": 1},
                "out_dir": {"type": "string"},
                "workers": {"type": "integer", "minimum": 1, "maximum": 8, "default": 4},
                "max_height": {"type": "integer", "default": 1080},
                "compat": {"type": "string", "enum": ["editor", "best"], "default": "editor"},
                "skip_sponsors": {"type": "boolean", "default": False},
                "reframe": {"type": "string", "enum": ["9:16", "16:9", "1:1"]},
                "reframe_fit": {"type": "string", "enum": ["contain", "cover"], "default": "contain"},
                "concurrent_fragments": {"type": "integer", "default": 8},
                "fast": {"type": "boolean", "default": False},
                "audio_only": {"type": "boolean", "default": False},
                "cookies": {"type": "string"},
                "force": {"type": "boolean", "default": False},
            },
            "required": ["urls", "out_dir"],
            "additionalProperties": False,
        },
    },
    {
        "name": "assemble_cutaways",
        "description": "Render cutaways (video, Ken Burns photos, PiP, split-screen, fades, grades, credits, mirror, vignette, opacity, letterbox, music bed, loudnorm, draft, HW accel).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest": {"type": "string"},
                "out": {"type": "string"},
                "auto_even": {"type": "boolean", "default": False},
                "draft": {"type": "boolean", "default": False},
                "hwaccel": {"type": "string", "enum": ["none", "auto"], "default": "none"},
                "normalize_audio": {"type": "boolean", "default": False},
                "dry_run": {"type": "boolean", "default": False},
                "force": {"type": "boolean", "default": False},
                "qc_dir": {"type": "string"},
            },
            "required": ["manifest", "out"],
            "additionalProperties": False,
        },
    },
    {
        "name": "export_nle_timeline",
        "description": "Export a cutaway manifest to editable NLE timelines: FCPXML (Final Cut/Resolve), XMEML (Premiere/AE), CMX 3600 EDL, Markers CSV, or all.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest": {"type": "string"},
                "out": {"type": "string"},
                "format": {"type": "string", "enum": ["fcpxml", "xmeml", "edl", "markers", "all"], "default": "fcpxml"},
            },
            "required": ["manifest", "out"],
            "additionalProperties": False,
        },
    },
    {
        "name": "generate_proxies",
        "description": "Batch-transcode a video or folder of B-roll into editing proxies in parallel (ProRes 422 Proxy or fast 720p H.264).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string"},
                "out_dir": {"type": "string"},
                "codec": {"type": "string", "enum": ["h264-proxy", "prores"], "default": "h264-proxy"},
                "workers": {"type": "integer", "minimum": 1, "maximum": 8, "default": 4},
                "force": {"type": "boolean", "default": False},
            },
            "required": ["target", "out_dir"],
            "additionalProperties": False,
        },
    },
    {
        "name": "build_moodboard",
        "description": "Stitch videos (mid-frame) and photos in a folder into a single JPEG contact sheet for editors and vision agents.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dir": {"type": "string"},
                "out": {"type": "string"},
                "cols": {"type": "integer", "default": 4},
            },
            "required": ["dir", "out"],
            "additionalProperties": False,
        },
    },
    {
        "name": "detect_audio_beats",
        "description": "Detect audio energy peaks / beat hits and estimate BPM so cutaways can snap to music drops.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "media": {"type": "string"},
                "sensitivity": {"type": "number", "default": 1.25},
                "min_gap": {"type": "number", "default": 0.35},
            },
            "required": ["media"],
            "additionalProperties": False,
        },
    },
    {
        "name": "format_credits",
        "description": "Format SOURCES.json in a folder into copy-pasteable youtube, markdown, or json credits.",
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


def _capture_cli(fn, argv: list[str]) -> tuple[int, str, str]:
    out_buf = io.StringIO()
    err_buf = io.StringIO()
    with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
        rc = fn(argv)
    return rc, out_buf.getvalue(), err_buf.getvalue()


def _ytdlp_dl_args(args: dict[str, Any]) -> list[str]:
    argv = ["get", str(args["url"]), "--out-dir", str(args["out_dir"]), "--json"]
    if args.get("start") is not None:
        argv.extend(["--start", str(args["start"])])
    if args.get("end") is not None:
        argv.extend(["--end", str(args["end"])])
    if args.get("chapter") is not None:
        argv.extend(["--chapter", str(args["chapter"])])
    if args.get("max_height") is not None:
        argv.extend(["--max-height", str(args["max_height"])])
    if args.get("compat"):
        argv.extend(["--compat", str(args["compat"])])
    if args.get("skip_sponsors"):
        argv.append("--skip-sponsors")
    if args.get("reframe"):
        argv.extend(["--reframe", str(args["reframe"])])
    if args.get("reframe_fit"):
        argv.extend(["--reframe-fit", str(args["reframe_fit"])])
    if args.get("playlist"):
        argv.append("--playlist")
    if args.get("max_downloads") is not None:
        argv.extend(["--max-downloads", str(args["max_downloads"])])
    if args.get("concurrent_fragments") is not None:
        argv.extend(["--concurrent-fragments", str(args["concurrent_fragments"])])
    if args.get("fast"):
        argv.append("--fast")
    if args.get("cookies"):
        argv.extend(["--cookies", str(args["cookies"])])
    if args.get("audio_only"):
        argv.append("--audio-only")
    if args.get("audio_format"):
        argv.extend(["--audio-format", str(args["audio_format"])])
    if args.get("no_audio"):
        argv.append("--no-audio")
    if args.get("name"):
        argv.extend(["--name", str(args["name"])])
    if args.get("force"):
        argv.append("--force")
    return argv


def call_tool(name: str, args: dict[str, Any]) -> tuple[str, bool]:
    """Execute an MCP tool and return (text_content, is_error)."""
    try:
        if name == "doctor_checkup":
            return json.dumps(doctor_mod.run_checkup(check_network=bool(args.get("network", False))), indent=2), False
        if name == "analyze_video":
            data = analyze_mod.analyze_video(
                Path(args["video"]),
                pacing=str(args.get("pacing", "medium")),
                contact_sheet=Path(args["contact_sheet"]) if args.get("contact_sheet") else None,
                emit_manifest=Path(args["emit_manifest"]) if args.get("emit_manifest") else None,
                force=bool(args.get("force", False)),
            )
            return json.dumps(data, indent=2), False
        if name == "list_asset_sources":
            rc, out, err = _capture_cli(assets_mod.main, ["sources"])
            return (out if rc == 0 else err or out), rc != 0
        if name == "search_assets":
            data = assets_mod.search_assets(
                str(args["query"]),
                kind=str(args.get("type", "video")),
                source=str(args.get("source", "auto")),
                orientation=str(args.get("orientation", "any")),
                min_duration=args.get("min_duration"),
                max_duration=args.get("max_duration"),
                n=int(args.get("n", 6)),
            )
            return json.dumps(data, indent=2), False
        if name == "preview_asset":
            rc, out, err = _capture_cli(assets_mod.main, ["preview", str(args["id"]), "--out", str(args["out"]), "--json"])
            return (out if rc == 0 else err or out), rc != 0
        if name == "download_asset":
            data = assets_mod.download_cached_asset(
                str(args["id"]), Path(args["out_dir"]), name=args.get("name"), force=bool(args.get("force", False))
            )
            return json.dumps(data, indent=2), False
        if name == "fetch_direct_url":
            data = assets_mod.fetch_direct_url(
                str(args["url"]), Path(args["out_dir"]), name=args.get("name"), title=args.get("title"),
                author=args.get("author"), license_text=args.get("license"), force=bool(args.get("force", False)),
            )
            return json.dumps(data, indent=2), False
        if name == "universal_download":
            url = str(args["url"])
            if ytdlp_mod.is_direct_media_url(url):
                data = assets_mod.fetch_direct_url(url, Path(args["out_dir"]), name=args.get("name"), force=bool(args.get("force", False)))
                return json.dumps(data, indent=2), False
            rc, out, err = _capture_cli(ytdlp_mod.main, _ytdlp_dl_args(args))
            return (out if rc == 0 else err or out), rc != 0
        if name == "ytdlp_search":
            argv = [
                "search", str(args["query"]), "--n", str(args.get("n", 6)),
                "--sort", str(args.get("sort", "relevance")), "--duration", str(args.get("duration", "any")), "--json",
            ]
            if args.get("cc_only"):
                argv.append("--cc-only")
            if args.get("min_duration") is not None:
                argv.extend(["--min-duration", str(args["min_duration"])])
            if args.get("max_duration") is not None:
                argv.extend(["--max-duration", str(args["max_duration"])])
            rc, out, err = _capture_cli(ytdlp_mod.main, argv)
            return (out if rc == 0 else err or out), rc != 0
        if name == "ytdlp_info":
            rc, out, err = _capture_cli(ytdlp_mod.main, ["info", str(args["url"]), "--json"])
            return (out if rc == 0 else err or out), rc != 0
        if name == "ytdlp_formats":
            rc, out, err = _capture_cli(ytdlp_mod.main, ["formats", str(args["url"]), "--json"])
            return (out if rc == 0 else err or out), rc != 0
        if name == "ytdlp_transcript":
            argv = [
                "transcript", str(args["url"]), "--lang", str(args.get("lang", "en")),
                "--context", str(args.get("context", 1)), "--max-lines", str(args.get("max_lines", 120)), "--json",
            ]
            if args.get("find"):
                argv.extend(["--find", str(args["find"])])
            if args.get("manual_only"):
                argv.append("--manual-only")
            rc, out, err = _capture_cli(ytdlp_mod.main, argv)
            return (out if rc == 0 else err or out), rc != 0
        if name == "ytdlp_download":
            rc, out, err = _capture_cli(ytdlp_mod.main, _ytdlp_dl_args(args))
            return (out if rc == 0 else err or out), rc != 0
        if name == "ytdlp_batch":
            argv = ["batch", *[str(u) for u in args["urls"]], "--out-dir", str(args["out_dir"]), "--json"]
            if args.get("workers") is not None:
                argv.extend(["--workers", str(args["workers"])])
            if args.get("max_height") is not None:
                argv.extend(["--max-height", str(args["max_height"])])
            if args.get("compat"):
                argv.extend(["--compat", str(args["compat"])])
            if args.get("skip_sponsors"):
                argv.append("--skip-sponsors")
            if args.get("reframe"):
                argv.extend(["--reframe", str(args["reframe"])])
            if args.get("reframe_fit"):
                argv.extend(["--reframe-fit", str(args["reframe_fit"])])
            if args.get("concurrent_fragments") is not None:
                argv.extend(["--concurrent-fragments", str(args["concurrent_fragments"])])
            if args.get("fast"):
                argv.append("--fast")
            if args.get("audio_only"):
                argv.append("--audio-only")
            if args.get("cookies"):
                argv.extend(["--cookies", str(args["cookies"])])
            if args.get("force"):
                argv.append("--force")
            rc, out, err = _capture_cli(ytdlp_mod.main, argv)
            return (out if out else err), rc != 0
        if name == "assemble_cutaways":
            data = assemble_mod.run(
                args["manifest"], args["out"],
                force=bool(args.get("force", False)), dry_run=bool(args.get("dry_run", False)),
                auto_even=bool(args.get("auto_even", False)), draft=bool(args.get("draft", False)),
                hwaccel=str(args.get("hwaccel", "none")), normalize_audio=bool(args.get("normalize_audio", False)),
                qc_dir=args.get("qc_dir"),
            )
            return json.dumps(data, indent=2), False
        if name == "export_nle_timeline":
            data = nle_mod.export_timeline(Path(args["manifest"]), Path(args["out"]), fmt=str(args.get("format", "fcpxml")))
            return json.dumps(data, indent=2), False
        if name == "generate_proxies":
            data = motion_mod.generate_proxies(
                Path(args["target"]), Path(args["out_dir"]), codec=str(args.get("codec", "h264-proxy")),
                workers=int(args.get("workers", 4)), force=bool(args.get("force", False)),
            )
            return json.dumps(data, indent=2), False
        if name == "build_moodboard":
            data = motion_mod.build_moodboard(Path(args["dir"]), Path(args["out"]), cols=int(args.get("cols", 4)))
            return json.dumps(data, indent=2), False
        if name == "detect_audio_beats":
            data = motion_mod.detect_audio_beats(
                Path(args["media"]), sensitivity=float(args.get("sensitivity", 1.25)), min_gap=float(args.get("min_gap", 0.35)),
            )
            return json.dumps(data, indent=2), False
        if name == "format_credits":
            return format_credits(Path(args["dir"]), fmt=str(args.get("format", "youtube"))), False

        return f"Unknown tool: {name}", True
    except Exception as exc:
        return f"Error: {exc}", True


def handle_message(msg: dict[str, Any]) -> dict[str, Any] | None:
    req_id = msg.get("id")
    method = msg.get("method")
    params = msg.get("params") or {}
    if req_id is None:
        return None
    if method == "initialize":
        return {
            "jsonrpc": "2.0", "id": req_id,
            "result": {"protocolVersion": PROTOCOL_VERSION, "capabilities": {"tools": {"listChanged": False}}, "serverInfo": SERVER_INFO},
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        tool_name = params.get("name")
        tool_args = params.get("arguments") or {}
        if not isinstance(tool_name, str) or not isinstance(tool_args, dict):
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": "Invalid tools/call parameters"}}
        text, is_error = call_tool(tool_name, tool_args)
        return {"jsonrpc": "2.0", "id": req_id, "result": {"content": [{"type": "text", "text": text}], "isError": is_error}}
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}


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

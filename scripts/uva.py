#!/usr/bin/env python3
"""Unified CLI entry point for Unlimited Video Asset (v3.0 — AAA Studio Edition).

Usage:
  uva doctor [--json] [--network]
  uva studio [--port 8787] [--work-dir .] [--no-open]
  uva download <url-or-id> --out-dir <dir> [options]
  uva reframe <input> --out <output> --aspect 9:16|16:9|1:1 [--fit contain|cover]
  uva analyze <video> [--pacing fast|medium|cinematic] [--contact-sheet ...] [--emit-manifest ...] [--json]
  uva sources
  uva search <query> [--type video|photo|audio] [--source auto|...] [--orientation ...] [--n 6] [--pretty]
  uva preview <asset-id> --out <file> [--json]
  uva get <asset-id> --out-dir <dir> [--name ...] [--force] [--json]
  uva batch-get <id1> [id2 ...] --out-dir <dir> [--force] [--json]
  uva fetch-url <direct-url> --out-dir <dir> [--name ...] [--license ...] [--json]
  uva cache [--stats | --clear]
  uva yt <search|info|formats|get|batch|subs|transcript> ...
  uva assemble <manifest.json> --out <output.mp4> [--draft] [--hwaccel auto] [--normalize-audio] [--qc-dir ...] [--json]
  uva export <manifest.json> --format fcpxml|xmeml|edl|markers|all --out <path> [--json]
  uva proxy <input_or_dir> --out-dir <dir> [--codec h264-proxy|prores] [--workers 4] [--json]
  uva frames <video> --out-dir <dir> [--every 2.0] [--max-frames 24] [--format png|jpg] [--json]
  uva moodboard <dir> --out <moodboard.jpg> [--cols 4] [--json]
  uva loudnorm <input> --out <output> [--target -14] [--json]
  uva beats <media> [--sensitivity 1.25] [--json]
  uva credits <sources-dir> [--format youtube|markdown|json]
  uva mcp
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import analyze as analyze_mod
import assemble as assemble_mod
import assets as assets_mod
import doctor as doctor_mod
import export_nle as nle_mod
import mcp_server as mcp_mod
import motion as motion_mod
import studio as studio_mod
import ytdlp_fetch as ytdlp_mod
from _common import format_credits


def _print_usage() -> None:
    print((__doc__ or "").strip())


def _handle_download(rest: list[str]) -> int:
    if not rest or rest[0] in ("-h", "--help"):
        print("Usage: uva download <url-or-ytdlp-id> --out-dir <dir> [yt-dlp or fetch-url flags]")
        return 0
    target = next((arg for arg in rest if not arg.startswith("-")), "")
    if target and ytdlp_mod.is_direct_media_url(target):
        return assets_mod.main(["fetch-url", *rest])
    return ytdlp_mod.main(["get", *rest])


def _handle_reframe(rest: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="uva reframe", description="Reframe any local video for social (9:16, 16:9, 1:1).")
    parser.add_argument("input", help="Source video file")
    parser.add_argument("--out", required=True, help="Output MP4 path")
    parser.add_argument("--aspect", default="9:16", choices=list(ytdlp_mod.REFRAME_DIMS))
    parser.add_argument("--fit", default="contain", choices=["contain", "cover"])
    parser.add_argument("--json", action="store_true")
    parsed = parser.parse_args(rest)
    try:
        dest = ytdlp_mod.reframe_video(Path(parsed.input), Path(parsed.out), aspect=parsed.aspect, fit=parsed.fit)
        if parsed.json:
            print(json.dumps({"path": str(dest), "aspect": parsed.aspect, "fit": parsed.fit}, indent=2))
        else:
            print(dest)
        return 0
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help", "help"):
        _print_usage()
        return 0

    cmd, rest = args[0], args[1:]
    if cmd == "doctor":
        return doctor_mod.main(rest)
    if cmd == "studio":
        return studio_mod.main(rest)
    if cmd == "download":
        return _handle_download(rest)
    if cmd == "reframe":
        return _handle_reframe(rest)
    if cmd == "analyze":
        return analyze_mod.main(rest)
    if cmd == "sources":
        return assets_mod.main(["sources", *rest])
    if cmd in ("search", "get", "batch-get", "fetch-url", "preview", "cache"):
        return assets_mod.main([cmd, *rest])
    if cmd in ("yt", "ytdlp"):
        return ytdlp_mod.main(rest)
    if cmd == "assemble":
        return assemble_mod.main(rest)
    if cmd == "export":
        return nle_mod.main(rest)
    if cmd in ("proxy", "frames", "moodboard", "loudnorm", "beats"):
        return motion_mod.main([cmd, *rest])
    if cmd == "mcp":
        return mcp_mod.main(rest)
    if cmd == "credits":
        parser = argparse.ArgumentParser(prog="uva credits", description="Format SOURCES.json into ready-to-paste credits.")
        parser.add_argument("dir", help="Directory containing SOURCES.json (e.g. broll/)")
        parser.add_argument("--format", default="youtube", choices=["youtube", "markdown", "json"])
        parsed = parser.parse_args(rest)
        try:
            print(format_credits(Path(parsed.dir), fmt=parsed.format))
            return 0
        except Exception as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

    print(f"Unknown command: {cmd}\n", file=sys.stderr)
    _print_usage()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

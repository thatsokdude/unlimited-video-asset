#!/usr/bin/env python3
"""Triple A Studio — Unlimited Free Video Assets (v4.0).

One CLI to search, verify, audit, and download unlimited free B-roll videos,
photos, textures, HDRI backdrops, sound effects, music, SVG icons, and social
media clips from 15 free sources (10 zero-key + 5 keyed) & 1,000+ yt-dlp sites.

Usage:
  uva doctor [--json] [--network]
  uva studio [--port 8787] [--work-dir .] [--no-open]
  uva sources
  uva search <query> [--type video|photo|audio|music|icon] [--source auto|...] [--orientation ...] [--commercial-only] [--n 6] [--pretty]
  uva pack [shots|@file.txt] [--topic <topic>] --out-dir <dir> [--per-shot 2] [--orientation ...] [--commercial-only] [--json]
  uva download <asset-id | direct-url | social-url> --out-dir <dir> [options]
  uva preview <asset-id> --out <file> [--json]
  uva get <asset-id> --out-dir <dir> [--name ...] [--force] [--json]
  uva batch-get <id1> [id2 ...] --out-dir <dir> [--force] [--json]
  uva fetch-url <direct-url> --out-dir <dir> [--name ...] [--license ...] [--json]
  uva reframe <input> --out <output> --aspect 9:16|16:9|1:1 [--fit contain|cover]
  uva yt <search|info|formats|get|batch|subs|transcript> ...
  uva audit <dir> [--json]
  uva credits <sources-dir> [--format youtube|markdown|json]
  uva cache [--stats | --clear]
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

import assets as assets_mod
import doctor as doctor_mod
import mcp_server as mcp_mod
import pack as pack_mod
import studio as studio_mod
import ytdlp_fetch as ytdlp_mod
from _common import audit_sources, format_credits


def _print_usage() -> None:
    print((__doc__ or "").strip())


def _is_asset_id(target: str) -> bool:
    if ":" not in target or target.startswith(("http://", "https://", "ytdlp:")):
        return False
    prefix = target.split(":", 1)[0].strip().lower()
    return prefix in assets_mod.SOURCES


def _handle_download(rest: list[str]) -> int:
    if not rest or rest[0] in ("-h", "--help"):
        print("Usage: uva download <asset-id | direct-url | social-url> --out-dir <dir> [flags]")
        return 0
    target = next((arg for arg in rest if not arg.startswith("-")), "")
    if target and _is_asset_id(target):
        return assets_mod.main(["get", *rest])
    if target and ytdlp_mod.is_direct_media_url(target):
        return assets_mod.main(["fetch-url", *rest])
    return ytdlp_mod.main(["get", *rest])


def _handle_reframe(rest: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="uva reframe", description="Reframe a downloaded clip for social (9:16, 16:9, 1:1).")
    parser.add_argument("input", help="Downloaded video file")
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


def _handle_audit(rest: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="uva audit", description="Audit downloaded asset integrity and commercial license safety.")
    parser.add_argument("dir", nargs="?", default=".", help="Directory containing SOURCES.json (or subfolders with SOURCES.json)")
    parser.add_argument("--json", action="store_true", help="Output machine-readable JSON")
    parsed = parser.parse_args(rest)
    report = audit_sources(Path(parsed.dir))
    if parsed.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"Asset Audit: {report['root_dir']}")
        print(f"  Total tracked:        {report['total']}")
        print(f"  Public Domain / CC0:  {report['public_domain_cc0_count']}")
        print(f"  Attribution required: {report['attribution_required_count']}")
        print(f"  Needs review:         {report['needs_review_count']}")
        print(f"  Missing / empty:      {report['missing_count']}")
        print("  Status:", "OK" if report["ok"] else "MISSING FILES DETECTED")
    return 0 if report["ok"] else 1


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
    if cmd == "pack":
        return pack_mod.main(rest)
    if cmd == "audit":
        return _handle_audit(rest)
    if cmd == "sources":
        return assets_mod.main(["sources", *rest])
    if cmd in ("search", "get", "batch-get", "fetch-url", "preview", "cache"):
        return assets_mod.main([cmd, *rest])
    if cmd in ("yt", "ytdlp"):
        return ytdlp_mod.main(rest)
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

#!/usr/bin/env python3
"""Unified CLI entry point for Unlimited Video Asset.

Usage:
  uva doctor [--json] [--network]
  uva analyze <video> [--pacing fast|medium|cinematic] [--contact-sheet ...] [--emit-manifest ...] [--json]
  uva sources
  uva search <query> [--type video|photo|audio] [--source auto|...] [--orientation ...] [--n 6] [--pretty]
  uva preview <asset-id> --out <file> [--json]
  uva get <asset-id> --out-dir <dir> [--name ...] [--force] [--json]
  uva cache [--stats | --clear]
  uva yt <search|info|get|subs|transcript> ...
  uva assemble <manifest.json> --out <output.mp4> [--auto-even] [--dry-run] [--qc-dir ...] [--force] [--json]
  uva credits <sources-dir> [--format youtube|markdown|json]
  uva mcp
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import analyze as analyze_mod
import assemble as assemble_mod
import assets as assets_mod
import doctor as doctor_mod
import mcp_server as mcp_mod
import ytdlp_fetch as ytdlp_mod
from _common import format_credits


def _print_usage() -> None:
    print((__doc__ or "").strip())


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help", "help"):
        _print_usage()
        return 0

    cmd, rest = args[0], args[1:]
    if cmd == "doctor":
        return doctor_mod.main(rest)
    if cmd == "analyze":
        return analyze_mod.main(rest)
    if cmd == "sources":
        return assets_mod.main(["sources", *rest])
    if cmd in ("search", "get", "preview", "cache"):
        return assets_mod.main([cmd, *rest])
    if cmd in ("yt", "ytdlp"):
        return ytdlp_mod.main(rest)
    if cmd == "assemble":
        return assemble_mod.main(rest)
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

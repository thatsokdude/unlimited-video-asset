#!/usr/bin/env python3
"""Environment & source health checkup for Triple A Studio — Unlimited Free Video Assets (v4.0).

Checks Python, yt-dlp, ffmpeg, ffprobe, aria2c, required FFmpeg reframe filters,
all 10 zero-key asset sources (with optional live parallel network probes),
5 optional keyed sources, cache writability, Web Studio UI, and 14-tool MCP server.

Examples:
  doctor.py
  doctor.py --json
  doctor.py --network
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from _common import USER_AGENT, cache_dir

REQUIRED_FILTERS = ("scale", "crop", "gblur", "overlay")
STOCK_KEYS = {
    "pexels": "PEXELS_API_KEY",
    "pixabay": "PIXABAY_API_KEY",
    "unsplash": "UNSPLASH_ACCESS_KEY",
    "freesound": "FREESOUND_API_KEY",
    "giphy": "GIPHY_API_KEY",
}
NETWORK_PROBES = {
    "wikimedia": "https://commons.wikimedia.org/w/api.php?action=query&meta=siteinfo&format=json",
    "nasa": "https://images-api.nasa.gov/search?q=earth&page_size=1",
    "archive": "https://archive.org/advancedsearch.php?q=nasa&rows=1&output=json",
    "peertube": "https://sepiasearch.org/api/v1/search/videos?search=nature&count=1",
    "artic": "https://api.artic.edu/api/v1/artworks/search?q=ocean&limit=1",
    "cleveland": "https://openaccess-api.clevelandart.org/api/artworks/?q=ocean&has_image=1&cc0=1&limit=1",
    "inaturalist": "https://api.inaturalist.org/v1/observations?q=bird&photos=true&per_page=1",
    "polyhaven": "https://api.polyhaven.com/assets?t=hdris",
    "ccmixter": "https://ccmixter.org/api/query?f=json&tags=ambient&lic=by&limit=1",
    "iconify": "https://api.iconify.design/search?query=camera&limit=1",
}


def _cmd_version(binary: str, flag: str = "-version") -> str | None:
    path = shutil.which(binary)
    if not path:
        return None
    try:
        out = subprocess.check_output([path, flag], stderr=subprocess.STDOUT, text=True, timeout=10)
        return out.strip().splitlines()[0] if out.strip() else "installed"
    except Exception:
        return "installed (version check failed)"


def _list_ffmpeg_filters() -> set[str]:
    path = shutil.which("ffmpeg")
    if not path:
        return set()
    try:
        out = subprocess.check_output([path, "-hide_banner", "-filters"], stderr=subprocess.STDOUT, text=True, timeout=10)
    except Exception:
        return set()
    present = set()
    for line in out.splitlines():
        parts = line.strip().split()
        if len(parts) >= 2:
            present.add(parts[1])
    return present


def _check_cache_writable() -> tuple[bool, str]:
    cdir = cache_dir()
    try:
        cdir.mkdir(parents=True, exist_ok=True)
        probe = cdir / ".doctor-write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True, str(cdir)
    except Exception as exc:
        return False, f"{cdir}: {exc}"


def _check_network() -> dict[str, dict[str, Any]]:
    def _probe(item: tuple[str, str]) -> tuple[str, dict[str, Any]]:
        name, url = item
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return name, {"ok": 200 <= resp.status < 400, "status": resp.status}
        except Exception as exc:
            return name, {"ok": False, "error": str(exc)}

    results: dict[str, dict[str, Any]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(NETWORK_PROBES)) as pool:
        for name, res in pool.map(_probe, NETWORK_PROBES.items()):
            results[name] = res
    return results


def run_checkup(check_network: bool = False) -> dict[str, Any]:
    ffmpeg_ver = _cmd_version("ffmpeg", "-version")
    ffprobe_ver = _cmd_version("ffprobe", "-version")
    ytdlp_ver = _cmd_version("yt-dlp", "--version")
    aria2_ver = _cmd_version("aria2c", "--version")
    present_filters = _list_ffmpeg_filters()
    filters = {f: (f in present_filters) for f in REQUIRED_FILTERS}
    cache_ok, cache_info = _check_cache_writable()
    mcp_ready = (SCRIPT_DIR / "mcp_server.py").is_file()
    uva_ready = (SCRIPT_DIR / "uva.py").is_file()
    pack_ready = (SCRIPT_DIR / "pack.py").is_file()
    studio_html = SCRIPT_DIR.parent / "studio" / "index.html"
    studio_ready = studio_html.is_file() and (SCRIPT_DIR / "studio.py").is_file()

    api_sources = {name: bool(os.environ.get(env)) for name, env in STOCK_KEYS.items()}
    keyless_sources = list(NETWORK_PROBES.keys())

    hints: list[str] = []
    if not ffmpeg_ver or not ffprobe_ver:
        hints.append("Install ffmpeg/ffprobe for stream merging & 9:16 reframing: `brew install ffmpeg` or `sudo apt-get install ffmpeg`.")
    if not ytdlp_ver:
        hints.append("Install yt-dlp for YouTube/Instagram/TikTok/X/Reddit/1,000+ site downloads: `pip install -U yt-dlp`.")
    if not any(api_sources.values()):
        hints.append(
            "All 10 zero-key sources (wikimedia, nasa, archive, peertube, artic, cleveland, inaturalist, polyhaven, ccmixter, iconify) "
            "work immediately. Optionally export PEXELS_API_KEY, PIXABAY_API_KEY, UNSPLASH_ACCESS_KEY, FREESOUND_API_KEY, or GIPHY_API_KEY."
        )
    if studio_ready:
        hints.append("Launch Local Web Studio UI: `uva studio` (or `uva-studio`).")

    missing_filters = [k for k, v in filters.items() if not v]
    if ffmpeg_ver and missing_filters:
        hints.append(f"Some ffmpeg reframe filters are unavailable: {', '.join(missing_filters)}")

    report: dict[str, Any] = {
        "ok": bool(ffmpeg_ver and ffprobe_ver and cache_ok),
        "version": "4.0.0",
        "product": "Triple A Studio — Unlimited Free Video Assets",
        "python": sys.version.split()[0],
        "binaries": {
            "ffmpeg": {"installed": bool(ffmpeg_ver), "version": ffmpeg_ver},
            "ffprobe": {"installed": bool(ffprobe_ver), "version": ffprobe_ver},
            "yt-dlp": {"installed": bool(ytdlp_ver), "version": ytdlp_ver},
            "aria2c": {"installed": bool(aria2_ver), "version": aria2_ver},
        },
        "ffmpeg_filters": filters,
        "mcp_server": {"ready": mcp_ready, "tools": 14, "path": str(SCRIPT_DIR / "mcp_server.py")},
        "unified_cli": {"ready": uva_ready, "path": str(SCRIPT_DIR / "uva.py")},
        "pack_builder": {"ready": pack_ready, "path": str(SCRIPT_DIR / "pack.py")},
        "studio": {"ready": studio_ready, "path": str(studio_html)},
        "sources": {
            "zero_key_ready": keyless_sources,
            "stock_api_keys_configured": api_sources,
            "yt_dlp_ready": bool(ytdlp_ver),
        },
        "cache": {"writable": cache_ok, "path": cache_info},
        "hints": hints,
    }
    if check_network:
        report["network"] = _check_network()
    return report


def print_human(report: dict[str, Any]) -> None:
    def badge(ok: bool) -> str:
        return "OK  " if ok else "MISS"

    print(f"Triple A Studio — Unlimited Free Video Assets v{report['version']}")
    print("=" * 56)
    print(f"[OK  ] Python:   {report['python']}")
    for name, info in report["binaries"].items():
        status = badge(info["installed"])
        detail = info["version"] or "not found"
        print(f"[{status}] {name:<9} {detail}")

    missing_f = [k for k, v in report["ffmpeg_filters"].items() if not v]
    print(f"[{badge(not missing_f)}] Filters:  {'reframe filters ready' if not missing_f else 'missing: ' + ', '.join(missing_f)}")
    print(f"[{badge(report['pack_builder']['ready'])}] Pack:     {report['pack_builder']['path']}")
    print(f"[{badge(report['mcp_server']['ready'])}] MCP:      {report['mcp_server']['path']} ({report['mcp_server']['tools']} tools)")
    print(f"[{badge(report['studio']['ready'])}] Studio:   {report['studio']['path']}")
    print(f"[{badge(report['cache']['writable'])}] Cache:    {report['cache']['path']}")

    print("\nAsset Sources (15 Total):")
    print(f"  Zero-key ready ({len(report['sources']['zero_key_ready'])}): {', '.join(report['sources']['zero_key_ready'])}")
    for src, configured in report["sources"]["stock_api_keys_configured"].items():
        env = STOCK_KEYS[src]
        print(f"  {src:<12} {'configured' if configured else f'not set (export {env})'}")
    print(f"  {'yt-dlp':<12} {'ready (1,000+ social/web sites)' if report['sources']['yt_dlp_ready'] else 'install yt-dlp to enable'}")

    if "network" in report:
        print("\nNetwork Probes (10 Zero-Key APIs):")
        for src, res in report["network"].items():
            print(f"  [{badge(res['ok'])}] {src}: {res.get('status') or res.get('error')}")

    if report["hints"]:
        print("\nRecommendations:")
        for h in report["hints"]:
            print(f"  - {h}")

    print("\nOverall status:", "READY" if report["ok"] else "NEEDS ATTENTION")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--json", action="store_true", help="Output machine-readable JSON")
    parser.add_argument("--network", action="store_true", help="Also probe all 10 zero-key API endpoints in parallel")
    args = parser.parse_args(argv)

    report = run_checkup(check_network=args.network)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print_human(report)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

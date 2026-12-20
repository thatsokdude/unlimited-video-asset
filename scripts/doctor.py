#!/usr/bin/env python3
"""Environment & dependency checkup for Unlimited Video Asset.

Checks Python, ffmpeg, ffprobe, yt-dlp, required & optional ffmpeg filters,
configured stock API keys (without printing values), zero-key sources,
MCP server readiness, cache writability, and optional live network reachability.

Examples:
  doctor.py
  doctor.py --json
  doctor.py --network
"""
from __future__ import annotations

import argparse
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

from _common import USER_AGENT, cache_dir, detect_hw_h264_encoder

REQUIRED_FILTERS = ("overlay", "scale", "crop", "zoompan", "fade", "gblur", "amix", "silencedetect")
OPTIONAL_FILTERS = ("drawtext", "afade", "aformat", "eq", "colorbalance", "hue", "adelay", "loudnorm", "vignette", "drawbox", "hflip")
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
    "artic": "https://api.artic.edu/api/v1/artworks/search?q=ocean&limit=1",
    "cleveland": "https://openaccess-api.clevelandart.org/api/artworks/?q=ocean&has_image=1&cc0=1&limit=1",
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
    results: dict[str, dict[str, Any]] = {}
    for name, url in NETWORK_PROBES.items():
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                results[name] = {"ok": 200 <= resp.status < 400, "status": resp.status}
        except Exception as exc:
            results[name] = {"ok": False, "error": str(exc)}
    return results


def run_checkup(check_network: bool = False) -> dict[str, Any]:
    ffmpeg_ver = _cmd_version("ffmpeg", "-version")
    ffprobe_ver = _cmd_version("ffprobe", "-version")
    ytdlp_ver = _cmd_version("yt-dlp", "--version")
    aria2_ver = _cmd_version("aria2c", "--version")
    present_filters = _list_ffmpeg_filters()
    filters = {f: (f in present_filters) for f in REQUIRED_FILTERS}
    opt_filters = {f: (f in present_filters) for f in OPTIONAL_FILTERS}
    cache_ok, cache_info = _check_cache_writable()
    mcp_ready = (SCRIPT_DIR / "mcp_server.py").is_file()
    uva_ready = (SCRIPT_DIR / "uva.py").is_file()
    studio_html = SCRIPT_DIR.parent / "studio" / "index.html"
    studio_ready = studio_html.is_file() and (SCRIPT_DIR / "studio.py").is_file()
    hw_enc, _ = detect_hw_h264_encoder()

    api_sources = {name: bool(os.environ.get(env)) for name, env in STOCK_KEYS.items()}
    keyless_sources = ["wikimedia", "nasa", "archive", "artic", "cleveland"]

    hints: list[str] = []
    if not ffmpeg_ver or not ffprobe_ver:
        hints.append("Install ffmpeg/ffprobe: `brew install ffmpeg` (macOS) or `sudo apt-get install ffmpeg` (Debian/Ubuntu).")
    if not ytdlp_ver:
        hints.append("Install yt-dlp for YouTube/Instagram/TikTok/web clipping: `pip install -U yt-dlp` or `brew install yt-dlp`.")
    if not any(api_sources.values()):
        hints.append(
            "All 5 zero-key sources (wikimedia, nasa, archive, artic, cleveland) work immediately. "
            "Optionally export PEXELS_API_KEY, PIXABAY_API_KEY, UNSPLASH_ACCESS_KEY, FREESOUND_API_KEY, or GIPHY_API_KEY."
        )
    if ffmpeg_ver and not opt_filters["drawtext"]:
        hints.append("Optional filter `drawtext` unavailable; cutaway credit burn-in will be skipped gracefully.")
    if studio_ready:
        hints.append("Launch Local Web Studio UI: `uva studio` (or `python3 scripts/studio.py`).")

    missing_filters = [k for k, v in filters.items() if not v]
    if ffmpeg_ver and missing_filters:
        hints.append(f"Some ffmpeg filters are unavailable: {', '.join(missing_filters)}")

    report: dict[str, Any] = {
        "ok": bool(ffmpeg_ver and ffprobe_ver and cache_ok),
        "version": "3.0.0",
        "python": sys.version.split()[0],
        "binaries": {
            "ffmpeg": {"installed": bool(ffmpeg_ver), "version": ffmpeg_ver},
            "ffprobe": {"installed": bool(ffprobe_ver), "version": ffprobe_ver},
            "yt-dlp": {"installed": bool(ytdlp_ver), "version": ytdlp_ver},
            "aria2c": {"installed": bool(aria2_ver), "version": aria2_ver},
        },
        "hw_encoder": hw_enc,
        "ffmpeg_filters": filters,
        "optional_filters": opt_filters,
        "mcp_server": {"ready": mcp_ready, "tools": 20, "path": str(SCRIPT_DIR / "mcp_server.py")},
        "unified_cli": {"ready": uva_ready, "path": str(SCRIPT_DIR / "uva.py")},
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

    print(f"Unlimited Video Asset v{report['version']} — Environment Checkup")
    print("=" * 52)
    print(f"[OK  ] Python:   {report['python']}")
    for name, info in report["binaries"].items():
        status = badge(info["installed"])
        detail = info["version"] or "not found"
        print(f"[{status}] {name:<9} {detail}")

    missing_f = [k for k, v in report["ffmpeg_filters"].items() if not v]
    print(f"[{badge(not missing_f)}] Filters:  {'all required filters ready' if not missing_f else 'missing: ' + ', '.join(missing_f)}")
    opt_ready = [k for k, v in report["optional_filters"].items() if v]
    opt_miss = [k for k, v in report["optional_filters"].items() if not v]
    opt_summary = f"{len(opt_ready)}/{len(report['optional_filters'])} ready" + (f" (missing: {', '.join(opt_miss)})" if opt_miss else "")
    print(f"[{badge(not opt_miss)}] Optional: {opt_summary}")
    print(f"[OK  ] Encoder:  {report['hw_encoder']}")
    print(f"[{badge(report['mcp_server']['ready'])}] MCP:      {report['mcp_server']['path']} ({report['mcp_server']['tools']} tools)")
    print(f"[{badge(report['studio']['ready'])}] Studio:   {report['studio']['path']}")
    print(f"[{badge(report['cache']['writable'])}] Cache:    {report['cache']['path']}")

    print("\nAsset Sources:")
    print(f"  Zero-key ready: {', '.join(report['sources']['zero_key_ready'])}")
    for src, configured in report["sources"]["stock_api_keys_configured"].items():
        env = STOCK_KEYS[src]
        print(f"  {src:<10} {'configured' if configured else f'not set (export {env})'}")
    print(f"  {'yt-dlp':<10} {'ready (1,000+ sites)' if report['sources']['yt_dlp_ready'] else 'install yt-dlp to enable'}")

    if "network" in report:
        print("\nNetwork Probes:")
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
    parser.add_argument("--network", action="store_true", help="Also probe zero-key API endpoints over the network")
    args = parser.parse_args(argv)

    report = run_checkup(check_network=args.network)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print_human(report)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

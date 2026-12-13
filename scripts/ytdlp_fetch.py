#!/usr/bin/env python3
"""Universal web video, audio, clip-section, and subtitle fetcher powered by yt-dlp.

Examples:
  ytdlp_fetch.py search "vintage computer lab 1980s" --cc-only --n 6 --json
  ytdlp_fetch.py info "https://www.youtube.com/watch?v=VIDEO_ID" --json
  ytdlp_fetch.py get "https://www.youtube.com/watch?v=VIDEO_ID" --start 00:01:10 --end 00:01:16 --out-dir broll/
  ytdlp_fetch.py get "https://www.youtube.com/watch?v=VIDEO_ID" --audio-only --start 5 --end 20 --out-dir broll/
  ytdlp_fetch.py subs "https://www.youtube.com/watch?v=VIDEO_ID" --out-dir work/
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import urllib.parse
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from _common import format_timestamp, parse_timestamp, record_source, safe_slug

CC_YOUTUBE_SP = "EgIwAQ%253D%253D"


def require_ytdlp() -> str:
    binary = shutil.which("yt-dlp")
    if not binary:
        raise RuntimeError(
            "yt-dlp is not installed or not on PATH. "
            "Install it with: pip install -U yt-dlp  (or: brew install yt-dlp)"
        )
    return binary


def is_open_license(license_text: str | None) -> bool:
    if not license_text:
        return False
    low = license_text.lower()
    return any(tok in low for tok in ("creative commons", "cc by", "cc-by", "cc0", "public domain", "unlicense"))


def build_section_arg(start: str | None, end: str | None) -> tuple[str | None, str | None]:
    """Validate start/end timestamps and return (ytdlp_section, human_range)."""
    if start is None and end is None:
        return None, None
    start_s = parse_timestamp(start) if start is not None else 0.0
    end_s = parse_timestamp(end) if end is not None else None
    if end_s is not None and end_s <= start_s:
        raise ValueError(f"--end ({end}) must be greater than --start ({start or '0'})")
    start_fmt = format_timestamp(start_s)
    end_fmt = format_timestamp(end_s) if end_s is not None else "inf"
    return f"*{start_fmt}-{end_fmt}", f"{start_fmt}..{end_fmt}"


def build_search_command(
    ytdlp_bin: str,
    query: str,
    n: int,
    cc_only: bool = False,
    cookies_from_browser: str | None = None,
) -> list[str]:
    n = max(1, min(n, 25))
    cmd = [ytdlp_bin, "--flat-playlist", "--dump-json", "--no-warnings", "--ignore-errors"]
    if cookies_from_browser:
        cmd.extend(["--cookies-from-browser", cookies_from_browser])
    if cc_only:
        search_url = f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(query)}&sp={CC_YOUTUBE_SP}"
        cmd.extend(["--playlist-end", str(n), search_url])
    else:
        cmd.append(f"ytsearch{n}:{query}")
    return cmd


def build_download_command(
    ytdlp_bin: str,
    url: str,
    output_template: str,
    *,
    max_height: int = 1080,
    audio_only: bool = False,
    audio_format: str = "mp3",
    no_audio: bool = False,
    section: str | None = None,
    cookies_from_browser: str | None = None,
    force: bool = False,
) -> list[str]:
    cmd = [
        ytdlp_bin,
        "--no-playlist",
        "--no-warnings",
        "--restrict-filenames",
        "-o",
        output_template,
    ]
    if force:
        cmd.append("--force-overwrites")
    if cookies_from_browser:
        cmd.extend(["--cookies-from-browser", cookies_from_browser])

    if audio_only:
        cmd.extend(["-x", "--audio-format", audio_format, "--audio-quality", "0"])
    elif no_audio:
        fmt = f"bv*[height<={max_height}][ext=mp4]/bv*[height<={max_height}]/b[height<={max_height}]"
        cmd.extend(["-f", fmt, "--remux-video", "mp4"])
    else:
        fmt = (
            f"bv*[height<={max_height}][ext=mp4]+ba[ext=m4a]/"
            f"b[height<={max_height}][ext=mp4]/"
            f"bv*[height<={max_height}]+ba/b[height<={max_height}]/b"
        )
        cmd.extend(["-f", fmt, "--merge-output-format", "mp4"])

    if section:
        cmd.extend(["--download-sections", section, "--force-keyframes-at-cuts"])

    cmd.extend(["--print", "after_move:filepath", url])
    return cmd


def fetch_info(ytdlp_bin: str, url: str, cookies_from_browser: str | None = None) -> dict[str, Any]:
    cmd = [ytdlp_bin, "--dump-single-json", "--no-playlist", "--no-warnings"]
    if cookies_from_browser:
        cmd.extend(["--cookies-from-browser", cookies_from_browser])
    cmd.append(url)
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"yt-dlp failed inspecting {url}")
    return json.loads(proc.stdout)


def summarize_info(raw: dict[str, Any]) -> dict[str, Any]:
    lic = raw.get("license")
    chapters = [
        {"title": c.get("title"), "start": c.get("start_time"), "end": c.get("end_time")}
        for c in (raw.get("chapters") or [])
    ]
    return {
        "id": raw.get("id"),
        "extractor": raw.get("extractor_key") or raw.get("extractor") or "yt-dlp",
        "title": raw.get("title"),
        "uploader": raw.get("uploader") or raw.get("channel") or "Unknown",
        "url": raw.get("webpage_url") or raw.get("original_url"),
        "duration": raw.get("duration"),
        "width": raw.get("width"),
        "height": raw.get("height"),
        "fps": raw.get("fps"),
        "license": lic or "Unspecified / Standard License",
        "is_open_license": is_open_license(lic),
        "thumbnail": raw.get("thumbnail"),
        "chapters": chapters,
        "subtitles_langs": sorted((raw.get("subtitles") or {}).keys()),
        "auto_captions_langs": sorted((raw.get("automatic_captions") or {}).keys())[:10],
    }


def cmd_search(args: argparse.Namespace) -> int:
    ytdlp_bin = require_ytdlp()
    cmd = build_search_command(ytdlp_bin, args.query, args.n, args.cc_only, args.cookies_from_browser)
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0 and not proc.stdout.strip():
        raise RuntimeError(proc.stderr.strip() or "yt-dlp search failed")

    results: list[dict[str, Any]] = []
    for line in proc.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        dur = item.get("duration")
        if dur is not None:
            if args.min_duration is not None and dur < args.min_duration:
                continue
            if args.max_duration is not None and dur > args.max_duration:
                continue
        vid_id = item.get("id", "")
        url = item.get("webpage_url") or item.get("url") or (f"https://www.youtube.com/watch?v={vid_id}" if vid_id else "")
        if url and not url.startswith("http"):
            url = f"https://www.youtube.com/watch?v={url}"
        results.append({
            "id": f"ytdlp:{vid_id}" if vid_id else "ytdlp:unknown",
            "title": item.get("title") or "",
            "url": url,
            "uploader": item.get("uploader") or item.get("channel") or "Unknown",
            "duration": dur,
            "view_count": item.get("view_count"),
            "thumbnail": item.get("thumbnail") or ((item.get("thumbnails") or [{}])[-1].get("url")),
            "cc_filtered": bool(args.cc_only),
        })

    if args.json:
        print(json.dumps(results, indent=2))
    else:
        if not results:
            print("No matching videos found.")
            return 0
        for r in results:
            dur = format_timestamp(r["duration"]) if isinstance(r.get("duration"), (int, float)) else "-"
            print(f"{r['id']:<20} {dur:<9} {r['uploader'][:20]:<20} {r['title'][:50]}  {r['url']}")
    return 0


def cmd_info(args: argparse.Namespace) -> int:
    ytdlp_bin = require_ytdlp()
    raw = fetch_info(ytdlp_bin, args.url, args.cookies_from_browser)
    summary = summarize_info(raw)
    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        print(f"Title:    {summary['title']}")
        print(f"Uploader: {summary['uploader']} ({summary['extractor']})")
        print(f"URL:      {summary['url']}")
        print(f"Duration: {summary['duration']}s  Resolution: {summary['width']}x{summary['height']} @ {summary['fps']}fps")
        print(f"License:  {summary['license']} (open={summary['is_open_license']})")
        if summary["chapters"]:
            print(f"Chapters: {len(summary['chapters'])}")
    return 0


def cmd_get(args: argparse.Namespace) -> int:
    ytdlp_bin = require_ytdlp()
    section, human_range = build_section_arg(args.start, args.end)

    # Probe metadata first for clean filenames and accurate attribution logging
    meta = summarize_info(fetch_info(ytdlp_bin, args.url, args.cookies_from_browser))
    out_dir = Path(args.out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    stem = safe_slug(args.name) if args.name else safe_slug(f"{meta['extractor']}-{meta['id']}-{meta['title']}", max_len=64)
    if section and not args.name:
        start_tag = safe_slug(human_range.replace(":", "").replace("..", "_to_"), max_len=24)
        stem = f"{stem}-{start_tag}"
    template = str(out_dir / f"{stem}.%(ext)s")

    cmd = build_download_command(
        ytdlp_bin,
        args.url,
        template,
        max_height=args.max_height,
        audio_only=args.audio_only,
        audio_format=args.audio_format,
        no_audio=args.no_audio,
        section=section,
        cookies_from_browser=args.cookies_from_browser,
        force=args.force,
    )
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"yt-dlp download failed for {args.url}")

    lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
    downloaded = Path(lines[-1]).resolve() if lines else None
    if not downloaded or not downloaded.exists():
        matches = sorted(out_dir.glob(f"{stem}.*"))
        if not matches:
            raise RuntimeError("yt-dlp completed but output file could not be located.")
        downloaded = matches[0].resolve()

    record_source(out_dir, {
        "file": downloaded.name,
        "id": f"ytdlp:{meta['extractor'].lower()}:{meta['id']}",
        "source": f"yt-dlp ({meta['extractor']})",
        "title": meta["title"] or "",
        "author": meta["uploader"],
        "page": meta["url"] or args.url,
        "license": meta["license"],
        "needs_license_review": not meta["is_open_license"],
        "clip_range": human_range,
    })

    result = {
        "path": str(downloaded),
        "title": meta["title"],
        "uploader": meta["uploader"],
        "url": meta["url"],
        "license": meta["license"],
        "needs_license_review": not meta["is_open_license"],
        "clip_range": human_range,
    }
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(downloaded)
        if result["needs_license_review"]:
            print(
                f"[license-warning] '{meta['license']}' — verify rights or fair-use compliance before publishing.",
                file=sys.stderr,
            )
    return 0


def cmd_subs(args: argparse.Namespace) -> int:
    ytdlp_bin = require_ytdlp()
    out_dir = Path(args.out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        ytdlp_bin,
        "--skip-download",
        "--no-playlist",
        "--no-warnings",
        "--write-subs",
        "--sub-langs",
        args.lang,
        "--convert-subs",
        args.format,
        "-o",
        str(out_dir / "%(id)s.%(ext)s"),
    ]
    if not args.manual_only:
        cmd.append("--write-auto-subs")
    if args.cookies_from_browser:
        cmd.extend(["--cookies-from-browser", args.cookies_from_browser])
    cmd.append(args.url)

    before = set(out_dir.glob(f"*.{args.format}"))
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"yt-dlp subtitle fetch failed for {args.url}")
    after = sorted(set(out_dir.glob(f"*.{args.format}")) - before)
    files = [str(p) for p in after] or [str(p) for p in sorted(out_dir.glob(f"*.{args.format}"))]
    if args.json:
        print(json.dumps({"subtitles": files}, indent=2))
    else:
        for f in files:
            print(f)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("search", help="Search YouTube via yt-dlp (supports --cc-only)")
    s.add_argument("query")
    s.add_argument("--n", type=int, default=6)
    s.add_argument("--cc-only", action="store_true", help="Filter YouTube search to Creative Commons videos")
    s.add_argument("--min-duration", type=float, default=None)
    s.add_argument("--max-duration", type=float, default=None)
    s.add_argument("--cookies-from-browser", default=None)
    s.add_argument("--json", action="store_true")

    i = sub.add_parser("info", help="Inspect video metadata, license, resolution, and chapters")
    i.add_argument("url")
    i.add_argument("--cookies-from-browser", default=None)
    i.add_argument("--json", action="store_true")

    g = sub.add_parser("get", help="Download a video, audio track, or exact --start/--end clip section")
    g.add_argument("url")
    g.add_argument("--out-dir", required=True)
    g.add_argument("--start", default=None, help="Clip start timestamp (seconds or HH:MM:SS)")
    g.add_argument("--end", default=None, help="Clip end timestamp (seconds or HH:MM:SS)")
    g.add_argument("--max-height", type=int, default=1080)
    g.add_argument("--audio-only", action="store_true")
    g.add_argument("--audio-format", default="mp3", choices=["mp3", "wav", "m4a", "opus"])
    g.add_argument("--no-audio", action="store_true", help="Download video stream only")
    g.add_argument("--name", default=None, help="Custom output filename stem")
    g.add_argument("--force", action="store_true", help="Overwrite existing output file")
    g.add_argument("--cookies-from-browser", default=None)
    g.add_argument("--json", action="store_true")

    sb = sub.add_parser("subs", help="Download subtitles/transcript to pinpoint clip timestamps")
    sb.add_argument("url")
    sb.add_argument("--out-dir", required=True)
    sb.add_argument("--lang", default="en")
    sb.add_argument("--format", default="srt", choices=["srt", "vtt"])
    sb.add_argument("--manual-only", action="store_true", help="Skip auto-generated captions")
    sb.add_argument("--cookies-from-browser", default=None)
    sb.add_argument("--json", action="store_true")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.cmd == "search":
            return cmd_search(args)
        if args.cmd == "info":
            return cmd_info(args)
        if args.cmd == "get":
            return cmd_get(args)
        if args.cmd == "subs":
            return cmd_subs(args)
        parser.error("Unknown command")
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Universal social media & web video downloader powered by yt-dlp + FFmpeg.

Optimized for YouTube (including Shorts, playlists, chapters, SponsorBlock,
format inspection, and transcript keyword search), Instagram (Reels & multi-slide
carousels), TikTok (watermark-free H.264 MP4), X/Twitter, Reddit, Vimeo, Twitch,
SoundCloud, and 1,000+ yt-dlp sites — with optional 9:16 / 16:9 / 1:1 reframing.

Examples:
  ytdlp_fetch.py search "earth from space nasa" --cc-only --sort date --duration short --n 5 --json
  ytdlp_fetch.py info ytdlp:iufG3-wrFHA --json
  ytdlp_fetch.py formats ytdlp:iufG3-wrFHA --json
  ytdlp_fetch.py transcript ytdlp:iufG3-wrFHA --find earth --json
  ytdlp_fetch.py get ytdlp:iufG3-wrFHA --chapter 2 --compat editor --reframe 9:16 --out-dir broll/ --json
  ytdlp_fetch.py get "https://www.instagram.com/p/CODE/" --out-dir broll/
  ytdlp_fetch.py get "https://www.tiktok.com/@user/video/123" --out-dir broll/
  ytdlp_fetch.py batch @urls.txt --out-dir broll/ --compat editor --skip-sponsors --json
"""
from __future__ import annotations

import argparse
import concurrent.futures
import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from _common import (
    file_sha256,
    format_short_timestamp,
    format_timestamp,
    parse_timestamp,
    probe_media_summary,
    record_source,
    safe_slug,
)

CC_YOUTUBE_SP = "EgIwAQ%253D%253D"
SIDECAR_EXTS = {".part", ".ytdl", ".srt", ".vtt", ".json", ".md", ".jpg", ".jpeg", ".png", ".webp", ".txt"}
DIRECT_MEDIA_EXTS = (".mp4", ".webm", ".mov", ".m4v", ".ogv", ".mkv", ".jpg", ".jpeg", ".png", ".webp", ".gif", ".svg", ".mp3", ".wav", ".flac", ".ogg", ".m4a")
QUALITY_MAP = {
    "2160p": 2160,
    "4k": 2160,
    "1440p": 1440,
    "1080p": 1080,
    "720p": 720,
    "480p": 480,
    "360p": 360,
}
REFRAME_DIMS = {
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
    "1:1": (1080, 1080),
}
DEFAULT_SPONSOR_CATS = "sponsor,selfpromo,interaction,intro,outro"


def require_ytdlp() -> str:
    binary = shutil.which("yt-dlp")
    if not binary:
        raise RuntimeError(
            "yt-dlp is not installed or not on PATH. "
            "Install it with: pip install -U yt-dlp  (or: brew install yt-dlp)"
        )
    return binary


def normalize_url(url_or_id: str) -> str:
    """Expand shorthand IDs like `ytdlp:VIDEO_ID` to full YouTube URLs."""
    text = (url_or_id or "").strip()
    if text.startswith("ytdlp:"):
        vid = text.split(":", 1)[1].strip()
        if not vid:
            raise ValueError("Empty video ID after 'ytdlp:'")
        if vid.startswith(("http://", "https://")):
            return vid
        return f"https://www.youtube.com/watch?v={vid}"
    return text


def detect_platform(url_or_id: str) -> str:
    """Detect social media platform from a URL or shorthand ID."""
    url = normalize_url(url_or_id)
    parsed = urllib.parse.urlparse(url)
    host = (parsed.netloc or "").lower()
    if host.startswith("www."):
        host = host[4:]
    path = (parsed.path or "").lower()
    query = (parsed.query or "").lower()

    if host in ("youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"):
        if "/shorts/" in path:
            return "youtube_shorts"
        if "/playlist" in path or ("list=" in query and "v=" not in query and host != "youtu.be"):
            return "youtube_playlist"
        return "youtube"
    if "instagram.com" in host or host == "instagr.am":
        return "instagram"
    if "tiktok.com" in host:
        return "tiktok"
    if host in ("x.com", "twitter.com", "mobile.twitter.com", "vxtwitter.com", "fxtwitter.com"):
        return "twitter"
    if "reddit.com" in host or host == "redd.it":
        return "reddit"
    if "vimeo.com" in host:
        return "vimeo"
    if "twitch.tv" in host:
        return "twitch"
    if host in ("facebook.com", "m.facebook.com", "fb.watch"):
        return "facebook"
    if "soundcloud.com" in host:
        return "soundcloud"
    if "dailymotion.com" in host or host == "dai.ly":
        return "dailymotion"
    if "pinterest." in host or host == "pin.it":
        return "pinterest"
    if "bilibili.com" in host or host == "b23.tv":
        return "bilibili"
    if "linkedin.com" in host:
        return "linkedin"
    if "threads.net" in host or "threads.com" in host:
        return "threads"
    if "bsky.app" in host:
        return "bluesky"
    if "rumble.com" in host:
        return "rumble"
    if "odysee.com" in host:
        return "odysee"
    return "generic"


def is_direct_media_url(url: str) -> bool:
    """Return True if URL points directly to a media file on a non-social host."""
    text = (url or "").strip()
    if text.startswith("ytdlp:"):
        return False
    parsed = urllib.parse.urlparse(text)
    if parsed.scheme not in ("http", "https"):
        return False
    if detect_platform(text) != "generic":
        return False
    return parsed.path.lower().endswith(DIRECT_MEDIA_EXTS)


def is_open_license(license_text: str | None) -> bool:
    if not license_text:
        return False
    low = license_text.lower()
    return any(tok in low for tok in ("creative commons", "cc by", "cc-by", "cc0", "public domain", "unlicense"))


def resolve_max_height(max_height: int = 1080, quality: str | None = None) -> int:
    if quality:
        key = quality.strip().lower()
        if key not in QUALITY_MAP:
            raise ValueError(f"Invalid --quality '{quality}'. Valid: {', '.join(QUALITY_MAP)}")
        return QUALITY_MAP[key]
    return max(144, int(max_height))


def resolve_chapter_range(chapters: list[dict[str, Any]], spec: str) -> tuple[float, float, str]:
    """Resolve a 1-based chapter index or case-insensitive title substring."""
    if not chapters:
        raise ValueError("This video has no chapter metadata.")
    text = spec.strip()
    if text.isdigit():
        idx = int(text) - 1
        if 0 <= idx < len(chapters):
            ch = chapters[idx]
            return float(ch["start"]), float(ch["end"]), str(ch.get("title") or f"chapter-{idx + 1}")
        names = ", ".join(f"{i + 1}:{c.get('title')}" for i, c in enumerate(chapters[:8]))
        raise ValueError(f"Chapter index {text} out of range (1..{len(chapters)}). Available: {names}")

    needle = text.lower()
    for ch in chapters:
        title = str(ch.get("title") or "")
        if needle in title.lower():
            return float(ch["start"]), float(ch["end"]), title

    names = ", ".join(str(c.get("title")) for c in chapters[:8])
    raise ValueError(f"No chapter matching '{spec}'. Available: {names}")


def build_error_hint(stderr: str, platform: str) -> str:
    low = (stderr or "").lower()
    hints: list[str] = []
    if any(k in low for k in (
        "login", "sign in", "cookies", "private", "age-restricted",
        "not available", "confirm you’re not a bot", "confirm you're not a bot",
        "not a bot", "http error 403", "403: forbidden", "exited with code 8",
    )):
        hints.append(
            "Tip: the platform blocked anonymous access (403/auth/bot-check) — pass `--cookies-from-browser chrome` "
            "(or firefox/safari) or `--cookies cookies.txt`, and update yt-dlp (`pip install -U yt-dlp`)."
        )
    if "429" in low or "too many requests" in low:
        hints.append("Tip: platform rate-limited the request — try `--rate-limit 2M` or wait briefly and retry.")
    return (" " + " ".join(hints)) if hints else ""


def validate_cookies_file(path_str: str | None) -> str | None:
    if not path_str:
        return None
    p = Path(path_str).expanduser().resolve()
    if not p.is_file():
        raise FileNotFoundError(f"Cookies file not found: {p}")
    return str(p)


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


def _auth_args(
    cookies: str | None = None,
    cookies_from_browser: str | None = None,
    proxy: str | None = None,
    retries: int = 3,
    rate_limit: str | None = None,
) -> list[str]:
    args: list[str] = []
    if retries and retries > 0:
        args.extend(["--retries", str(retries)])
    if cookies:
        args.extend(["--cookies", cookies])
    elif cookies_from_browser:
        args.extend(["--cookies-from-browser", cookies_from_browser])
    if proxy:
        args.extend(["--proxy", proxy])
    if rate_limit:
        args.extend(["--limit-rate", rate_limit])
    return args


def build_search_command(
    ytdlp_bin: str,
    query: str,
    n: int,
    cc_only: bool = False,
    sort: str = "relevance",
    cookies_from_browser: str | None = None,
    cookies: str | None = None,
) -> list[str]:
    n = max(1, min(n, 25))
    cmd = [ytdlp_bin, "--flat-playlist", "--dump-json", "--no-warnings", "--ignore-errors"]
    cmd.extend(_auth_args(cookies=cookies, cookies_from_browser=cookies_from_browser))
    if cc_only:
        search_url = f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(query)}&sp={CC_YOUTUBE_SP}"
        cmd.extend(["--playlist-end", str(n), search_url])
    else:
        prefix = "ytsearchdate" if sort == "date" else "ytsearch"
        cmd.append(f"{prefix}{n}:{query}")
    return cmd


def build_download_command(
    ytdlp_bin: str,
    url: str,
    output_template: str,
    *,
    max_height: int = 1080,
    compat: str = "editor",
    audio_only: bool = False,
    audio_format: str = "mp3",
    no_audio: bool = False,
    section: str | None = None,
    split_chapters: bool = False,
    skip_sponsors: bool = False,
    sponsorblock_remove: str | None = None,
    playlist: bool = False,
    playlist_items: str | None = None,
    max_downloads: int | None = None,
    archive_file: str | None = None,
    write_thumbnail: bool = False,
    embed_thumbnail: bool = False,
    embed_metadata: bool = False,
    embed_subs: bool = False,
    cookies: str | None = None,
    cookies_from_browser: str | None = None,
    proxy: str | None = None,
    rate_limit: str | None = None,
    retries: int = 3,
    concurrent_fragments: int = 8,
    use_aria2: bool = False,
    platform: str | None = None,
    force: bool = False,
) -> list[str]:
    eff_platform = platform or detect_platform(url)
    cmd = [ytdlp_bin, "--no-warnings", "--restrict-filenames", "-o", output_template]
    if concurrent_fragments and concurrent_fragments > 1:
        cmd.extend(["-N", str(int(concurrent_fragments))])
    if use_aria2 and shutil.which("aria2c"):
        cmd.extend(["--downloader", "aria2c", "--downloader-args", "aria2c:-x 8 -k 1M"])
    if not playlist:
        cmd.append("--no-playlist")
    if playlist_items:
        cmd.extend(["--playlist-items", playlist_items])
    if max_downloads:
        cmd.extend(["--max-downloads", str(max_downloads)])
    if archive_file:
        cmd.extend(["--download-archive", archive_file])
    if force:
        cmd.append("--force-overwrites")

    cmd.extend(_auth_args(cookies=cookies, cookies_from_browser=cookies_from_browser, proxy=proxy, retries=retries, rate_limit=rate_limit))

    if audio_only:
        cmd.extend(["-x", "--audio-format", audio_format, "--audio-quality", "0"])
    elif no_audio:
        if compat == "editor":
            cmd.extend(["-S", f"res:{max_height},vcodec:h264,ext:mp4", "-f", f"bv*[height<={max_height}]/bv*/b", "--remux-video", "mp4"])
        else:
            cmd.extend(["-f", f"bv*[height<={max_height}]/bv*/b", "--remux-video", "mp4"])
    else:
        if eff_platform == "tiktok":
            # Prefer clean non-watermarked H.264 MP4 streams on TikTok
            cmd.extend(["-S", f"vcodec:h264,res:{max_height},ext:mp4:m4a", "--merge-output-format", "mp4"])
        elif compat == "editor":
            # Editor-friendly H.264 + AAC MP4 (Premiere, CapCut, DaVinci, QuickTime, FFmpeg)
            cmd.extend([
                "-S",
                f"res:{max_height},vcodec:h264,acodec:m4a,ext:mp4:m4a",
                "-f",
                f"bv*[height<={max_height}]+ba/b[height<={max_height}]/b",
                "--merge-output-format",
                "mp4",
            ])
        else:
            cmd.extend([
                "-S",
                f"res:{max_height}",
                "-f",
                f"bv*[height<={max_height}]+ba/b[height<={max_height}]/b",
                "--merge-output-format",
                "mp4",
            ])

    if section:
        cmd.extend(["--download-sections", section, "--force-keyframes-at-cuts"])
    if split_chapters:
        cmd.append("--split-chapters")
    sb_cats = sponsorblock_remove or (DEFAULT_SPONSOR_CATS if skip_sponsors else None)
    if sb_cats:
        cmd.extend(["--sponsorblock-remove", sb_cats])
    if write_thumbnail:
        cmd.append("--write-thumbnail")
    if embed_thumbnail:
        cmd.append("--embed-thumbnail")
    if embed_metadata:
        cmd.append("--embed-metadata")
    if embed_subs:
        cmd.extend(["--embed-subs", "--sub-langs", "en"])

    cmd.extend(["--print", "after_move:filepath", url])
    return cmd


def fetch_info(
    ytdlp_bin: str,
    url: str,
    cookies_from_browser: str | None = None,
    cookies: str | None = None,
    proxy: str | None = None,
    retries: int = 3,
) -> dict[str, Any]:
    url = normalize_url(url)
    cmd = [ytdlp_bin, "--dump-single-json", "--no-playlist", "--no-warnings"]
    cmd.extend(_auth_args(cookies=cookies, cookies_from_browser=cookies_from_browser, proxy=proxy, retries=retries))
    cmd.append(url)
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        hint = build_error_hint(proc.stderr, detect_platform(url))
        raise RuntimeError((proc.stderr.strip() or f"yt-dlp failed inspecting {url}") + hint)
    return json.loads(proc.stdout)


def summarize_info(raw: dict[str, Any]) -> dict[str, Any]:
    lic = raw.get("license")
    chapters = [
        {"title": c.get("title"), "start": c.get("start_time"), "end": c.get("end_time")}
        for c in (raw.get("chapters") or [])
    ]
    url = raw.get("webpage_url") or raw.get("original_url") or ""
    return {
        "id": raw.get("id"),
        "platform": detect_platform(url) if url else (raw.get("extractor") or "generic").lower(),
        "extractor": raw.get("extractor_key") or raw.get("extractor") or "yt-dlp",
        "title": raw.get("title"),
        "uploader": raw.get("uploader") or raw.get("channel") or "Unknown",
        "url": url,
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


def summarize_formats(raw: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for f in raw.get("formats") or []:
        if not isinstance(f, dict) or not f.get("format_id"):
            continue
        vcodec = f.get("vcodec") or "none"
        acodec = f.get("acodec") or "none"
        if vcodec == "none" and acodec == "none":
            continue
        fsize = f.get("filesize") or f.get("filesize_approx")
        rows.append({
            "format_id": str(f["format_id"]),
            "ext": f.get("ext"),
            "resolution": f.get("resolution") or (f"{f.get('width')}x{f.get('height')}" if f.get("width") and f.get("height") else "audio"),
            "height": f.get("height"),
            "fps": f.get("fps"),
            "vcodec": vcodec,
            "acodec": acodec,
            "protocol": f.get("protocol"),
            "filesize_mb": round(float(fsize) / (1024 * 1024), 2) if fsize else None,
            "note": f.get("format_note") or "",
        })
    return rows


def reframe_video(input_path: Path, output_path: Path, aspect: str = "9:16", fit: str = "contain") -> Path:
    """Reframe any local video into 9:16, 16:9, or 1:1 H.264 MP4 (contain w/ blur BG or cover crop)."""
    if aspect not in REFRAME_DIMS:
        raise ValueError(f"Unsupported aspect '{aspect}'. Valid: {', '.join(REFRAME_DIMS)}")
    if fit not in ("cover", "contain"):
        raise ValueError(f"Unsupported fit '{fit}'. Valid: cover, contain")
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RuntimeError("ffmpeg is required for --reframe.")

    tw, th = REFRAME_DIMS[aspect]
    src = Path(input_path).expanduser().resolve()
    dest = Path(output_path).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError(f"Input video not found: {src}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp_out = dest.with_name(f"{dest.stem}.reframe_tmp.mp4")

    if fit == "cover":
        vf = f"[0:v]scale={tw}:{th}:force_original_aspect_ratio=increase,crop={tw}:{th},setsar=1[vout]"
    else:
        vf = (
            f"[0:v]split=2[bg][fg];"
            f"[bg]scale={tw}:{th}:force_original_aspect_ratio=increase,crop={tw}:{th},gblur=sigma=24,setsar=1[bgb];"
            f"[fg]scale={tw}:{th}:force_original_aspect_ratio=decrease,setsar=1[fgs];"
            f"[bgb][fgs]overlay=(W-w)/2:(H-h)/2,setsar=1[vout]"
        )

    cmd = [
        ffmpeg_bin,
        "-nostdin",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(src),
        "-filter_complex",
        vf,
        "-map",
        "[vout]",
        "-map",
        "0:a?",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "19",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        str(tmp_out),
    ]
    try:
        subprocess.run(cmd, check=True)
        tmp_out.replace(dest)
    except Exception:
        tmp_out.unlink(missing_ok=True)
        raise
    return dest


def _clean_cue_text(lines: list[str]) -> str:
    joined = " ".join(ln.strip() for ln in lines if ln.strip())
    cleaned = re.sub(r"<[^>]+>", "", joined)
    cleaned = html.unescape(cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def parse_subtitle_cues(text: str) -> list[dict[str, Any]]:
    """Parse VTT or SRT content into clean, deduplicated timestamped cues."""
    time_re = re.compile(
        r"(\d{1,2}:)?(\d{2}):(\d{2})[.,](\d{3})\s*-->\s*(\d{1,2}:)?(\d{2}):(\d{2})[.,](\d{3})"
    )

    def _to_sec(h: str | None, m: str, s: str, ms: str) -> float:
        hours = int(h.rstrip(":")) if h else 0
        return hours * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0

    raw_blocks = re.split(r"\r?\n\r?\n+", text.strip())
    cues: list[dict[str, Any]] = []
    for block in raw_blocks:
        lines = [ln for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        ts_idx = None
        m = None
        for idx, ln in enumerate(lines):
            match = time_re.search(ln)
            if match:
                ts_idx = idx
                m = match
                break
        if ts_idx is None or m is None:
            continue
        start_s = _to_sec(m.group(1), m.group(2), m.group(3), m.group(4))
        end_s = _to_sec(m.group(5), m.group(6), m.group(7), m.group(8))
        cue_text = _clean_cue_text(lines[ts_idx + 1 :])
        if not cue_text:
            continue

        if cues:
            prev = cues[-1]["text"]
            if cue_text == prev:
                cues[-1]["end"] = round(end_s, 3)
                continue
            if cue_text.startswith(prev):
                new_part = cue_text[len(prev) :].strip()
                if not new_part:
                    cues[-1]["end"] = round(end_s, 3)
                    continue
                cue_text = new_part
            elif prev.endswith(cue_text):
                cues[-1]["end"] = round(end_s, 3)
                continue

        cues.append({
            "start": round(start_s, 3),
            "end": round(end_s, 3),
            "timestamp": format_short_timestamp(start_s),
            "text": cue_text,
        })
    return cues


def filter_cues(cues: list[dict[str, Any]], keyword: str | None = None, context: int = 1) -> list[dict[str, Any]]:
    if not keyword:
        return cues
    needle = keyword.strip().lower()
    if not needle:
        return cues
    keep: set[int] = set()
    for i, cue in enumerate(cues):
        if needle in cue["text"].lower():
            for j in range(max(0, i - context), min(len(cues), i + context + 1)):
                keep.add(j)
    return [cues[i] for i in sorted(keep)]


def _locate_downloaded_files(stdout: str, out_dir: Path, stem: str) -> list[Path]:
    found: list[Path] = []
    seen: set[Path] = set()
    for ln in stdout.splitlines():
        candidate = ln.strip()
        if not candidate or candidate.upper() == "NA":
            continue
        p = Path(candidate).expanduser()
        if p.is_file():
            rp = p.resolve()
            if rp not in seen:
                seen.add(rp)
                found.append(rp)
    if found:
        return found

    matches = [
        p.resolve()
        for p in sorted(out_dir.glob(f"{stem}*"))
        if p.is_file() and p.suffix.lower() not in SIDECAR_EXTS
    ]
    if not matches:
        raise RuntimeError("yt-dlp completed but output media file could not be located.")
    return matches


def _locate_downloaded_file(stdout: str, out_dir: Path, stem: str) -> Path:
    return _locate_downloaded_files(stdout, out_dir, stem)[-1]


def _fetch_sub_files(
    ytdlp_bin: str,
    url: str,
    out_dir: Path,
    *,
    lang: str = "en",
    fmt: str = "srt",
    manual_only: bool = False,
    cookies: str | None = None,
    cookies_from_browser: str | None = None,
    prefix: str = "%(id)s",
) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        ytdlp_bin,
        "--skip-download",
        "--no-playlist",
        "--no-warnings",
        "--write-subs",
        "--sub-langs",
        lang,
        "--convert-subs",
        fmt,
        "-o",
        str(out_dir / f"{prefix}.%(ext)s"),
    ]
    if not manual_only:
        cmd.append("--write-auto-subs")
    cmd.extend(_auth_args(cookies=cookies, cookies_from_browser=cookies_from_browser))
    cmd.append(url)

    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        hint = build_error_hint(proc.stderr, detect_platform(url))
        raise RuntimeError((proc.stderr.strip() or f"yt-dlp subtitle fetch failed for {url}") + hint)
    return sorted(p.resolve() for p in out_dir.glob(f"*.{fmt}") if p.is_file())


def _duration_matches(dur: float | int | None, bucket: str) -> bool:
    if bucket == "any" or dur is None:
        return True
    d = float(dur)
    if bucket == "short":
        return d <= 240
    if bucket == "medium":
        return 240 < d <= 1200
    if bucket == "long":
        return d > 1200
    return True


def _load_batch_urls(items: list[str]) -> list[str]:
    urls: list[str] = []
    for item in items:
        raw = item.strip()
        if not raw:
            continue
        file_candidate = Path(raw[1:]) if raw.startswith("@") else Path(raw)
        if (raw.startswith("@") or raw.endswith(".txt")) and file_candidate.is_file():
            for line in file_candidate.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if stripped and not stripped.startswith("#"):
                    urls.append(stripped)
        else:
            urls.append(raw)
    return urls


def _execute_get(
    url_or_id: str,
    out_dir: Path,
    *,
    start: str | None = None,
    end: str | None = None,
    chapter: str | None = None,
    max_height: int = 1080,
    quality: str | None = None,
    compat: str = "editor",
    audio_only: bool = False,
    audio_format: str = "mp3",
    no_audio: bool = False,
    split_chapters: bool = False,
    skip_sponsors: bool = False,
    sponsorblock_remove: str | None = None,
    playlist: bool = False,
    playlist_items: str | None = None,
    max_downloads: int | None = None,
    archive_file: str | None = None,
    single: bool = False,
    reframe: str | None = None,
    reframe_fit: str = "contain",
    write_thumbnail: bool = False,
    embed_thumbnail: bool = False,
    embed_metadata: bool = False,
    embed_subs: bool = False,
    name: str | None = None,
    force: bool = False,
    cookies: str | None = None,
    cookies_from_browser: str | None = None,
    proxy: str | None = None,
    rate_limit: str | None = None,
    retries: int = 3,
    concurrent_fragments: int = 8,
    use_aria2: bool = False,
    fast: bool = False,
) -> dict[str, Any]:
    ytdlp_bin = require_ytdlp()
    url = normalize_url(url_or_id)
    platform = detect_platform(url)
    eff_cookies = validate_cookies_file(cookies)
    eff_height = resolve_max_height(max_height, quality)

    if chapter and (start or end):
        raise ValueError("Use either --chapter OR --start/--end, not both.")

    eff_playlist = bool(playlist or platform == "youtube_playlist" or (platform == "instagram" and not single))
    if fast and not chapter:
        meta = {
            "id": safe_slug(Path(urllib.parse.urlparse(url).path).name or url_or_id, max_len=24),
            "platform": platform,
            "extractor": platform.title(),
            "title": "",
            "uploader": "Unknown",
            "url": url,
            "license": "Unspecified / Standard License",
            "is_open_license": False,
            "chapters": [],
        }
    else:
        meta = summarize_info(fetch_info(ytdlp_bin, url, cookies_from_browser=cookies_from_browser, cookies=eff_cookies, proxy=proxy, retries=retries))

    section, human_range = build_section_arg(start, end)
    chapter_title = None
    if chapter:
        ch_s, ch_e, chapter_title = resolve_chapter_range(meta.get("chapters") or [], chapter)
        section, human_range = build_section_arg(str(ch_s), str(ch_e))

    out_dir = Path(out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    if name:
        stem = safe_slug(name)
    elif chapter_title:
        stem = safe_slug(f"{meta['extractor']}-{meta['id']}-{chapter_title}", max_len=64)
    elif fast and not chapter:
        stem = safe_slug(f"{platform}-{meta['id']}", max_len=64)
    else:
        stem = safe_slug(f"{meta['extractor']}-{meta['id']}-{meta['title']}", max_len=64)

    if section and not name and not chapter_title:
        start_tag = safe_slug((human_range or "").replace(":", "").replace("..", "_to_"), max_len=24)
        stem = f"{stem}-{start_tag}"

    if eff_playlist and not split_chapters:
        template = str(out_dir / f"{stem}_%(autonumber)02d.%(ext)s")
    else:
        template = str(out_dir / f"{stem}.%(ext)s")

    cmd = build_download_command(
        ytdlp_bin,
        url,
        template,
        max_height=eff_height,
        compat=compat,
        audio_only=audio_only,
        audio_format=audio_format,
        no_audio=no_audio,
        section=section,
        split_chapters=split_chapters,
        skip_sponsors=skip_sponsors,
        sponsorblock_remove=sponsorblock_remove,
        playlist=eff_playlist,
        playlist_items=playlist_items,
        max_downloads=max_downloads,
        archive_file=archive_file,
        write_thumbnail=write_thumbnail,
        embed_thumbnail=embed_thumbnail,
        embed_metadata=embed_metadata,
        embed_subs=embed_subs,
        cookies=eff_cookies,
        cookies_from_browser=cookies_from_browser,
        proxy=proxy,
        rate_limit=rate_limit,
        retries=retries,
        concurrent_fragments=concurrent_fragments,
        use_aria2=use_aria2,
        platform=platform,
        force=force,
    )
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    # Note: yt-dlp exits with code 101 when --max-downloads limit is reached; treat as success if files exist
    if proc.returncode not in (0, 101):
        hint = build_error_hint(proc.stderr, platform)
        raise RuntimeError((proc.stderr.strip() or f"yt-dlp download failed for {url}") + hint)

    files = _locate_downloaded_files(proc.stdout, out_dir, stem)

    # Optional social reframing (9:16 / 16:9 / 1:1)
    if reframe and not audio_only:
        reframed_files: list[Path] = []
        aspect_tag = reframe.replace(":", "x")
        for f in files:
            dest = f.with_name(f"{f.stem}_{aspect_tag}.mp4")
            reframed_files.append(reframe_video(f, dest, aspect=reframe, fit=reframe_fit))
            if dest != f and f.exists():
                try:
                    f.unlink()
                except OSError:
                    pass
        files = reframed_files

    primary = files[-1]
    for f in files:
        digest = None
        try:
            if f.is_file():
                digest = file_sha256(f)
        except OSError:
            digest = None
        record_source(out_dir, {
            "file": f.name,
            "id": f"ytdlp:{meta['extractor'].lower()}:{meta['id']}",
            "source": f"yt-dlp ({meta['extractor']})",
            "kind": "audio" if audio_only else "video",
            "title": meta["title"] or "",
            "author": meta["uploader"],
            "page": meta["url"] or url,
            "license": meta["license"],
            "needs_license_review": not meta["is_open_license"],
            "clip_range": human_range,
            "sha256": digest,
        })

    return {
        "path": str(primary),
        "paths": [str(f) for f in files],
        "platform": platform,
        "compat": compat,
        "title": meta["title"],
        "uploader": meta["uploader"],
        "url": meta["url"] or url,
        "license": meta["license"],
        "needs_license_review": not meta["is_open_license"],
        "clip_range": human_range,
        "chapter": chapter_title,
        "reframe": reframe,
        "media": probe_media_summary(primary),
    }


def cmd_search(args: argparse.Namespace) -> int:
    ytdlp_bin = require_ytdlp()
    eff_cookies = validate_cookies_file(args.cookies)
    cmd = build_search_command(
        ytdlp_bin,
        args.query,
        args.n,
        cc_only=args.cc_only,
        sort=args.sort,
        cookies_from_browser=args.cookies_from_browser,
        cookies=eff_cookies,
    )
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
        if not _duration_matches(dur, args.duration):
            continue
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
    raw = fetch_info(ytdlp_bin, args.url, cookies_from_browser=args.cookies_from_browser, cookies=validate_cookies_file(args.cookies))
    summary = summarize_info(raw)
    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        print(f"Title:    {summary['title']}")
        print(f"Platform: {summary['platform']} ({summary['extractor']})")
        print(f"Uploader: {summary['uploader']}")
        print(f"URL:      {summary['url']}")
        print(f"Duration: {summary['duration']}s  Resolution: {summary['width']}x{summary['height']} @ {summary['fps']}fps")
        print(f"License:  {summary['license']} (open={summary['is_open_license']})")
        if summary["chapters"]:
            print(f"Chapters: {len(summary['chapters'])}")
    return 0


def cmd_formats(args: argparse.Namespace) -> int:
    ytdlp_bin = require_ytdlp()
    raw = fetch_info(ytdlp_bin, args.url, cookies_from_browser=args.cookies_from_browser, cookies=validate_cookies_file(args.cookies))
    fmts = summarize_formats(raw)
    payload = {
        "id": raw.get("id"),
        "title": raw.get("title"),
        "platform": detect_platform(args.url),
        "formats": fmts,
    }
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(f"{'ID':<10} {'EXT':<6} {'RES':<12} {'FPS':<6} {'VCODEC':<14} {'ACODEC':<12} {'MB':<8} NOTE")
        for f in fmts:
            mb = f"{f['filesize_mb']:.2f}" if f.get("filesize_mb") is not None else "-"
            fps = str(f["fps"]) if f.get("fps") is not None else "-"
            print(f"{f['format_id']:<10} {str(f['ext']):<6} {str(f['resolution']):<12} {fps:<6} {str(f['vcodec'])[:13]:<14} {str(f['acodec'])[:11]:<12} {mb:<8} {f['note']}")
    return 0


def cmd_get(args: argparse.Namespace) -> int:
    res = _execute_get(
        args.url,
        Path(args.out_dir),
        start=args.start,
        end=args.end,
        chapter=args.chapter,
        max_height=args.max_height,
        quality=args.quality,
        compat=args.compat,
        audio_only=args.audio_only,
        audio_format=args.audio_format,
        no_audio=args.no_audio,
        split_chapters=args.split_chapters,
        skip_sponsors=args.skip_sponsors,
        sponsorblock_remove=args.sponsorblock_remove,
        playlist=args.playlist,
        playlist_items=args.playlist_items,
        max_downloads=args.max_downloads,
        archive_file=args.archive_file,
        single=args.single,
        reframe=args.reframe,
        reframe_fit=args.reframe_fit,
        write_thumbnail=args.write_thumbnail,
        embed_thumbnail=args.embed_thumbnail,
        embed_metadata=args.embed_metadata,
        embed_subs=args.embed_subs,
        name=args.name,
        force=args.force,
        cookies=args.cookies,
        cookies_from_browser=args.cookies_from_browser,
        proxy=args.proxy,
        rate_limit=args.rate_limit,
        retries=args.retries,
        concurrent_fragments=args.concurrent_fragments,
        use_aria2=args.use_aria2,
        fast=args.fast,
    )
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        for p in res["paths"]:
            print(p)
        if res["needs_license_review"]:
            print(
                f"[license-warning] '{res['license']}' — verify rights or fair-use compliance before publishing.",
                file=sys.stderr,
            )
    return 0


def cmd_batch(args: argparse.Namespace) -> int:
    urls = _load_batch_urls(args.sources)
    if not urls:
        raise ValueError("No URLs provided to batch.")
    out_dir = Path(args.out_dir)
    workers = max(1, min(int(getattr(args, "workers", 4)), 8))

    def _run_one(url: str) -> tuple[bool, dict[str, Any]]:
        try:
            if is_direct_media_url(url):
                import assets as assets_mod
                res = assets_mod.fetch_direct_url(url, out_dir, force=args.force)
                res["platform"] = "direct_url"
                return True, res
            res = _execute_get(
                url,
                out_dir,
                start=args.start,
                end=args.end,
                max_height=args.max_height,
                quality=args.quality,
                compat=args.compat,
                audio_only=args.audio_only,
                audio_format=args.audio_format,
                no_audio=args.no_audio,
                skip_sponsors=args.skip_sponsors,
                reframe=args.reframe,
                reframe_fit=args.reframe_fit,
                archive_file=args.archive_file,
                cookies=args.cookies,
                cookies_from_browser=args.cookies_from_browser,
                proxy=args.proxy,
                rate_limit=args.rate_limit,
                retries=args.retries,
                concurrent_fragments=args.concurrent_fragments,
                use_aria2=args.use_aria2,
                fast=args.fast,
                force=args.force,
            )
            return True, res
        except Exception as exc:
            return False, {"url": url, "error": str(exc)}

    succeeded: list[dict[str, Any]] = []
    failed: list[dict[str, str]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(workers, len(urls))) as pool:
        outcomes = list(pool.map(_run_one, urls))
    for ok, payload in outcomes:
        if ok:
            succeeded.append(payload)
        else:
            failed.append(payload)  # type: ignore[arg-type]

    report = {"total": len(urls), "succeeded": succeeded, "failed": failed}
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for item in succeeded:
            print(item["path"])
        for err in failed:
            print(f"[failed] {err['url']}: {err['error']}", file=sys.stderr)
    return 0 if succeeded else 1


def cmd_subs(args: argparse.Namespace) -> int:
    ytdlp_bin = require_ytdlp()
    url = normalize_url(args.url)
    out_dir = Path(args.out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="uva-subs-") as tmp:
        fetched = _fetch_sub_files(
            ytdlp_bin,
            url,
            Path(tmp),
            lang=args.lang,
            fmt=args.format,
            manual_only=args.manual_only,
            cookies=validate_cookies_file(args.cookies),
            cookies_from_browser=args.cookies_from_browser,
        )
        copied: list[str] = []
        for src in fetched:
            dest = out_dir / src.name
            shutil.copy2(src, dest)
            copied.append(str(dest.resolve()))

    if args.json:
        print(json.dumps({"subtitles": copied}, indent=2))
    else:
        for f in copied:
            print(f)
    return 0


def cmd_transcript(args: argparse.Namespace) -> int:
    ytdlp_bin = require_ytdlp()
    url = normalize_url(args.url)
    eff_cookies = validate_cookies_file(args.cookies)

    with tempfile.TemporaryDirectory(prefix="uva-transcript-") as tmp:
        tmp_dir = Path(tmp)
        sub_files = _fetch_sub_files(
            ytdlp_bin, url, tmp_dir, lang=args.lang, fmt="vtt", manual_only=args.manual_only,
            cookies=eff_cookies, cookies_from_browser=args.cookies_from_browser,
        )
        if not sub_files:
            sub_files = _fetch_sub_files(
                ytdlp_bin, url, tmp_dir, lang=args.lang, fmt="srt", manual_only=args.manual_only,
                cookies=eff_cookies, cookies_from_browser=args.cookies_from_browser,
            )
        cues: list[dict[str, Any]] = []
        if sub_files:
            cues = parse_subtitle_cues(sub_files[0].read_text(encoding="utf-8", errors="replace"))

    matched = filter_cues(cues, keyword=args.find, context=args.context)
    limited = matched[: max(1, args.max_lines)]
    if args.json:
        print(json.dumps(limited, indent=2))
    else:
        if not limited:
            print("No matching transcript cues found.")
            return 0
        for c in limited:
            print(f"[{c['timestamp']}] {c['text']}")
    return 0


def _add_common_download_flags(p: argparse.ArgumentParser) -> None:
    p.add_argument("--out-dir", required=True)
    p.add_argument("--start", default=None, help="Clip start timestamp (seconds or HH:MM:SS)")
    p.add_argument("--end", default=None, help="Clip end timestamp (seconds or HH:MM:SS)")
    p.add_argument("--max-height", type=int, default=1080)
    p.add_argument("--quality", default=None, choices=list(QUALITY_MAP), help="Quality alias (2160p, 1080p, 720p, ...)")
    p.add_argument("--compat", default="editor", choices=["editor", "best"], help="'editor' prefers H.264/AAC MP4 (default)")
    p.add_argument("--audio-only", action="store_true")
    p.add_argument("--audio-format", default="mp3", choices=["mp3", "wav", "m4a", "opus"])
    p.add_argument("--no-audio", action="store_true", help="Download video stream only")
    p.add_argument("--skip-sponsors", action="store_true", help="Remove YouTube sponsor segments via SponsorBlock")
    p.add_argument("--reframe", default=None, choices=list(REFRAME_DIMS), help="Reframe video for social (9:16, 16:9, 1:1)")
    p.add_argument("--reframe-fit", default="contain", choices=["contain", "cover"], help="Reframe fit mode (default: contain w/ blur BG)")
    p.add_argument("--archive-file", default=None, help="Track downloaded IDs to skip duplicates")
    p.add_argument("--cookies", default=None, help="Path to Netscape cookies.txt file")
    p.add_argument("--cookies-from-browser", default=None, help="Browser to load cookies from (chrome, firefox, safari)")
    p.add_argument("--proxy", default=None)
    p.add_argument("--rate-limit", default=None, help="Max download rate (e.g. 5M)")
    p.add_argument("--retries", type=int, default=3)
    p.add_argument("--concurrent-fragments", "-N", type=int, default=8, help="Concurrent fragment downloads (default: 8)")
    p.add_argument("--use-aria2", action="store_true", help="Use aria2c external downloader if installed")
    p.add_argument("--fast", action="store_true", help="Skip separate pre-download metadata probe for faster startup")
    p.add_argument("--force", action="store_true", help="Overwrite existing output file")
    p.add_argument("--json", action="store_true")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("search", help="Search YouTube via yt-dlp (supports --cc-only, --sort, --duration)")
    s.add_argument("query")
    s.add_argument("--n", type=int, default=6)
    s.add_argument("--cc-only", action="store_true", help="Filter YouTube search to Creative Commons videos")
    s.add_argument("--sort", default="relevance", choices=["relevance", "date"])
    s.add_argument("--duration", default="any", choices=["any", "short", "medium", "long"])
    s.add_argument("--min-duration", type=float, default=None)
    s.add_argument("--max-duration", type=float, default=None)
    s.add_argument("--cookies", default=None)
    s.add_argument("--cookies-from-browser", default=None)
    s.add_argument("--json", action="store_true")

    i = sub.add_parser("info", help="Inspect video metadata, platform, license, resolution, and chapters")
    i.add_argument("url", help="Video URL or shorthand ytdlp:VIDEO_ID")
    i.add_argument("--cookies", default=None)
    i.add_argument("--cookies-from-browser", default=None)
    i.add_argument("--json", action="store_true")

    fm = sub.add_parser("formats", help="List available resolutions, codecs, FPS, and stream sizes")
    fm.add_argument("url", help="Video URL or shorthand ytdlp:VIDEO_ID")
    fm.add_argument("--cookies", default=None)
    fm.add_argument("--cookies-from-browser", default=None)
    fm.add_argument("--json", action="store_true")

    g = sub.add_parser("get", help="Download YouTube/Instagram/TikTok/web video, audio, chapter, or exact clip range")
    g.add_argument("url", help="Video URL or shorthand ytdlp:VIDEO_ID")
    _add_common_download_flags(g)
    g.add_argument("--chapter", default=None, help="Download a single YouTube chapter (1-based index or title match)")
    g.add_argument("--split-chapters", action="store_true", help="Split video into separate files per chapter")
    g.add_argument("--sponsorblock-remove", default=None, help="Comma-separated SponsorBlock categories to remove")
    g.add_argument("--playlist", action="store_true", help="Download full playlist instead of single item")
    g.add_argument("--playlist-items", default=None, help="Subset of playlist items (e.g. 1-5)")
    g.add_argument("--max-downloads", type=int, default=None)
    g.add_argument("--single", action="store_true", help="Force single item even on Instagram carousels")
    g.add_argument("--write-thumbnail", action="store_true")
    g.add_argument("--embed-thumbnail", action="store_true")
    g.add_argument("--embed-metadata", action="store_true")
    g.add_argument("--embed-subs", action="store_true")
    g.add_argument("--name", default=None, help="Custom output filename stem")

    bt = sub.add_parser("batch", help="Resilient parallel batch download from multiple URLs/IDs or @urls.txt")
    bt.add_argument("sources", nargs="+", help="URLs, ytdlp:IDs, or @urls.txt file")
    bt.add_argument("--workers", type=int, default=4, help="Parallel download workers (1-8, default: 4)")
    _add_common_download_flags(bt)

    sb = sub.add_parser("subs", help="Download subtitles/transcript files to a folder")
    sb.add_argument("url", help="Video URL or shorthand ytdlp:VIDEO_ID")
    sb.add_argument("--out-dir", required=True)
    sb.add_argument("--lang", default="en")
    sb.add_argument("--format", default="srt", choices=["srt", "vtt"])
    sb.add_argument("--manual-only", action="store_true", help="Skip auto-generated captions")
    sb.add_argument("--cookies", default=None)
    sb.add_argument("--cookies-from-browser", default=None)
    sb.add_argument("--json", action="store_true")

    tr = sub.add_parser("transcript", help="Print a clean timestamped transcript (with optional --find filter)")
    tr.add_argument("url", help="Video URL or shorthand ytdlp:VIDEO_ID")
    tr.add_argument("--lang", default="en")
    tr.add_argument("--find", default=None, help="Case-insensitive keyword filter")
    tr.add_argument("--context", type=int, default=1, help="Context cues around each --find match")
    tr.add_argument("--max-lines", type=int, default=200)
    tr.add_argument("--manual-only", action="store_true", help="Skip auto-generated captions")
    tr.add_argument("--cookies", default=None)
    tr.add_argument("--cookies-from-browser", default=None)
    tr.add_argument("--json", action="store_true")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.cmd == "search":
            return cmd_search(args)
        if args.cmd == "info":
            return cmd_info(args)
        if args.cmd == "formats":
            return cmd_formats(args)
        if args.cmd == "get":
            return cmd_get(args)
        if args.cmd == "batch":
            return cmd_batch(args)
        if args.cmd == "subs":
            return cmd_subs(args)
        if args.cmd == "transcript":
            return cmd_transcript(args)
        parser.error("Unknown command")
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

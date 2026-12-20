#!/usr/bin/env python3
"""Shared helpers for Unlimited Video Asset scripts (stdlib only)."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

USER_AGENT = "unlimited-video-asset/3.0"
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
DEFAULT_MAX_RETRIES = 3
_SOURCES_LOCK = threading.Lock()
_HW_ENCODER_CACHE: tuple[str, list[str]] | None = None


def cache_dir() -> Path:
    override = os.environ.get("UVA_CACHE_DIR")
    if override:
        return Path(override).expanduser().resolve()
    xdg = os.environ.get("XDG_CACHE_HOME")
    base = Path(xdg).expanduser() if xdg else Path.home() / ".cache"
    return (base / "unlimited-video-asset").resolve()


def _retry_delay(attempt: int, retry_after: str | None = None) -> float:
    if retry_after:
        try:
            val = float(retry_after.strip())
            if val >= 0:
                return min(val, 5.0)
        except ValueError:
            pass
    return min(0.5 * (2 ** attempt), 5.0)


def http_json(
    url: str,
    headers: dict[str, str] | None = None,
    timeout: int = 30,
    max_retries: int = DEFAULT_MAX_RETRIES,
) -> Any:
    req_headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        req_headers.update(headers)

    last_exc: Exception | None = None
    attempts = max(1, max_retries)
    for attempt in range(attempts):
        req = urllib.request.Request(url, headers=req_headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                return json.loads(raw)
        except urllib.error.HTTPError as exc:
            body = ""
            try:
                body = exc.read().decode("utf-8", errors="replace")[:200]
            except Exception:
                pass
            retry_after = exc.headers.get("Retry-After") if exc.headers else None
            last_exc = RuntimeError(f"HTTP {exc.code} fetching {url}: {body or exc.reason}")
            if exc.code in RETRYABLE_STATUS_CODES and attempt < attempts - 1:
                time.sleep(_retry_delay(attempt, retry_after))
                continue
            raise last_exc from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            reason = getattr(exc, "reason", str(exc))
            last_exc = RuntimeError(f"Network error fetching {url}: {reason}")
            if attempt < attempts - 1:
                time.sleep(_retry_delay(attempt))
                continue
            raise last_exc from exc

    raise last_exc or RuntimeError(f"Failed fetching {url}")


def http_download_checked(
    url: str,
    dest: Path,
    *,
    headers: dict[str, str] | None = None,
    timeout: int = 120,
    max_retries: int = DEFAULT_MAX_RETRIES,
    reject_html: bool = False,
) -> tuple[Path, str]:
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    req_headers = {"User-Agent": USER_AGENT}
    if headers:
        req_headers.update(headers)

    attempts = max(1, max_retries)
    for attempt in range(attempts):
        req = urllib.request.Request(url, headers=req_headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                content_type = (resp.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
                if reject_html and content_type in ("text/html", "application/xhtml+xml"):
                    raise ValueError(
                        "URL returned HTML instead of a direct media file; use yt-dlp / `uva download` for webpages."
                    )
                with part.open("wb") as fh:
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        fh.write(chunk)
            part.replace(dest)
            return dest, content_type
        except ValueError:
            _cleanup_part(part)
            raise
        except urllib.error.HTTPError as exc:
            _cleanup_part(part)
            retry_after = exc.headers.get("Retry-After") if exc.headers else None
            if exc.code in RETRYABLE_STATUS_CODES and attempt < attempts - 1:
                time.sleep(_retry_delay(attempt, retry_after))
                continue
            raise RuntimeError(f"HTTP {exc.code} downloading {url}: {exc.reason}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            _cleanup_part(part)
            if attempt < attempts - 1:
                time.sleep(_retry_delay(attempt))
                continue
            reason = getattr(exc, "reason", str(exc))
            raise RuntimeError(f"Network error downloading {url}: {reason}") from exc
        except Exception:
            _cleanup_part(part)
            raise

    return dest, ""


def http_download(
    url: str,
    dest: Path,
    headers: dict[str, str] | None = None,
    timeout: int = 120,
    max_retries: int = DEFAULT_MAX_RETRIES,
) -> Path:
    path, _ = http_download_checked(url, dest, headers=headers, timeout=timeout, max_retries=max_retries)
    return path


def _cleanup_part(part: Path) -> None:
    if part.exists():
        try:
            part.unlink()
        except OSError:
            pass


def safe_slug(text: str, max_len: int = 48) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "-", (text or "").strip().lower()).strip("-._")
    cleaned = re.sub(r"-{2,}", "-", cleaned)
    return (cleaned[:max_len].rstrip("-._")) or "asset"


def parse_timestamp(value: str | int | float) -> float:
    """Parse seconds or HH:MM:SS(.ms) / MM:SS(.ms) into non-negative float seconds."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if value < 0:
            raise ValueError(f"Timestamp must be non-negative: {value}")
        return float(value)
    text = str(value).strip()
    if not text:
        raise ValueError("Timestamp cannot be empty")
    if ":" not in text:
        sec = float(text)
        if sec < 0:
            raise ValueError(f"Timestamp must be non-negative: {text}")
        return sec
    parts = text.split(":")
    if len(parts) not in (2, 3):
        raise ValueError(f"Invalid timestamp format: {text}")
    try:
        nums = [float(p) for p in parts]
    except ValueError as exc:
        raise ValueError(f"Invalid timestamp format: {text}") from exc
    if any(n < 0 for n in nums):
        raise ValueError(f"Timestamp parts must be non-negative: {text}")
    if len(parts) == 2:
        minutes, seconds = nums
        return minutes * 60.0 + seconds
    hours, minutes, seconds = nums
    return hours * 3600.0 + minutes * 60.0 + seconds


def format_timestamp(seconds: float) -> str:
    """Format seconds into HH:MM:SS or HH:MM:SS.mmm for yt-dlp / display."""
    if seconds < 0:
        raise ValueError("seconds must be non-negative")
    whole = int(seconds)
    ms = round((seconds - whole) * 1000)
    if ms == 1000:
        whole += 1
        ms = 0
    hours, rem = divmod(whole, 3600)
    minutes, secs = divmod(rem, 60)
    if ms:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}.{ms:03d}"
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def format_short_timestamp(seconds: float) -> str:
    """Format seconds as MM:SS (or HH:MM:SS when >= 1 hour)."""
    if seconds < 0:
        seconds = 0.0
    whole = int(seconds)
    hours, rem = divmod(whole, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def extract_duration(probe_data: dict[str, Any]) -> float | None:
    """Safely extract duration from ffprobe output (handles WebM/MKV missing format.duration)."""
    candidates: list[Any] = []
    fmt = probe_data.get("format") or {}
    if fmt.get("duration") is not None:
        candidates.append(fmt.get("duration"))
    streams = probe_data.get("streams") or []
    for s in streams:
        if s.get("codec_type") == "video" and s.get("duration") is not None:
            candidates.append(s.get("duration"))
    for s in streams:
        if s.get("duration") is not None:
            candidates.append(s.get("duration"))
    for s in streams:
        tags = s.get("tags") or {}
        for key in ("DURATION", "duration"):
            if tags.get(key):
                candidates.append(tags[key])
    fmt_tags = fmt.get("tags") or {}
    for key in ("DURATION", "duration"):
        if fmt_tags.get(key):
            candidates.append(fmt_tags[key])

    for cand in candidates:
        text = str(cand).strip()
        if not text or text.upper() == "N/A":
            continue
        try:
            val = float(text)
            if val > 0:
                return val
        except ValueError:
            try:
                val = parse_timestamp(text)
                if val > 0:
                    return val
            except ValueError:
                continue
    return None


def display_dimensions(vstream: dict[str, Any]) -> tuple[int, int, int]:
    """Return (display_width, display_height, rotation_deg) honoring mobile rotation metadata."""
    width = int(vstream["width"])
    height = int(vstream["height"])
    rotation = 0

    for sd in vstream.get("side_data_list") or []:
        if isinstance(sd, dict) and sd.get("rotation") is not None:
            try:
                rotation = int(round(float(sd["rotation"])))
                break
            except (TypeError, ValueError):
                pass

    if rotation == 0:
        tags = vstream.get("tags") or {}
        raw_rot = tags.get("rotate")
        if raw_rot is not None:
            try:
                rotation = int(round(float(raw_rot)))
            except (TypeError, ValueError):
                rotation = 0

    normalized = rotation % 360
    if normalized in (90, 270):
        return height, width, rotation
    return width, height, rotation


def escape_drawtext(text: str) -> str:
    """Escape text safely for FFmpeg drawtext filter (expansion=none) inside single quotes."""
    s = str(text)
    s = s.replace("\\", "\\\\\\\\")
    s = s.replace(":", "\\:")
    s = s.replace("'", "\\'\\\\\\'\\'")
    s = s.replace(",", "\\,")
    s = s.replace(";", "\\;")
    s = s.replace("[", "\\[")
    s = s.replace("]", "\\]")
    return s


def orientation_of(width: int | None, height: int | None) -> str | None:
    if not width or not height:
        return None
    ratio = width / height
    if ratio > 1.05:
        return "landscape"
    if ratio < 0.95:
        return "portrait"
    return "square"


def record_source(out_dir: Path, entry: dict[str, Any]) -> None:
    """Thread-safely append deduplicated provenance to SOURCES.md and SOURCES.json."""
    out_dir = Path(out_dir).resolve()
    with _SOURCES_LOCK:
        out_dir.mkdir(parents=True, exist_ok=True)
        json_path = out_dir / "SOURCES.json"
        md_path = out_dir / "SOURCES.md"

        existing: list[dict[str, Any]] = []
        if json_path.exists():
            try:
                loaded = json.loads(json_path.read_text(encoding="utf-8"))
                if isinstance(loaded, list):
                    existing = loaded
            except (OSError, json.JSONDecodeError):
                existing = []

        record = {
            "file": entry.get("file", ""),
            "id": entry.get("id", ""),
            "source": entry.get("source", "unknown"),
            "title": entry.get("title", ""),
            "author": entry.get("author") or "Unknown",
            "page": entry.get("page", ""),
            "license": entry.get("license") or "Unspecified — verify usage rights",
            "needs_license_review": bool(entry.get("needs_license_review", False)),
            "clip_range": entry.get("clip_range"),
            "downloaded_at": entry.get("downloaded_at") or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }

        key = (record["file"], record["id"])
        replaced = False
        for idx, item in enumerate(existing):
            if (item.get("file"), item.get("id")) == key:
                existing[idx] = record
                replaced = True
                break
        if not replaced:
            existing.append(record)

        json_path.write_text(json.dumps(existing, indent=2) + "\n", encoding="utf-8")

        lines = [
            "# Asset Sources & Attribution",
            "",
            "Automatically tracked by Unlimited Video Asset. Review licenses before publishing.",
            "",
        ]
        for item in existing:
            flag = " **[REVIEW LICENSE]**" if item.get("needs_license_review") else ""
            clip = f" [clip {item['clip_range']}]" if item.get("clip_range") else ""
            title = f" \"{item['title']}\"" if item.get("title") else ""
            page = f", {item['page']}" if item.get("page") else ""
            lines.append(
                f"- `{item['file']}`{clip}:{title} by {item['author']} via {item['source']}{page} "
                f"({item['license']}){flag}"
            )
        md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def format_credits(sources_dir: Path, fmt: str = "youtube") -> str:
    """Compile SOURCES.json into copy-pasteable youtube, markdown, or json credits."""
    sources_dir = Path(sources_dir).expanduser().resolve()
    json_path = sources_dir / "SOURCES.json"
    if not json_path.is_file():
        raise FileNotFoundError(f"SOURCES.json not found in {sources_dir}")
    data = json.loads(json_path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"Invalid SOURCES.json format in {json_path}")

    open_items = [item for item in data if not item.get("needs_license_review")]
    review_items = [item for item in data if item.get("needs_license_review")]

    if fmt == "json":
        return json.dumps(
            {
                "count": len(data),
                "open_license": open_items,
                "needs_review": review_items,
            },
            indent=2,
        )

    if fmt == "markdown":
        lines = ["## Footage & Asset Credits", ""]
        for item in open_items:
            title = f"\"*{item['title']}*\" — " if item.get("title") else ""
            clip = f" (`{item['clip_range']}`)" if item.get("clip_range") else ""
            url = f" ([link]({item['page']}))" if item.get("page") else ""
            lines.append(
                f"- {title}{item.get('author') or 'Unknown'} via {item.get('source', 'unknown')}{clip}{url} — {item.get('license', '')}"
            )
        if review_items:
            lines.extend(["", "### Review License Before Publishing", ""])
            for item in review_items:
                title = f"\"*{item['title']}*\" — " if item.get("title") else ""
                clip = f" (`{item['clip_range']}`)" if item.get("clip_range") else ""
                url = f" ([link]({item['page']}))" if item.get("page") else ""
                lines.append(
                    f"- **[REVIEW LICENSE]** {title}{item.get('author') or 'Unknown'} via {item.get('source', 'unknown')}{clip}{url} — {item.get('license', '')}"
                )
        return "\n".join(lines)

    if fmt == "youtube":
        lines = ["Footage & Asset Credits:"]
        for item in open_items:
            title = f"\"{item['title']}\" by " if item.get("title") else "Clip by "
            clip = f" [{item['clip_range']}]" if item.get("clip_range") else ""
            page = f" - {item['page']}" if item.get("page") else ""
            lines.append(
                f"- {title}{item.get('author') or 'Unknown'} via {item.get('source', 'unknown')}{clip} ({item.get('license', '')}){page}"
            )
        if review_items:
            lines.append("")
            lines.append("Items requiring license review before publishing:")
            for item in review_items:
                title = f"\"{item['title']}\" by " if item.get("title") else "Clip by "
                clip = f" [{item['clip_range']}]" if item.get("clip_range") else ""
                page = f" - {item['page']}" if item.get("page") else ""
                lines.append(
                    f"- [REVIEW LICENSE] {title}{item.get('author') or 'Unknown'} via {item.get('source', 'unknown')}{clip} ({item.get('license', '')}){page}"
                )
        return "\n".join(lines)

    raise ValueError(f"Unsupported credits format '{fmt}'. Valid: youtube, markdown, json")


def probe_media_summary(path: Path) -> dict[str, Any]:
    """Return compact ffprobe metadata for a downloaded asset, falling back cleanly."""
    path = Path(path)
    summary: dict[str, Any] = {}
    if path.is_file():
        summary["filesize_bytes"] = path.stat().st_size
    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin or not path.is_file():
        return summary
    try:
        raw = subprocess.check_output(
            [
                ffprobe_bin,
                "-v",
                "error",
                "-show_entries",
                "format=duration:stream=codec_type,codec_name,width,height,duration:stream_tags=rotate,DURATION:stream_side_data=rotation",
                "-of",
                "json",
                str(path),
            ],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=15,
        )
        data = json.loads(raw)
        streams = data.get("streams") or []
        vstream = next((s for s in streams if s.get("codec_type") == "video"), None)
        astream = next((s for s in streams if s.get("codec_type") == "audio"), None)
        dur = extract_duration(data)
        summary["has_video"] = vstream is not None
        summary["has_audio"] = astream is not None
        if vstream:
            w, h, _ = display_dimensions(vstream)
            summary["width"] = w
            summary["height"] = h
            summary["orientation"] = orientation_of(w, h)
            summary["video_codec"] = vstream.get("codec_name")
        if astream:
            summary["audio_codec"] = astream.get("codec_name")
        if dur is not None:
            summary["duration"] = round(dur, 3)
    except Exception:
        pass
    return summary


def seconds_to_smpte(seconds: float, fps: float = 30.0) -> str:
    """Format seconds as non-drop-frame SMPTE timecode HH:MM:SS:FF."""
    rate = max(1, int(round(fps or 30.0)))
    total_frames = max(0, int(round(max(0.0, seconds) * rate)))
    ff = total_frames % rate
    total_secs = total_frames // rate
    ss = total_secs % 60
    total_mins = total_secs // 60
    mm = total_mins % 60
    hh = total_mins // 60
    return f"{hh:02d}:{mm:02d}:{ss:02d}:{ff:02d}"


def detect_hw_h264_encoder() -> tuple[str, list[str]]:
    """Probe and test-encode a working hardware H.264 encoder, falling back cleanly to libx264."""
    global _HW_ENCODER_CACHE
    if _HW_ENCODER_CACHE is not None:
        return _HW_ENCODER_CACHE

    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        _HW_ENCODER_CACHE = ("libx264", [])
        return _HW_ENCODER_CACHE

    try:
        listing = subprocess.check_output(
            [ffmpeg_bin, "-hide_banner", "-encoders"],
            stderr=subprocess.STDOUT,
            text=True,
            timeout=10,
        )
    except Exception:
        _HW_ENCODER_CACHE = ("libx264", [])
        return _HW_ENCODER_CACHE

    candidates = [
        ("h264_videotoolbox", ["-b:v", "6M"]),
        ("h264_nvenc", ["-preset", "p4", "-cq", "20"]),
        ("h264_qsv", ["-global_quality", "20"]),
        ("h264_vaapi", ["-qp", "20"]),
    ]
    for enc, extra in candidates:
        if f" {enc} " not in listing:
            continue
        # Run a tiny real 0.1s null encode so missing GPUs/drivers never break assembly
        try:
            proc = subprocess.run(
                [
                    ffmpeg_bin, "-nostdin", "-v", "error",
                    "-f", "lavfi", "-i", "color=black:size=128x128:rate=15",
                    "-t", "0.1", "-c:v", enc, "-pix_fmt", "yuv420p",
                    "-f", "null", "-",
                ],
                capture_output=True,
                timeout=8,
                check=False,
            )
            if proc.returncode == 0:
                _HW_ENCODER_CACHE = (enc, extra)
                return _HW_ENCODER_CACHE
        except Exception:
            continue

    _HW_ENCODER_CACHE = ("libx264", [])
    return _HW_ENCODER_CACHE

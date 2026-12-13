#!/usr/bin/env python3
"""Shared helpers for Unlimited Video Asset scripts (stdlib only)."""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

USER_AGENT = "unlimited-video-asset/1.0 (+https://github.com/thatsokdude/unlimited-video-asset)"


def cache_dir() -> Path:
    override = os.environ.get("UVA_CACHE_DIR")
    if override:
        return Path(override).expanduser().resolve()
    xdg = os.environ.get("XDG_CACHE_HOME")
    base = Path(xdg).expanduser() if xdg else Path.home() / ".cache"
    return (base / "unlimited-video-asset").resolve()


def http_json(url: str, headers: dict[str, str] | None = None, timeout: int = 30) -> Any:
    req_headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        req_headers.update(headers)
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
        raise RuntimeError(f"HTTP {exc.code} fetching {url}: {body or exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network error fetching {url}: {exc.reason}") from exc


def http_download(url: str, dest: Path, headers: dict[str, str] | None = None, timeout: int = 120) -> Path:
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    req_headers = {"User-Agent": USER_AGENT}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp, part.open("wb") as fh:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                fh.write(chunk)
        part.replace(dest)
        return dest
    except Exception:
        if part.exists():
            try:
                part.unlink()
            except OSError:
                pass
        raise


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
    """Append deduplicated provenance to SOURCES.md and SOURCES.json."""
    out_dir = Path(out_dir).resolve()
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

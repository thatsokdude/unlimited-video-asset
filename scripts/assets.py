#!/usr/bin/env python3
"""Triple A Studio — Unified 15-source free asset search, preview, direct URL & batch downloader.

Works with ZERO API keys across 10 open-access libraries:
  - Wikimedia Commons (video, photo, audio, music)
  - NASA Image & Video Library (video, photo, audio)
  - Internet Archive (video, photo, audio, music — CC / Public Domain)
  - PeerTube / SepiaSearch (video — federated CC/PD MP4s)
  - Art Institute of Chicago (photo — CC0 Public Domain via IIIF)
  - Cleveland Museum of Art (photo — CC0 Public Domain)
  - iNaturalist (photo, audio — CC0/CC-BY nature imagery & field recordings)
  - Poly Haven (photo — CC0 2K/4K HDRI backdrops & PBR diffuse textures)
  - ccMixter (music, audio — Creative Commons music & stems)
  - Iconify (icon — 200,000+ open-source SVG icons)

Automatically unlocks 5 more libraries when optional free API keys are set:
  - Pexels (PEXELS_API_KEY — video, photo)
  - Pixabay (PIXABAY_API_KEY — video, photo)
  - Unsplash (UNSPLASH_ACCESS_KEY — photo)
  - Freesound (FREESOUND_API_KEY — audio SFX / foley / music)
  - Giphy (GIPHY_API_KEY — MP4 reaction clips / loops)

Examples:
  assets.py sources
  assets.py search "ocean waves" --type video --orientation landscape --n 6 --pretty
  assets.py search "ambient" --type music --commercial-only --pretty
  assets.py search "camera" --type icon --n 5 --pretty
  assets.py fetch-url "https://example.com/clip.mp4" --out-dir broll/ --json
  assets.py batch-get nasa:NHQ_001 wikimedia:42 --out-dir broll/ --json
"""
from __future__ import annotations

import argparse
import concurrent.futures
import html
import json
import os
import re
import sys
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from _common import (
    cache_dir,
    file_sha256,
    http_download,
    http_download_checked,
    http_json,
    is_commercial_safe_license,
    orientation_of,
    parse_timestamp,
    probe_media_summary,
    record_source,
    safe_slug,
)

STOCK_ENV_VARS = {
    "pexels": "PEXELS_API_KEY",
    "pixabay": "PIXABAY_API_KEY",
    "unsplash": "UNSPLASH_ACCESS_KEY",
    "freesound": "FREESOUND_API_KEY",
    "giphy": "GIPHY_API_KEY",
}

KEYLESS_SOURCES = (
    "wikimedia",
    "nasa",
    "archive",
    "peertube",
    "artic",
    "cleveland",
    "inaturalist",
    "polyhaven",
    "ccmixter",
    "iconify",
)
VALID_KINDS = ("video", "photo", "audio", "music", "icon")
CACHE_TTL_SECONDS = 86400  # 24 hours
CACHE_MAX_ITEMS = 1000
_SOURCES_LOCK = threading.Lock()
_POLYHAVEN_LOCK = threading.Lock()
_POLYHAVEN_CACHE: dict[str, dict[str, Any]] = {}

CONTENT_TYPE_EXTS = {
    "video/mp4": ".mp4",
    "video/webm": ".webm",
    "video/quicktime": ".mov",
    "video/ogg": ".ogv",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
    "image/svg+xml": ".svg",
    "audio/mpeg": ".mp3",
    "audio/mp3": ".mp3",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "audio/flac": ".flac",
    "audio/x-flac": ".flac",
    "audio/ogg": ".ogg",
    "audio/mp4": ".m4a",
}

MEDIA_EXTS = (".mp4", ".webm", ".mov", ".ogv", ".mkv", ".jpg", ".jpeg", ".png", ".webp", ".gif", ".svg", ".mp3", ".wav", ".flac", ".ogg", ".m4a")


def _strip_html(text: str | None) -> str:
    if not text:
        return ""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", str(text)))).strip()


def _is_open_license(text: str | None) -> bool:
    if not text:
        return False
    low = text.lower()
    return any(tok in low for tok in ("cc0", "cc by", "cc-by", "creative commons", "public domain", "unlicense", "pexels", "pixabay", "unsplash", "mit", "apache"))


def _best_video(files: list[dict[str, Any]], key_w: str, key_link: str) -> tuple[str | None, int | None, int | None]:
    valid = [f for f in files if f.get(key_w) and f.get(key_link)]
    if not valid:
        return None, None, None
    hd = [f for f in valid if 720 <= int(f[key_w]) <= 3840]
    chosen = max(hd or valid, key=lambda f: int(f[key_w]))
    return chosen[key_link], int(chosen[key_w]), chosen.get("height")


def search_pixabay(query: str, kind: str, n: int, orientation: str = "any") -> list[dict[str, Any]]:
    key = os.environ.get("PIXABAY_API_KEY")
    if not key or kind not in ("video", "photo"):
        return []
    base = "https://pixabay.com/api/videos/" if kind == "video" else "https://pixabay.com/api/"
    params: dict[str, Any] = {
        "key": key,
        "q": query[:100],
        "per_page": max(3, min(n, 30)),
        "safesearch": "true",
    }
    if orientation == "landscape":
        params["orientation"] = "horizontal"
    elif orientation == "portrait":
        params["orientation"] = "vertical"
    data = http_json(f"{base}?{urllib.parse.urlencode(params)}")
    out: list[dict[str, Any]] = []
    for hit in data.get("hits", [])[:n]:
        if kind == "video":
            videos = [v for v in hit.get("videos", {}).values() if isinstance(v, dict) and v.get("url")]
            if not videos:
                continue
            hd = [v for v in videos if v.get("width", 0) <= 3840]
            chosen = max(hd or videos, key=lambda f: f.get("width", 0))
            w, h = chosen.get("width"), chosen.get("height")
            out.append({
                "id": f"pixabay:{hit['id']}",
                "source": "Pixabay",
                "kind": "video",
                "title": hit.get("tags", ""),
                "url": chosen["url"],
                "preview": hit.get("videos", {}).get("tiny", {}).get("thumbnail") or chosen.get("thumbnail"),
                "width": w,
                "height": h,
                "orientation": orientation_of(w, h),
                "duration": hit.get("duration"),
                "page": hit.get("pageURL", ""),
                "author": hit.get("user") or "Pixabay contributor",
                "license": "Pixabay Content License: free commercial use, no attribution required",
                "needs_license_review": False,
            })
        else:
            w, h = hit.get("imageWidth"), hit.get("imageHeight")
            out.append({
                "id": f"pixabay:{hit['id']}",
                "source": "Pixabay",
                "kind": "photo",
                "title": hit.get("tags", ""),
                "url": hit.get("largeImageURL"),
                "preview": hit.get("previewURL"),
                "width": w,
                "height": h,
                "orientation": orientation_of(w, h),
                "duration": None,
                "page": hit.get("pageURL", ""),
                "author": hit.get("user") or "Pixabay contributor",
                "license": "Pixabay Content License: free commercial use, no attribution required",
                "needs_license_review": False,
            })
    return out


def search_pexels(query: str, kind: str, n: int, orientation: str = "any") -> list[dict[str, Any]]:
    key = os.environ.get("PEXELS_API_KEY")
    if not key or kind not in ("video", "photo"):
        return []
    headers = {"Authorization": key}
    params: dict[str, Any] = {"query": query, "per_page": max(1, min(n, 30))}
    if orientation in ("landscape", "portrait", "square"):
        params["orientation"] = orientation
    if kind == "video":
        data = http_json(f"https://api.pexels.com/videos/search?{urllib.parse.urlencode(params)}", headers)
        out = []
        for item in data.get("videos", [])[:n]:
            link, w, h = _best_video(item.get("video_files", []), "width", "link")
            if not link:
                continue
            w = w or item.get("width")
            h = h or item.get("height")
            out.append({
                "id": f"pexels:{item['id']}",
                "source": "Pexels",
                "kind": "video",
                "title": item.get("url", "").rstrip("/").split("/")[-1].replace("-", " "),
                "url": link,
                "preview": item.get("image"),
                "width": w,
                "height": h,
                "orientation": orientation_of(w, h),
                "duration": item.get("duration"),
                "page": item.get("url", ""),
                "author": item.get("user", {}).get("name") or "Pexels contributor",
                "license": "Pexels License: free commercial use; credit Pexels and the creator where shown",
                "needs_license_review": False,
            })
        return out
    data = http_json(f"https://api.pexels.com/v1/search?{urllib.parse.urlencode(params)}", headers)
    out = []
    for item in data.get("photos", [])[:n]:
        w, h = item.get("width"), item.get("height")
        out.append({
            "id": f"pexels:{item['id']}",
            "source": "Pexels",
            "kind": "photo",
            "title": item.get("alt") or "",
            "url": item.get("src", {}).get("original"),
            "preview": item.get("src", {}).get("medium"),
            "width": w,
            "height": h,
            "orientation": orientation_of(w, h),
            "duration": None,
            "page": item.get("url", ""),
            "author": item.get("photographer") or "Pexels contributor",
            "license": "Pexels License: free commercial use; credit Pexels and the creator where shown",
            "needs_license_review": False,
        })
    return out


def search_unsplash(query: str, kind: str, n: int, orientation: str = "any") -> list[dict[str, Any]]:
    key = os.environ.get("UNSPLASH_ACCESS_KEY")
    if not key or kind != "photo":
        return []
    params: dict[str, Any] = {"query": query, "per_page": max(1, min(n, 30))}
    if orientation == "square":
        params["orientation"] = "squarish"
    elif orientation in ("landscape", "portrait"):
        params["orientation"] = orientation
    data = http_json(
        f"https://api.unsplash.com/search/photos?{urllib.parse.urlencode(params)}",
        {"Authorization": f"Client-ID {key}"},
    )
    out = []
    for item in data.get("results", [])[:n]:
        w, h = item.get("width"), item.get("height")
        out.append({
            "id": f"unsplash:{item['id']}",
            "source": "Unsplash",
            "kind": "photo",
            "title": item.get("alt_description") or item.get("description") or "",
            "url": item.get("urls", {}).get("full"),
            "preview": item.get("urls", {}).get("small"),
            "width": w,
            "height": h,
            "orientation": orientation_of(w, h),
            "duration": None,
            "page": item.get("links", {}).get("html", ""),
            "author": item.get("user", {}).get("name") or "Unsplash photographer",
            "download_location": item.get("links", {}).get("download_location"),
            "license": "Unsplash License: free commercial use; credit the photographer on Unsplash",
            "needs_license_review": False,
        })
    return out


def search_freesound(query: str, kind: str, n: int, orientation: str = "any") -> list[dict[str, Any]]:
    """Optional-key SFX, foley, music, and ambient audio search via Freesound API v2."""
    key = os.environ.get("FREESOUND_API_KEY")
    if not key or kind not in ("audio", "music"):
        return []
    params = {
        "query": query,
        "fields": "id,name,username,duration,license,url,previews",
        "page_size": str(max(1, min(n, 30))),
    }
    data = http_json(
        f"https://freesound.org/apiv2/search/text/?{urllib.parse.urlencode(params)}",
        {"Authorization": f"Token {key}"},
    )
    out: list[dict[str, Any]] = []
    for item in data.get("results", [])[:n]:
        previews = item.get("previews") or {}
        mp3_url = previews.get("preview-hq-mp3") or previews.get("preview-lq-mp3")
        if not mp3_url:
            continue
        lic = item.get("license") or "Freesound Creative Commons"
        out.append({
            "id": f"freesound:{item['id']}",
            "source": "Freesound",
            "kind": kind,
            "title": item.get("name") or f"freesound-{item['id']}",
            "url": mp3_url,
            "preview": mp3_url,
            "width": None,
            "height": None,
            "orientation": None,
            "duration": round(float(item["duration"]), 2) if item.get("duration") else None,
            "page": item.get("url") or f"https://freesound.org/s/{item['id']}/",
            "author": item.get("username") or "Freesound contributor",
            "license": str(lic),
            "needs_license_review": not _is_open_license(str(lic)),
        })
    return out


def search_giphy(query: str, kind: str, n: int, orientation: str = "any") -> list[dict[str, Any]]:
    """Optional-key MP4 reaction clips & loops via Giphy API."""
    key = os.environ.get("GIPHY_API_KEY")
    if not key or kind != "video":
        return []
    params = {
        "api_key": key,
        "q": query,
        "limit": str(max(1, min(n, 25))),
        "rating": "g",
    }
    data = http_json(f"https://api.giphy.com/v1/gifs/search?{urllib.parse.urlencode(params)}")
    out: list[dict[str, Any]] = []
    for item in data.get("data", []):
        images = item.get("images") or {}
        orig_mp4 = images.get("original_mp4") or {}
        orig = images.get("original") or {}
        mp4_url = orig_mp4.get("mp4") or orig.get("mp4")
        if not mp4_url:
            continue
        raw_w = orig_mp4.get("width") or orig.get("width")
        raw_h = orig_mp4.get("height") or orig.get("height")
        w = int(raw_w) if str(raw_w).isdigit() else None
        h = int(raw_h) if str(raw_h).isdigit() else None
        orient = orientation_of(w, h)
        if orientation != "any" and orient and orient != orientation:
            continue
        preview = (images.get("fixed_width_small_still") or {}).get("url") or (images.get("original_still") or {}).get("url")
        out.append({
            "id": f"giphy:{item['id']}",
            "source": "Giphy",
            "kind": "video",
            "title": item.get("title") or item["id"],
            "url": mp4_url,
            "preview": preview,
            "width": w,
            "height": h,
            "orientation": orient,
            "duration": None,
            "page": item.get("url") or "",
            "author": item.get("username") or "Giphy contributor",
            "license": "Giphy Terms — verify commercial rights",
            "needs_license_review": True,
        })
        if len(out) >= n:
            break
    return out


def search_wikimedia(query: str, kind: str, n: int, orientation: str = "any") -> list[dict[str, Any]]:
    """Zero-key Creative Commons / Public Domain search on Wikimedia Commons."""
    if kind not in ("video", "photo", "audio", "music"):
        return []
    filetype_clause = {
        "video": "filetype:video",
        "photo": "filetype:bitmap",
        "audio": "filetype:audio",
        "music": "filetype:audio",
    }[kind]
    search_q = f"{query} music" if kind == "music" and "music" not in query.lower() else query
    limit = min(50, max(n * 3, 15))
    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrnamespace": "6",
        "gsrsearch": f"{search_q} {filetype_clause}",
        "gsrlimit": str(limit),
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": "640",
    }
    data = http_json(f"https://commons.wikimedia.org/w/api.php?{urllib.parse.urlencode(params)}")
    pages = (data.get("query") or {}).get("pages") or {}
    out: list[dict[str, Any]] = []
    for page_id, page in pages.items():
        infos = page.get("imageinfo") or []
        if not infos:
            continue
        info = infos[0]
        mime = (info.get("mime") or "").lower()
        url = info.get("url")
        if not url:
            continue
        if kind == "video" and not (mime.startswith("video/") or url.lower().endswith((".webm", ".mp4", ".ogv"))):
            continue
        if kind == "photo" and mime not in ("image/jpeg", "image/png", "image/webp"):
            continue
        if kind in ("audio", "music") and not mime.startswith("audio/"):
            continue

        w, h = info.get("width"), info.get("height")
        orient = orientation_of(w, h)
        if orientation != "any" and orient and orient != orientation:
            continue

        ext = info.get("extmetadata") or {}
        lic_short = _strip_html((ext.get("LicenseShortName") or {}).get("value")) or "Wikimedia Commons (verify license)"
        artist = _strip_html((ext.get("Artist") or {}).get("value")) or "Wikimedia Commons contributor"
        if len(artist) > 80:
            artist = artist[:77] + "..."
        duration = info.get("duration")
        title = (page.get("title") or "").replace("File:", "")
        low_lic = lic_short.lower()
        open_ok = any(tok in low_lic for tok in ("cc", "public domain", "pd", "gfdl", "mit", "bsd", "free"))
        out.append({
            "id": f"wikimedia:{page_id}",
            "source": "Wikimedia Commons",
            "kind": kind,
            "title": title,
            "url": url,
            "preview": info.get("thumburl") or url,
            "width": w,
            "height": h,
            "orientation": orient,
            "duration": round(float(duration), 2) if duration else None,
            "page": info.get("descriptionurl") or f"https://commons.wikimedia.org/?curid={page_id}",
            "author": artist,
            "license": lic_short,
            "needs_license_review": not open_ok,
        })
        if len(out) >= n:
            break
    return out


def search_nasa(query: str, kind: str, n: int, orientation: str = "any") -> list[dict[str, Any]]:
    """Zero-key Public Domain search on the NASA Image and Video Library (parallel collection fetch)."""
    if kind not in ("video", "photo", "audio"):
        return []
    media_type = {"video": "video", "photo": "image", "audio": "audio"}[kind]
    page_size = min(30, max(n * 2, 10))
    params = {"q": query, "media_type": media_type, "page_size": str(page_size)}
    data = http_json(f"https://images-api.nasa.gov/search?{urllib.parse.urlencode(params)}")
    items = (data.get("collection") or {}).get("items") or []

    def _fetch_one(item: dict[str, Any]) -> dict[str, Any] | None:
        meta_list = item.get("data") or []
        if not meta_list:
            return None
        meta = meta_list[0]
        nasa_id = meta.get("nasa_id")
        collection_href = item.get("href")
        if not nasa_id or not collection_href:
            return None
        try:
            assets_list = http_json(collection_href, timeout=15)
            asset_url = _pick_nasa_asset(assets_list, kind) if isinstance(assets_list, list) else None
        except Exception:
            return None
        if not asset_url:
            return None
        preview = None
        for link in item.get("links") or []:
            if link.get("rel") == "preview":
                preview = link.get("href")
                break
        center = meta.get("center") or "NASA"
        creator = meta.get("photographer") or meta.get("secondary_creator") or f"NASA ({center})"
        return {
            "id": f"nasa:{nasa_id}",
            "source": "NASA",
            "kind": kind,
            "title": meta.get("title") or nasa_id,
            "url": asset_url,
            "preview": preview,
            "width": None,
            "height": None,
            "orientation": None,
            "duration": None,
            "page": f"https://images.nasa.gov/details/{urllib.parse.quote(str(nasa_id))}",
            "author": creator,
            "license": "NASA Public Domain (credit NASA)",
            "needs_license_review": False,
        }

    candidates = items[: max(n * 2, 10)]
    if not candidates:
        return []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(6, len(candidates))) as pool:
        resolved = list(pool.map(_fetch_one, candidates))
    return [r for r in resolved if r is not None][:n]


def _pick_nasa_asset(urls: list[str], kind: str) -> str | None:
    if kind == "video":
        mp4s = [u for u in urls if isinstance(u, str) and u.lower().endswith(".mp4")]
        preferred = [u for u in mp4s if any(tag in u.lower() for tag in ("~medium", "~orig", "~large"))]
        return (preferred or mp4s or [None])[0]
    if kind == "photo":
        imgs = [u for u in urls if isinstance(u, str) and u.lower().endswith((".jpg", ".jpeg", ".png"))]
        preferred = [u for u in imgs if any(tag in u.lower() for tag in ("~large", "~medium", "~orig"))]
        return (preferred or imgs or [None])[0]
    auds = [u for u in urls if isinstance(u, str) and u.lower().endswith((".mp3", ".wav", ".m4a"))]
    return auds[0] if auds else None


def search_archive(query: str, kind: str, n: int, orientation: str = "any") -> list[dict[str, Any]]:
    """Zero-key Public Domain & Creative Commons search on Internet Archive (parallel metadata fetch)."""
    if kind not in ("video", "photo", "audio", "music"):
        return []
    mediatype = {"video": "movies", "photo": "image", "audio": "audio", "music": "audio"}[kind]
    extra = " AND music" if kind == "music" and "music" not in query.lower() else ""
    q_expr = f'({query}) AND mediatype:{mediatype}{extra} AND (licenseurl:*creativecommons* OR licenseurl:*publicdomain*)'
    params = {
        "q": q_expr,
        "fl[]": ["identifier", "title", "creator", "licenseurl", "runtime"],
        "rows": str(max(1, min(n * 3, 24))),
        "page": "1",
        "output": "json",
    }
    url = f"https://archive.org/advancedsearch.php?{urllib.parse.urlencode(params, doseq=True)}"
    data = http_json(url)
    docs = (data.get("response") or {}).get("docs") or []

    def _fetch_doc(doc: dict[str, Any]) -> dict[str, Any] | None:
        ident = doc.get("identifier")
        if not ident:
            return None
        try:
            meta = http_json(f"https://archive.org/metadata/{urllib.parse.quote(str(ident))}", timeout=15)
        except Exception:
            return None
        files = meta.get("files") or []
        chosen = _pick_archive_file(files, kind)
        if not chosen:
            return None
        w = int(chosen["width"]) if str(chosen.get("width", "")).isdigit() else None
        h = int(chosen["height"]) if str(chosen.get("height", "")).isdigit() else None
        orient = orientation_of(w, h)
        if orientation != "any" and orient and orient != orientation:
            return None
        fname = chosen["name"]
        file_url = f"https://archive.org/download/{urllib.parse.quote(str(ident))}/{urllib.parse.quote(fname)}"
        dur = None
        if chosen.get("length"):
            try:
                dur = round(float(chosen["length"]), 2)
            except ValueError:
                pass
        creator = doc.get("creator")
        if isinstance(creator, list):
            creator = ", ".join(str(c) for c in creator)
        lic = doc.get("licenseurl") or "Internet Archive Open License"
        return {
            "id": f"archive:{ident}",
            "source": "Internet Archive",
            "kind": kind,
            "title": doc.get("title") or ident,
            "url": file_url,
            "preview": f"https://archive.org/services/img/{urllib.parse.quote(str(ident))}",
            "width": w,
            "height": h,
            "orientation": orient,
            "duration": dur,
            "page": f"https://archive.org/details/{urllib.parse.quote(str(ident))}",
            "author": creator or "Internet Archive contributor",
            "license": str(lic),
            "needs_license_review": False,
        }

    candidates = docs[: max(n * 2, 12)]
    if not candidates:
        return []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(6, len(candidates))) as pool:
        resolved = list(pool.map(_fetch_doc, candidates))
    return [r for r in resolved if r is not None][:n]


def _pick_archive_file(files: list[dict[str, Any]], kind: str) -> dict[str, Any] | None:
    if kind == "video":
        mp4s = [
            f for f in files
            if isinstance(f, dict)
            and str(f.get("name", "")).lower().endswith(".mp4")
            and not str(f.get("name", "")).lower().endswith(".ia.mp4")
        ]
        fallback = [f for f in files if isinstance(f, dict) and str(f.get("name", "")).lower().endswith(".mp4")]
        pool = mp4s or fallback
        if not pool:
            return None
        sized = []
        for f in pool:
            try:
                sz = int(f.get("size", 0))
            except (TypeError, ValueError):
                sz = 0
            sized.append((sz, f))
        reasonable = [pair for pair in sized if 0 < pair[0] <= 250 * 1024 * 1024]
        return max(reasonable or sized, key=lambda pair: pair[0])[1]

    if kind == "photo":
        imgs = []
        for f in files:
            if not isinstance(f, dict):
                continue
            name = str(f.get("name", "")).lower()
            if not name.endswith((".jpg", ".jpeg", ".png")):
                continue
            if "_thumb" in name or "__ia_thumb" in name or name.endswith(".gif"):
                continue
            try:
                sz = int(f.get("size", 0))
            except (TypeError, ValueError):
                sz = 0
            imgs.append((sz, f))
        if not imgs:
            return None
        reasonable = [pair for pair in imgs if 0 < pair[0] <= 50 * 1024 * 1024]
        return max(reasonable or imgs, key=lambda pair: pair[0])[1]

    auds = [f for f in files if isinstance(f, dict) and str(f.get("name", "")).lower().endswith((".mp3", ".wav", ".flac", ".ogg"))]
    return auds[0] if auds else None


def search_artic(query: str, kind: str, n: int, orientation: str = "any") -> list[dict[str, Any]]:
    """Zero-key CC0 Public Domain photo search via Art Institute of Chicago Open Access API."""
    if kind != "photo":
        return []
    params = {
        "q": query,
        "query[term][is_public_domain]": "true",
        "fields": "id,title,image_id,artist_display,is_public_domain,thumbnail",
        "limit": str(min(30, max(n * 2, 10))),
    }
    data = http_json(f"https://api.artic.edu/api/v1/artworks/search?{urllib.parse.urlencode(params)}")
    iiif = ((data.get("config") or {}).get("iiif_url") or "https://www.artic.edu/iiif/2").rstrip("/")
    out: list[dict[str, Any]] = []
    for item in data.get("data") or []:
        if not item.get("is_public_domain") or not item.get("image_id"):
            continue
        thumb = item.get("thumbnail") or {}
        w, h = thumb.get("width"), thumb.get("height")
        orient = orientation_of(w, h)
        if orientation != "any" and orient and orient != orientation:
            continue
        img_id = item["image_id"]
        art_id = item["id"]
        out.append({
            "id": f"artic:{art_id}",
            "source": "Art Institute of Chicago",
            "kind": "photo",
            "title": item.get("title") or f"artwork-{art_id}",
            "url": f"{iiif}/{img_id}/full/843,/0/default.jpg",
            "preview": f"{iiif}/{img_id}/full/400,/0/default.jpg",
            "width": w,
            "height": h,
            "orientation": orient,
            "duration": None,
            "page": f"https://www.artic.edu/artworks/{art_id}",
            "author": item.get("artist_display") or "Art Institute of Chicago",
            "license": "CC0 Public Domain (Art Institute of Chicago)",
            "needs_license_review": False,
        })
        if len(out) >= n:
            break
    return out


def search_cleveland(query: str, kind: str, n: int, orientation: str = "any") -> list[dict[str, Any]]:
    """Zero-key CC0 Public Domain photo search via Cleveland Museum of Art Open Access API."""
    if kind != "photo":
        return []
    params = {
        "q": query,
        "has_image": "1",
        "cc0": "1",
        "limit": str(min(30, max(n * 2, 10))),
    }
    data = http_json(f"https://openaccess-api.clevelandart.org/api/artworks/?{urllib.parse.urlencode(params)}")
    out: list[dict[str, Any]] = []
    for item in data.get("data") or []:
        images = item.get("images") or {}
        img_print = images.get("print") or {}
        img_web = images.get("web") or {}
        dl_url = img_print.get("url") or img_web.get("url")
        if not dl_url:
            continue
        raw_w = img_print.get("width") or img_web.get("width")
        raw_h = img_print.get("height") or img_web.get("height")
        w = int(raw_w) if str(raw_w).isdigit() else None
        h = int(raw_h) if str(raw_h).isdigit() else None
        orient = orientation_of(w, h)
        if orientation != "any" and orient and orient != orientation:
            continue
        creators = [c.get("description") for c in (item.get("creators") or []) if isinstance(c, dict) and c.get("description")]
        author = ", ".join(creators) if creators else "Cleveland Museum of Art"
        art_id = item.get("id")
        out.append({
            "id": f"cleveland:{art_id}",
            "source": "Cleveland Museum of Art",
            "kind": "photo",
            "title": item.get("title") or f"artwork-{art_id}",
            "url": dl_url,
            "preview": img_web.get("url") or dl_url,
            "width": w,
            "height": h,
            "orientation": orient,
            "duration": None,
            "page": item.get("url") or f"https://www.clevelandart.org/art/{art_id}",
            "author": author,
            "license": "CC0 Public Domain (Cleveland Museum of Art)",
            "needs_license_review": False,
        })
        if len(out) >= n:
            break
    return out


def _pick_peertube_mp4(detail: dict[str, Any]) -> tuple[str | None, int | None]:
    candidates: list[dict[str, Any]] = []
    for f in detail.get("files") or []:
        if isinstance(f, dict) and (f.get("fileDownloadUrl") or f.get("fileUrl")):
            candidates.append(f)
    for pl in detail.get("streamingPlaylists") or []:
        if not isinstance(pl, dict):
            continue
        for f in pl.get("files") or []:
            if isinstance(f, dict) and (f.get("fileDownloadUrl") or f.get("fileUrl")):
                candidates.append(f)
    if not candidates:
        return None, None

    def _res_id(item: dict[str, Any]) -> int:
        res = item.get("resolution")
        if isinstance(res, dict) and res.get("id") is not None:
            try:
                return int(res["id"])
            except (TypeError, ValueError):
                return 0
        return 0

    preferred = [c for c in candidates if 720 <= _res_id(c) <= 2160]
    chosen = max(preferred or candidates, key=_res_id)
    dl_url = chosen.get("fileDownloadUrl") or chosen.get("fileUrl")
    res_h = _res_id(chosen) or None
    return dl_url, res_h


def search_peertube(query: str, kind: str, n: int, orientation: str = "any") -> list[dict[str, Any]]:
    """Zero-key federated Creative Commons / Public Domain video search via SepiaSearch (PeerTube)."""
    if kind != "video":
        return []
    count = min(20, max(n * 2, 8))
    params = [
        ("search", query),
        ("licenceOneOf", "1"),
        ("licenceOneOf", "2"),
        ("licenceOneOf", "7"),
        ("nsfw", "false"),
        ("count", str(count)),
    ]
    data = http_json(f"https://sepiasearch.org/api/v1/search/videos?{urllib.parse.urlencode(params)}")
    items = data.get("data") or []

    def _fetch_one(item: dict[str, Any]) -> dict[str, Any] | None:
        uuid = item.get("uuid")
        watch_url = item.get("url") or ""
        if not uuid or not watch_url:
            return None
        parsed = urllib.parse.urlparse(watch_url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            return None
        detail_url = f"{parsed.scheme}://{parsed.netloc}/api/v1/videos/{urllib.parse.quote(str(uuid))}"
        try:
            detail = http_json(detail_url, timeout=10, max_retries=1)
        except Exception:
            return None
        dl_url, res_h = _pick_peertube_mp4(detail)
        if not dl_url:
            return None
        host = parsed.netloc.lower()
        est_w = int(round(res_h * 16 / 9)) if res_h else None
        lic_label = ((item.get("licence") or detail.get("licence") or {}).get("label")) or "Creative Commons"
        low_lic = lic_label.lower()
        if "public domain" in low_lic or "cc0" in low_lic:
            license_text = f"CC0 Public Domain ({lic_label}) via PeerTube/{host}"
        else:
            license_text = f"CC BY{'-SA' if 'share alike' in low_lic else ''} ({lic_label}) via PeerTube/{host}"
        account = item.get("account") or detail.get("account") or {}
        author = account.get("displayName") or account.get("name") or host
        dur = item.get("duration") or detail.get("duration")
        return {
            "id": f"peertube:{host}:{str(uuid)[:12]}",
            "source": "PeerTube",
            "kind": "video",
            "title": item.get("name") or detail.get("name") or str(uuid),
            "url": dl_url,
            "preview": item.get("thumbnailUrl") or item.get("previewPath"),
            "width": est_w,
            "height": res_h,
            "orientation": orientation_of(est_w, res_h) if est_w and res_h else None,
            "duration": round(float(dur), 2) if dur else None,
            "page": watch_url,
            "author": author,
            "license": license_text,
            "needs_license_review": False,
        }

    out: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for res in pool.map(_fetch_one, items[:count]):
            if res is None:
                continue
            if orientation != "any" and res.get("orientation") and res["orientation"] != orientation:
                continue
            out.append(res)
            if len(out) >= n:
                break
    return out


def search_inaturalist(query: str, kind: str, n: int, orientation: str = "any") -> list[dict[str, Any]]:
    """Zero-key CC0/CC-BY nature photography & field recordings via iNaturalist API."""
    if kind not in ("photo", "audio"):
        return []
    per_page = min(20, max(n * 2, 10))
    if kind == "photo":
        params = {
            "q": query,
            "photo_license": "cc0,cc-by",
            "photos": "true",
            "per_page": str(per_page),
        }
    else:
        params = {
            "q": query,
            "sound_license": "cc0,cc-by",
            "sounds": "true",
            "per_page": str(per_page),
        }
    data = http_json(f"https://api.inaturalist.org/v1/observations?{urllib.parse.urlencode(params)}")
    out: list[dict[str, Any]] = []
    for obs in data.get("results") or []:
        species = obs.get("species_guess") or (obs.get("taxon") or {}).get("preferred_common_name") or (obs.get("taxon") or {}).get("name") or query
        obs_page = obs.get("uri") or f"https://www.inaturalist.org/observations/{obs.get('id')}"
        if kind == "photo":
            photos = obs.get("photos") or []
            if not photos:
                continue
            p = photos[0]
            raw_url = p.get("url") or ""
            if not raw_url or not p.get("id"):
                continue
            dl_url = raw_url.replace("square.", "large.")
            prev_url = raw_url.replace("square.", "medium.")
            dims = p.get("original_dimensions") or {}
            w, h = dims.get("width"), dims.get("height")
            orient = orientation_of(w, h)
            if orientation != "any" and orient and orient != orientation:
                continue
            lic_code = (p.get("license_code") or "cc-by").upper()
            lic_label = "CC0 Public Domain (iNaturalist)" if "CC0" in lic_code else f"{lic_code} (iNaturalist)"
            out.append({
                "id": f"inaturalist:p{p['id']}",
                "source": "iNaturalist",
                "kind": "photo",
                "title": str(species),
                "url": dl_url,
                "preview": prev_url,
                "width": w,
                "height": h,
                "orientation": orient,
                "duration": None,
                "page": obs_page,
                "author": p.get("attribution") or (obs.get("user") or {}).get("login") or "iNaturalist contributor",
                "license": lic_label,
                "needs_license_review": False,
            })
        else:
            sounds = obs.get("sounds") or []
            if not sounds:
                continue
            s = sounds[0]
            file_url = s.get("file_url") or ""
            if not file_url or not s.get("id"):
                continue
            lic_code = (s.get("license_code") or "cc-by").upper()
            lic_label = "CC0 Public Domain (iNaturalist)" if "CC0" in lic_code else f"{lic_code} (iNaturalist)"
            out.append({
                "id": f"inaturalist:s{s['id']}",
                "source": "iNaturalist",
                "kind": "audio",
                "title": f"{species} (field recording)",
                "url": file_url,
                "preview": None,
                "width": None,
                "height": None,
                "orientation": None,
                "duration": None,
                "page": obs_page,
                "author": s.get("attribution") or (obs.get("user") or {}).get("login") or "iNaturalist contributor",
                "license": lic_label,
                "needs_license_review": False,
            })
        if len(out) >= n:
            break
    return out


def _get_polyhaven_catalog(asset_type: str) -> dict[str, Any]:
    with _POLYHAVEN_LOCK:
        cached = _POLYHAVEN_CACHE.get(asset_type)
        if cached is not None:
            return cached
    data = http_json(f"https://api.polyhaven.com/assets?t={asset_type}", timeout=15)
    if isinstance(data, dict):
        with _POLYHAVEN_LOCK:
            _POLYHAVEN_CACHE[asset_type] = data
        return data
    return {}


def search_polyhaven(query: str, kind: str, n: int, orientation: str = "any") -> list[dict[str, Any]]:
    """Zero-key 100% CC0 2K/4K HDRI backdrops & PBR diffuse textures via Poly Haven API."""
    if kind != "photo":
        return []
    tokens = [t for t in re.split(r"[^a-z0-9]+", (query or "").lower()) if len(t) >= 2]
    if not tokens:
        return []

    scored: list[tuple[int, str, str, dict[str, Any]]] = []
    for asset_type in ("hdris", "textures"):
        try:
            catalog = _get_polyhaven_catalog(asset_type)
        except Exception:
            continue
        for asset_id, meta in catalog.items():
            if not isinstance(meta, dict):
                continue
            haystack_parts = [
                asset_id.lower().replace("_", " "),
                str(meta.get("name") or "").lower(),
                " ".join(str(t).lower() for t in (meta.get("tags") or [])),
                " ".join(str(c).lower() for c in (meta.get("categories") or [])),
            ]
            haystack = " ".join(haystack_parts)
            score = sum(2 if re.search(rf"\b{re.escape(tok)}\b", haystack) else (1 if tok in haystack else 0) for tok in tokens)
            if score > 0:
                scored.append((score, asset_type, asset_id, meta))

    if not scored:
        return []
    scored.sort(key=lambda item: (-item[0], item[2]))
    top = scored[: min(12, max(n, 4))]

    def _fetch_one(entry: tuple[int, str, str, dict[str, Any]]) -> dict[str, Any] | None:
        _, asset_type, asset_id, meta = entry
        try:
            files = http_json(f"https://api.polyhaven.com/files/{urllib.parse.quote(asset_id)}", timeout=12, max_retries=1)
        except Exception:
            return None
        dl_url = None
        w, h = None, None
        if asset_type == "hdris":
            tonemapped = files.get("tonemapped") if isinstance(files, dict) else None
            if isinstance(tonemapped, dict) and tonemapped.get("url"):
                dl_url = tonemapped["url"]
                w, h = 2048, 1024
        else:
            diffuse = files.get("Diffuse") if isinstance(files, dict) else None
            if isinstance(diffuse, dict):
                for res_key, dim in (("2k", 2048), ("1k", 1024)):
                    slot = (diffuse.get(res_key) or {}).get("jpg")
                    if isinstance(slot, dict) and slot.get("url"):
                        dl_url = slot["url"]
                        w, h = dim, dim
                        break
        if not dl_url:
            return None
        orient = orientation_of(w, h)
        return {
            "id": f"polyhaven:{asset_id}",
            "source": "Poly Haven",
            "kind": "photo",
            "title": str(meta.get("name") or asset_id),
            "url": dl_url,
            "preview": f"https://cdn.polyhaven.com/asset_img/thumbs/{asset_id}.png?width=480",
            "width": w,
            "height": h,
            "orientation": orient,
            "duration": None,
            "page": f"https://polyhaven.com/a/{asset_id}",
            "author": ", ".join(str(k) for k in (meta.get("authors") or {}).keys()) or "Poly Haven",
            "license": "CC0 1.0 Public Domain (Poly Haven): free commercial use, no attribution required",
            "needs_license_review": False,
        }

    out: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for res in pool.map(_fetch_one, top):
            if res is None:
                continue
            if orientation != "any" and res.get("orientation") and res["orientation"] != orientation:
                continue
            out.append(res)
            if len(out) >= n:
                break
    return out


def search_ccmixter(query: str, kind: str, n: int, orientation: str = "any") -> list[dict[str, Any]]:
    """Zero-key Creative Commons music & audio search via ccMixter."""
    if kind not in ("music", "audio"):
        return []
    # ccMixter's backend returns HTTP 502 on larger search limits (e.g. limit>=10).
    limit = min(6, max(n, 3))
    params = {"f": "json", "search": query, "lic": "by", "limit": str(limit)}
    data: Any = []
    try:
        data = http_json(f"https://ccmixter.org/api/query?{urllib.parse.urlencode(params)}", max_retries=1)
    except Exception:
        data = []
    if not isinstance(data, list) or not data:
        first_tok = next((t for t in re.split(r"[^a-zA-Z0-9]+", query or "") if t), "")
        if first_tok:
            fb_params = {"f": "json", "tags": first_tok.lower(), "lic": "by", "limit": str(limit)}
            fb_data = http_json(f"https://ccmixter.org/api/query?{urllib.parse.urlencode(fb_params)}", max_retries=1)
            data = fb_data if isinstance(fb_data, list) else []
        else:
            data = []

    ext_rank = {".mp3": 0, ".wav": 1, ".ogg": 2, ".flac": 3}
    out: list[dict[str, Any]] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        files = [f for f in (item.get("files") or []) if isinstance(f, dict) and f.get("download_url")]
        if not files:
            continue
        def _rank(f: dict[str, Any]) -> tuple[int, str]:
            u = str(f.get("download_url") or "").lower()
            for ext, r in ext_rank.items():
                if u.endswith(ext):
                    return r, u
            return 9, u
        chosen = min(files, key=_rank)
        dl_url = chosen["download_url"]
        fmt_info = chosen.get("file_format_info") or {}
        dur = None
        ps = fmt_info.get("ps")
        if ps:
            try:
                dur = round(parse_timestamp(str(ps)), 2)
            except Exception:
                dur = None
        lic_name = str(item.get("license_name") or "Attribution")
        needs_rev = "noncommercial" in lic_name.lower() or "nc" in lic_name.lower().split()
        out.append({
            "id": f"ccmixter:{item.get('upload_id')}",
            "source": "ccMixter",
            "kind": kind,
            "title": str(item.get("upload_name") or f"ccmixter-{item.get('upload_id')}"),
            "url": dl_url,
            "preview": dl_url,
            "width": None,
            "height": None,
            "orientation": None,
            "duration": dur,
            "page": item.get("file_page_url") or "",
            "author": item.get("user_real_name") or item.get("user_name") or "ccMixter artist",
            "license": f"Creative Commons {lic_name} (ccMixter)",
            "needs_license_review": needs_rev,
        })
        if len(out) >= n:
            break
    return out


def search_iconify(query: str, kind: str, n: int, orientation: str = "any") -> list[dict[str, Any]]:
    """Zero-key open-source SVG icon search (200,000+ icons) via Iconify API."""
    if kind != "icon":
        return []
    params = {"query": query, "limit": str(max(1, min(n, 30)))}
    data = http_json(f"https://api.iconify.design/search?{urllib.parse.urlencode(params)}")
    icons = data.get("icons") or []
    collections = data.get("collections") or {}
    out: list[dict[str, Any]] = []
    for full_id in icons[:n]:
        if ":" not in str(full_id):
            continue
        prefix, name = str(full_id).split(":", 1)
        col = collections.get(prefix) or {}
        lic_info = col.get("license") or {}
        lic_title = lic_info.get("title") or "Open Source Icon License"
        author_info = col.get("author") or {}
        author_name = author_info.get("name") or col.get("name") or prefix
        out.append({
            "id": f"iconify:{prefix}-{name}",
            "source": "Iconify",
            "kind": "icon",
            "title": f"{prefix}:{name}",
            "url": f"https://api.iconify.design/{urllib.parse.quote(prefix)}/{urllib.parse.quote(name)}.svg?height=512",
            "preview": f"https://api.iconify.design/{urllib.parse.quote(prefix)}/{urllib.parse.quote(name)}.svg?height=128",
            "width": 512,
            "height": 512,
            "orientation": "square",
            "duration": None,
            "page": f"https://icon-sets.iconify.design/{urllib.parse.quote(prefix)}/{urllib.parse.quote(name)}/",
            "author": str(author_name),
            "license": f"{lic_title} (Iconify/{prefix})",
            "needs_license_review": False,
        })
    return out


SOURCES = {
    "pexels": search_pexels,
    "pixabay": search_pixabay,
    "unsplash": search_unsplash,
    "freesound": search_freesound,
    "giphy": search_giphy,
    "wikimedia": search_wikimedia,
    "nasa": search_nasa,
    "archive": search_archive,
    "peertube": search_peertube,
    "artic": search_artic,
    "cleveland": search_cleveland,
    "inaturalist": search_inaturalist,
    "polyhaven": search_polyhaven,
    "ccmixter": search_ccmixter,
    "iconify": search_iconify,
}

SOURCE_TYPES = {
    "pexels": ["video", "photo"],
    "pixabay": ["video", "photo"],
    "unsplash": ["photo"],
    "freesound": ["audio", "music"],
    "giphy": ["video"],
    "wikimedia": ["video", "photo", "audio", "music"],
    "nasa": ["video", "photo", "audio"],
    "archive": ["video", "photo", "audio", "music"],
    "peertube": ["video"],
    "artic": ["photo"],
    "cleveland": ["photo"],
    "inaturalist": ["photo", "audio"],
    "polyhaven": ["photo"],
    "ccmixter": ["music", "audio"],
    "iconify": ["icon"],
}


def resolve_sources(spec: str, kind: str) -> tuple[list[str], list[str]]:
    """Return (active_sources, warnings)."""
    warnings: list[str] = []
    if spec == "auto":
        active = [name for name, env in STOCK_ENV_VARS.items() if os.environ.get(env) and kind in SOURCE_TYPES[name]]
        active.extend(name for name in KEYLESS_SOURCES if kind in SOURCE_TYPES[name])
        return active, warnings

    requested = [x.strip().lower() for x in spec.split(",") if x.strip()]
    unknown = [x for x in requested if x not in SOURCES]
    if unknown:
        raise ValueError(f"Unknown source(s): {', '.join(unknown)}. Valid: {', '.join(SOURCES)}")

    active = []
    for name in requested:
        env = STOCK_ENV_VARS.get(name)
        if env and not os.environ.get(env):
            warnings.append(f"Skipped {name}: set {env} to enable it.")
            continue
        active.append(name)
    return active, warnings


def filter_hits(
    hits: list[dict[str, Any]],
    orientation: str = "any",
    min_duration: float | None = None,
    max_duration: float | None = None,
) -> list[dict[str, Any]]:
    out = []
    for h in hits:
        if orientation != "any" and h.get("orientation") and h["orientation"] != orientation:
            continue
        dur = h.get("duration")
        if dur is not None:
            if min_duration is not None and dur < min_duration:
                continue
            if max_duration is not None and dur > max_duration:
                continue
        out.append(h)
    return out


def infer_extension(url: str, kind: str = "video", content_type: str = "") -> str:
    path = urllib.parse.urlparse(url).path.lower()
    for ext in MEDIA_EXTS:
        if path.endswith(ext):
            return ".jpg" if ext == ".jpeg" else ext
    if content_type:
        ct = content_type.split(";", 1)[0].strip().lower()
        if ct in CONTENT_TYPE_EXTS:
            return CONTENT_TYPE_EXTS[ct]
    return {"video": ".mp4", "photo": ".jpg", "audio": ".mp3", "music": ".mp3", "icon": ".svg"}.get(kind, ".bin")


def score_hit(hit: dict[str, Any], orientation: str = "any") -> float:
    """Rank search hits by license safety, orientation match, resolution, sweet-spot duration & preview."""
    score = 0.0
    if is_commercial_safe_license(hit.get("license"), bool(hit.get("needs_license_review"))):
        score += 20.0
    if orientation != "any" and hit.get("orientation") == orientation:
        score += 15.0
    kind = hit.get("kind")
    w = hit.get("width")
    if kind == "icon" or (isinstance(w, (int, float)) and w >= 720):
        score += 15.0
    elif isinstance(w, (int, float)) and w >= 480:
        score += 5.0
    dur = hit.get("duration")
    if isinstance(dur, (int, float)):
        if kind == "video" and 3.0 <= dur <= 60.0:
            score += 10.0
        elif kind == "audio" and 0.5 <= dur <= 20.0:
            score += 10.0
        elif kind == "music" and 15.0 <= dur <= 300.0:
            score += 10.0
    if hit.get("preview"):
        score += 5.0
    return score


def _interleave_ranked(results_by_source: dict[str, list[dict[str, Any]]], active: list[str], orientation: str) -> list[dict[str, Any]]:
    ranked_lists: list[list[dict[str, Any]]] = []
    for name in active:
        items = list(results_by_source.get(name, []))
        for item in items:
            item["quality_score"] = score_hit(item, orientation)
        items.sort(key=lambda h: float(h.get("quality_score", 0.0)), reverse=True)
        if items:
            ranked_lists.append(items)

    seen_urls: set[str] = set()
    hits: list[dict[str, Any]] = []
    max_len = max((len(lst) for lst in ranked_lists), default=0)
    for idx in range(max_len):
        for lst in ranked_lists:
            if idx >= len(lst):
                continue
            h = lst[idx]
            u = h.get("url") or ""
            if u and u in seen_urls:
                continue
            if u:
                seen_urls.add(u)
            hits.append(h)
    return hits


def _prune_cache(data: dict[str, Any], now: float | None = None) -> dict[str, Any]:
    now_ts = time.time() if now is None else now
    cutoff = now_ts - CACHE_TTL_SECONDS
    fresh: list[tuple[float, str, Any]] = []
    for k, v in data.items():
        if not isinstance(v, dict):
            continue
        cached_at = v.get("_cached_at")
        if isinstance(cached_at, (int, float)):
            if cached_at < cutoff:
                continue
            ts = float(cached_at)
        else:
            ts = now_ts
        fresh.append((ts, k, v))
    fresh.sort(key=lambda item: item[0], reverse=True)
    return {k: v for _, k, v in fresh[:CACHE_MAX_ITEMS]}


def cache_path() -> Path:
    return cache_dir() / "search-cache.json"


def load_cache() -> dict[str, Any]:
    path = cache_path()
    if path.exists():
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return _prune_cache(raw)
        except (OSError, json.JSONDecodeError):
            return {}
    return {}


def save_cache(data: dict[str, Any]) -> None:
    path = cache_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    pruned = _prune_cache(data)
    path.write_text(json.dumps(pruned, indent=1), encoding="utf-8")


def search_assets(
    query: str,
    *,
    kind: str = "video",
    source: str = "auto",
    orientation: str = "any",
    min_duration: float | None = None,
    max_duration: float | None = None,
    commercial_only: bool = False,
    n: int = 6,
) -> dict[str, Any]:
    """Programmatic parallel search with smart quality ranking & cross-source interleaving."""
    if kind not in VALID_KINDS:
        raise ValueError(f"Unsupported asset type '{kind}'. Valid: {', '.join(VALID_KINDS)}")
    active, warnings = resolve_sources(source, kind)
    if not active:
        raise ValueError("No enabled sources for this query. " + " ".join(warnings))
    per_source = max(1, min(n, 30))

    results_by_source: dict[str, list[dict[str, Any]]] = {}
    errors: list[str] = []

    def _run_one(name: str) -> list[dict[str, Any]]:
        return SOURCES[name](query, kind, per_source, orientation)

    with concurrent.futures.ThreadPoolExecutor(max_workers=min(10, len(active))) as pool:
        future_map = {pool.submit(_run_one, name): name for name in active}
        for future in concurrent.futures.as_completed(future_map):
            name = future_map[future]
            try:
                results_by_source[name] = future.result()
            except Exception as exc:
                errors.append(f"{name}: {exc}")
                results_by_source[name] = []

    hits = _interleave_ranked(results_by_source, active, orientation)
    hits = filter_hits(hits, orientation, min_duration, max_duration)
    if commercial_only:
        hits = [h for h in hits if is_commercial_safe_license(h.get("license"), bool(h.get("needs_license_review")))]

    now_ts = time.time()
    cache = load_cache()
    for h in hits:
        entry = dict(h)
        entry["_cached_at"] = now_ts
        cache[h["id"]] = entry
    save_cache(cache)

    return {"hits": hits, "sources": active, "warnings": warnings, "errors": errors}


def _find_existing_by_sha256(sources_root: Path, digest: str) -> Path | None:
    json_path = sources_root / "SOURCES.json"
    if not json_path.is_file():
        return None
    try:
        loaded = json.loads(json_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(loaded, list):
        return None
    for item in loaded:
        if isinstance(item, dict) and item.get("sha256") == digest and item.get("file"):
            cand = sources_root / str(item["file"])
            if cand.is_file() and cand.stat().st_size > 0:
                return cand
    return None


def download_cached_asset(
    asset_id: str,
    out_dir: Path,
    *,
    name: str | None = None,
    force: bool = False,
    sources_root: Path | None = None,
    hit_override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if hit_override is not None:
        hit = hit_override
    else:
        cache = load_cache()
        hit = cache.get(asset_id)
        if not hit:
            raise ValueError(f"Unknown or expired asset id '{asset_id}'. Run `assets.py search ...` first.")
    if hit["id"].startswith("unsplash:") and hit.get("download_location"):
        key = os.environ.get("UNSPLASH_ACCESS_KEY")
        if key:
            http_json(hit["download_location"], {"Authorization": f"Client-ID {key}"})

    out_dir = Path(out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    record_root = Path(sources_root).expanduser().resolve() if sources_root else out_dir

    ext = infer_extension(hit["url"], hit.get("kind", "video"))
    stem = safe_slug(name) if name else safe_slug(hit["id"].replace(":", "-"), max_len=64)
    dest = out_dir / f"{stem}{ext}"
    deduplicated = False

    if dest.exists() and dest.stat().st_size > 0 and not force:
        digest = file_sha256(dest)
    else:
        tmp = out_dir / f"{stem}.dl_tmp"
        http_download(hit["url"], tmp)
        if not tmp.is_file() or tmp.stat().st_size == 0:
            tmp.unlink(missing_ok=True)
            raise RuntimeError(f"Downloaded empty file from {hit['url']}")
        digest = file_sha256(tmp)
        with _SOURCES_LOCK:
            existing = None if force else _find_existing_by_sha256(record_root, digest)
            if existing is not None and existing.resolve() != dest.resolve():
                tmp.unlink(missing_ok=True)
                dest = existing
                deduplicated = True
            else:
                tmp.replace(dest)

    rel_name = str(dest.relative_to(record_root)) if record_root in dest.parents else dest.name
    with _SOURCES_LOCK:
        record_source(record_root, {
            "file": rel_name,
            "id": hit["id"],
            "source": hit.get("source") or hit["id"].split(":")[0].title(),
            "kind": hit.get("kind"),
            "title": hit.get("title", ""),
            "author": hit.get("author", "Unknown"),
            "page": hit.get("page", ""),
            "license": hit.get("license", ""),
            "needs_license_review": hit.get("needs_license_review", False),
            "sha256": digest,
        })

    return {
        "path": str(dest),
        "id": hit["id"],
        "kind": hit.get("kind"),
        "source": hit.get("source"),
        "license": hit.get("license"),
        "sha256": digest,
        "deduplicated": deduplicated,
        "media": probe_media_summary(dest),
    }


def fetch_direct_url(
    url: str,
    out_dir: Path,
    *,
    name: str | None = None,
    title: str | None = None,
    author: str | None = None,
    license_text: str | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Download a direct internet media URL (rejecting HTML webpages) and record provenance."""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"Unsupported URL scheme: {url}")

    out_dir = Path(out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    url_name = Path(parsed.path).name
    stem = safe_slug(name) if name else safe_slug(Path(url_name).stem or parsed.netloc or "asset", max_len=64)
    guessed_ext = infer_extension(url, kind="video")
    temp_dest = out_dir / f"{stem}.dl_tmp"

    _, content_type = http_download_checked(url, temp_dest, reject_html=True)
    if not temp_dest.is_file() or temp_dest.stat().st_size == 0:
        temp_dest.unlink(missing_ok=True)
        raise RuntimeError(f"Downloaded empty file from {url}")
    final_ext = infer_extension(url, kind="video", content_type=content_type)
    if final_ext == ".mp4" and content_type and content_type not in CONTENT_TYPE_EXTS and guessed_ext != ".mp4":
        final_ext = guessed_ext
    dest = out_dir / f"{stem}{final_ext}"
    if dest.exists() and not force:
        temp_dest.unlink(missing_ok=True)
        raise FileExistsError(f"Output already exists: {dest} (pass --force to overwrite)")
    temp_dest.replace(dest)
    digest = file_sha256(dest)

    lic = license_text or "Direct URL — verify license before publishing"
    needs_review = not _is_open_license(license_text)
    with _SOURCES_LOCK:
        record_source(out_dir, {
            "file": dest.name,
            "id": f"url:{stem}",
            "source": parsed.netloc or "Direct URL",
            "title": title or url_name or stem,
            "author": author or parsed.netloc or "Unknown",
            "page": url,
            "license": lic,
            "needs_license_review": needs_review,
            "sha256": digest,
        })

    return {
        "path": str(dest),
        "url": url,
        "content_type": content_type,
        "license": lic,
        "needs_license_review": needs_review,
        "sha256": digest,
        "media": probe_media_summary(dest),
    }


def cmd_sources(_args: argparse.Namespace) -> int:
    rows = []
    for name in SOURCES:
        env = STOCK_ENV_VARS.get(name)
        ready = True if not env else bool(os.environ.get(env))
        rows.append({
            "source": name,
            "auth": "zero-key" if not env else f"env:{env}",
            "ready": ready,
            "types": SOURCE_TYPES[name],
        })
    print(json.dumps(rows, indent=2))
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    res = search_assets(
        args.query,
        kind=args.type,
        source=args.source,
        orientation=args.orientation,
        min_duration=args.min_duration,
        max_duration=args.max_duration,
        commercial_only=args.commercial_only,
        n=args.n,
    )
    for msg in res["warnings"] + res["errors"]:
        print(f"[note] {msg}", file=sys.stderr)

    hits = res["hits"]
    if args.pretty:
        if not hits:
            print("No matching assets found.")
            return 0
        for h in hits:
            dur = f"{h['duration']}s" if h.get("duration") else "-"
            dim = f"{h['width']}x{h['height']}" if h.get("width") and h.get("height") else "-"
            print(f"{h['id']:<30} {h['kind']:<6} {dim:<11} {dur:<7} {h['source']:<24} {h.get('title', '')[:42]}")
        return 0

    print(json.dumps(hits, indent=2))
    return 0


def cmd_preview(args: argparse.Namespace) -> int:
    cache = load_cache()
    hit = cache.get(args.id)
    if not hit:
        raise ValueError(f"Unknown or expired asset id '{args.id}'. Run `assets.py search ...` first.")
    preview_url = hit.get("preview")
    if not preview_url:
        raise ValueError(f"Asset '{args.id}' has no preview thumbnail URL.")
    out_path = Path(args.out).expanduser().resolve()
    http_download(preview_url, out_path)
    if args.json:
        print(json.dumps({"path": str(out_path), "id": hit["id"], "preview_url": preview_url}, indent=2))
    else:
        print(out_path)
    return 0


def cmd_get(args: argparse.Namespace) -> int:
    res = download_cached_asset(args.id, Path(args.out_dir), name=args.name, force=args.force)
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(res["path"])
    return 0


def cmd_batch_get(args: argparse.Namespace) -> int:
    out_dir = Path(args.out_dir)
    downloaded: list[dict[str, Any]] = []
    failed: list[dict[str, str]] = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=min(6, max(1, len(args.ids)))) as pool:
        futs = {pool.submit(download_cached_asset, aid, out_dir, force=args.force): aid for aid in args.ids}
        for fut in concurrent.futures.as_completed(futs):
            aid = futs[fut]
            try:
                downloaded.append(fut.result())
            except Exception as exc:
                failed.append({"id": aid, "error": str(exc)})

    result = {"downloaded": downloaded, "failed": failed}
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        for d in downloaded:
            print(d["path"])
        for f in failed:
            print(f"[failed] {f['id']}: {f['error']}", file=sys.stderr)
    return 0 if downloaded else 1


def cmd_fetch_url(args: argparse.Namespace) -> int:
    res = fetch_direct_url(
        args.url,
        Path(args.out_dir),
        name=args.name,
        title=args.title,
        author=args.author,
        license_text=args.license,
        force=args.force,
    )
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(res["path"])
        if res["needs_license_review"]:
            print(f"[license-warning] '{res['license']}'", file=sys.stderr)
    return 0


def cmd_cache(args: argparse.Namespace) -> int:
    path = cache_path()
    if args.clear:
        if path.exists():
            path.unlink()
        print(json.dumps({"cleared": True, "path": str(path)}, indent=2))
        return 0
    data = load_cache()
    print(json.dumps({
        "path": str(path),
        "entries": len(data),
        "ttl_seconds": CACHE_TTL_SECONDS,
        "max_items": CACHE_MAX_ITEMS,
    }, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("sources", help="List all 15 asset sources and API key status")

    s = sub.add_parser("search", help="Search across free stock, archive, music, icon & public-domain libraries in parallel")
    s.add_argument("query", help="Concrete visual, audio, music, or icon search query")
    s.add_argument("--type", default="video", choices=list(VALID_KINDS))
    s.add_argument("--source", default="auto", help="Comma-separated sources or 'auto' (default)")
    s.add_argument("--orientation", default="any", choices=["any", "landscape", "portrait", "square"])
    s.add_argument("--min-duration", type=float, default=None)
    s.add_argument("--max-duration", type=float, default=None)
    s.add_argument("--commercial-only", "--safe", action="store_true", dest="commercial_only", help="Only return verified commercial-safe licenses")
    s.add_argument("--n", type=int, default=6, help="Max results per source (1-30)")
    s.add_argument("--pretty", action="store_true", help="Print compact human-readable table")

    pv = sub.add_parser("preview", help="Download a lightweight preview thumbnail before fetching full media")
    pv.add_argument("id", help="Asset ID returned by search")
    pv.add_argument("--out", required=True, help="Output image path for the preview thumbnail")
    pv.add_argument("--json", action="store_true", help="Print JSON result")

    g = sub.add_parser("get", help="Download a chosen asset by id from search")
    g.add_argument("id", help="Asset ID returned by search (e.g. pexels:123456, nasa:..., artic:..., wikimedia:...)")
    g.add_argument("--out-dir", required=True, help="Directory to save downloaded media and SOURCES.md")
    g.add_argument("--name", default=None, help="Optional output filename stem")
    g.add_argument("--force", action="store_true", help="Re-download even if destination exists")
    g.add_argument("--json", action="store_true", help="Print JSON result")

    bg = sub.add_parser("batch-get", help="Download multiple cached asset IDs in parallel")
    bg.add_argument("ids", nargs="+", help="One or more asset IDs returned by search")
    bg.add_argument("--out-dir", required=True)
    bg.add_argument("--force", action="store_true")
    bg.add_argument("--json", action="store_true")

    fu = sub.add_parser("fetch-url", help="Download a direct media URL (video/photo/audio) with HTML guard")
    fu.add_argument("url")
    fu.add_argument("--out-dir", required=True)
    fu.add_argument("--name", default=None)
    fu.add_argument("--title", default=None)
    fu.add_argument("--author", default=None)
    fu.add_argument("--license", default=None)
    fu.add_argument("--force", action="store_true")
    fu.add_argument("--json", action="store_true")

    c = sub.add_parser("cache", help="Inspect or clear the local search lookup cache")
    c.add_argument("--clear", action="store_true", help="Delete all cached search entries")
    c.add_argument("--stats", action="store_true", help="Show cache statistics (default)")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.cmd == "sources":
            return cmd_sources(args)
        if args.cmd == "search":
            return cmd_search(args)
        if args.cmd == "preview":
            return cmd_preview(args)
        if args.cmd == "get":
            return cmd_get(args)
        if args.cmd == "batch-get":
            return cmd_batch_get(args)
        if args.cmd == "fetch-url":
            return cmd_fetch_url(args)
        if args.cmd == "cache":
            return cmd_cache(args)
        parser.error("Unknown command")
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

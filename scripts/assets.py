#!/usr/bin/env python3
"""Unified 10-source free asset search, preview, direct URL & batch downloader.

Works with ZERO API keys across 5 open-access archives:
  - Wikimedia Commons (video, photo, audio)
  - NASA Image & Video Library (video, photo, audio)
  - Internet Archive (video, photo, audio — CC / Public Domain)
  - Art Institute of Chicago (photo — CC0 Public Domain via IIIF)
  - Cleveland Museum of Art (photo — CC0 Public Domain)

Automatically unlocks 5 more libraries when optional free API keys are set:
  - Pexels (PEXELS_API_KEY — video, photo)
  - Pixabay (PIXABAY_API_KEY — video, photo)
  - Unsplash (UNSPLASH_ACCESS_KEY — photo)
  - Freesound (FREESOUND_API_KEY — audio SFX / foley / ambiences)
  - Giphy (GIPHY_API_KEY — MP4 reaction clips / loops)

Examples:
  assets.py sources
  assets.py search "ocean waves" --type video --orientation landscape --n 6 --pretty
  assets.py search "vintage ocean" --type photo --source artic,cleveland,archive --n 4 --pretty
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
    http_download,
    http_download_checked,
    http_json,
    orientation_of,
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

KEYLESS_SOURCES = ("wikimedia", "nasa", "archive", "artic", "cleveland")
CACHE_TTL_SECONDS = 86400  # 24 hours
CACHE_MAX_ITEMS = 500
_SOURCES_LOCK = threading.Lock()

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
    "audio/mpeg": ".mp3",
    "audio/mp3": ".mp3",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "audio/ogg": ".ogg",
    "audio/mp4": ".m4a",
}

MEDIA_EXTS = (".mp4", ".webm", ".mov", ".ogv", ".mkv", ".jpg", ".jpeg", ".png", ".webp", ".gif", ".mp3", ".wav", ".ogg", ".m4a")


def _strip_html(text: str | None) -> str:
    if not text:
        return ""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", str(text)))).strip()


def _is_open_license(text: str | None) -> bool:
    if not text:
        return False
    low = text.lower()
    return any(tok in low for tok in ("cc0", "cc by", "cc-by", "creative commons", "public domain", "unlicense", "pexels", "pixabay", "unsplash"))


def _best_video(files: list[dict[str, Any]], key_w: str, key_link: str) -> tuple[str | None, int | None, int | None]:
    valid = [f for f in files if f.get(key_w) and f.get(key_link)]
    if not valid:
        return None, None, None
    hd = [f for f in valid if 720 <= int(f[key_w]) <= 3840]
    chosen = max(hd or valid, key=lambda f: int(f[key_w]))
    return chosen[key_link], int(chosen[key_w]), chosen.get("height")


def search_pixabay(query: str, kind: str, n: int, orientation: str = "any") -> list[dict[str, Any]]:
    key = os.environ.get("PIXABAY_API_KEY")
    if not key or kind == "audio":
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
    if not key or kind == "audio":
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
    """Optional-key SFX, foley, and ambient audio search via Freesound API v2."""
    key = os.environ.get("FREESOUND_API_KEY")
    if not key or kind != "audio":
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
            "kind": "audio",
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
    filetype_clause = {
        "video": "filetype:video",
        "photo": "filetype:bitmap",
        "audio": "filetype:audio",
    }[kind]
    limit = min(50, max(n * 3, 15))
    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrnamespace": "6",
        "gsrsearch": f"{query} {filetype_clause}",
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
        if kind == "audio" and not mime.startswith("audio/"):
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
    mediatype = {"video": "movies", "photo": "image", "audio": "audio"}[kind]
    q_expr = f'({query}) AND mediatype:{mediatype} AND (licenseurl:*creativecommons* OR licenseurl:*publicdomain*)'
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

    auds = [f for f in files if isinstance(f, dict) and str(f.get("name", "")).lower().endswith((".mp3", ".wav", ".ogg"))]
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


SOURCES = {
    "pexels": search_pexels,
    "pixabay": search_pixabay,
    "unsplash": search_unsplash,
    "freesound": search_freesound,
    "giphy": search_giphy,
    "wikimedia": search_wikimedia,
    "nasa": search_nasa,
    "archive": search_archive,
    "artic": search_artic,
    "cleveland": search_cleveland,
}

SOURCE_TYPES = {
    "pexels": ["video", "photo"],
    "pixabay": ["video", "photo"],
    "unsplash": ["photo"],
    "freesound": ["audio"],
    "giphy": ["video"],
    "wikimedia": ["video", "photo", "audio"],
    "nasa": ["video", "photo", "audio"],
    "archive": ["video", "photo", "audio"],
    "artic": ["photo"],
    "cleveland": ["photo"],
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
    return {"video": ".mp4", "photo": ".jpg", "audio": ".mp3"}.get(kind, ".bin")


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
    n: int = 6,
) -> dict[str, Any]:
    """Programmatic parallel search across active sources (used by CLI and MCP)."""
    active, warnings = resolve_sources(source, kind)
    if not active:
        raise ValueError("No enabled sources for this query. " + " ".join(warnings))
    per_source = max(1, min(n, 30))

    results_by_source: dict[str, list[dict[str, Any]]] = {}
    errors: list[str] = []

    def _run_one(name: str) -> list[dict[str, Any]]:
        return SOURCES[name](query, kind, per_source, orientation)

    with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, len(active))) as pool:
        future_map = {pool.submit(_run_one, name): name for name in active}
        for future in concurrent.futures.as_completed(future_map):
            name = future_map[future]
            try:
                results_by_source[name] = future.result()
            except Exception as exc:
                errors.append(f"{name}: {exc}")
                results_by_source[name] = []

    # Preserve deterministic source order and deduplicate by URL
    seen_urls: set[str] = set()
    hits: list[dict[str, Any]] = []
    for name in active:
        for h in results_by_source.get(name, []):
            u = h.get("url") or ""
            if u and u in seen_urls:
                continue
            if u:
                seen_urls.add(u)
            hits.append(h)

    hits = filter_hits(hits, orientation, min_duration, max_duration)

    now_ts = time.time()
    cache = load_cache()
    for h in hits:
        entry = dict(h)
        entry["_cached_at"] = now_ts
        cache[h["id"]] = entry
    save_cache(cache)

    return {"hits": hits, "sources": active, "warnings": warnings, "errors": errors}


def download_cached_asset(asset_id: str, out_dir: Path, *, name: str | None = None, force: bool = False) -> dict[str, Any]:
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
    ext = infer_extension(hit["url"], hit["kind"])
    stem = safe_slug(name) if name else safe_slug(hit["id"].replace(":", "-"), max_len=64)
    dest = out_dir / f"{stem}{ext}"
    if not dest.exists() or force:
        http_download(hit["url"], dest)

    with _SOURCES_LOCK:
        record_source(out_dir, {
            "file": dest.name,
            "id": hit["id"],
            "source": hit.get("source") or hit["id"].split(":")[0].title(),
            "title": hit.get("title", ""),
            "author": hit.get("author", "Unknown"),
            "page": hit.get("page", ""),
            "license": hit.get("license", ""),
            "needs_license_review": hit.get("needs_license_review", False),
        })

    return {
        "path": str(dest),
        "id": hit["id"],
        "source": hit.get("source"),
        "license": hit.get("license"),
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
    final_ext = infer_extension(url, kind="video", content_type=content_type)
    if final_ext == ".mp4" and content_type and content_type not in CONTENT_TYPE_EXTS and guessed_ext != ".mp4":
        final_ext = guessed_ext
    dest = out_dir / f"{stem}{final_ext}"
    if dest.exists() and not force:
        temp_dest.unlink(missing_ok=True)
        raise FileExistsError(f"Output already exists: {dest} (pass --force to overwrite)")
    temp_dest.replace(dest)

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
        })

    return {
        "path": str(dest),
        "url": url,
        "content_type": content_type,
        "license": lic,
        "needs_license_review": needs_review,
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
            print(f"{h['id']:<28} {h['kind']:<6} {dim:<11} {dur:<7} {h['source']:<24} {h.get('title', '')[:42]}")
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

    with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, max(1, len(args.ids)))) as pool:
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

    sub.add_parser("sources", help="List all 10 asset sources and API key status")

    s = sub.add_parser("search", help="Search across free stock and public-domain libraries in parallel")
    s.add_argument("query", help="Concrete visual search query")
    s.add_argument("--type", default="video", choices=["video", "photo", "audio"])
    s.add_argument("--source", default="auto", help="Comma-separated sources or 'auto' (default)")
    s.add_argument("--orientation", default="any", choices=["any", "landscape", "portrait", "square"])
    s.add_argument("--min-duration", type=float, default=None)
    s.add_argument("--max-duration", type=float, default=None)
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

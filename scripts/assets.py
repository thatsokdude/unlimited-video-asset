#!/usr/bin/env python3
"""Unified multi-source B-roll & asset search + downloader.

Works with ZERO API keys via Wikimedia Commons, Internet Archive, and NASA,
and automatically unlocks Pexels, Pixabay, and Unsplash when optional free
API keys are present in the environment.

Examples:
  assets.py sources
  assets.py search "drone shot of a city at night" --type video --orientation landscape --n 6
  assets.py search "apollo rocket launch" --source nasa,archive,wikimedia --type video
  assets.py preview wikimedia:123456 --out work/thumb.jpg
  assets.py get pexels:123456 --out-dir broll/
  assets.py cache --stats
"""
from __future__ import annotations

import argparse
import concurrent.futures
import html
import json
import os
import re
import sys
import time
import urllib.parse
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from _common import cache_dir, http_download, http_json, orientation_of, record_source, safe_slug

STOCK_ENV_VARS = {
    "pexels": "PEXELS_API_KEY",
    "pixabay": "PIXABAY_API_KEY",
    "unsplash": "UNSPLASH_ACCESS_KEY",
}

KEYLESS_SOURCES = ("wikimedia", "nasa", "archive")
CACHE_TTL_SECONDS = 86400  # 24 hours (keeps Pixabay compliance & avoids stale URLs)
CACHE_MAX_ITEMS = 500


def _strip_html(text: str | None) -> str:
    if not text:
        return ""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", str(text)))).strip()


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


def search_wikimedia(query: str, kind: str, n: int, orientation: str = "any") -> list[dict[str, Any]]:
    """Zero-key Creative Commons / Public Domain search on Wikimedia Commons."""
    filetype_clause = {
        "video": "filetype:video",
        "photo": "filetype:bitmap",
        "audio": "filetype:audio",
    }[kind]
    # Fetch extra candidates so pre-cap orientation filtering keeps up to n matching results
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
    """Zero-key Public Domain search on the NASA Image and Video Library."""
    media_type = {"video": "video", "photo": "image", "audio": "audio"}[kind]
    page_size = min(30, max(n * 2, 10))
    params = {"q": query, "media_type": media_type, "page_size": str(page_size)}
    data = http_json(f"https://images-api.nasa.gov/search?{urllib.parse.urlencode(params)}")
    items = (data.get("collection") or {}).get("items") or []
    out: list[dict[str, Any]] = []
    for item in items:
        meta_list = item.get("data") or []
        if not meta_list:
            continue
        meta = meta_list[0]
        nasa_id = meta.get("nasa_id")
        collection_href = item.get("href")
        if not nasa_id or not collection_href:
            continue
        asset_url = None
        try:
            assets = http_json(collection_href, timeout=15)
            if isinstance(assets, list):
                asset_url = _pick_nasa_asset(assets, kind)
        except Exception:
            continue
        if not asset_url:
            continue
        preview = None
        for link in item.get("links") or []:
            if link.get("rel") == "preview":
                preview = link.get("href")
                break
        center = meta.get("center") or "NASA"
        creator = meta.get("photographer") or meta.get("secondary_creator") or f"NASA ({center})"
        out.append({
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
        })
        if len(out) >= n:
            break
    return out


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
    """Zero-key Public Domain & Creative Commons search on Internet Archive."""
    if kind == "photo":
        return []
    mediatype = "movies" if kind == "video" else "audio"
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
    out: list[dict[str, Any]] = []
    for doc in docs:
        ident = doc.get("identifier")
        if not ident:
            continue
        try:
            meta = http_json(f"https://archive.org/metadata/{urllib.parse.quote(str(ident))}", timeout=15)
        except Exception:
            continue
        files = meta.get("files") or []
        chosen = _pick_archive_file(files, kind)
        if not chosen:
            continue
        w = int(chosen["width"]) if str(chosen.get("width", "")).isdigit() else None
        h = int(chosen["height"]) if str(chosen.get("height", "")).isdigit() else None
        orient = orientation_of(w, h)
        if orientation != "any" and orient and orient != orientation:
            continue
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
        out.append({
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
        })
        if len(out) >= n:
            break
    return out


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
    auds = [f for f in files if isinstance(f, dict) and str(f.get("name", "")).lower().endswith((".mp3", ".wav", ".ogg"))]
    return auds[0] if auds else None


SOURCES = {
    "pexels": search_pexels,
    "pixabay": search_pixabay,
    "unsplash": search_unsplash,
    "wikimedia": search_wikimedia,
    "nasa": search_nasa,
    "archive": search_archive,
}


def resolve_sources(spec: str, kind: str) -> tuple[list[str], list[str]]:
    """Return (active_sources, warnings)."""
    warnings: list[str] = []
    if spec == "auto":
        active = [name for name, env in STOCK_ENV_VARS.items() if os.environ.get(env)]
        active.extend(KEYLESS_SOURCES)
        if kind == "photo":
            active = [s for s in active if s != "archive"]
        elif kind == "video":
            active = [s for s in active if s != "unsplash"]
        elif kind == "audio":
            active = [s for s in active if s in ("wikimedia", "nasa", "archive")]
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


def infer_extension(url: str, kind: str) -> str:
    path = urllib.parse.urlparse(url).path.lower()
    for ext in (".mp4", ".webm", ".mov", ".ogv", ".jpg", ".jpeg", ".png", ".webp", ".mp3", ".wav", ".ogg", ".m4a"):
        if path.endswith(ext):
            return ".jpg" if ext == ".jpeg" else ext
    return {"video": ".mp4", "photo": ".jpg", "audio": ".mp3"}[kind]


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

    with concurrent.futures.ThreadPoolExecutor(max_workers=min(6, len(active))) as pool:
        future_map = {pool.submit(_run_one, name): name for name in active}
        for future in concurrent.futures.as_completed(future_map):
            name = future_map[future]
            try:
                results_by_source[name] = future.result()
            except Exception as exc:
                errors.append(f"{name}: {exc}")
                results_by_source[name] = []

    # Preserve deterministic source ordering
    hits = [h for name in active for h in results_by_source.get(name, [])]
    hits = filter_hits(hits, orientation, min_duration, max_duration)

    now_ts = time.time()
    cache = load_cache()
    for h in hits:
        entry = dict(h)
        entry["_cached_at"] = now_ts
        cache[h["id"]] = entry
    save_cache(cache)

    return {"hits": hits, "sources": active, "warnings": warnings, "errors": errors}


def cmd_sources(_args: argparse.Namespace) -> int:
    rows = []
    for name in SOURCES:
        env = STOCK_ENV_VARS.get(name)
        ready = True if not env else bool(os.environ.get(env))
        rows.append({
            "source": name,
            "auth": "zero-key" if not env else f"env:{env}",
            "ready": ready,
            "types": (
                ["photo"] if name == "unsplash"
                else ["video", "audio"] if name == "archive"
                else ["video", "photo"] if env
                else ["video", "photo", "audio"]
            ),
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
            print(f"{h['id']:<28} {h['kind']:<6} {dim:<11} {dur:<7} {h['source']:<18} {h.get('title', '')[:45]}")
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
    cache = load_cache()
    hit = cache.get(args.id)
    if not hit:
        raise ValueError(f"Unknown or expired asset id '{args.id}'. Run `assets.py search ...` first.")
    if hit["id"].startswith("unsplash:") and hit.get("download_location"):
        key = os.environ.get("UNSPLASH_ACCESS_KEY")
        if key:
            http_json(hit["download_location"], {"Authorization": f"Client-ID {key}"})

    out_dir = Path(args.out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    ext = infer_extension(hit["url"], hit["kind"])
    stem = safe_slug(args.name) if args.name else safe_slug(hit["id"].replace(":", "-"), max_len=64)
    dest = out_dir / f"{stem}{ext}"
    if not dest.exists() or args.force:
        http_download(hit["url"], dest)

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

    if args.json:
        print(json.dumps({"path": str(dest), "id": hit["id"], "source": hit.get("source"), "license": hit.get("license")}, indent=2))
    else:
        print(dest)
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

    sub.add_parser("sources", help="List available asset sources and API key status")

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
    g.add_argument("id", help="Asset ID returned by search (e.g. pexels:123456, nasa:..., wikimedia:...)")
    g.add_argument("--out-dir", required=True, help="Directory to save downloaded media and SOURCES.md")
    g.add_argument("--name", default=None, help="Optional output filename stem")
    g.add_argument("--force", action="store_true", help="Re-download even if destination exists")
    g.add_argument("--json", action="store_true", help="Print JSON result")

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
        if args.cmd == "cache":
            return cmd_cache(args)
        parser.error("Unknown command")
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

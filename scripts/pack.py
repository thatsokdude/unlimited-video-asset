#!/usr/bin/env python3
"""Triple A Studio — One-command shot-list & topic asset pack builder (stdlib only).

Downloads a balanced, deduplicated, license-tracked pack of videos, photos,
sound effects, music, and SVG icons into clean subfolders with automatic
fallback when any candidate URL fails, plus PACK.json, SOURCES.json, SOURCES.md,
and YouTube-ready CREDITS.txt.

Examples:
  pack.py --topic "space exploration" --out-dir ./space-pack --per-shot 2
  pack.py "ocean sunset:video, rain thunder:audio, ambient:music, map:photo, arrow:icon" --out-dir ./pack
  pack.py @examples/shotlist-documentary.txt --out-dir ./doc-pack --commercial-only --json
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import sys
import threading
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import assets as assets_mod
from _common import format_credits

SUBDIRS = {
    "video": "videos",
    "photo": "photos",
    "audio": "audio",
    "music": "music",
    "icon": "icons",
}
VALID_KINDS = set(SUBDIRS)


def _normalize_kind(raw: str | None, fallback: str = "video") -> str:
    k = (raw or fallback).strip().lower()
    aliases = {
        "vid": "video",
        "videos": "video",
        "broll": "video",
        "b-roll": "video",
        "footage": "video",
        "clip": "video",
        "img": "photo",
        "image": "photo",
        "images": "photo",
        "photos": "photo",
        "texture": "photo",
        "sfx": "audio",
        "sound": "audio",
        "sounds": "audio",
        "foley": "audio",
        "bgm": "music",
        "track": "music",
        "song": "music",
        "icons": "icon",
        "svg": "icon",
    }
    k = aliases.get(k, k)
    if k not in VALID_KINDS:
        raise ValueError(f"Unsupported asset kind '{raw}'. Valid: {', '.join(sorted(VALID_KINDS))}")
    return k


def _parse_single_shot(line: str, default_count: int = 1) -> dict[str, Any]:
    text = line.strip()
    count = max(1, int(default_count))
    kind = "video"
    query = text

    if "|" in text:
        parts = [p.strip() for p in text.split("|")]
        query = parts[0]
        if len(parts) >= 2 and parts[1]:
            kind = _normalize_kind(parts[1])
        if len(parts) >= 3 and parts[2]:
            count = max(1, int(parts[2]))
    elif ":" in text:
        left, right = text.rsplit(":", 1)
        if right.strip().lower() in VALID_KINDS or right.strip().lower() in (
            "vid", "videos", "broll", "b-roll", "footage", "clip", "img", "image", "images", "photos",
            "texture", "sfx", "sound", "sounds", "foley", "bgm", "track", "song", "icons", "svg",
        ):
            query = left.strip()
            kind = _normalize_kind(right)

    if not query:
        raise ValueError(f"Empty shot query in '{line}'")
    return {"query": query, "kind": kind, "count": count}


def parse_shotlist(spec: str, default_count: int = 2) -> list[dict[str, Any]]:
    """Parse inline comma/semicolon shot-list specs or @file.txt into normalized shots."""
    raw = (spec or "").strip()
    if not raw:
        return []
    if raw.startswith("@"):
        path = Path(raw[1:]).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"Shot-list file not found: {path}")
        shots: list[dict[str, Any]] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            clean = line.strip()
            if not clean or clean.startswith("#"):
                continue
            shots.append(_parse_single_shot(clean, default_count=default_count))
        return shots

    parts: list[str] = []
    for chunk in raw.replace(";", "\n").replace(",", "\n").splitlines():
        clean = chunk.strip()
        if clean:
            parts.append(clean)
    return [_parse_single_shot(p, default_count=default_count) for p in parts]


def expand_topic(topic: str, per_shot: int = 2) -> list[dict[str, Any]]:
    """Auto-expand a single topic into a balanced 5-bucket creator starter asset pack."""
    t = (topic or "").strip()
    if not t:
        raise ValueError("Topic cannot be empty")
    n = max(1, int(per_shot))
    return [
        {"query": t, "kind": "video", "count": n},
        {"query": t, "kind": "photo", "count": n},
        {"query": t, "kind": "music", "count": 1},
        {"query": t, "kind": "audio", "count": 1},
        {"query": t, "kind": "icon", "count": 2},
    ]


def build_pack(
    shots: list[dict[str, Any]],
    out_dir: Path,
    *,
    source: str = "auto",
    orientation: str = "any",
    commercial_only: bool = False,
    per_shot: int = 2,
    workers: int = 4,
    force: bool = False,
) -> dict[str, Any]:
    """Search and download a deduplicated multi-type asset pack with automatic fallback."""
    if not shots:
        raise ValueError("No shots provided. Pass a shot-list spec, @file.txt, or --topic.")

    root = Path(out_dir).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    max_workers = max(1, min(int(workers or 4), 8))

    normalized: list[dict[str, Any]] = []
    for s in shots:
        normalized.append({
            "query": str(s["query"]).strip(),
            "kind": _normalize_kind(s.get("kind", "video")),
            "count": max(1, int(s.get("count", per_shot))),
        })

    # Phase 1: parallel search across all shots (fetch extra candidates for fallback)
    def _search_one(shot: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        fetch_n = min(15, max(shot["count"] * 3, 4))
        try:
            res = assets_mod.search_assets(
                shot["query"],
                kind=shot["kind"],
                source=source,
                orientation=orientation,
                commercial_only=commercial_only,
                n=fetch_n,
            )
            return shot, res
        except Exception as exc:
            return shot, {"hits": [], "sources": [], "warnings": [], "errors": [str(exc)]}

    search_results: list[tuple[dict[str, Any], dict[str, Any]]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(max_workers, len(normalized))) as pool:
        search_results = list(pool.map(_search_one, normalized))

    # Phase 2: download unique assets per shot with fallback on failure/empty/duplicate
    seen_urls: set[str] = set()
    seen_sha: set[str] = set()
    seen_lock = threading.Lock()
    pack_shots: list[dict[str, Any]] = []
    all_downloaded: list[dict[str, Any]] = []
    all_failed: list[dict[str, str]] = []

    def _download_shot(item: tuple[dict[str, Any], dict[str, Any]]) -> dict[str, Any]:
        shot, res = item
        kind = shot["kind"]
        target_dir = root / SUBDIRS[kind]
        target_dir.mkdir(parents=True, exist_ok=True)
        hits = res.get("hits") or []
        got: list[dict[str, Any]] = []
        failed_attempts: list[dict[str, str]] = []

        for hit in hits:
            if len(got) >= shot["count"]:
                break
            url = str(hit.get("url") or "")
            if url:
                with seen_lock:
                    if url in seen_urls:
                        continue
                    seen_urls.add(url)
            try:
                dl = assets_mod.download_cached_asset(
                    hit["id"],
                    target_dir,
                    force=force,
                    sources_root=root,
                    hit_override=hit,
                )
                digest = dl.get("sha256") or ""
                with seen_lock:
                    if dl.get("deduplicated") or (digest and digest in seen_sha):
                        continue
                    if digest:
                        seen_sha.add(digest)
                got.append(dl)
            except Exception as exc:
                failed_attempts.append({"id": str(hit.get("id")), "error": str(exc)})

        return {
            "query": shot["query"],
            "kind": kind,
            "requested": shot["count"],
            "downloaded_count": len(got),
            "downloaded": got,
            "failed_attempts": failed_attempts,
            "search_errors": res.get("errors") or [],
        }

    with concurrent.futures.ThreadPoolExecutor(max_workers=min(max_workers, len(search_results))) as pool:
        pack_shots = list(pool.map(_download_shot, search_results))

    for ps in pack_shots:
        all_downloaded.extend(ps["downloaded"])
        all_failed.extend(ps["failed_attempts"])

    credits_yt = ""
    if (root / "SOURCES.json").is_file():
        try:
            credits_yt = format_credits(root, fmt="youtube")
            (root / "CREDITS.txt").write_text(credits_yt + "\n", encoding="utf-8")
        except Exception:
            pass

    summary = {
        "out_dir": str(root),
        "shots_total": len(pack_shots),
        "downloaded_total": len(all_downloaded),
        "failed_attempts_total": len(all_failed),
        "commercial_only": commercial_only,
        "orientation": orientation,
        "shots": pack_shots,
        "credits_file": str(root / "CREDITS.txt") if credits_yt else None,
        "sources_file": str(root / "SOURCES.json") if (root / "SOURCES.json").is_file() else None,
    }
    (root / "PACK.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("shots", nargs="?", default=None, help="Inline shot-list ('q1:video, q2:audio') or @file.txt")
    p.add_argument("--topic", default=None, help="Auto-expand a single topic into videos, photos, music, SFX & icons")
    p.add_argument("--out-dir", required=True, help="Output folder for the asset pack")
    p.add_argument("--per-shot", type=int, default=2, help="Default count per shot (default: 2)")
    p.add_argument("--source", default="auto", help="Comma-separated source filter or 'auto'")
    p.add_argument("--orientation", default="any", choices=["any", "landscape", "portrait", "square"])
    p.add_argument("--commercial-only", "--safe", action="store_true", dest="commercial_only", help="Only download commercial-safe licenses")
    p.add_argument("--workers", type=int, default=4, help="Parallel search/download workers (default: 4, max: 8)")
    p.add_argument("--force", action="store_true", help="Re-download existing files")
    p.add_argument("--json", action="store_true", help="Print JSON summary")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.topic:
            shots = expand_topic(args.topic, per_shot=args.per_shot)
            if args.shots:
                shots.extend(parse_shotlist(args.shots, default_count=args.per_shot))
        elif args.shots:
            shots = parse_shotlist(args.shots, default_count=args.per_shot)
        else:
            parser.error("Provide either a shot-list spec/@file.txt or --topic.")
            return 2

        summary = build_pack(
            shots,
            Path(args.out_dir),
            source=args.source,
            orientation=args.orientation,
            commercial_only=args.commercial_only,
            per_shot=args.per_shot,
            workers=args.workers,
            force=args.force,
        )
        if args.json:
            print(json.dumps(summary, indent=2))
        else:
            print(f"Asset pack ready: {summary['out_dir']} ({summary['downloaded_total']} files across {summary['shots_total']} shots)")
            for ps in summary["shots"]:
                print(f"  - [{ps['kind']:<5}] {ps['query']}: {ps['downloaded_count']}/{ps['requested']}")
            if summary.get("credits_file"):
                print(f"Credits: {summary['credits_file']}")
        return 0 if summary["downloaded_total"] > 0 else 1
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

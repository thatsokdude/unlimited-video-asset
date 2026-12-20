#!/usr/bin/env python3
"""Unit tests for scripts/pack.py and _common.audit_sources() (Triple A Studio v4.0)."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest import mock

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import _common  # noqa: E402
import assets  # noqa: E402
import pack  # noqa: E402


def test_parse_shotlist_and_expand_topic(tmp_path: Path) -> None:
    inline = pack.parse_shotlist("ocean sunset:video, rain thunder:audio; ambient:music, map:photo, arrow:icon")
    assert [(s["query"], s["kind"]) for s in inline] == [
        ("ocean sunset", "video"),
        ("rain thunder", "audio"),
        ("ambient", "music"),
        ("map", "photo"),
        ("arrow", "icon"),
    ]

    shot_file = tmp_path / "shots.txt"
    shot_file.write_text(
        "# comment line\n"
        "\n"
        "aerial city | video | 3\n"
        "wood texture | photo | 1\n"
        "camera:icon\n",
        encoding="utf-8",
    )
    from_file = pack.parse_shotlist(f"@{shot_file}", default_count=2)
    assert from_file == [
        {"query": "aerial city", "kind": "video", "count": 3},
        {"query": "wood texture", "kind": "photo", "count": 1},
        {"query": "camera", "kind": "icon", "count": 2},
    ]

    topic_shots = pack.expand_topic("space exploration", per_shot=2)
    assert len(topic_shots) == 5
    assert {s["kind"] for s in topic_shots} == {"video", "photo", "music", "audio", "icon"}


def test_build_pack_subfolders_fallback_and_sha256_dedup(tmp_path: Path) -> None:
    out_dir = tmp_path / "my-pack"

    def fake_search(query: str, *, kind: str = "video", **_kwargs):
        if kind == "video":
            return {
                "hits": [
                    {"id": "pt:bad", "source": "PeerTube", "kind": "video", "title": "Bad", "url": "https://x/bad.mp4", "author": "A", "page": "p0", "license": "CC BY 4.0", "needs_license_review": False},
                    {"id": "nasa:dup1", "source": "NASA", "kind": "video", "title": "Dup1", "url": "https://x/dup1.mp4", "author": "NASA", "page": "p1", "license": "Public Domain", "needs_license_review": False},
                    {"id": "nasa:dup2", "source": "NASA", "kind": "video", "title": "Dup2", "url": "https://x/dup2.mp4", "author": "NASA", "page": "p2", "license": "Public Domain", "needs_license_review": False},
                    {"id": "nasa:ok2", "source": "NASA", "kind": "video", "title": "OK2", "url": "https://x/ok2.mp4", "author": "NASA", "page": "p3", "license": "Public Domain", "needs_license_review": False},
                ],
                "sources": ["peertube", "nasa"],
                "warnings": [],
                "errors": [],
            }
        return {
            "hits": [
                {"id": f"src:{kind}", "source": "Iconify" if kind == "icon" else "Test", "kind": kind, "title": f"{kind}-title", "url": f"https://x/{kind}.{'svg' if kind == 'icon' else 'jpg' if kind == 'photo' else 'mp3'}", "author": "Tester", "page": f"p-{kind}", "license": "CC0 Public Domain", "needs_license_review": False},
            ],
            "sources": ["test"],
            "warnings": [],
            "errors": [],
        }

    def fake_dl(url: str, dest: Path, **_kwargs):
        dest.parent.mkdir(parents=True, exist_ok=True)
        if "bad.mp4" in url:
            # Simulate empty file -> pack must fall back cleanly
            dest.write_bytes(b"")
            return dest
        if "dup1.mp4" in url or "dup2.mp4" in url:
            # Identical bytes -> SHA-256 deduplication skips dup2 and fetches ok2
            dest.write_bytes(b"IDENTICAL-VIDEO-BYTES")
            return dest
        dest.write_bytes(f"bytes-for-{url}".encode("utf-8"))
        return dest

    shots = [
        {"query": "earth", "kind": "video", "count": 2},
        {"query": "map", "kind": "photo", "count": 1},
        {"query": "rain", "kind": "audio", "count": 1},
        {"query": "ambient", "kind": "music", "count": 1},
        {"query": "camera", "kind": "icon", "count": 1},
    ]

    with mock.patch.object(assets, "search_assets", side_effect=fake_search), mock.patch.object(assets, "http_download", side_effect=fake_dl):
        summary = pack.build_pack(shots, out_dir, workers=2)

    assert summary["downloaded_total"] == 6
    assert (out_dir / "videos").is_dir()
    assert (out_dir / "photos").is_dir()
    assert (out_dir / "audio").is_dir()
    assert (out_dir / "music").is_dir()
    assert (out_dir / "icons").is_dir()
    assert (out_dir / "PACK.json").is_file()
    assert (out_dir / "SOURCES.json").is_file()
    assert (out_dir / "SOURCES.md").is_file()
    assert (out_dir / "CREDITS.txt").is_file()

    vid_ids = [d["id"] for d in summary["shots"][0]["downloaded"]]
    assert vid_ids == ["nasa:dup1", "nasa:ok2"]
    assert len(summary["shots"][0]["failed_attempts"]) == 1


def test_audit_sources_classifications_and_missing(tmp_path: Path) -> None:
    broll = tmp_path / "broll"
    broll.mkdir()
    (broll / "cc0.jpg").write_bytes(b"cc0")
    (broll / "ccby.mp3").write_bytes(b"ccby")
    (broll / "review.mp4").write_bytes(b"rev")
    (broll / "empty.mp4").write_bytes(b"")

    (broll / "SOURCES.json").write_text(json.dumps([
        {"file": "cc0.jpg", "id": "polyhaven:1", "source": "Poly Haven", "title": "Wood", "author": "PH", "license": "CC0 1.0 Public Domain", "needs_license_review": False},
        {"file": "ccby.mp3", "id": "ccmixter:2", "source": "ccMixter", "title": "Drift", "author": "Artist", "license": "Creative Commons Attribution 3.0", "needs_license_review": False},
        {"file": "review.mp4", "id": "url:3", "source": "example.com", "title": "Clip", "author": "Site", "license": "Direct URL — verify license before publishing", "needs_license_review": True},
        {"file": "empty.mp4", "id": "nasa:4", "source": "NASA", "title": "Empty", "author": "NASA", "license": "Public Domain", "needs_license_review": False},
        {"file": "missing.mp4", "id": "nasa:5", "source": "NASA", "title": "Missing", "author": "NASA", "license": "Public Domain", "needs_license_review": False},
    ]), encoding="utf-8")

    audit = _common.audit_sources(broll)
    assert audit["total"] == 5
    assert audit["public_domain_cc0_count"] == 1
    assert audit["attribution_required_count"] == 1
    assert audit["needs_review_count"] == 1
    assert audit["missing_count"] == 2
    assert audit["ok"] is False
    assert "Footage & Asset Credits:" in audit["credits_youtube"]

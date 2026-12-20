#!/usr/bin/env python3
"""Unit tests for scripts/assets.py and scripts/_common.py (v2.0)."""
from __future__ import annotations

import json
import sys
import time
import urllib.error
from pathlib import Path
from unittest import mock

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import _common  # noqa: E402
import assets  # noqa: E402


def test_resolve_sources_works_with_zero_api_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in ("PEXELS_API_KEY", "PIXABAY_API_KEY", "UNSPLASH_ACCESS_KEY"):
        monkeypatch.delenv(var, raising=False)

    active, warnings = assets.resolve_sources("auto", "video")
    assert warnings == []
    assert set(active) == {"wikimedia", "nasa", "archive"}

    active_photo, _ = assets.resolve_sources("auto", "photo")
    assert set(active_photo) == {"wikimedia", "nasa"}


def test_resolve_sources_includes_keyed_when_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PEXELS_API_KEY", "dummy-pexels")
    monkeypatch.delenv("PIXABAY_API_KEY", raising=False)
    monkeypatch.setenv("UNSPLASH_ACCESS_KEY", "dummy-unsplash")

    active_v, _ = assets.resolve_sources("auto", "video")
    assert "pexels" in active_v
    assert "unsplash" not in active_v
    assert "wikimedia" in active_v

    active_p, _ = assets.resolve_sources("auto", "photo")
    assert "pexels" in active_p
    assert "unsplash" in active_p


def test_wikimedia_pre_cap_orientation_filtering() -> None:
    fake_payload = {
        "query": {
            "pages": {
                "1": {
                    "title": "File:Portrait.webm",
                    "imageinfo": [{"url": "https://upload.wikimedia.org/p.webm", "mime": "video/webm", "width": 720, "height": 1280, "extmetadata": {"LicenseShortName": {"value": "CC0"}}}],
                },
                "2": {
                    "title": "File:Landscape.webm",
                    "imageinfo": [{"url": "https://upload.wikimedia.org/l.webm", "mime": "video/webm", "width": 1280, "height": 720, "extmetadata": {"LicenseShortName": {"value": "CC BY 4.0"}}}],
                },
            }
        }
    }
    with mock.patch.object(assets, "http_json", return_value=fake_payload):
        res = assets.search_wikimedia("city", "video", n=1, orientation="landscape")
    assert len(res) == 1
    assert res[0]["id"] == "wikimedia:2"
    assert res[0]["orientation"] == "landscape"


def test_parallel_search_preview_and_deduplicated_download(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("UVA_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("PEXELS_API_KEY", "test-key")
    monkeypatch.delenv("PIXABAY_API_KEY", raising=False)
    monkeypatch.delenv("UNSPLASH_ACCESS_KEY", raising=False)

    def fake_http_json(url: str, headers=None, timeout=30):
        if "api.pexels.com/videos/search" in url:
            return {
                "videos": [{
                    "id": 999,
                    "width": 1920,
                    "height": 1080,
                    "duration": 8,
                    "url": "https://www.pexels.com/video/night-city-999/",
                    "image": "https://images.pexels.com/thumb.jpg",
                    "user": {"name": "Jane Doe"},
                    "video_files": [{"width": 1920, "height": 1080, "link": "https://cdn.pexels.com/999.mp4"}],
                }]
            }
        if "commons.wikimedia.org" in url:
            return {
                "query": {
                    "pages": {
                        "42": {
                            "title": "File:City_Timelapse.webm",
                            "imageinfo": [{
                                "url": "https://upload.wikimedia.org/city.webm",
                                "thumburl": "https://upload.wikimedia.org/city_thumb.jpg",
                                "mime": "video/webm",
                                "width": 1280,
                                "height": 720,
                                "duration": 12.4,
                                "descriptionurl": "https://commons.wikimedia.org/wiki/File:City_Timelapse.webm",
                                "extmetadata": {
                                    "LicenseShortName": {"value": "CC BY-SA 4.0"},
                                    "Artist": {"value": "<a href='#'>Alex Wiki</a>"},
                                },
                            }],
                        }
                    }
                }
            }
        if "images-api.nasa.gov/search" in url:
            return {
                "collection": {
                    "items": [{
                        "href": "https://images-assets.nasa.gov/video/NHQ_001/collection.json",
                        "data": [{"nasa_id": "NHQ_001", "title": "Earth Orbit", "center": "JSC"}],
                        "links": [{"rel": "preview", "href": "https://images-assets.nasa.gov/preview.jpg"}],
                    }]
                }
            }
        if "collection.json" in url:
            return ["https://images-assets.nasa.gov/video/NHQ_001/NHQ_001~medium.mp4"]
        raise AssertionError(f"Unexpected URL: {url}")

    def fake_download(url: str, dest: Path, headers=None, timeout=120):
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"fake-bytes")
        return dest

    with mock.patch.object(assets, "http_json", side_effect=fake_http_json), \
         mock.patch.object(assets, "http_download", side_effect=fake_download):
        rc = assets.main(["search", "city earth", "--type", "video", "--source", "pexels,wikimedia,nasa", "--orientation", "landscape", "--min-duration", "5"])
        assert rc == 0

        thumb = tmp_path / "preview.jpg"
        assert assets.main(["preview", "wikimedia:42", "--out", str(thumb)]) == 0
        assert thumb.is_file()

        out_dir = tmp_path / "broll"
        assert assets.main(["get", "pexels:999", "--out-dir", str(out_dir)]) == 0
        assert assets.main(["get", "pexels:999", "--out-dir", str(out_dir)]) == 0
        assert assets.main(["get", "wikimedia:42", "--out-dir", str(out_dir)]) == 0
        assert assets.main(["get", "nasa:NHQ_001", "--out-dir", str(out_dir)]) == 0

    sources_json = json.loads((out_dir / "SOURCES.json").read_text())
    assert len(sources_json) == 3

    yt_credits = _common.format_credits(out_dir, fmt="youtube")
    assert "Footage & Asset Credits:" in yt_credits
    assert "Jane Doe" in yt_credits and "Alex Wiki" in yt_credits and "NASA" in yt_credits

    md_credits = _common.format_credits(out_dir, fmt="markdown")
    assert "## Footage & Asset Credits" in md_credits

    js_credits = json.loads(_common.format_credits(out_dir, fmt="json"))
    assert js_credits["count"] == 3 and js_credits["needs_review"] == []


def test_cache_ttl_pruning_and_clear(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    monkeypatch.setenv("UVA_CACHE_DIR", str(tmp_path / "cache"))
    stale_ts = time.time() - assets.CACHE_TTL_SECONDS - 60
    fresh_ts = time.time()
    assets.save_cache({
        "old:1": {"id": "old:1", "_cached_at": stale_ts},
        "new:2": {"id": "new:2", "_cached_at": fresh_ts},
    })
    loaded = assets.load_cache()
    assert "old:1" not in loaded
    assert "new:2" in loaded

    assert assets.main(["cache", "--stats"]) == 0
    stats = json.loads(capsys.readouterr().out)
    assert stats["entries"] == 1

    assert assets.main(["cache", "--clear"]) == 0
    assert assets.load_cache() == {}


def test_http_json_retries_on_429_and_succeeds() -> None:
    class FakeResp:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def read(self):
            return b'{"ok": true}'

    err_429 = urllib.error.HTTPError("https://example.com/api", 429, "Too Many Requests", {"Retry-After": "0"}, None)
    with mock.patch("urllib.request.urlopen", side_effect=[err_429, FakeResp()]) as m_open, \
         mock.patch("time.sleep"):
        result = _common.http_json("https://example.com/api", max_retries=3)
    assert result == {"ok": True}
    assert m_open.call_count == 2


def test_filter_hits_duration_and_orientation() -> None:
    hits = [
        {"id": "1", "orientation": "landscape", "duration": 2.0},
        {"id": "2", "orientation": "landscape", "duration": 8.0},
        {"id": "3", "orientation": "portrait", "duration": 8.0},
    ]
    res = assets.filter_hits(hits, orientation="landscape", min_duration=4.0, max_duration=10.0)
    assert [r["id"] for r in res] == ["2"]


def test_extract_duration_and_escape_drawtext() -> None:
    assert _common.extract_duration({"format": {"duration": "N/A"}, "streams": [{"codec_type": "video", "tags": {"DURATION": "00:01:05.500"}}]}) == pytest.approx(65.5)
    escaped = _common.escape_drawtext("NASA: Apollo '11', part; 1")
    assert "\\:" in escaped and "\\," in escaped and "\\;" in escaped and "Apollo" in escaped

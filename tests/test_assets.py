#!/usr/bin/env python3
"""Unit tests for scripts/assets.py (10 sources, fetch-url, batch-get) and scripts/_common.py."""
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
    for var in assets.STOCK_ENV_VARS.values():
        monkeypatch.delenv(var, raising=False)

    active_v, warnings = assets.resolve_sources("auto", "video")
    assert warnings == []
    assert set(active_v) == {"wikimedia", "nasa", "archive"}

    active_p, _ = assets.resolve_sources("auto", "photo")
    assert set(active_p) == {"wikimedia", "nasa", "archive", "artic", "cleveland"}

    active_a, _ = assets.resolve_sources("auto", "audio")
    assert set(active_a) == {"wikimedia", "nasa", "archive"}


def test_resolve_sources_includes_keyed_when_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PEXELS_API_KEY", "dummy-pexels")
    monkeypatch.setenv("UNSPLASH_ACCESS_KEY", "dummy-unsplash")
    monkeypatch.setenv("FREESOUND_API_KEY", "dummy-freesound")
    monkeypatch.setenv("GIPHY_API_KEY", "dummy-giphy")
    monkeypatch.delenv("PIXABAY_API_KEY", raising=False)

    active_v, _ = assets.resolve_sources("auto", "video")
    assert {"pexels", "giphy", "wikimedia", "nasa", "archive"} <= set(active_v)
    assert "unsplash" not in active_v

    active_p, _ = assets.resolve_sources("auto", "photo")
    assert {"pexels", "unsplash", "artic", "cleveland", "archive"} <= set(active_p)

    active_a, _ = assets.resolve_sources("auto", "audio")
    assert {"freesound", "wikimedia", "nasa", "archive"} <= set(active_a)


def test_artic_cleveland_freesound_giphy_and_archive_photo_parsers() -> None:
    with mock.patch.object(assets, "http_json", return_value={
        "config": {"iiif_url": "https://www.artic.edu/iiif/2"},
        "data": [{
            "id": 889,
            "title": "Storm",
            "image_id": "abc-123",
            "artist_display": "Jules",
            "is_public_domain": True,
            "thumbnail": {"width": 1200, "height": 800},
        }],
    }):
        res_artic = assets.search_artic("ocean", "photo", n=2, orientation="landscape")
    assert len(res_artic) == 1
    assert res_artic[0]["id"] == "artic:889"
    assert res_artic[0]["needs_license_review"] is False
    assert "/iiif/2/abc-123/full/843,/0/default.jpg" in res_artic[0]["url"]

    with mock.patch.object(assets, "http_json", return_value={
        "data": [{
            "id": 148671,
            "title": "Ocean Scroll",
            "url": "https://clevelandart.org/art/1976.13",
            "creators": [{"description": "Zhao Qi"}],
            "images": {"web": {"url": "https://cdn.cma/web.jpg", "width": "1200", "height": "800"}},
        }],
    }):
        res_cma = assets.search_cleveland("ocean", "photo", n=2, orientation="landscape")
    assert len(res_cma) == 1
    assert res_cma[0]["id"] == "cleveland:148671"
    assert res_cma[0]["author"] == "Zhao Qi"

    with mock.patch.object(assets, "http_json", return_value={
        "results": [{
            "id": 55,
            "name": "Rain Thunder",
            "username": "soundguy",
            "duration": 14.2,
            "license": "http://creativecommons.org/publicdomain/zero/1.0/",
            "url": "https://freesound.org/s/55/",
            "previews": {"preview-hq-mp3": "https://cdn.freesound.org/55.mp3"},
        }],
    }), mock.patch.dict("os.environ", {"FREESOUND_API_KEY": "k"}):
        res_fs = assets.search_freesound("rain", "audio", n=2)
    assert len(res_fs) == 1 and res_fs[0]["id"] == "freesound:55"
    assert res_fs[0]["url"].endswith(".mp3")

    with mock.patch.object(assets, "http_json", return_value={
        "data": [{
            "id": "gif1",
            "title": "Clapping",
            "url": "https://giphy.com/gifs/gif1",
            "username": "gipher",
            "images": {
                "original_mp4": {"mp4": "https://media.giphy.com/gif1.mp4", "width": "480", "height": "360"},
                "fixed_width_small_still": {"url": "https://media.giphy.com/gif1.jpg"},
            },
        }],
    }), mock.patch.dict("os.environ", {"GIPHY_API_KEY": "k"}):
        res_gp = assets.search_giphy("clap", "video", n=2)
    assert len(res_gp) == 1 and res_gp[0]["id"] == "giphy:gif1"
    assert res_gp[0]["needs_license_review"] is True

    # Archive photo picker skips *_thumb.jpg and picks the largest real photo
    picked = assets._pick_archive_file([
        {"name": "pic_thumb.jpg", "size": "999999"},
        {"name": "__ia_thumb.jpg", "size": "999999"},
        {"name": "real_small.jpg", "size": "1000"},
        {"name": "real_full.JPG", "size": "500000"},
    ], "photo")
    assert picked is not None and picked["name"] == "real_full.JPG"


def test_fetch_direct_url_and_html_rejection(tmp_path: Path) -> None:
    out_dir = tmp_path / "broll"

    def fake_checked_ok(url: str, dest: Path, **_kwargs):
        dest.write_bytes(b"mp4bytes")
        return dest, "video/mp4"

    with mock.patch.object(assets, "http_download_checked", side_effect=fake_checked_ok):
        res = assets.fetch_direct_url("https://cdn.example.com/clip", out_dir, name="myclip", license_text="CC0 1.0")
    assert res["path"].endswith("myclip.mp4")
    assert res["needs_license_review"] is False
    assert (out_dir / "SOURCES.json").is_file()

    # Reject HTML response cleanly
    class HtmlResp:
        headers = {"Content-Type": "text/html; charset=utf-8"}
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False

    with mock.patch("urllib.request.urlopen", return_value=HtmlResp()):
        with pytest.raises(ValueError, match="HTML"):
            _common.http_download_checked("https://example.com/page", tmp_path / "bad.mp4", reject_html=True)
    assert not (tmp_path / "bad.mp4").exists()


def test_batch_get_parallel_and_thread_safe(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    monkeypatch.setenv("UVA_CACHE_DIR", str(tmp_path / "cache"))
    assets.save_cache({
        "nasa:1": {"id": "nasa:1", "source": "NASA", "kind": "video", "title": "A", "url": "https://x/1.mp4", "author": "NASA", "page": "p1", "license": "PD", "needs_license_review": False, "_cached_at": time.time()},
        "wikimedia:2": {"id": "wikimedia:2", "source": "Wikimedia Commons", "kind": "video", "title": "B", "url": "https://x/2.webm", "author": "W", "page": "p2", "license": "CC BY", "needs_license_review": False, "_cached_at": time.time()},
    })
    out_dir = tmp_path / "broll"

    def fake_dl(url: str, dest: Path, headers=None, timeout=120):
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"ok")
        return dest

    with mock.patch.object(assets, "http_download", side_effect=fake_dl):
        rc = assets.main(["batch-get", "nasa:1", "wikimedia:2", "missing:9", "--out-dir", str(out_dir), "--json"])
    assert rc == 0
    report = json.loads(capsys.readouterr().out)
    assert len(report["downloaded"]) == 2
    assert len(report["failed"]) == 1
    sources = json.loads((out_dir / "SOURCES.json").read_text())
    assert {s["id"] for s in sources} == {"nasa:1", "wikimedia:2"}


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


def test_cache_ttl_pruning_and_clear(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    monkeypatch.setenv("UVA_CACHE_DIR", str(tmp_path / "cache"))
    assets.save_cache({
        "old:1": {"id": "old:1", "_cached_at": time.time() - assets.CACHE_TTL_SECONDS - 60},
        "new:2": {"id": "new:2", "_cached_at": time.time()},
    })
    loaded = assets.load_cache()
    assert "old:1" not in loaded and "new:2" in loaded

    assert assets.main(["cache", "--stats"]) == 0
    assert json.loads(capsys.readouterr().out)["entries"] == 1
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
    with mock.patch("urllib.request.urlopen", side_effect=[err_429, FakeResp()]) as m_open, mock.patch("time.sleep"):
        result = _common.http_json("https://example.com/api", max_retries=3)
    assert result == {"ok": True}
    assert m_open.call_count == 2


def test_extract_duration_and_escape_drawtext() -> None:
    assert _common.extract_duration({"format": {"duration": "N/A"}, "streams": [{"codec_type": "video", "tags": {"DURATION": "00:01:05.500"}}]}) == pytest.approx(65.5)
    escaped = _common.escape_drawtext("NASA: Apollo '11', part; 1")
    assert "\\:" in escaped and "\\," in escaped and "\\;" in escaped and "Apollo" in escaped

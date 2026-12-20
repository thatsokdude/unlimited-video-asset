#!/usr/bin/env python3
"""Unit tests for scripts/assets.py (15 sources, 5 types, ranking, dedup, fetch-url) and _common.py."""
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
    assert set(active_v) == {"wikimedia", "nasa", "archive", "peertube"}

    active_p, _ = assets.resolve_sources("auto", "photo")
    assert set(active_p) == {"wikimedia", "nasa", "archive", "artic", "cleveland", "inaturalist", "polyhaven"}

    active_a, _ = assets.resolve_sources("auto", "audio")
    assert set(active_a) == {"wikimedia", "nasa", "archive", "inaturalist", "ccmixter"}

    active_m, _ = assets.resolve_sources("auto", "music")
    assert set(active_m) == {"wikimedia", "archive", "ccmixter"}

    active_i, _ = assets.resolve_sources("auto", "icon")
    assert set(active_i) == {"iconify"}


def test_resolve_sources_includes_keyed_when_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PEXELS_API_KEY", "dummy-pexels")
    monkeypatch.setenv("UNSPLASH_ACCESS_KEY", "dummy-unsplash")
    monkeypatch.setenv("FREESOUND_API_KEY", "dummy-freesound")
    monkeypatch.setenv("GIPHY_API_KEY", "dummy-giphy")
    monkeypatch.delenv("PIXABAY_API_KEY", raising=False)

    active_v, _ = assets.resolve_sources("auto", "video")
    assert {"pexels", "giphy", "wikimedia", "nasa", "archive", "peertube"} <= set(active_v)
    assert "unsplash" not in active_v

    active_p, _ = assets.resolve_sources("auto", "photo")
    assert {"pexels", "unsplash", "artic", "cleveland", "inaturalist", "polyhaven"} <= set(active_p)

    active_a, _ = assets.resolve_sources("auto", "audio")
    assert {"freesound", "wikimedia", "nasa", "archive", "inaturalist", "ccmixter"} <= set(active_a)

    active_m, _ = assets.resolve_sources("auto", "music")
    assert {"freesound", "ccmixter", "wikimedia", "archive"} <= set(active_m)


def test_new_five_zero_key_source_parsers() -> None:
    # PeerTube (files + streamingPlaylists)
    def fake_pt(url: str, **_kwargs):
        if "sepiasearch.org" in url:
            return {
                "data": [
                    {"uuid": "u111111111111", "name": "Ocean 1", "duration": 20, "url": "https://video.blender.org/videos/watch/u111111111111", "thumbnailUrl": "https://t/1.jpg", "licence": {"label": "Attribution"}, "account": {"displayName": "Blender"}},
                    {"uuid": "u222222222222", "name": "Ocean 2", "duration": 30, "url": "https://tube.example/videos/watch/u222222222222", "thumbnailUrl": "https://t/2.jpg", "licence": {"label": "Public Domain"}, "account": {"name": "PD"}},
                ]
            }
        if "video.blender.org" in url:
            return {"files": [{"resolution": {"id": 1080}, "fileDownloadUrl": "https://video.blender.org/dl/1080.mp4"}]}
        return {"streamingPlaylists": [{"files": [{"resolution": {"id": 720}, "fileDownloadUrl": "https://tube.example/hls/720.mp4"}]}]}

    with mock.patch.object(assets, "http_json", side_effect=fake_pt):
        pt_hits = assets.search_peertube("ocean", "video", n=2)
    assert len(pt_hits) == 2
    assert pt_hits[0]["url"].endswith("1080.mp4") and pt_hits[0]["needs_license_review"] is False
    assert pt_hits[1]["url"].endswith("720.mp4") and "CC0" in pt_hits[1]["license"]

    # iNaturalist photo + audio
    with mock.patch.object(assets, "http_json", return_value={
        "results": [{
            "id": 99,
            "species_guess": "Eagle",
            "uri": "https://www.inaturalist.org/observations/99",
            "photos": [{"id": 123, "license_code": "cc0", "attribution": "Jane", "url": "https://inat.s3/photos/123/square.jpg", "original_dimensions": {"width": 1600, "height": 900}}],
            "sounds": [{"id": 456, "license_code": "cc-by", "attribution": "Bob", "file_url": "https://inat.s3/sounds/456.wav"}],
        }]
    }):
        in_p = assets.search_inaturalist("eagle", "photo", n=2)
        in_a = assets.search_inaturalist("eagle", "audio", n=2)
    assert in_p[0]["url"].endswith("large.jpg") and in_p[0]["orientation"] == "landscape"
    assert in_a[0]["url"].endswith(".wav") and in_a[0]["id"] == "inaturalist:s456"

    # Poly Haven HDRI + texture
    with mock.patch.object(assets, "_POLYHAVEN_CACHE", {
        "hdris": {"wood_studio": {"name": "Wood Studio", "tags": ["wood", "indoor"], "categories": ["studio"], "authors": {"PH": ""}}},
        "textures": {"oak_wood_01": {"name": "Oak Wood", "tags": ["wood", "planks"], "categories": ["wood"], "authors": {"PH": ""}}},
    }):
        def fake_ph(url: str, **_kwargs):
            if "wood_studio" in url:
                return {"tonemapped": {"url": "https://dl.polyhaven.org/wood_studio.jpg"}}
            return {"Diffuse": {"2k": {"jpg": {"url": "https://dl.polyhaven.org/oak_2k.jpg"}}}}
        with mock.patch.object(assets, "http_json", side_effect=fake_ph):
            ph_hits = assets.search_polyhaven("wood", "photo", n=2)
    assert len(ph_hits) == 2
    assert any(h["url"].endswith("oak_2k.jpg") for h in ph_hits)
    assert any(h["url"].endswith("wood_studio.jpg") for h in ph_hits)

    # ccMixter search empty -> tags fallback
    def fake_cc(url: str, **_kwargs):
        if "search=" in url:
            return []
        return [{
            "upload_id": 77,
            "upload_name": "Drift",
            "user_real_name": "SynthArtist",
            "license_name": "Attribution (3.0)",
            "file_page_url": "https://ccmixter.org/files/a/77",
            "files": [
                {"download_url": "https://ccmixter.org/a/drift.flac", "file_format_info": {"ps": "2:15"}},
                {"download_url": "https://ccmixter.org/a/drift.mp3", "file_format_info": {"ps": "2:15"}},
            ],
        }]
    with mock.patch.object(assets, "http_json", side_effect=fake_cc):
        cc_hits = assets.search_ccmixter("ambient synth", "music", n=2)
    assert len(cc_hits) == 1
    assert cc_hits[0]["url"].endswith(".mp3")
    assert cc_hits[0]["duration"] == 135.0
    assert cc_hits[0]["needs_license_review"] is False

    # Iconify
    with mock.patch.object(assets, "http_json", return_value={
        "icons": ["mdi:camera", "lucide:video"],
        "collections": {
            "mdi": {"license": {"title": "Apache 2.0"}, "author": {"name": "Pictogrammers"}},
            "lucide": {"license": {"title": "ISC"}, "author": {"name": "Lucide"}},
        },
    }):
        ic_hits = assets.search_iconify("camera", "icon", n=4)
    assert len(ic_hits) == 2
    assert ic_hits[0]["url"] == "https://api.iconify.design/mdi/camera.svg?height=512"
    assert ic_hits[0]["needs_license_review"] is False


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
    assert len(res_cma) == 1 and res_cma[0]["author"] == "Zhao Qi"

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
        res_fs = assets.search_freesound("rain", "music", n=2)
    assert len(res_fs) == 1 and res_fs[0]["kind"] == "music"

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
    assert len(res_gp) == 1 and res_gp[0]["needs_license_review"] is True

    picked = assets._pick_archive_file([
        {"name": "pic_thumb.jpg", "size": "999999"},
        {"name": "real_full.JPG", "size": "500000"},
    ], "photo")
    assert picked is not None and picked["name"] == "real_full.JPG"


def test_score_interleaving_commercial_filter_and_sha256_dedup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("UVA_CACHE_DIR", str(tmp_path / "cache"))
    best = {"id": "nasa:best", "source": "NASA", "kind": "video", "url": "https://a/1.mp4", "width": 1920, "height": 1080, "orientation": "landscape", "duration": 15, "preview": "p", "license": "Public Domain", "needs_license_review": False}
    noncomm = {"id": "archive:nc", "source": "Internet Archive", "kind": "video", "url": "https://b/1.mp4", "width": 640, "height": 480, "orientation": "landscape", "duration": 200, "license": "CC BY-NC 4.0", "needs_license_review": False}
    assert assets.score_hit(best, "landscape") > assets.score_hit(noncomm, "landscape")

    with mock.patch.dict(assets.SOURCES, {
        "nasa": lambda *_a: [best],
        "archive": lambda *_a: [noncomm],
    }):
        res_all = assets.search_assets("earth", kind="video", source="nasa,archive", n=2)
        assert [h["id"] for h in res_all["hits"]] == ["nasa:best", "archive:nc"]

        res_safe = assets.search_assets("earth", kind="video", source="nasa,archive", commercial_only=True, n=2)
        assert [h["id"] for h in res_safe["hits"]] == ["nasa:best"]

    # SHA-256 deduplication in download_cached_asset
    out_dir = tmp_path / "broll"
    assets.save_cache({
        "nasa:1": {"id": "nasa:1", "source": "NASA", "kind": "video", "title": "A", "url": "https://x/1.mp4", "author": "NASA", "page": "p1", "license": "Public Domain", "needs_license_review": False, "_cached_at": time.time()},
        "nasa:2": {"id": "nasa:2", "source": "NASA", "kind": "video", "title": "B", "url": "https://x/2.mp4", "author": "NASA", "page": "p2", "license": "Public Domain", "needs_license_review": False, "_cached_at": time.time()},
    })

    def fake_dl(url: str, dest: Path, **_kwargs):
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"SAME-CONTENT")
        return dest

    with mock.patch.object(assets, "http_download", side_effect=fake_dl):
        r1 = assets.download_cached_asset("nasa:1", out_dir)
        r2 = assets.download_cached_asset("nasa:2", out_dir)
    assert r1["deduplicated"] is False
    assert r2["deduplicated"] is True
    assert r1["path"] == r2["path"]
    assert r1["sha256"] == r2["sha256"]


def test_fetch_direct_url_and_html_rejection(tmp_path: Path) -> None:
    out_dir = tmp_path / "broll"

    def fake_checked_ok(url: str, dest: Path, **_kwargs):
        dest.write_bytes(b"mp4bytes")
        return dest, "video/mp4"

    with mock.patch.object(assets, "http_download_checked", side_effect=fake_checked_ok):
        res = assets.fetch_direct_url("https://cdn.example.com/clip", out_dir, name="myclip", license_text="CC0 1.0")
    assert res["path"].endswith("myclip.mp4")
    assert res["needs_license_review"] is False
    assert len(res["sha256"]) == 64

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
        dest.write_bytes(f"data-{url}".encode("utf-8"))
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

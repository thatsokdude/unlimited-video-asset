#!/usr/bin/env python3
"""Tests for scripts/ytdlp_fetch.py (v2.1 social media downloader + FFmpeg reframing)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import ytdlp_fetch  # noqa: E402


def test_detect_platform_and_direct_media_url() -> None:
    assert ytdlp_fetch.detect_platform("ytdlp:iufG3-wrFHA") == "youtube"
    assert ytdlp_fetch.detect_platform("https://www.youtube.com/shorts/abc123") == "youtube_shorts"
    assert ytdlp_fetch.detect_platform("https://www.youtube.com/playlist?list=PL123") == "youtube_playlist"
    assert ytdlp_fetch.detect_platform("https://www.instagram.com/reel/CODE/") == "instagram"
    assert ytdlp_fetch.detect_platform("https://www.instagram.com/p/CODE/") == "instagram"
    assert ytdlp_fetch.detect_platform("https://www.tiktok.com/@creator/video/123456") == "tiktok"
    assert ytdlp_fetch.detect_platform("https://x.com/user/status/123") == "twitter"
    assert ytdlp_fetch.detect_platform("https://www.reddit.com/r/videos/comments/abc/") == "reddit"
    assert ytdlp_fetch.detect_platform("https://vimeo.com/123456") == "vimeo"
    assert ytdlp_fetch.detect_platform("https://clips.twitch.tv/FunClip") == "twitch"
    assert ytdlp_fetch.detect_platform("https://soundcloud.com/artist/track") == "soundcloud"
    assert ytdlp_fetch.detect_platform("https://www.dailymotion.com/video/x8abc") == "dailymotion"
    assert ytdlp_fetch.detect_platform("https://www.pinterest.com/pin/123/") == "pinterest"
    assert ytdlp_fetch.detect_platform("https://www.bilibili.com/video/BV1xx/") == "bilibili"
    assert ytdlp_fetch.detect_platform("https://www.linkedin.com/posts/abc") == "linkedin"
    assert ytdlp_fetch.detect_platform("https://www.threads.net/@u/post/abc") == "threads"
    assert ytdlp_fetch.detect_platform("https://bsky.app/profile/u/post/123") == "bluesky"
    assert ytdlp_fetch.detect_platform("https://rumble.com/v123-test.html") == "rumble"
    assert ytdlp_fetch.detect_platform("https://odysee.com/@ch/vid") == "odysee"

    assert ytdlp_fetch.is_direct_media_url("https://cdn.example.com/assets/video.mp4") is True
    assert ytdlp_fetch.is_direct_media_url("https://cdn.example.com/photo.JPG?size=lg") is True
    assert ytdlp_fetch.is_direct_media_url("https://cdn.example.com/icon.svg") is True
    assert ytdlp_fetch.is_direct_media_url("https://cdn.example.com/track.flac") is True
    assert ytdlp_fetch.is_direct_media_url("https://www.youtube.com/watch?v=abc") is False
    assert ytdlp_fetch.is_direct_media_url("ytdlp:abc") is False


def test_normalize_url_and_chapter_resolution() -> None:
    assert ytdlp_fetch.normalize_url("ytdlp:iufG3-wrFHA") == "https://www.youtube.com/watch?v=iufG3-wrFHA"
    with pytest.raises(ValueError):
        ytdlp_fetch.normalize_url("ytdlp:")

    chapters = [
        {"title": "Intro", "start": 0, "end": 20},
        {"title": "Seeing Earth from Orbit", "start": 20, "end": 55},
    ]
    assert ytdlp_fetch.resolve_chapter_range(chapters, "2") == (20.0, 55.0, "Seeing Earth from Orbit")
    assert ytdlp_fetch.resolve_chapter_range(chapters, "orbit") == (20.0, 55.0, "Seeing Earth from Orbit")
    with pytest.raises(ValueError, match="Available"):
        ytdlp_fetch.resolve_chapter_range(chapters, "nonexistent")


def test_download_command_editor_compat_sponsors_instagram_tiktok(tmp_path: Path) -> None:
    cookies = tmp_path / "cookies.txt"
    cookies.write_text("# Netscape HTTP Cookie File\n")

    cmd_yt = ytdlp_fetch.build_download_command(
        "yt-dlp",
        "https://www.youtube.com/watch?v=abc123",
        "/tmp/out.%(ext)s",
        max_height=720,
        compat="editor",
        skip_sponsors=True,
        section="*00:00:05-00:00:10",
        cookies=str(cookies),
    )
    assert "-S" in cmd_yt and "vcodec:h264" in cmd_yt[cmd_yt.index("-S") + 1]
    assert "-N" in cmd_yt and cmd_yt[cmd_yt.index("-N") + 1] == "8"
    assert "--sponsorblock-remove" in cmd_yt
    assert "--download-sections" in cmd_yt
    assert "--cookies" in cmd_yt and "--no-playlist" in cmd_yt

    cmd_ig = ytdlp_fetch.build_download_command(
        "yt-dlp",
        "https://www.instagram.com/p/CODE/",
        "/tmp/out_%(autonumber)02d.%(ext)s",
        playlist=True,
        platform="instagram",
    )
    assert "--no-playlist" not in cmd_ig

    cmd_tt = ytdlp_fetch.build_download_command(
        "yt-dlp",
        "https://www.tiktok.com/@u/video/123",
        "/tmp/tt.%(ext)s",
        platform="tiktok",
    )
    assert "vcodec:h264" in cmd_tt[cmd_tt.index("-S") + 1]


def test_search_sort_date_and_duration_buckets() -> None:
    cmd_date = ytdlp_fetch.build_search_command("yt-dlp", "nasa", 5, sort="date")
    assert "ytsearchdate5:nasa" in cmd_date

    assert ytdlp_fetch._duration_matches(120, "short") is True
    assert ytdlp_fetch._duration_matches(600, "short") is False
    assert ytdlp_fetch._duration_matches(600, "medium") is True
    assert ytdlp_fetch._duration_matches(1500, "long") is True


def test_formats_summary_and_batch_resilience(tmp_path: Path, capsys) -> None:
    fake_raw = {
        "id": "vid1",
        "title": "Test",
        "formats": [
            {"format_id": "137", "ext": "mp4", "width": 1920, "height": 1080, "fps": 30, "vcodec": "avc1", "acodec": "none", "filesize": 10 * 1024 * 1024, "format_note": "1080p"},
            {"format_id": "140", "ext": "m4a", "vcodec": "none", "acodec": "mp4a", "filesize": 2 * 1024 * 1024},
        ],
    }
    fmts = ytdlp_fetch.summarize_formats(fake_raw)
    assert len(fmts) == 2 and fmts[0]["filesize_mb"] == 10.0

    # Batch reads @urls.txt, routes direct URLs to fetch_direct_url, and continues past individual errors
    url_file = tmp_path / "urls.txt"
    url_file.write_text("# comment\nhttps://youtu.be/good\nhttps://cdn.example.com/direct.mp4\nhttps://youtu.be/bad\n")

    def fake_exec(url, *_a, **_kw):
        if "bad" in url:
            raise RuntimeError("private video")
        return {"path": str(tmp_path / "good.mp4"), "url": url}

    def fake_direct(url, *_a, **_kw):
        return {"path": str(tmp_path / "direct.mp4"), "url": url}

    import assets as assets_mod
    with mock.patch.object(ytdlp_fetch, "_execute_get", side_effect=fake_exec), mock.patch.object(assets_mod, "fetch_direct_url", side_effect=fake_direct) as m_direct:
        rc = ytdlp_fetch.main(["batch", f"@{url_file}", "--out-dir", str(tmp_path), "--json"])
    assert rc == 0
    m_direct.assert_called_once()
    rep = json.loads(capsys.readouterr().out)
    assert rep["total"] == 3
    assert len(rep["succeeded"]) == 2
    assert len(rep["failed"]) == 1


def test_reframe_video_landscape_to_9x16_and_1x1(tmp_path: Path) -> None:
    src = tmp_path / "wide.mp4"
    out_916 = tmp_path / "vert.mp4"
    out_11 = tmp_path / "sq.mp4"
    subprocess.run([
        "ffmpeg", "-v", "error", "-y",
        "-f", "lavfi", "-i", "color=blue:size=320x180:rate=15",
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100",
        "-t", "1", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
        str(src),
    ], check=True)

    ytdlp_fetch.reframe_video(src, out_916, aspect="9:16", fit="contain")
    p916 = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "json", str(out_916)], text=True))["streams"][0]
    assert (int(p916["width"]), int(p916["height"])) == (1080, 1920)

    ytdlp_fetch.reframe_video(src, out_11, aspect="1:1", fit="cover")
    p11 = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "json", str(out_11)], text=True))["streams"][0]
    assert (int(p11["width"]), int(p11["height"])) == (1080, 1080)


def test_locate_downloaded_ignores_na_and_sidecars(tmp_path: Path) -> None:
    (tmp_path / "demo.srt").write_text("sub")
    media = tmp_path / "demo.mp4"
    media.write_bytes(b"mp4")
    assert ytdlp_fetch._locate_downloaded_file("NA\n\n", tmp_path, "demo") == media.resolve()


def test_parse_and_filter_rolling_vtt_transcript() -> None:
    vtt = """WEBVTT

00:00:01.000 --> 00:00:03.000
<c>Hello</c> <00:00:01.500><c>world</c>

00:00:03.000 --> 00:00:05.000
Hello world welcome to space

00:00:05.500 --> 00:00:08.000
Seeing Earth from orbit is unreal
"""
    cues = ytdlp_fetch.parse_subtitle_cues(vtt)
    assert len(cues) == 3
    assert cues[0]["text"] == "Hello world"
    assert cues[1]["text"] == "welcome to space"
    hits = ytdlp_fetch.filter_cues(cues, keyword="earth", context=0)
    assert len(hits) == 1

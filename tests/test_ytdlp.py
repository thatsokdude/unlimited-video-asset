#!/usr/bin/env python3
"""Unit tests for scripts/ytdlp_fetch.py (v2.0)."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest import mock

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import ytdlp_fetch  # noqa: E402


def test_normalize_url_expands_shorthand() -> None:
    assert ytdlp_fetch.normalize_url("ytdlp:iufG3-wrFHA") == "https://www.youtube.com/watch?v=iufG3-wrFHA"
    assert ytdlp_fetch.normalize_url("https://vimeo.com/12345") == "https://vimeo.com/12345"
    with pytest.raises(ValueError):
        ytdlp_fetch.normalize_url("ytdlp:")


def test_section_arg_parsing_and_validation() -> None:
    sec, human = ytdlp_fetch.build_section_arg("00:01:10", "00:01:18")
    assert sec == "*00:01:10-00:01:18"
    assert human == "00:01:10..00:01:18"

    sec2, human2 = ytdlp_fetch.build_section_arg("12.5", "20")
    assert sec2 == "*00:00:12.500-00:00:20"
    assert human2 == "00:00:12.500..00:00:20"

    assert ytdlp_fetch.build_section_arg(None, None) == (None, None)

    with pytest.raises(ValueError):
        ytdlp_fetch.build_section_arg("00:01:00", "00:00:30")


def test_search_command_cc_only_and_regular() -> None:
    cmd_regular = ytdlp_fetch.build_search_command("yt-dlp", "retro tech", 5, cc_only=False)
    assert "ytsearch5:retro tech" in cmd_regular

    cmd_cc = ytdlp_fetch.build_search_command("yt-dlp", "retro tech", 5, cc_only=True)
    assert any("sp=EgIwAQ" in part for part in cmd_cc)
    assert "--playlist-end" in cmd_cc


def test_download_command_variants() -> None:
    cmd_clip = ytdlp_fetch.build_download_command(
        "yt-dlp",
        "https://www.youtube.com/watch?v=abc123",
        "/tmp/out.%(ext)s",
        max_height=720,
        section="*00:00:05-00:00:10",
    )
    assert "--download-sections" in cmd_clip
    assert "*00:00:05-00:00:10" in cmd_clip
    assert "--force-keyframes-at-cuts" in cmd_clip
    assert "--merge-output-format" in cmd_clip

    cmd_audio = ytdlp_fetch.build_download_command(
        "yt-dlp",
        "https://www.youtube.com/watch?v=abc123",
        "/tmp/out.%(ext)s",
        audio_only=True,
        audio_format="wav",
    )
    assert "-x" in cmd_audio
    assert "wav" in cmd_audio


def test_locate_downloaded_ignores_na_and_sidecars(tmp_path: Path) -> None:
    (tmp_path / "demo.srt").write_text("sub")
    (tmp_path / "demo.json").write_text("{}")
    media = tmp_path / "demo.mp4"
    media.write_bytes(b"mp4")
    found = ytdlp_fetch._locate_downloaded_file("NA\n\n", tmp_path, "demo")
    assert found == media.resolve()


def test_subs_scoping_ignores_unrelated_existing_files(tmp_path: Path, capsys) -> None:
    (tmp_path / "old-unrelated.srt").write_text("old")
    with mock.patch.object(ytdlp_fetch, "require_ytdlp", return_value="yt-dlp"), \
         mock.patch("subprocess.run", return_value=mock.Mock(returncode=0, stdout="", stderr="")):
        rc = ytdlp_fetch.main(["subs", "ytdlp:abc123", "--out-dir", str(tmp_path), "--json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["subtitles"] == []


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
    assert cues[2]["timestamp"] == "00:05"

    hits = ytdlp_fetch.filter_cues(cues, keyword="earth", context=0)
    assert len(hits) == 1
    assert hits[0]["text"] == "Seeing Earth from orbit is unreal"


def test_get_logs_provenance_and_flags_standard_license(tmp_path: Path) -> None:
    fake_meta = {
        "id": "vid123",
        "extractor_key": "Youtube",
        "title": "Sample Clip",
        "uploader": "Creator Channel",
        "webpage_url": "https://www.youtube.com/watch?v=vid123",
        "duration": 120,
        "width": 1920,
        "height": 1080,
        "fps": 30,
        "license": None,
    }
    out_dir = tmp_path / "broll"
    expected_file = out_dir / "demo.mp4"

    def fake_run(cmd, capture_output=True, text=True, check=False):
        if "--dump-single-json" in cmd:
            return mock.Mock(returncode=0, stdout=json.dumps(fake_meta), stderr="")
        out_dir.mkdir(parents=True, exist_ok=True)
        expected_file.write_bytes(b"fake-mp4")
        return mock.Mock(returncode=0, stdout=f"{expected_file}\n", stderr="")

    with mock.patch.object(ytdlp_fetch, "require_ytdlp", return_value="yt-dlp"), \
         mock.patch("subprocess.run", side_effect=fake_run):
        rc = ytdlp_fetch.main([
            "get", "ytdlp:vid123",
            "--start", "00:00:05", "--end", "00:00:10",
            "--name", "demo",
            "--out-dir", str(out_dir),
            "--json",
        ])
        assert rc == 0

    sources = json.loads((out_dir / "SOURCES.json").read_text())
    assert len(sources) == 1
    assert sources[0]["needs_license_review"] is True
    assert sources[0]["clip_range"] == "00:00:05..00:00:10"
    assert "[REVIEW LICENSE]" in (out_dir / "SOURCES.md").read_text()


def test_open_license_detection() -> None:
    assert ytdlp_fetch.is_open_license("Creative Commons Attribution license (reuse allowed)") is True
    assert ytdlp_fetch.is_open_license("Public Domain") is True
    assert ytdlp_fetch.is_open_license("Standard YouTube License") is False
    assert ytdlp_fetch.is_open_license(None) is False

#!/usr/bin/env python3
"""Tests for scripts/export_nle.py (FCPXML, Premiere XMEML, EDL, Markers) and scripts/motion.py."""
from __future__ import annotations

import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import export_nle  # noqa: E402
import motion  # noqa: E402


def _make_sample_media(tmp_path: Path) -> tuple[Path, Path, Path, Path]:
    src = tmp_path / "main.mp4"
    broll = tmp_path / "broll.mp4"
    bgm = tmp_path / "bgm.wav"
    photo = tmp_path / "photo.png"

    subprocess.run([
        "ffmpeg", "-v", "error", "-y",
        "-f", "lavfi", "-i", "color=blue:size=320x180:rate=25",
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100",
        "-t", "3", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
        str(src),
    ], check=True)
    subprocess.run([
        "ffmpeg", "-v", "error", "-y",
        "-f", "lavfi", "-i", "color=red:size=320x180:rate=25",
        "-t", "2", "-c:v", "libx264", "-pix_fmt", "yuv420p",
        str(broll),
    ], check=True)
    # Create pulsed audio with distinct loud hits at t=0.5s, 1.5s, 2.5s for beat detection
    subprocess.run([
        "ffmpeg", "-v", "error", "-y",
        "-f", "lavfi", "-i", "aevalsrc=0.05*sin(2*PI*220*t)+0.9*sin(2*PI*110*t)*gt(mod(t\\,1.0)\\,0.45)*lt(mod(t\\,1.0)\\,0.55):d=3.2:s=44100",
        str(bgm),
    ], check=True)
    subprocess.run([
        "ffmpeg", "-v", "error", "-y",
        "-f", "lavfi", "-i", "color=green:size=320x180",
        "-frames:v", "1", str(photo),
    ], check=True)
    return src, broll, bgm, photo


def test_export_nle_all_formats_valid_xml_edl_and_csv(tmp_path: Path) -> None:
    src, broll, bgm, photo = _make_sample_media(tmp_path)
    manifest = tmp_path / "doc.json"
    manifest.write_text(json.dumps({
        "video": str(src),
        "music": {"file": str(bgm), "volume": 0.15, "start": 0.0},
        "cutaways": [
            {"file": str(broll), "at": 0.5, "source_start": 0.2, "duration": 1.0, "grade": "cinematic", "credit": "NASA"},
            {"file": str(photo), "at": 1.8, "duration": 0.8, "layout": "pip-tr"},
        ],
    }))

    out_dir = tmp_path / "nle"
    res = export_nle.export_timeline(manifest, out_dir, fmt="all")
    assert res["cutaway_count"] == 2
    assert len(res["files"]) == 5

    # Validate Final Cut / DaVinci FCPXML v1.10
    fcpxml_root = ET.fromstring((out_dir / "timeline.fcpxml").read_text(encoding="utf-8"))
    assert fcpxml_root.tag == "fcpxml"
    assert fcpxml_root.attrib["version"] == "1.10"
    assert len(fcpxml_root.findall(".//resources/asset")) == 4  # src + 2 cutaways + music

    # Validate Premiere Pro / AE XMEML v4
    xmeml_root = ET.fromstring((out_dir / "timeline.xml").read_text(encoding="utf-8"))
    assert xmeml_root.tag == "xmeml"
    tracks = xmeml_root.findall("./sequence/media/video/track")
    assert len(tracks) == 2
    assert len(tracks[1].findall("clipitem")) == 2

    # Validate CMX 3600 EDL
    edl = (out_dir / "timeline.edl").read_text(encoding="utf-8")
    assert "TITLE: doc" in edl and "FCM: NON-DROP FRAME" in edl
    assert "001  AX" in edl and "002  AX" in edl and "003  AX" in edl

    # Validate Markers CSV & Chapters TXT
    csv_text = (out_dir / "markers.csv").read_text(encoding="utf-8")
    assert "Timecode,Name,Color,Comment" in csv_text and "broll.mp4" in csv_text
    ch_text = (out_dir / "chapters.txt").read_text(encoding="utf-8")
    assert "00:00 Intro" in ch_text


def test_motion_proxies_frames_moodboard_loudnorm_and_beats(tmp_path: Path) -> None:
    src, broll, bgm, photo = _make_sample_media(tmp_path)

    # 1. Proxies (H.264 proxy + ProRes 422 Proxy)
    px_h264 = motion.generate_proxies(broll, tmp_path / "px_h264", codec="h264-proxy", workers=2)
    assert len(px_h264["proxies"]) == 1 and not px_h264["failed"]
    assert Path(px_h264["proxies"][0]["proxy"]).suffix == ".mp4"

    px_prores = motion.generate_proxies(broll, tmp_path / "px_prores", codec="prores", workers=2)
    assert len(px_prores["proxies"]) == 1 and not px_prores["failed"]
    assert Path(px_prores["proxies"][0]["proxy"]).suffix == ".mov"

    # 2. Extract frames
    fr = motion.extract_frames(src, tmp_path / "refs", every=1.0, max_frames=5, fmt="png")
    assert fr["count"] >= 2

    # 3. Moodboard contact sheet
    mb_dir = tmp_path / "mb_src"
    mb_dir.mkdir()
    (mb_dir / "p1.png").write_bytes(photo.read_bytes())
    (mb_dir / "v1.mp4").write_bytes(broll.read_bytes())
    mb = motion.build_moodboard(mb_dir, tmp_path / "moodboard.jpg", cols=2, tile_w=240)
    assert mb["item_count"] == 2 and Path(mb["out"]).is_file()

    # 4. EBU R128 loudness normalization
    ln = motion.normalize_loudness(src, tmp_path / "norm.mp4", target_lufs=-14.0)
    assert Path(ln["output"]).is_file()

    # 5. Beat detection on pulsed 1 Hz audio
    beats = motion.detect_audio_beats(bgm, sensitivity=1.0, min_gap=0.5)
    assert beats["peak_count"] >= 2
    assert beats["bpm_estimate"] is not None

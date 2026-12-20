#!/usr/bin/env python3
"""Tests for scripts/analyze.py and scripts/doctor.py (v2.0)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
ANALYZE = REPO_ROOT / "scripts" / "analyze.py"
DOCTOR = REPO_ROOT / "scripts" / "doctor.py"


def test_doctor_reports_ready_json() -> None:
    proc = subprocess.run([sys.executable, str(DOCTOR), "--json"], capture_output=True, text=True, check=True)
    report = json.loads(proc.stdout)
    assert report["ok"] is True
    assert report["version"] == "3.0.0"
    assert report["binaries"]["ffmpeg"]["installed"] is True
    assert report["binaries"]["ffprobe"]["installed"] is True
    assert report["binaries"]["yt-dlp"]["installed"] is True
    assert set(report["sources"]["zero_key_ready"]) == {"wikimedia", "nasa", "archive", "artic", "cleveland"}
    assert all(report["ffmpeg_filters"].values())
    assert report["mcp_server"]["ready"] is True
    assert report["mcp_server"]["tools"] == 20
    assert report["studio"]["ready"] is True
    assert isinstance(report["hw_encoder"], str) and report["hw_encoder"]
    assert report["unified_cli"]["ready"] is True
    assert isinstance(report["optional_filters"], dict)


def test_analyze_probes_detects_scene_builds_contact_sheet_and_emits_manifest(tmp_path: Path) -> None:
    part1 = tmp_path / "p1.mp4"
    part2 = tmp_path / "p2.mp4"
    combined = tmp_path / "sample.mp4"
    list_file = tmp_path / "concat.txt"

    subprocess.run([
        "ffmpeg", "-v", "error", "-y",
        "-f", "lavfi", "-i", "color=blue:size=320x180:rate=15",
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100",
        "-t", "3", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
        str(part1),
    ], check=True)
    subprocess.run([
        "ffmpeg", "-v", "error", "-y",
        "-f", "lavfi", "-i", "color=red:size=320x180:rate=15",
        "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
        "-t", "3", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
        str(part2),
    ], check=True)
    list_file.write_text(f"file '{part1}'\nfile '{part2}'\n")
    subprocess.run([
        "ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file), "-c", "copy", str(combined),
    ], check=True)

    sheet = tmp_path / "storyboard.jpg"
    emitted = tmp_path / "edit.json"
    proc = subprocess.run([
        sys.executable, str(ANALYZE), str(combined),
        "--pacing", "fast",
        "--contact-sheet", str(sheet),
        "--emit-manifest", str(emitted),
        "--cols", "3", "--rows", "2",
        "--json",
    ], capture_output=True, text=True, check=True)

    data = json.loads(proc.stdout)
    assert data["width"] == 320
    assert data["height"] == 180
    assert data["orientation"] == "landscape"
    assert data["has_audio"] is True
    assert data["even_dimensions"] is True
    assert 5.5 <= data["duration"] <= 6.5
    assert any(2.5 <= cut <= 3.5 for cut in data["scene_cuts"])
    assert len(data["suggested_slots"]) >= 1
    assert sheet.is_file() and sheet.stat().st_size > 1000
    assert emitted.is_file()
    skel = json.loads(emitted.read_text())
    assert skel["video"] == str(combined.resolve())
    assert len(skel["cutaways"]) == len(data["suggested_slots"])
    assert skel["cutaways"][0]["file"] == "REPLACE_WITH_ASSET_PATH"

    # Existing manifest is protected unless --force is passed
    fail = subprocess.run([sys.executable, str(ANALYZE), str(combined), "--emit-manifest", str(emitted)], capture_output=True)
    assert fail.returncode != 0

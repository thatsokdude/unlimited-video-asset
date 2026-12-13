#!/usr/bin/env python3
"""End-to-end ffmpeg tests for scripts/assemble.py."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
ASSEMBLE = REPO_ROOT / "scripts" / "assemble.py"


def ff(*args: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


def make_video(path: Path, color: str, duration: float, size: str = "160x120", freq: int | None = 440, fps: int = 15) -> None:
    if freq is not None:
        ff(
            "-f", "lavfi", "-i", f"color={color}:size={size}:rate={fps}",
            "-f", "lavfi", "-i", f"sine=frequency={freq}:sample_rate=44100",
            "-t", str(duration),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
            str(path),
        )
    else:
        ff(
            "-f", "lavfi", "-i", f"color={color}:size={size}:rate={fps}",
            "-t", str(duration),
            "-c:v", "libx264", "-pix_fmt", "yuv420p",
            str(path),
        )


def make_image(path: Path, color: str, size: str = "200x120") -> None:
    ff("-f", "lavfi", "-i", f"color={color}:size={size}", "-frames:v", "1", str(path))


def sample_rgb(video: Path, t: float, crop: str | None = None) -> tuple[int, int, int]:
    vf = f"{crop},scale=1:1" if crop else "scale=1:1"
    raw = subprocess.check_output([
        "ffmpeg", "-v", "error", "-ss", str(t), "-i", str(video),
        "-vf", vf, "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ])
    return raw[0], raw[1], raw[2]


def audio_md5(video: Path) -> bytes:
    return subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(video), "-map", "0:a:0", "-f", "md5", "-"])


def test_full_cutaway_preserves_audio_and_protects_overwrite(tmp_path: Path) -> None:
    src = tmp_path / "source.mp4"
    clip = tmp_path / "clip.mp4"
    make_video(src, "blue", 2.5, freq=440)
    make_video(clip, "red", 1.5, freq=None)

    manifest = {"video": "source.mp4", "cutaways": [{"file": "clip.mp4", "at": 0.5, "duration": 1.0}]}
    manifest_path = tmp_path / "edit.json"
    manifest_path.write_text(json.dumps(manifest))

    src_digest = hashlib.sha256(src.read_bytes()).digest()
    out = tmp_path / "result.mp4"
    qc_dir = tmp_path / "qc"

    # Dry-run succeeds without creating output
    dry = subprocess.run([sys.executable, str(ASSEMBLE), str(manifest_path), "--out", str(out), "--dry-run"], capture_output=True, text=True, check=True)
    plan = json.loads(dry.stdout)
    assert plan["audio_mode"] == "copy"
    assert not out.exists()

    # Actual render + QC generation
    subprocess.run([sys.executable, str(ASSEMBLE), str(manifest_path), "--out", str(out), "--qc-dir", str(qc_dir)], check=True, capture_output=True)
    assert out.exists()
    assert (qc_dir / "qc-sheet.jpg").is_file()
    assert (qc_dir / "cut00-before.png").is_file()
    assert (qc_dir / "cut00-mid.png").is_file()
    assert (qc_dir / "cut00-after.png").is_file()

    # Color checks before (blue), during (red), after (blue)
    assert sample_rgb(out, 0.2)[2] > 200
    assert sample_rgb(out, 1.0)[0] > 200
    assert sample_rgb(out, 2.0)[2] > 200

    # Bit-exact audio preservation and source untouched
    assert audio_md5(src) == audio_md5(out)
    assert hashlib.sha256(src.read_bytes()).digest() == src_digest

    # Overwrite protection without --force
    assert subprocess.run([sys.executable, str(ASSEMBLE), str(manifest_path), "--out", str(out)], capture_output=True).returncode != 0

    # Invalid duration (too short B-roll without loop) fails cleanly
    manifest["cutaways"][0]["duration"] = 10
    manifest_path.write_text(json.dumps(manifest))
    assert subprocess.run([sys.executable, str(ASSEMBLE), str(manifest_path), "--out", str(tmp_path / "bad.mp4")], capture_output=True).returncode != 0


def test_ken_burns_photo_pip_fade_split_contain_loop_and_audio_ducking(tmp_path: Path) -> None:
    src = tmp_path / "source.mp4"
    short_clip = tmp_path / "short.mp4"
    photo = tmp_path / "photo.png"
    wide_clip = tmp_path / "wide.mp4"

    # 9:16-like vertical source (120x160) with audio
    make_video(src, "blue", 5.0, size="120x160", freq=440)
    make_video(short_clip, "green", 0.6, size="120x160", freq=880)
    make_image(photo, "red", size="160x120")
    make_video(wide_clip, "yellow", 2.0, size="240x120", freq=None)

    manifest = {
        "video": "source.mp4",
        "cutaways": [
            # 1) Looped short clip with sound + original audio ducking + fade
            {
                "file": "short.mp4",
                "at": 0.4,
                "duration": 1.2,
                "loop": True,
                "transition": "fade",
                "transition_duration": 0.2,
                "audio_volume": 0.6,
                "duck_original": 0.25,
            },
            # 2) Still photo with Ken Burns zoom-in in PiP top-right
            {
                "file": "photo.png",
                "at": 2.0,
                "duration": 1.0,
                "motion": "zoom-in",
                "layout": "pip-tr",
                "pip_scale": 0.45,
                "pip_margin": 8,
            },
            # 3) Landscape clip in blurred-background contain mode + split-bottom
            {
                "file": "wide.mp4",
                "at": 3.4,
                "duration": 1.2,
                "layout": "split-bottom",
                "fit": "contain",
                "speed": 1.5,
            },
        ],
    }
    manifest_path = tmp_path / "creative.json"
    manifest_path.write_text(json.dumps(manifest))
    out = tmp_path / "creative_out.mp4"

    proc = subprocess.run([sys.executable, str(ASSEMBLE), str(manifest_path), "--out", str(out), "--json"], capture_output=True, text=True, check=True)
    res = json.loads(proc.stdout)
    assert res["audio_mode"] == "mixed"
    assert out.is_file()

    # During cutaway 1 (t=1.0): full-frame green
    r, g, b = sample_rgb(out, 1.0)
    assert g > 100 and g > r and g > b

    # During cutaway 2 (t=2.5): PiP top-right should be red, bottom-left should stay blue
    tr_r, tr_g, tr_b = sample_rgb(out, 2.5, crop="crop=20:20:85:15")
    bl_r, bl_g, bl_b = sample_rgb(out, 2.5, crop="crop=20:20:10:130")
    assert tr_r > 180 and tr_r > tr_b
    assert bl_b > 180 and bl_b > bl_r

    # During cutaway 3 (t=4.0): split-bottom -> top half stays blue, bottom half is yellow
    top_r, top_g, top_b = sample_rgb(out, 4.0, crop="crop=40:30:40:10")
    bot_r, bot_g, bot_b = sample_rgb(out, 4.0, crop="crop=40:30:40:110")
    assert top_b > 180 and top_b > top_r
    assert bot_r > 180 and bot_g > 180 and bot_b < 80

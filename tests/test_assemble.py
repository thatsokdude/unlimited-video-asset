#!/usr/bin/env python3
"""End-to-end FFmpeg tests for scripts/assemble.py (v2.0)."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
ASSEMBLE = REPO_ROOT / "scripts" / "assemble.py"
ANALYZE = REPO_ROOT / "scripts" / "analyze.py"


def ff(*args: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


def make_video(
    path: Path,
    color: str,
    duration: float,
    size: str = "160x120",
    freq: int | None = 440,
    fps: int = 15,
    extra_out: list[str] | None = None,
) -> None:
    cmd = ["-f", "lavfi", "-i", f"color={color}:size={size}:rate={fps}"]
    if freq is not None:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency={freq}:sample_rate=44100"]
    cmd += ["-t", str(duration), "-c:v", "libx264", "-pix_fmt", "yuv420p"]
    if freq is not None:
        cmd += ["-c:a", "aac", "-shortest"]
    if extra_out:
        cmd += extra_out
    cmd.append(str(path))
    ff(*cmd)


def make_audio(path: Path, duration: float, freq: int = 220, sample_rate: int = 44100) -> None:
    ff("-f", "lavfi", "-i", f"sine=frequency={freq}:sample_rate={sample_rate}", "-t", str(duration), str(path))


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


def probe_dims(video: Path) -> tuple[int, int]:
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height", "-of", "json", str(video),
    ], text=True)
    s = json.loads(out)["streams"][0]
    return int(s["width"]), int(s["height"])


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

    dry = subprocess.run([sys.executable, str(ASSEMBLE), str(manifest_path), "--out", str(out), "--dry-run"], capture_output=True, text=True, check=True)
    plan = json.loads(dry.stdout)
    assert plan["audio_mode"] == "copy"
    assert not out.exists()

    subprocess.run([sys.executable, str(ASSEMBLE), str(manifest_path), "--out", str(out), "--qc-dir", str(qc_dir)], check=True, capture_output=True)
    assert out.exists()
    assert (qc_dir / "qc-sheet.jpg").is_file()
    assert (qc_dir / "cut00-before.png").is_file()
    assert (qc_dir / "cut00-mid.png").is_file()
    assert (qc_dir / "cut00-after.png").is_file()

    assert sample_rgb(out, 0.2)[2] > 200
    assert sample_rgb(out, 1.0)[0] > 200
    assert sample_rgb(out, 2.0)[2] > 200

    assert audio_md5(src) == audio_md5(out)
    assert hashlib.sha256(src.read_bytes()).digest() == src_digest

    # Overwrite protection without --force
    assert subprocess.run([sys.executable, str(ASSEMBLE), str(manifest_path), "--out", str(out)], capture_output=True).returncode != 0

    # Too-short clip without loop fails cleanly
    manifest["cutaways"][0]["duration"] = 10
    manifest_path.write_text(json.dumps(manifest))
    assert subprocess.run([sys.executable, str(ASSEMBLE), str(manifest_path), "--out", str(tmp_path / "bad.mp4")], capture_output=True).returncode != 0


def test_ken_burns_photo_pip_fade_split_contain_loop_and_audio_ducking(tmp_path: Path) -> None:
    src = tmp_path / "source.mp4"
    short_clip = tmp_path / "short.mp4"
    photo = tmp_path / "photo.png"
    wide_clip = tmp_path / "wide.mp4"

    make_video(src, "blue", 5.0, size="120x160", freq=440)
    make_video(short_clip, "green", 0.6, size="120x160", freq=880)
    make_image(photo, "red", size="160x120")
    make_video(wide_clip, "yellow", 2.0, size="240x120", freq=None)

    manifest = {
        "video": "source.mp4",
        "cutaways": [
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
            {
                "file": "photo.png",
                "at": 2.0,
                "duration": 1.0,
                "motion": "zoom-in",
                "layout": "pip-tr",
                "pip_scale": 0.45,
                "pip_margin": 8,
            },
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

    r, g, b = sample_rgb(out, 1.0)
    assert g > 100 and g > r and g > b

    tr_r, _, tr_b = sample_rgb(out, 2.5, crop="crop=20:20:85:15")
    bl_r, _, bl_b = sample_rgb(out, 2.5, crop="crop=20:20:10:130")
    assert tr_r > 180 and tr_r > tr_b
    assert bl_b > 180 and bl_b > bl_r

    top_r, _, top_b = sample_rgb(out, 4.0, crop="crop=40:30:40:10")
    bot_r, bot_g, bot_b = sample_rgb(out, 4.0, crop="crop=40:30:40:110")
    assert top_b > 180 and top_b > top_r
    assert bot_r > 180 and bot_g > 180 and bot_b < 80


def test_rotated_vertical_phone_video_end_to_end(tmp_path: Path) -> None:
    src = tmp_path / "rotated.mp4"
    broll = tmp_path / "broll.mp4"
    # Stored as 160x120 with display rotation 90° -> displays as portrait 120x160
    ff(
        "-display_rotation", "90",
        "-f", "lavfi", "-i", "color=blue:size=160x120:rate=15",
        "-t", "2", "-c:v", "libx264", "-pix_fmt", "yuv420p",
        str(src),
    )
    make_video(broll, "red", 1.0, size="120x160", freq=None)

    # Probe via analyze.py first
    info = json.loads(subprocess.check_output([sys.executable, str(ANALYZE), str(src), "--skip-scenes", "--skip-silence", "--json"], text=True))
    # FFmpeg 6.1 auto-rotates on decode OR stores displaymatrix; either way display dims must be 120x160 portrait
    assert (info["width"], info["height"]) == (120, 160)
    assert info["orientation"] == "portrait"

    manifest = {"video": "rotated.mp4", "cutaways": [{"file": "broll.mp4", "at": 0.4, "duration": 0.8}]}
    mp = tmp_path / "rot.json"
    mp.write_text(json.dumps(manifest))
    out = tmp_path / "rot_out.mp4"
    subprocess.run([sys.executable, str(ASSEMBLE), str(mp), "--out", str(out), "--json"], check=True, capture_output=True)
    assert probe_dims(out) == (120, 160)
    assert sample_rgb(out, 0.8)[0] > 180


def test_back_to_back_zero_gap_cutaways(tmp_path: Path) -> None:
    src = tmp_path / "src.mp4"
    red = tmp_path / "red.mp4"
    green = tmp_path / "green.mp4"
    make_video(src, "blue", 3.0, freq=None)
    make_video(red, "red", 1.0, freq=None)
    make_video(green, "green", 1.0, freq=None)

    manifest = {
        "video": "src.mp4",
        "cutaways": [
            {"file": "red.mp4", "at": 0.5, "duration": 1.0},
            {"file": "green.mp4", "at": 1.5, "duration": 1.0},
        ],
    }
    mp = tmp_path / "b2b.json"
    mp.write_text(json.dumps(manifest))
    out = tmp_path / "b2b_out.mp4"
    subprocess.run([sys.executable, str(ASSEMBLE), str(mp), "--out", str(out)], check=True, capture_output=True)
    assert sample_rgb(out, 0.2)[2] > 180
    assert sample_rgb(out, 1.0)[0] > 180
    assert sample_rgb(out, 2.0)[1] > 100
    assert sample_rgb(out, 2.8)[2] > 180


def test_odd_dimensions_require_auto_even(tmp_path: Path) -> None:
    # Build raw odd-sized MJPEG/AVI source (H.264 rejects odd dims natively)
    src = tmp_path / "odd.mkv"
    clip = tmp_path / "clip.mp4"
    ff("-f", "lavfi", "-i", "color=blue:size=161x121:rate=15,format=rgb24", "-t", "1.5", "-c:v", "ffv1", str(src))
    make_video(clip, "red", 1.0, size="160x120", freq=None)

    manifest = {"video": "odd.mkv", "cutaways": [{"file": "clip.mp4", "at": 0.2, "duration": 0.8}]}
    mp = tmp_path / "odd.json"
    mp.write_text(json.dumps(manifest))
    out = tmp_path / "odd_out.mp4"

    # Without --auto-even: must fail
    fail = subprocess.run([sys.executable, str(ASSEMBLE), str(mp), "--out", str(out)], capture_output=True, text=True)
    assert fail.returncode != 0
    assert "auto-even" in fail.stderr.lower()

    # With --auto-even: pads cleanly to 162x122
    subprocess.run([sys.executable, str(ASSEMBLE), str(mp), "--out", str(out), "--auto-even"], check=True, capture_output=True)
    assert probe_dims(out) == (162, 122)


def test_grades_credit_escaping_and_music_bed(tmp_path: Path) -> None:
    src = tmp_path / "src.mp4"
    red = tmp_path / "red.mp4"
    bgm = tmp_path / "bgm.wav"
    make_video(src, "blue", 3.0, size="320x180", freq=440)
    make_video(red, "red", 2.0, size="320x180", freq=None)
    make_audio(bgm, 1.0, freq=220, sample_rate=22050)

    manifest = {
        "video": "src.mp4",
        "music": {"file": "bgm.wav", "volume": 0.2, "loop": True, "fade_in": 0.4, "fade_out": 0.5},
        "cutaways": [
            {
                "file": "red.mp4",
                "at": 0.3,
                "duration": 1.0,
                "grade": "bw",
                "credit": "Footage: NASA 'Apollo 11' (100%)",
                "credit_position": "bl",
            },
            {
                "file": "red.mp4",
                "at": 1.6,
                "duration": 1.0,
                "grade": "cinematic",
            },
        ],
    }
    mp = tmp_path / "polish.json"
    mp.write_text(json.dumps(manifest))
    out = tmp_path / "polish_out.mp4"

    proc = subprocess.run([sys.executable, str(ASSEMBLE), str(mp), "--out", str(out), "--json"], capture_output=True, text=True, check=True)
    res = json.loads(proc.stdout)
    assert res["audio_mode"] == "mixed"
    assert res["music"]["loop"] is True
    assert out.is_file()

    # B&W grade on pure red turns RGB nearly equal grayscale
    r, g, b = sample_rgb(out, 0.8, crop="crop=40:40:140:20")
    assert abs(r - g) < 15 and abs(g - b) < 15


def test_loop_rejects_source_start_past_end(tmp_path: Path) -> None:
    src = tmp_path / "src.mp4"
    clip = tmp_path / "clip.mp4"
    make_video(src, "blue", 2.0, freq=None)
    make_video(clip, "red", 0.5, freq=None)
    mp = tmp_path / "bad_loop.json"
    mp.write_text(json.dumps({"video": "src.mp4", "cutaways": [{"file": "clip.mp4", "at": 0.2, "source_start": 1.0, "duration": 1.0, "loop": True}]}))
    res = subprocess.run([sys.executable, str(ASSEMBLE), str(mp), "--out", str(tmp_path / "x.mp4")], capture_output=True, text=True)
    assert res.returncode != 0
    assert "source_start" in res.stderr


def test_short_video_qc_and_mkv_output(tmp_path: Path) -> None:
    src = tmp_path / "tiny.mp4"
    clip = tmp_path / "clip.mp4"
    make_video(src, "blue", 0.8, fps=10, freq=None)
    make_video(clip, "green", 0.5, fps=10, freq=None)
    mp = tmp_path / "tiny.json"
    mp.write_text(json.dumps({"video": "tiny.mp4", "cutaways": [{"file": "clip.mp4", "at": 0.1, "duration": 0.4}]}))
    out = tmp_path / "tiny_out.mkv"
    qc_dir = tmp_path / "qc"
    proc = subprocess.run([sys.executable, str(ASSEMBLE), str(mp), "--out", str(out), "--qc-dir", str(qc_dir), "--json"], capture_output=True, text=True, check=True)
    res = json.loads(proc.stdout)
    assert "-movflags" not in res["command"]
    assert out.is_file()
    assert (qc_dir / "qc-sheet.jpg").is_file()


def test_draft_letterbox_vignette_mirror_opacity_and_normalize(tmp_path: Path) -> None:
    src = tmp_path / "hd.mp4"
    clip = tmp_path / "ov.mp4"
    make_video(src, "blue", 1.5, size="1600x900", freq=440, fps=15)
    make_video(clip, "red", 1.0, size="320x180", freq=None, fps=15)

    mp = tmp_path / "cinema.json"
    mp.write_text(json.dumps({
        "video": "hd.mp4",
        "letterbox": "2.39:1",
        "cutaways": [{
            "file": "ov.mp4",
            "at": 0.2,
            "duration": 0.8,
            "mirror": True,
            "vignette": True,
            "opacity": 0.65,
        }],
    }))
    out = tmp_path / "draft.mp4"
    proc = subprocess.run(
        [sys.executable, str(ASSEMBLE), str(mp), "--out", str(out), "--draft", "--hwaccel", "auto", "--normalize-audio", "--json"],
        capture_output=True, text=True, check=True,
    )
    res = json.loads(proc.stdout)
    assert res["draft"] is True
    assert res["letterbox"] == "2.39:1"
    assert res["normalized_audio"] is True
    assert res["audio_mode"] == "normalized"
    # Draft caps longest edge to 1280px
    assert probe_dims(out) == (1280, 720)
    # Top cinema letterbox bar should be pure black
    r, g, b = sample_rgb(out, 0.5, crop="crop=20:10:640:2")
    assert r < 20 and g < 20 and b < 20

#!/usr/bin/env python3
"""Analyze a source video for AI agent B-roll planning.

Probes display dimensions (honoring mobile rotation metadata), FPS, orientation,
duration, and audio stream; detects scene cuts and silence intervals; suggests
non-overlapping cutaway slots for a chosen pacing profile; optionally emits a
ready-to-fill skeleton cutaway manifest and visual storyboard contact sheet.

Examples:
  analyze.py video.mp4 --json
  analyze.py video.mp4 --pacing fast --contact-sheet work/storyboard.jpg --emit-manifest work/edit.json --json
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from _common import display_dimensions, extract_duration, orientation_of

PACING_PROFILES = {
    "fast": {"lead_in": 1.2, "clip_dur": 2.2, "gap": 2.5},
    "medium": {"lead_in": 2.5, "clip_dur": 3.5, "gap": 5.0},
    "cinematic": {"lead_in": 4.0, "clip_dur": 5.0, "gap": 8.0},
}


def require_ffmpeg() -> None:
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise RuntimeError("ffmpeg and ffprobe are required.")


def parse_fps(raw: str | None) -> float:
    if not raw or raw == "0/0":
        return 30.0
    try:
        val = float(Fraction(raw))
        return round(val, 3) if val > 0 else 30.0
    except Exception:
        return 30.0


def probe_video(path: Path) -> dict[str, Any]:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration,size,bit_rate:stream=index,codec_type,codec_name,width,height,duration,r_frame_rate,avg_frame_rate,sample_rate,channels:stream_tags=rotate,DURATION:stream_side_data=rotation",
            "-of",
            "json",
            str(path),
        ],
        text=True,
    )
    data = json.loads(out)
    streams = data.get("streams") or []
    vstream = next((s for s in streams if s.get("codec_type") == "video"), None)
    astream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not vstream:
        raise ValueError(f"No video stream found in {path}")

    width, height, rotation = display_dimensions(vstream)
    fps = parse_fps(vstream.get("avg_frame_rate") or vstream.get("r_frame_rate"))
    duration = round(extract_duration(data) or 0.0, 3)
    orient = orientation_of(width, height) or "landscape"

    return {
        "path": str(path),
        "width": width,
        "height": height,
        "rotation": rotation,
        "even_dimensions": (width % 2 == 0 and height % 2 == 0),
        "aspect_ratio": round(width / height, 3) if height else None,
        "orientation": orient,
        "fps": fps,
        "duration": duration,
        "video_codec": vstream.get("codec_name"),
        "has_audio": astream is not None,
        "audio_codec": astream.get("codec_name") if astream else None,
        "recommended_search_orientation": orient,
    }


def detect_scenes(path: Path, threshold: float = 0.35) -> list[float]:
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-i",
        str(path),
        "-vf",
        f"select='gt(scene,{threshold})',showinfo",
        "-f",
        "null",
        "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    times: list[float] = []
    for match in re.finditer(r"pts_time:([0-9]+(?:\.[0-9]+)?)", proc.stderr):
        t = round(float(match.group(1)), 3)
        if not times or t - times[-1] >= 0.4:
            times.append(t)
    return times


def detect_silences(path: Path, noise_db: float = -35.0, min_dur: float = 0.4) -> list[dict[str, float]]:
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-i",
        str(path),
        "-af",
        f"silencedetect=noise={noise_db}dB:d={min_dur}",
        "-f",
        "null",
        "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    intervals: list[dict[str, float]] = []
    current_start: float | None = None
    for line in proc.stderr.splitlines():
        m_start = re.search(r"silence_start:\s*([0-9.]+)", line)
        if m_start:
            current_start = round(float(m_start.group(1)), 3)
            continue
        m_end = re.search(r"silence_end:\s*([0-9.]+)\s*\|\s*silence_duration:\s*([0-9.]+)", line)
        if m_end:
            end_t = round(float(m_end.group(1)), 3)
            dur_t = round(float(m_end.group(2)), 3)
            start_t = current_start if current_start is not None else round(max(0.0, end_t - dur_t), 3)
            intervals.append({"start": start_t, "end": end_t, "duration": dur_t})
            current_start = None
    return intervals


def suggest_slots(duration: float, pacing: str, scene_cuts: list[float]) -> list[dict[str, Any]]:
    """Suggest evenly spaced, non-overlapping cutaway slots snapped near scene cuts when close."""
    profile = PACING_PROFILES[pacing]
    if duration < 1.5:
        return []
    lead_in = min(profile["lead_in"], duration * 0.15)
    clip_dur = min(profile["clip_dur"], max(1.0, duration * 0.35))
    gap = profile["gap"]
    tail_pad = min(1.0, duration * 0.1)

    slots: list[dict[str, Any]] = []
    cursor = lead_in
    while cursor + 0.8 <= duration - tail_pad:
        snapped = cursor
        prev_end = slots[-1]["at"] + slots[-1]["duration"] + 0.25 if slots else 0.0
        for cut in scene_cuts:
            if abs(cut - cursor) <= 0.8 and cut >= prev_end:
                snapped = cut
                break
        dur = round(min(clip_dur, (duration - tail_pad) - snapped), 2)
        if dur < 0.8:
            break
        slots.append({
            "slot": len(slots) + 1,
            "at": round(snapped, 2),
            "duration": dur,
            "suggested_layout": "full" if len(slots) % 3 != 2 else "pip-tr",
        })
        cursor = snapped + dur + gap
    return slots


def generate_contact_sheet(path: Path, out_path: Path, duration: float, cols: int = 4, rows: int = 3, tile_w: int = 320) -> Path:
    out_path = out_path.expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    safe_dur = max(duration, 0.2)
    # For ultra-short clips, reduce grid to avoid empty tile failures
    if safe_dur < 0.5:
        cols, rows = min(cols, 2), 1
    total = max(1, cols * rows)
    fps_rate = total / safe_dur
    vf = f"fps={fps_rate:.6f},scale={tile_w}:-2,tile={cols}x{rows}"
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-y",
        "-i",
        str(path),
        "-frames:v",
        "1",
        "-vf",
        vf,
        str(out_path),
    ]
    subprocess.run(cmd, check=True)
    if not out_path.exists() or out_path.stat().st_size == 0:
        # Fallback: single thumbnail frame
        subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(path), "-frames:v", "1", "-vf", f"scale={tile_w}:-2", str(out_path)],
            check=True,
        )
    return out_path


def emit_skeleton_manifest(report: dict[str, Any], out_path: Path, *, force: bool = False) -> Path:
    out_path = out_path.expanduser().resolve()
    if out_path.exists() and not force:
        raise FileExistsError(f"Manifest already exists: {out_path} (pass --force to overwrite)")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    skeleton = {
        "video": report["path"],
        "auto_even": not report.get("even_dimensions", True),
        "cutaways": [
            {
                "file": "REPLACE_WITH_ASSET_PATH",
                "at": slot["at"],
                "duration": slot["duration"],
                "layout": slot["suggested_layout"],
                "fit": "cover" if report.get("orientation") != "portrait" else "contain",
                "transition": "fade",
                "transition_duration": 0.3,
            }
            for slot in report.get("suggested_slots", [])
        ],
    }
    out_path.write_text(json.dumps(skeleton, indent=2) + "\n", encoding="utf-8")
    return out_path


def analyze_video(
    video_path: Path,
    *,
    pacing: str = "medium",
    scene_threshold: float = 0.35,
    skip_scenes: bool = False,
    skip_silence: bool = False,
    contact_sheet: Path | None = None,
    emit_manifest: Path | None = None,
    force: bool = False,
    cols: int = 4,
    rows: int = 3,
) -> dict[str, Any]:
    require_ffmpeg()
    video_path = video_path.expanduser().resolve()
    if not video_path.is_file():
        raise FileNotFoundError(f"Video not found: {video_path}")

    info = probe_video(video_path)
    scenes = [] if skip_scenes else detect_scenes(video_path, threshold=scene_threshold)
    silences = [] if (skip_silence or not info["has_audio"]) else detect_silences(video_path)
    slots = suggest_slots(info["duration"], pacing, scenes)

    sheet_path = None
    if contact_sheet is not None:
        sheet_path = str(generate_contact_sheet(video_path, contact_sheet, info["duration"], cols=cols, rows=rows))

    result: dict[str, Any] = {
        **info,
        "pacing": pacing,
        "scene_cuts": scenes,
        "silences": silences,
        "suggested_slots": slots,
        "contact_sheet": sheet_path,
    }
    if emit_manifest is not None:
        result["emitted_manifest"] = str(emit_skeleton_manifest(result, emit_manifest, force=force))
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("video", help="Path to source video")
    parser.add_argument("--pacing", default="medium", choices=list(PACING_PROFILES))
    parser.add_argument("--scene-threshold", type=float, default=0.35)
    parser.add_argument("--skip-scenes", action="store_true")
    parser.add_argument("--skip-silence", action="store_true")
    parser.add_argument("--contact-sheet", default=None, help="Output path for storyboard thumbnail grid (.jpg/.png)")
    parser.add_argument("--emit-manifest", default=None, help="Write a starter cutaway manifest JSON from suggested slots")
    parser.add_argument("--force", action="store_true", help="Overwrite existing --emit-manifest file")
    parser.add_argument("--cols", type=int, default=4)
    parser.add_argument("--rows", type=int, default=3)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    try:
        report = analyze_video(
            Path(args.video),
            pacing=args.pacing,
            scene_threshold=args.scene_threshold,
            skip_scenes=args.skip_scenes,
            skip_silence=args.skip_silence,
            contact_sheet=Path(args.contact_sheet) if args.contact_sheet else None,
            emit_manifest=Path(args.emit_manifest) if args.emit_manifest else None,
            force=args.force,
            cols=args.cols,
            rows=args.rows,
        )
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        rot = f", rotated {report['rotation']}°" if report.get("rotation") else ""
        print(f"Video:       {report['path']}")
        print(f"Resolution:  {report['width']}x{report['height']} ({report['orientation']}, {report['fps']} fps{rot})")
        print(f"Duration:    {report['duration']}s  Audio: {'yes' if report['has_audio'] else 'no'}")
        print(f"Scene cuts:  {len(report['scene_cuts'])}  Silences: {len(report['silences'])}")
        print(f"Suggested cutaway slots ({report['pacing']}):")
        for s in report["suggested_slots"]:
            print(f"  - Slot {s['slot']}: at={s['at']}s duration={s['duration']}s ({s['suggested_layout']})")
        if report["contact_sheet"]:
            print(f"Storyboard:  {report['contact_sheet']}")
        if report.get("emitted_manifest"):
            print(f"Manifest:    {report['emitted_manifest']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

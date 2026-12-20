#!/usr/bin/env python3
"""Pro motion-graphics & creator toolkit (pure Python stdlib + FFmpeg).

Commands:
  proxy      Generate parallel editing proxies (ProRes 422 Proxy .mov or fast 720p H.264 .mp4)
  frames     Extract reference stills/textures for After Effects, Blender, or moodboards
  moodboard  Stitch a single visual contact sheet from a folder of videos & photos
  loudnorm   Broadcast / YouTube EBU R128 loudness normalization (default -14 LUFS)
  beats      Detect audio energy peaks / beat drops & estimate BPM for beat-synced cuts

Examples:
  motion.py proxy broll/ --out-dir proxies/ --codec h264-proxy --workers 4
  motion.py proxy clip.mp4 --out-dir proxies/ --codec prores
  motion.py frames clip.mp4 --out-dir refs/ --every 2.0 --max-frames 16
  motion.py moodboard broll/ --out work/moodboard.jpg --cols 4
  motion.py loudnorm final.mp4 --out final_norm.mp4 --target -14
  motion.py beats music.mp3 --json
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from _common import extract_duration

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".ogv"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}


def _require_ffmpeg() -> str:
    ff = shutil.which("ffmpeg")
    if not ff:
        raise RuntimeError("ffmpeg is required.")
    return ff


def _probe_streams(path: Path) -> dict[str, Any]:
    raw = subprocess.check_output(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration:stream=codec_type,duration",
            "-of", "json", str(path),
        ],
        text=True,
    )
    return json.loads(raw)


def _expand_videos(target: Path) -> list[Path]:
    target = target.expanduser().resolve()
    if target.is_file():
        return [target]
    if target.is_dir():
        return sorted(
            p for p in target.iterdir()
            if p.is_file() and p.suffix.lower() in VIDEO_EXTS
        )
    raise FileNotFoundError(f"Path not found: {target}")


def generate_proxies(
    target: Path,
    out_dir: Path,
    *,
    codec: str = "h264-proxy",
    workers: int = 4,
    force: bool = False,
) -> dict[str, Any]:
    """Batch-transcode videos in parallel into editing proxies (ProRes Proxy or fast 720p H.264)."""
    ffmpeg_bin = _require_ffmpeg()
    if codec not in ("h264-proxy", "prores"):
        raise ValueError("codec must be 'h264-proxy' or 'prores'")
    videos = _expand_videos(Path(target))
    if not videos:
        raise ValueError(f"No video files found in {target}")

    out_dir = Path(out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    def _transcode(src: Path) -> tuple[bool, dict[str, Any]]:
        ext = ".mov" if codec == "prores" else ".mp4"
        dest = out_dir / f"{src.stem}_proxy{ext}"
        if dest.exists() and not force:
            return True, {"source": str(src), "proxy": str(dest), "skipped": True}
        tmp = dest.with_name(f"{dest.stem}.tmp{ext}")
        if codec == "prores":
            cmd = [
                ffmpeg_bin, "-nostdin", "-loglevel", "error", "-y", "-i", str(src),
                "-vf", "scale=-2:'min(720,ih)'",
                "-c:v", "prores_ks", "-profile:v", "0", "-vendor", "apl0",
                "-pix_fmt", "yuv422p10le",
                "-c:a", "pcm_s16le",
                str(tmp),
            ]
        else:
            cmd = [
                ffmpeg_bin, "-nostdin", "-loglevel", "error", "-y", "-i", str(src),
                "-vf", "scale=-2:'min(720,ih)'",
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "22", "-g", "15",
                "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "128k",
                "-movflags", "+faststart",
                str(tmp),
            ]
        try:
            subprocess.run(cmd, check=True)
            tmp.replace(dest)
            return True, {"source": str(src), "proxy": str(dest), "codec": codec}
        except Exception as exc:
            tmp.unlink(missing_ok=True)
            return False, {"source": str(src), "error": str(exc)}

    created: list[dict[str, Any]] = []
    failed: list[dict[str, Any]] = []
    max_w = max(1, min(int(workers), 8, len(videos)))
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_w) as pool:
        for ok, res in pool.map(_transcode, videos):
            if ok:
                created.append(res)
            else:
                failed.append(res)
    return {"codec": codec, "out_dir": str(out_dir), "proxies": created, "failed": failed}


def extract_frames(
    video: Path,
    out_dir: Path,
    *,
    every: float = 2.0,
    max_frames: int = 24,
    fmt: str = "png",
) -> dict[str, Any]:
    """Extract reference stills/textures from a video at regular intervals."""
    ffmpeg_bin = _require_ffmpeg()
    src = Path(video).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError(f"Video not found: {src}")
    if every <= 0:
        raise ValueError("--every must be positive")
    if fmt not in ("png", "jpg"):
        raise ValueError("--format must be 'png' or 'jpg'")

    out_dir = Path(out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    fps_expr = f"1/{every:.4f}"
    pattern = str(out_dir / f"{src.stem}_frame_%03d.{fmt}")
    cmd = [
        ffmpeg_bin, "-nostdin", "-loglevel", "error", "-y", "-i", str(src),
        "-vf", f"fps={fps_expr}",
        "-frames:v", str(max(1, int(max_frames))),
        pattern,
    ]
    subprocess.run(cmd, check=True)
    frames = sorted(str(p.resolve()) for p in out_dir.glob(f"{src.stem}_frame_*.{fmt}"))
    return {"video": str(src), "out_dir": str(out_dir), "count": len(frames), "frames": frames}


def build_moodboard(
    media_dir: Path,
    out_path: Path,
    *,
    cols: int = 4,
    tile_w: int = 320,
    max_items: int = 24,
) -> dict[str, Any]:
    """Stitch videos (mid-frame) and photos from a folder into a single moodboard JPEG."""
    ffmpeg_bin = _require_ffmpeg()
    folder = Path(media_dir).expanduser().resolve()
    if not folder.is_dir():
        raise NotADirectoryError(f"Directory not found: {folder}")

    candidates = [
        p for p in sorted(folder.iterdir())
        if p.is_file()
        and (p.suffix.lower() in VIDEO_EXTS or p.suffix.lower() in IMAGE_EXTS)
        and not p.name.startswith(("qc-", "moodboard"))
    ][: max(1, max_items)]

    if not candidates:
        raise ValueError(f"No video or image files found in {folder}")

    dest = Path(out_path).expanduser().resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="uva-mood-") as tmp:
        tmp_dir = Path(tmp)
        tiles: list[Path] = []
        for idx, item in enumerate(candidates):
            tile_file = tmp_dir / f"tile_{idx:03d}.png"
            if item.suffix.lower() in IMAGE_EXTS:
                cmd = [
                    ffmpeg_bin, "-nostdin", "-v", "error", "-y", "-i", str(item),
                    "-vf", f"scale={tile_w}:{int(tile_w * 9 / 16)}:force_original_aspect_ratio=increase,crop={tile_w}:{int(tile_w * 9 / 16)},setsar=1",
                    "-frames:v", "1", str(tile_file),
                ]
            else:
                mid = 0.0
                try:
                    dur = extract_duration(_probe_streams(item)) or 0.0
                    mid = max(0.0, dur * 0.45)
                except Exception:
                    mid = 0.0
                cmd = [
                    ffmpeg_bin, "-nostdin", "-v", "error", "-y", "-ss", f"{mid:.3f}", "-i", str(item),
                    "-vf", f"scale={tile_w}:{int(tile_w * 9 / 16)}:force_original_aspect_ratio=increase,crop={tile_w}:{int(tile_w * 9 / 16)},setsar=1",
                    "-frames:v", "1", str(tile_file),
                ]
            proc = subprocess.run(cmd, capture_output=True, check=False)
            if proc.returncode == 0 and tile_file.is_file() and tile_file.stat().st_size > 0:
                tiles.append(tile_file)

        if not tiles:
            raise RuntimeError("Could not extract any frames for moodboard.")

        eff_cols = max(1, min(int(cols), len(tiles)))
        eff_rows = math.ceil(len(tiles) / eff_cols)
        inputs: list[str] = []
        for t in tiles:
            inputs.extend(["-i", str(t)])
        concat_in = "".join(f"[{i}:v]" for i in range(len(tiles)))
        filt = f"{concat_in}concat=n={len(tiles)}:v=1:a=0,tile={eff_cols}x{eff_rows}[sheet]"
        subprocess.run(
            [
                ffmpeg_bin, "-nostdin", "-v", "error", "-y", *inputs,
                "-filter_complex", filt, "-map", "[sheet]", "-frames:v", "1", str(dest),
            ],
            check=True,
        )

    return {
        "media_dir": str(folder),
        "out": str(dest),
        "item_count": len(tiles),
        "items": [str(p.name) for p in candidates[: len(tiles)]],
    }


def normalize_loudness(
    input_path: Path,
    output_path: Path,
    *,
    target_lufs: float = -14.0,
    true_peak: float = -1.5,
    lra: float = 11.0,
    force: bool = False,
) -> dict[str, Any]:
    """Normalize audio loudness to broadcast/YouTube EBU R128 standard (default -14 LUFS)."""
    ffmpeg_bin = _require_ffmpeg()
    src = Path(input_path).expanduser().resolve()
    dest = Path(output_path).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError(f"Input not found: {src}")
    if dest.exists() and not force:
        raise FileExistsError(f"Output already exists: {dest} (pass --force to overwrite)")
    if dest == src:
        raise ValueError("Output path must differ from input path.")

    info = _probe_streams(src)
    streams = info.get("streams") or []
    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    has_video = any(s.get("codec_type") == "video" for s in streams)
    if not has_audio:
        raise ValueError(f"Input has no audio stream: {src}")

    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(f"{dest.stem}.ln_tmp{dest.suffix}")
    cmd = [
        ffmpeg_bin, "-nostdin", "-loglevel", "error", "-y", "-i", str(src),
        "-af", f"loudnorm=I={target_lufs}:TP={true_peak}:LRA={lra}",
    ]
    if has_video:
        cmd.extend(["-c:v", "copy"])
    if dest.suffix.lower() == ".wav":
        cmd.extend(["-c:a", "pcm_s16le"])
    elif dest.suffix.lower() == ".mp3":
        cmd.extend(["-c:a", "libmp3lame", "-b:a", "192k"])
    else:
        cmd.extend(["-c:a", "aac", "-b:a", "192k"])
    cmd.append(str(tmp))

    try:
        subprocess.run(cmd, check=True)
        tmp.replace(dest)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise

    return {"source": str(src), "output": str(dest), "target_lufs": target_lufs, "true_peak": true_peak}


def detect_audio_beats(
    media_path: Path,
    *,
    sensitivity: float = 1.25,
    min_gap: float = 0.35,
) -> dict[str, Any]:
    """Detect audio energy peaks / beat hits using FFmpeg astats RMS analysis."""
    ffmpeg_bin = _require_ffmpeg()
    src = Path(media_path).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError(f"Media not found: {src}")

    info = _probe_streams(src)
    if not any(s.get("codec_type") == "audio" for s in (info.get("streams") or [])):
        raise ValueError(f"No audio stream found in {src}")
    duration = round(extract_duration(info) or 0.0, 3)

    # Frame-level RMS via fixed 50ms chunks (asetnsamples) for consistent beat timing across codecs
    cmd = [
        ffmpeg_bin, "-nostdin", "-hide_banner", "-i", str(src),
        "-af", "asetnsamples=n=2205:p=0,astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.RMS_level:file=-",
        "-f", "null", "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    samples: list[tuple[float, float]] = []
    cur_t: float | None = None
    for line in proc.stdout.splitlines():
        mt = re.search(r"pts_time:([0-9.]+)", line)
        if mt:
            cur_t = float(mt.group(1))
            continue
        mr = re.search(r"RMS_level=(-?[0-9.]+|-inf|nan)", line, re.IGNORECASE)
        if mr and cur_t is not None:
            raw_val = mr.group(1).lower()
            if raw_val in ("-inf", "nan"):
                db = -90.0
            else:
                db = max(-90.0, float(raw_val))
            samples.append((cur_t, db))
            cur_t = None

    if len(samples) < 3:
        return {"path": str(src), "duration": duration, "bpm_estimate": None, "peak_count": 0, "beats": []}

    # Convert dB to linear energy and pick local maxima above mean + sensitivity * std
    energies = [10 ** (db / 20.0) for _, db in samples]
    mean_e = sum(energies) / len(energies)
    var_e = sum((e - mean_e) ** 2 for e in energies) / len(energies)
    std_e = math.sqrt(var_e)
    threshold = mean_e + sensitivity * max(std_e, 1e-6)

    beats: list[float] = []
    for i in range(1, len(samples) - 1):
        e = energies[i]
        if e >= threshold and e >= energies[i - 1] and e >= energies[i + 1]:
            t = round(samples[i][0], 3)
            if not beats or (t - beats[-1]) >= min_gap:
                beats.append(t)

    bpm = None
    if len(beats) >= 2:
        intervals = [beats[i] - beats[i - 1] for i in range(1, len(beats)) if 0.2 <= (beats[i] - beats[i - 1]) <= 2.5]
        if intervals:
            avg_iv = sum(intervals) / len(intervals)
            bpm = round(60.0 / avg_iv, 1)

    return {
        "path": str(src),
        "duration": duration,
        "bpm_estimate": bpm,
        "peak_count": len(beats),
        "beats": beats,
    }


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    px = sub.add_parser("proxy", help="Generate editing proxies in parallel (ProRes Proxy or 720p H.264)")
    px.add_argument("target", help="Video file or directory")
    px.add_argument("--out-dir", required=True)
    px.add_argument("--codec", default="h264-proxy", choices=["h264-proxy", "prores"])
    px.add_argument("--workers", type=int, default=4)
    px.add_argument("--force", action="store_true")
    px.add_argument("--json", action="store_true")

    fr = sub.add_parser("frames", help="Extract reference stills/textures from a video")
    fr.add_argument("video")
    fr.add_argument("--out-dir", required=True)
    fr.add_argument("--every", type=float, default=2.0)
    fr.add_argument("--max-frames", type=int, default=24)
    fr.add_argument("--format", default="png", choices=["png", "jpg"])
    fr.add_argument("--json", action="store_true")

    mb = sub.add_parser("moodboard", help="Generate a visual moodboard contact sheet from a folder")
    mb.add_argument("dir")
    mb.add_argument("--out", required=True)
    mb.add_argument("--cols", type=int, default=4)
    mb.add_argument("--tile-width", type=int, default=320)
    mb.add_argument("--max-items", type=int, default=24)
    mb.add_argument("--json", action="store_true")

    ln = sub.add_parser("loudnorm", help="Normalize audio loudness (EBU R128, default -14 LUFS)")
    ln.add_argument("input")
    ln.add_argument("--out", required=True)
    ln.add_argument("--target", type=float, default=-14.0)
    ln.add_argument("--true-peak", type=float, default=-1.5)
    ln.add_argument("--force", action="store_true")
    ln.add_argument("--json", action="store_true")

    bt = sub.add_parser("beats", help="Detect audio beat/drop timestamps and estimate BPM")
    bt.add_argument("media")
    bt.add_argument("--sensitivity", type=float, default=1.25)
    bt.add_argument("--min-gap", type=float, default=0.35)
    bt.add_argument("--json", action="store_true")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.cmd == "proxy":
            res = generate_proxies(Path(args.target), Path(args.out_dir), codec=args.codec, workers=args.workers, force=args.force)
        elif args.cmd == "frames":
            res = extract_frames(Path(args.video), Path(args.out_dir), every=args.every, max_frames=args.max_frames, fmt=args.format)
        elif args.cmd == "moodboard":
            res = build_moodboard(Path(args.dir), Path(args.out), cols=args.cols, tile_w=args.tile_width, max_items=args.max_items)
        elif args.cmd == "loudnorm":
            res = normalize_loudness(Path(args.input), Path(args.out), target_lufs=args.target, true_peak=args.true_peak, force=args.force)
        elif args.cmd == "beats":
            res = detect_audio_beats(Path(args.media), sensitivity=args.sensitivity, min_gap=args.min_gap)
        else:
            parser.error("Unknown command")
            return 2
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

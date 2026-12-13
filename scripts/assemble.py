#!/usr/bin/env python3
"""Render pro-grade B-roll cutaways (video & still photos) over a video while preserving original audio.

Supports:
- Full-frame (`full`), Picture-in-Picture (`pip-tr`, `pip-tl`, `pip-br`, `pip-bl`),
  and 50/50 split-screen (`split-left`, `split-right`, `split-top`, `split-bottom`) layouts
- `cover` (center-crop) and `contain` (letterbox over blurred background — ideal for 9:16 Reels)
- Still photos with Ken Burns motion (`zoom-in`, `zoom-out`, `pan-left`, `pan-right`, `static`)
- Hard `cut` or smooth alpha `fade` transitions
- Playback `speed` multiplier and seamless `loop` for short video clips
- Bit-exact original audio copy (`-c:a copy`) when muted, OR B-roll audio mixing with original audio ducking
- Atomic temp-file output, overwrite protection, `--dry-run`, and `--qc-dir` visual QC verification strips

Examples:
  assemble.py edit.json --out final.mp4 --dry-run
  assemble.py edit.json --out final.mp4 --qc-dir work/qc/
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
VALID_LAYOUTS = {
    "full",
    "pip-tr",
    "pip-tl",
    "pip-br",
    "pip-bl",
    "split-left",
    "split-right",
    "split-top",
    "split-bottom",
}
VALID_FITS = {"cover", "contain"}
VALID_MOTIONS = {"zoom-in", "zoom-out", "pan-left", "pan-right", "static"}
VALID_TRANSITIONS = {"cut", "fade"}


def asset_path(value: str, root: Path) -> Path:
    path = Path(value).expanduser()
    return (root / path).resolve() if not path.is_absolute() else path.resolve()


def even(n: int) -> int:
    n = max(2, int(round(n)))
    return n if n % 2 == 0 else n - 1


def number(value: Any, name: str, *, allow_zero: bool = True, max_val: float | None = None) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    val = float(value)
    if allow_zero:
        if val < 0:
            raise ValueError(f"{name} must be a non-negative number")
    elif val <= 0:
        raise ValueError(f"{name} must be a positive number")
    if max_val is not None and val > max_val:
        raise ValueError(f"{name} must be <= {max_val}")
    return val


def parse_fps(raw: str | None) -> float:
    if not raw or raw == "0/0":
        return 30.0
    try:
        val = float(Fraction(raw))
        return val if val > 0 else 30.0
    except Exception:
        return 30.0


def probe(path: Path) -> dict[str, Any]:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration:stream=codec_type,width,height,r_frame_rate,avg_frame_rate",
            "-of",
            "json",
            str(path),
        ],
        text=True,
    )
    return json.loads(out)


def is_still_image(path: Path) -> bool:
    return path.suffix.lower() in IMAGE_EXTS


def atempo_chain(speed: float) -> str:
    """Build valid ffmpeg atempo filter chain (each stage in [0.5, 2.0])."""
    factors: list[float] = []
    remaining = speed
    while remaining > 2.0:
        factors.append(2.0)
        remaining /= 2.0
    while remaining < 0.5:
        factors.append(0.5)
        remaining /= 0.5
    factors.append(remaining)
    return ",".join(f"atempo={f:.6f}" for f in factors)


def target_box(layout: str, width: int, height: int, pip_scale: float, pip_margin: int) -> tuple[int, int, str, str]:
    """Return (target_w, target_h, overlay_x, overlay_y)."""
    if layout == "full":
        return width, height, "0", "0"
    if layout == "split-left":
        return even(width // 2), height, "0", "0"
    if layout == "split-right":
        tw = even(width // 2)
        return tw, height, str(width - tw), "0"
    if layout == "split-top":
        return width, even(height // 2), "0", "0"
    if layout == "split-bottom":
        th = even(height // 2)
        return width, th, "0", str(height - th)

    # Picture-in-Picture
    tw = even(width * pip_scale)
    th = even(height * pip_scale)
    m = max(0, int(pip_margin))
    if layout == "pip-tl":
        return tw, th, str(m), str(m)
    if layout == "pip-tr":
        return tw, th, f"W-w-{m}", str(m)
    if layout == "pip-bl":
        return tw, th, str(m), f"H-h-{m}"
    return tw, th, f"W-w-{m}", f"H-h-{m}"  # pip-br


def fit_filter_chain(in_label: str, out_label: str, tw: int, th: int, fit: str, idx: int) -> list[str]:
    if fit == "cover":
        return [
            f"{in_label}scale={tw}:{th}:force_original_aspect_ratio=increase,crop={tw}:{th},setsar=1{out_label}"
        ]
    # Blurred-background contain (ideal for landscape clips inside 9:16 vertical videos)
    bg = f"[bg{idx}]"
    fg = f"[fg{idx}]"
    bgb = f"[bgb{idx}]"
    fgs = f"[fgs{idx}]"
    return [
        f"{in_label}split=2{bg}{fg}",
        f"{bg}scale={tw}:{th}:force_original_aspect_ratio=increase,crop={tw}:{th},gblur=sigma=20,setsar=1{bgb}",
        f"{fg}scale={tw}:{th}:force_original_aspect_ratio=decrease,setsar=1{fgs}",
        f"{bgb}{fgs}overlay=(W-w)/2:(H-h)/2,setsar=1{out_label}",
    ]


def ken_burns_filter(in_label: str, out_label: str, tw: int, th: int, duration: float, fps: float, motion: str, fit: str, idx: int) -> list[str]:
    frames = max(2, int(round(duration * fps)))
    denom = max(1, frames - 1)
    # Render onto a 2x canvas for smooth subpixel zoom/pan
    cw, ch = tw * 2, th * 2
    chains = fit_filter_chain(in_label, f"[kb_src{idx}]", cw, ch, fit, idx)
    if motion == "zoom-in":
        z_expr = f"1+0.12*(on/{denom})"
        x_expr = "iw/2-(iw/zoom/2)"
        y_expr = "ih/2-(ih/zoom/2)"
    elif motion == "zoom-out":
        z_expr = f"1.12-0.12*(on/{denom})"
        x_expr = "iw/2-(iw/zoom/2)"
        y_expr = "ih/2-(ih/zoom/2)"
    elif motion == "pan-right":
        z_expr = "1.12"
        x_expr = f"(iw-iw/zoom)*(on/{denom})"
        y_expr = "ih/2-(ih/zoom/2)"
    elif motion == "pan-left":
        z_expr = "1.12"
        x_expr = f"(iw-iw/zoom)*(1-on/{denom})"
        y_expr = "ih/2-(ih/zoom/2)"
    else:  # static
        z_expr = "1"
        x_expr = "0"
        y_expr = "0"

    chains.append(
        f"[kb_src{idx}]zoompan=z='{z_expr}':x='{x_expr}':y='{y_expr}':d={frames}:s={tw}x{th}:fps={fps:.4f},"
        f"trim=duration={duration},setpts=PTS-STARTPTS,setsar=1{out_label}"
    )
    return chains


def build_plan(manifest_path: Path, output_path: Path, *, force: bool = False) -> dict[str, Any]:
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise ValueError("ffmpeg and ffprobe are required")

    manifest_path = manifest_path.expanduser().resolve()
    if not manifest_path.is_file():
        raise ValueError(f"Manifest not found: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    root = manifest_path.parent

    source = asset_path(manifest["video"], root)
    output = output_path.expanduser().resolve()
    if not source.is_file():
        raise ValueError(f"Video not found: {source}")
    if output.exists() and not force:
        raise ValueError(f"Output already exists: {output} (pass --force to overwrite)")
    if output == source:
        raise ValueError("Output path must not be the same as the source video")

    src_info = probe(source)
    vstream = next((s for s in src_info.get("streams", []) if s.get("codec_type") == "video"), None)
    if vstream is None:
        raise ValueError("Input has no video stream")
    src_has_audio = any(s.get("codec_type") == "audio" for s in src_info.get("streams", []))
    width, height = int(vstream["width"]), int(vstream["height"])
    if width % 2 or height % 2:
        raise ValueError("Source dimensions must be even for H.264 output")
    src_fps = parse_fps(vstream.get("avg_frame_rate") or vstream.get("r_frame_rate"))
    src_duration = float(src_info["format"]["duration"])

    cuts = manifest.get("cutaways")
    if not isinstance(cuts, list) or not cuts:
        raise ValueError("cutaways must be a non-empty list")

    crf = int(manifest.get("crf", 18))
    if not (0 <= crf <= 51):
        raise ValueError("crf must be between 0 and 51")
    preset = str(manifest.get("preset", "medium"))

    cmd: list[str] = ["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(source)]
    v_filters: list[str] = []
    a_filters: list[str] = []
    audio_mix_labels: list[str] = []
    duck_terms: list[tuple[float, float, float]] = []
    cut_summary: list[dict[str, Any]] = []

    previous_end = 0.0
    for idx, cut in enumerate(cuts):
        if not isinstance(cut, dict):
            raise ValueError(f"Cutaway #{idx} must be an object")
        start = number(cut["at"], "at")
        duration = number(cut["duration"], "duration", allow_zero=False)
        clip_start = number(cut.get("source_start", 0.0), "source_start")
        speed = number(cut.get("speed", 1.0), "speed", allow_zero=False, max_val=8.0)
        loop = bool(cut.get("loop", False))
        layout = str(cut.get("layout", "full"))
        fit = str(cut.get("fit", "cover"))
        transition = str(cut.get("transition", "cut"))
        transition_dur = number(cut.get("transition_duration", 0.35), "transition_duration")
        pip_scale = number(cut.get("pip_scale", 0.35), "pip_scale", allow_zero=False, max_val=0.85)
        pip_margin = int(cut.get("pip_margin", 32))
        audio_vol = number(cut.get("audio_volume", 0.0), "audio_volume", max_val=2.0)
        duck_orig = number(cut.get("duck_original", 1.0), "duck_original", max_val=1.0)

        if layout not in VALID_LAYOUTS:
            raise ValueError(f"Invalid layout '{layout}'. Valid: {sorted(VALID_LAYOUTS)}")
        if fit not in VALID_FITS:
            raise ValueError(f"Invalid fit '{fit}'. Valid: {sorted(VALID_FITS)}")
        if transition not in VALID_TRANSITIONS:
            raise ValueError(f"Invalid transition '{transition}'. Valid: {sorted(VALID_TRANSITIONS)}")
        if start < previous_end - 1e-6 or start + duration > src_duration + 0.002:
            raise ValueError("Cutaways must be ordered, non-overlapping and inside the original video")

        asset = asset_path(cut["file"], root)
        if not asset.is_file():
            raise ValueError(f"B-roll not found: {asset}")

        still = is_still_image(asset)
        motion = str(cut.get("motion", "zoom-in" if still else "static"))
        if motion not in VALID_MOTIONS:
            raise ValueError(f"Invalid motion '{motion}'. Valid: {sorted(VALID_MOTIONS)}")

        info = probe(asset)
        if not any(s.get("codec_type") == "video" for s in info.get("streams", [])):
            raise ValueError(f"B-roll has no video stream: {asset}")
        asset_has_audio = (not still) and any(s.get("codec_type") == "audio" for s in info.get("streams", []))

        needed_src_dur = duration * speed
        if not still and not loop:
            asset_dur = float((info.get("format") or {}).get("duration") or 0.0)
            if clip_start + needed_src_dur > asset_dur + 0.002:
                raise ValueError(
                    f"B-roll is too short: {asset} (needs {clip_start + needed_src_dur:.2f}s, has {asset_dur:.2f}s; set loop:true to loop)"
                )

        if not still and loop:
            cmd.extend(["-stream_loop", "-1"])
        cmd.extend(["-i", str(asset)])
        in_idx = idx + 1

        tw, th, ox, oy = target_box(layout, width, height, pip_scale, pip_margin)

        if still:
            v_filters.extend(ken_burns_filter(f"[{in_idx}:v:0]", f"[raw{idx}]", tw, th, duration, src_fps, motion, fit, idx))
        else:
            v_filters.append(
                f"[{in_idx}:v:0]trim=start={clip_start}:duration={needed_src_dur},"
                f"setpts=(PTS-STARTPTS)/{speed:.6f},fps={src_fps:.4f}[trim{idx}]"
            )
            v_filters.extend(fit_filter_chain(f"[trim{idx}]", f"[raw{idx}]", tw, th, fit, idx))

        # Optional PiP border + optional fade alpha + timeline PTS shift
        post_ops: list[str] = []
        if layout.startswith("pip-"):
            post_ops.append("format=yuva420p")
            post_ops.append("pad=w=iw+8:h=ih+8:x=4:y=4:color=white@0.85")
        if transition == "fade" and transition_dur > 0:
            td = min(transition_dur, duration / 2.0)
            fade_out_st = max(0.0, duration - td)
            if "format=yuva420p" not in post_ops:
                post_ops.append("format=yuva420p")
            post_ops.append(f"fade=t=in:st=0:d={td:.4f}:alpha=1")
            post_ops.append(f"fade=t=out:st={fade_out_st:.4f}:d={td:.4f}:alpha=1")

        post_ops.append(f"setpts=PTS+{start:.6f}/TB")
        v_filters.append(f"[raw{idx}]{','.join(post_ops)}[cut{idx}]")

        base = "[0:v:0]" if idx == 0 else f"[v{idx - 1}]"
        v_filters.append(
            f"{base}[cut{idx}]overlay={ox}:{oy}:eof_action=pass:repeatlast=0:"
            f"enable='between(t,{start:.6f},{start + duration:.6f})'[v{idx}]"
        )

        # Optional audio mixing for this cutaway
        if audio_vol > 0.0 and asset_has_audio:
            delay_ms = int(round(start * 1000))
            a_ops = [f"atrim=start={clip_start}:duration={needed_src_dur}", "asetpts=PTS-STARTPTS"]
            if abs(speed - 1.0) > 1e-4:
                a_ops.append(atempo_chain(speed))
            a_ops.append(f"volume={audio_vol:.4f}")
            a_ops.append(f"adelay={delay_ms}|{delay_ms}")
            a_filters.append(f"[{in_idx}:a:0]{','.join(a_ops)}[ca{idx}]")
            audio_mix_labels.append(f"[ca{idx}]")
            if duck_orig < 0.999:
                duck_terms.append((start, start + duration, duck_orig))

        cut_summary.append({
            "index": idx,
            "file": str(asset),
            "kind": "photo" if still else "video",
            "at": start,
            "duration": duration,
            "layout": layout,
            "fit": fit,
            "motion": motion if still else None,
            "transition": transition,
            "speed": speed,
            "loop": loop,
            "audio_volume": audio_vol if asset_has_audio else 0.0,
        })
        previous_end = start + duration

    mix_audio = bool(audio_mix_labels)
    if mix_audio:
        if src_has_audio:
            if duck_terms:
                expr = "1"
                for s, e, d in reversed(duck_terms):
                    expr = f"if(between(t,{s:.4f},{e:.4f}),{d:.4f},{expr})"
                a_filters.insert(0, f"[0:a:0]volume='{expr}':eval=frame[orig_a]")
                inputs_str = "[orig_a]" + "".join(audio_mix_labels)
                n_inputs = 1 + len(audio_mix_labels)
            else:
                inputs_str = "[0:a:0]" + "".join(audio_mix_labels)
                n_inputs = 1 + len(audio_mix_labels)
            a_filters.append(
                f"{inputs_str}amix=inputs={n_inputs}:duration=first:dropout_transition=0:normalize=0[aout]"
            )
        else:
            inputs_str = "".join(audio_mix_labels)
            a_filters.append(
                f"{inputs_str}amix=inputs={len(audio_mix_labels)}:duration=longest:dropout_transition=0:normalize=0[aout]"
            )

    all_filters = v_filters + a_filters
    temp_out = output.with_name(output.stem + ".tmp" + output.suffix)
    cmd.extend([
        "-filter_complex",
        ";".join(all_filters),
        "-map",
        f"[v{len(cuts) - 1}]",
    ])
    if mix_audio:
        cmd.extend(["-map", "[aout]", "-c:a", "aac", "-b:a", "192k"])
    else:
        cmd.extend(["-map", "0:a?", "-c:a", "copy"])

    cmd.extend([
        "-map_metadata",
        "0",
        "-c:v",
        "libx264",
        "-preset",
        preset,
        "-crf",
        str(crf),
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(temp_out),
    ])

    return {
        "source": str(source),
        "output": str(output),
        "temp_output": str(temp_out),
        "width": width,
        "height": height,
        "fps": round(src_fps, 3),
        "duration": round(src_duration, 3),
        "audio_mode": "mixed" if mix_audio else ("copy" if src_has_audio else "none"),
        "cutaways": cut_summary,
        "command": cmd,
    }


def generate_qc_frames(output: Path, plan: dict[str, Any], qc_dir: Path) -> dict[str, Any]:
    """Extract before / mid / after frames for each cutaway and stitch a QC contact sheet."""
    qc_dir = qc_dir.expanduser().resolve()
    qc_dir.mkdir(parents=True, exist_ok=True)
    dur = float(plan["duration"])
    frame_paths: list[Path] = []

    for c in plan["cutaways"]:
        idx = c["index"]
        at = float(c["at"])
        cdur = float(c["duration"])
        samples = [
            ("before", max(0.0, at - 0.25)),
            ("mid", min(dur - 0.05, at + cdur / 2.0)),
            ("after", min(dur - 0.05, at + cdur + 0.25)),
        ]
        for label, ts in samples:
            dest = qc_dir / f"cut{idx:02d}-{label}.png"
            subprocess.run(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-v",
                    "error",
                    "-y",
                    "-ss",
                    f"{max(0.0, ts):.3f}",
                    "-i",
                    str(output),
                    "-frames:v",
                    "1",
                    str(dest),
                ],
                check=True,
            )
            frame_paths.append(dest)

    sheet_path = qc_dir / "qc-sheet.jpg"
    if frame_paths:
        rows = len(plan["cutaways"])
        inputs: list[str] = []
        for fp in frame_paths:
            inputs.extend(["-i", str(fp)])
        stack_in = "".join(f"[s{i}]" for i in range(len(frame_paths)))
        # Use tile via concat for arbitrary aspect ratios without hardcoded row heights
        tile_filt = (
            ";".join(f"[{i}:v]scale=320:-2,setsar=1[s{i}]" for i in range(len(frame_paths)))
            + f";{stack_in}concat=n={len(frame_paths)}:v=1:a=0,tile=3x{rows}[sheet]"
        )
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-y",
                *inputs,
                "-filter_complex",
                tile_filt,
                "-map",
                "[sheet]",
                "-frames:v",
                "1",
                str(sheet_path),
            ],
            check=True,
        )

    return {
        "qc_dir": str(qc_dir),
        "frames": [str(p) for p in frame_paths],
        "sheet": str(sheet_path) if sheet_path.exists() else None,
    }


def run(
    manifest_path: str | Path,
    output_path: str | Path,
    *,
    force: bool = False,
    dry_run: bool = False,
    qc_dir: str | Path | None = None,
) -> dict[str, Any]:
    plan = build_plan(Path(manifest_path), Path(output_path), force=force)
    if dry_run:
        return plan

    output = Path(plan["output"])
    temp_out = Path(plan["temp_output"])
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(plan["command"], check=True)
        temp_out.replace(output)
    except Exception:
        if temp_out.exists():
            try:
                temp_out.unlink()
            except OSError:
                pass
        raise

    if qc_dir is not None:
        plan["qc"] = generate_qc_frames(output, plan, Path(qc_dir))
    return plan


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("manifest", help="Path to JSON assembly manifest")
    parser.add_argument("--out", required=True, help="Output video path (must not exist unless --force)")
    parser.add_argument("--force", action="store_true", help="Overwrite existing output file")
    parser.add_argument("--dry-run", action="store_true", help="Validate manifest and print render plan without rendering")
    parser.add_argument("--qc-dir", default=None, help="Generate before/mid/after QC frames and contact sheet")
    parser.add_argument("--json", action="store_true", help="Output structured JSON result")
    args = parser.parse_args(argv)

    try:
        result = run(args.manifest, args.out, force=args.force, dry_run=args.dry_run, qc_dir=args.qc_dir)
    except (KeyError, ValueError, OSError, subprocess.CalledProcessError, json.JSONDecodeError) as exc:
        sys.exit(f"B-roll assembly failed: {exc}")

    if args.json or args.dry_run:
        print(json.dumps(result, indent=2))
    else:
        print(f"B-roll edit: {result['output']} ({len(result['cutaways'])} cutaway(s), audio={result['audio_mode']})")
        if result.get("qc", {}).get("sheet"):
            print(f"QC sheet:    {result['qc']['sheet']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

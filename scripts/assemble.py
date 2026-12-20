#!/usr/bin/env python3
"""Render pro-grade B-roll cutaways (video & still photos) over a video while preserving original audio.

Supports:
- Full-frame (`full`), Picture-in-Picture (`pip-tr`, `pip-tl`, `pip-br`, `pip-bl`),
  and 50/50 split-screen (`split-left`, `split-right`, `split-top`, `split-bottom`) layouts
- `cover` (center-crop) and `contain` (letterbox over blurred background — ideal for 9:16 Reels)
- Still photos with Ken Burns motion (`zoom-in`, `zoom-out`, `pan-left`, `pan-right`, `static`)
- Hard `cut` or smooth alpha `fade` transitions
- Playback `speed` multiplier and seamless `loop` for short video clips
- Color grading presets (`none`, `cinematic`, `vintage`, `bw`, `vibrant`, `cool`)
- Optional source credit / label burn-in (`credit` + `credit_position`)
- Optional background music bed (`music` with `loop`, `volume`, `fade_in`, `fade_out`, `start`)
- Bit-exact original audio copy (`-c:a copy`) when muted & no music, OR mixed audio with ducking
- Mobile rotation metadata support, `--auto-even`, atomic temp-file output, `--dry-run`, and `--qc-dir`

Examples:
  assemble.py edit.json --out final.mp4 --dry-run
  assemble.py edit.json --out final.mp4 --qc-dir work/qc/
  assemble.py edit.json --out final.mp4 --auto-even --json
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
import tempfile
from fractions import Fraction
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from _common import detect_hw_h264_encoder, display_dimensions, escape_drawtext, extract_duration

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
FASTSTART_EXTS = {".mp4", ".mov", ".m4v"}
LETTERBOX_RATIOS = {"2.39:1": 2.39, "2.35:1": 2.35, "1.85:1": 1.85}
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
VALID_CREDIT_POSITIONS = {"bl", "br", "tl", "tr"}
GRADE_FILTERS: dict[str, str | None] = {
    "none": None,
    "cinematic": "eq=contrast=1.08:saturation=0.92,colorbalance=rs=-0.04:gs=-0.01:bs=0.05:rh=0.04:gh=0.01:bh=-0.03",
    "vintage": "eq=contrast=0.95:saturation=0.65:brightness=0.03,colorbalance=rs=0.08:gs=0.03:bs=-0.06",
    "bw": "hue=s=0,eq=contrast=1.1",
    "vibrant": "eq=contrast=1.06:saturation=1.28",
    "cool": "eq=contrast=1.03:saturation=0.95,colorbalance=rs=-0.05:gs=0.0:bs=0.07",
}

_DRAWTEXT_AVAILABLE: bool | None = None


def has_drawtext() -> bool:
    global _DRAWTEXT_AVAILABLE
    if _DRAWTEXT_AVAILABLE is not None:
        return _DRAWTEXT_AVAILABLE
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        _DRAWTEXT_AVAILABLE = False
        return False
    try:
        out = subprocess.check_output([ffmpeg_bin, "-hide_banner", "-filters"], stderr=subprocess.STDOUT, text=True, timeout=10)
        _DRAWTEXT_AVAILABLE = any(
            len(line.strip().split()) >= 2 and line.strip().split()[1] == "drawtext"
            for line in out.splitlines()
        )
    except Exception:
        _DRAWTEXT_AVAILABLE = False
    return _DRAWTEXT_AVAILABLE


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
            "format=duration:stream=codec_type,width,height,duration,r_frame_rate,avg_frame_rate:stream_tags=rotate,DURATION:stream_side_data=rotation",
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

    tw = even(width * pip_scale)
    th = even(height * pip_scale)
    m = max(0, int(pip_margin))
    if layout == "pip-tl":
        return tw, th, str(m), str(m)
    if layout == "pip-tr":
        return tw, th, f"W-w-{m}", str(m)
    if layout == "pip-bl":
        return tw, th, str(m), f"H-h-{m}"
    return tw, th, f"W-w-{m}", f"H-h-{m}"


def fit_filter_chain(in_label: str, out_label: str, tw: int, th: int, fit: str, idx: int) -> list[str]:
    if fit == "cover":
        return [
            f"{in_label}scale={tw}:{th}:force_original_aspect_ratio=increase,crop={tw}:{th},setsar=1{out_label}"
        ]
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


def _drawtext_filter(text: str, position: str, box_h: int, text_file: Path | None = None) -> str:
    fontsize = max(12, min(28, int(round(box_h * 0.032))))
    pad = max(10, int(round(box_h * 0.025)))
    if position == "tl":
        x, y = str(pad), str(pad)
    elif position == "tr":
        x, y = f"w-tw-{pad}", str(pad)
    elif position == "br":
        x, y = f"w-tw-{pad}", f"h-th-{pad}"
    else:  # bl
        x, y = str(pad), f"h-th-{pad}"
    if text_file is not None:
        safe_path = str(text_file).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
        text_arg = f"textfile='{safe_path}'"
    else:
        text_arg = f"text='{escape_drawtext(text)}'"
    return (
        f"drawtext={text_arg}:expansion=none:fontsize={fontsize}:fontcolor=white:"
        f"box=1:boxcolor=black@0.55:boxborderw=6:x={x}:y={y}"
    )


def build_plan(
    manifest_path: Path,
    output_path: Path,
    *,
    force: bool = False,
    auto_even: bool = False,
    draft: bool = False,
    hwaccel: str = "none",
    threads: int | None = None,
    normalize_audio: bool = False,
    text_dir: Path | None = None,
) -> dict[str, Any]:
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

    effective_auto_even = bool(auto_even or manifest.get("auto_even", False) or draft)
    effective_normalize = bool(normalize_audio or manifest.get("normalize_audio", False))
    letterbox = manifest.get("letterbox")
    if letterbox is not None and str(letterbox) not in LETTERBOX_RATIOS:
        raise ValueError(f"Invalid letterbox '{letterbox}'. Valid: {', '.join(LETTERBOX_RATIOS)}")

    src_info = probe(source)
    vstream = next((s for s in src_info.get("streams", []) if s.get("codec_type") == "video"), None)
    if vstream is None:
        raise ValueError("Input has no video stream")
    src_has_audio = any(s.get("codec_type") == "audio" for s in src_info.get("streams", []))
    raw_w, raw_h, src_rotation = display_dimensions(vstream)
    if (raw_w % 2 or raw_h % 2) and not effective_auto_even:
        raise ValueError(
            f"Source dimensions {raw_w}x{raw_h} must be even for H.264 output (pass --auto-even or set \"auto_even\": true)"
        )
    width = raw_w + (raw_w % 2) if effective_auto_even else raw_w
    height = raw_h + (raw_h % 2) if effective_auto_even else raw_h
    if draft and max(width, height) > 1280:
        scale_f = 1280.0 / max(width, height)
        width = even(int(round(width * scale_f)))
        height = even(int(round(height * scale_f)))
    src_fps = parse_fps(vstream.get("avg_frame_rate") or vstream.get("r_frame_rate"))
    src_duration = extract_duration(src_info)
    if src_duration is None or src_duration <= 0:
        raise ValueError(f"Could not determine duration of source video: {source}")

    cuts = manifest.get("cutaways")
    if not isinstance(cuts, list) or not cuts:
        raise ValueError("cutaways must be a non-empty list")

    crf = 26 if draft else int(manifest.get("crf", 18))
    if not (0 <= crf <= 51):
        raise ValueError("crf must be between 0 and 51")
    preset = "ultrafast" if draft else str(manifest.get("preset", "medium"))

    cmd: list[str] = ["ffmpeg", "-nostdin", "-loglevel", "error", "-y"]
    if threads and threads > 0:
        cmd.extend(["-threads", str(int(threads))])
    cmd.extend(["-i", str(source)])
    v_filters: list[str] = []
    a_filters: list[str] = []
    audio_mix_labels: list[str] = []
    duck_terms: list[tuple[float, float, float]] = []
    cut_summary: list[dict[str, Any]] = []
    warnings: list[str] = []

    base_label = "[0:v:0]"
    if width != raw_w or height != raw_h:
        if draft and max(raw_w, raw_h) > 1280:
            v_filters.append(f"[0:v:0]scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black,setsar=1[src_even]")
        else:
            v_filters.append(f"[0:v:0]pad={width}:{height}:0:0:black[src_even]")
        base_label = "[src_even]"

    next_input_idx = 1
    previous_end = 0.0
    drawtext_ok: bool | None = None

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
        grade = str(cut.get("grade", "none")).lower()
        credit_text = cut.get("credit") or cut.get("label")
        credit_pos = str(cut.get("credit_position", "bl")).lower()

        if layout not in VALID_LAYOUTS:
            raise ValueError(f"Invalid layout '{layout}'. Valid: {sorted(VALID_LAYOUTS)}")
        if fit not in VALID_FITS:
            raise ValueError(f"Invalid fit '{fit}'. Valid: {sorted(VALID_FITS)}")
        if transition not in VALID_TRANSITIONS:
            raise ValueError(f"Invalid transition '{transition}'. Valid: {sorted(VALID_TRANSITIONS)}")
        if grade not in GRADE_FILTERS:
            raise ValueError(f"Invalid grade '{grade}'. Valid: {sorted(GRADE_FILTERS)}")
        if credit_pos not in VALID_CREDIT_POSITIONS:
            raise ValueError(f"Invalid credit_position '{credit_pos}'. Valid: {sorted(VALID_CREDIT_POSITIONS)}")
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
        if not still:
            asset_dur = extract_duration(info)
            if loop:
                if asset_dur is not None and clip_start >= asset_dur - 1e-3:
                    raise ValueError(
                        f"source_start ({clip_start:.2f}s) must be less than B-roll duration ({asset_dur:.2f}s): {asset}"
                    )
            else:
                if asset_dur is None:
                    raise ValueError(f"Could not determine duration of B-roll: {asset}")
                if clip_start + needed_src_dur > asset_dur + 0.002:
                    raise ValueError(
                        f"B-roll is too short: {asset} (needs {clip_start + needed_src_dur:.2f}s, has {asset_dur:.2f}s; set loop:true to loop)"
                    )

        if not still and loop:
            cmd.extend(["-stream_loop", "-1"])
        cmd.extend(["-i", str(asset)])
        in_idx = next_input_idx
        next_input_idx += 1

        tw, th, ox, oy = target_box(layout, width, height, pip_scale, pip_margin)

        if still:
            v_filters.extend(ken_burns_filter(f"[{in_idx}:v:0]", f"[raw{idx}]", tw, th, duration, src_fps, motion, fit, idx))
        else:
            v_filters.append(
                f"[{in_idx}:v:0]trim=start={clip_start}:duration={needed_src_dur},"
                f"setpts=(PTS-STARTPTS)/{speed:.6f},fps={src_fps:.4f}[trim{idx}]"
            )
            v_filters.extend(fit_filter_chain(f"[trim{idx}]", f"[raw{idx}]", tw, th, fit, idx))

        post_ops: list[str] = []
        if cut.get("mirror"):
            post_ops.append("hflip")
        grade_expr = GRADE_FILTERS[grade]
        if grade_expr:
            post_ops.append(grade_expr)
        if cut.get("vignette"):
            post_ops.append("vignette=PI/5")

        applied_credit = None
        if credit_text:
            if drawtext_ok is None:
                drawtext_ok = has_drawtext()
            if drawtext_ok:
                tf_path = None
                if text_dir is not None:
                    tf_path = text_dir / f"credit_{idx:02d}.txt"
                    tf_path.write_text(str(credit_text), encoding="utf-8")
                post_ops.append(_drawtext_filter(str(credit_text), credit_pos, th, text_file=tf_path))
                applied_credit = str(credit_text)
            else:
                warnings.append(f"Skipped credit burn-in on cutaway #{idx}: ffmpeg drawtext filter is unavailable.")

        opacity = number(cut.get("opacity", 1.0), "opacity", max_val=1.0)
        if layout.startswith("pip-"):
            post_ops.append("format=yuva420p")
            post_ops.append("pad=w=iw+8:h=ih+8:x=4:y=4:color=white@0.85")
        if opacity < 0.999:
            if "format=yuva420p" not in post_ops:
                post_ops.append("format=yuva420p")
            post_ops.append(f"colorchannelmixer=aa={opacity:.4f}")
        if transition == "fade" and transition_dur > 0:
            td = min(transition_dur, duration / 2.0)
            fade_out_st = max(0.0, duration - td)
            if "format=yuva420p" not in post_ops:
                post_ops.append("format=yuva420p")
            post_ops.append(f"fade=t=in:st=0:d={td:.4f}:alpha=1")
            post_ops.append(f"fade=t=out:st={fade_out_st:.4f}:d={td:.4f}:alpha=1")

        post_ops.append(f"setpts=PTS+{start:.6f}/TB")
        v_filters.append(f"[raw{idx}]{','.join(post_ops)}[cut{idx}]")

        base = base_label if idx == 0 else f"[v{idx - 1}]"
        end_t = start + duration
        # Half-open window prevents boundary-frame collisions on back-to-back cutaways
        v_filters.append(
            f"{base}[cut{idx}]overlay={ox}:{oy}:eof_action=pass:repeatlast=0:"
            f"enable='gte(t,{start:.6f})*lt(t,{end_t:.6f})'[v{idx}]"
        )

        if audio_vol > 0.0 and asset_has_audio:
            delay_ms = int(round(start * 1000))
            a_ops = [
                f"atrim=start={clip_start}:duration={needed_src_dur}",
                "asetpts=PTS-STARTPTS",
            ]
            if abs(speed - 1.0) > 1e-4:
                a_ops.append(atempo_chain(speed))
            a_ops.append("aformat=sample_rates=48000:channel_layouts=stereo")
            a_ops.append(f"volume={audio_vol:.4f}")
            if delay_ms > 0:
                a_ops.append(f"adelay={delay_ms}:all=1")
            a_filters.append(f"[{in_idx}:a:0]{','.join(a_ops)}[ca{idx}]")
            audio_mix_labels.append(f"[ca{idx}]")
            if duck_orig < 0.999:
                duck_terms.append((start, end_t, duck_orig))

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
            "grade": grade,
            "credit": applied_credit,
            "speed": speed,
            "loop": loop,
            "audio_volume": audio_vol if asset_has_audio else 0.0,
        })
        previous_end = end_t

    # Optional top-level background music bed
    music_cfg = manifest.get("music")
    music_summary = None
    if music_cfg is not None:
        if not isinstance(music_cfg, dict) or not music_cfg.get("file"):
            raise ValueError("music must be an object containing 'file'")
        music_path = asset_path(str(music_cfg["file"]), root)
        if not music_path.is_file():
            raise ValueError(f"Music file not found: {music_path}")
        m_info = probe(music_path)
        if not any(s.get("codec_type") == "audio" for s in m_info.get("streams", [])):
            raise ValueError(f"Music file has no audio stream: {music_path}")
        m_vol = number(music_cfg.get("volume", 0.15), "music.volume", max_val=2.0)
        m_loop = bool(music_cfg.get("loop", True))
        m_start = number(music_cfg.get("start", 0.0), "music.start")
        m_fade_in = number(music_cfg.get("fade_in", 1.0), "music.fade_in")
        m_fade_out = number(music_cfg.get("fade_out", 2.0), "music.fade_out")
        if m_loop:
            cmd.extend(["-stream_loop", "-1"])
        cmd.extend(["-i", str(music_path)])
        m_idx = next_input_idx
        next_input_idx += 1

        m_ops = [
            f"atrim=start={m_start}:duration={src_duration:.4f}",
            "asetpts=PTS-STARTPTS",
            "aformat=sample_rates=48000:channel_layouts=stereo",
        ]
        if m_fade_in > 0:
            fi = min(m_fade_in, src_duration / 2.0)
            m_ops.append(f"afade=t=in:st=0:d={fi:.4f}")
        if m_fade_out > 0:
            fo = min(m_fade_out, src_duration / 2.0)
            fo_st = max(0.0, src_duration - fo)
            m_ops.append(f"afade=t=out:st={fo_st:.4f}:d={fo:.4f}")
        m_ops.append(f"volume={m_vol:.4f}")
        a_filters.append(f"[{m_idx}:a:0]{','.join(m_ops)}[bgm]")
        audio_mix_labels.append("[bgm]")
        music_summary = {
            "file": str(music_path),
            "volume": m_vol,
            "loop": m_loop,
            "start": m_start,
            "fade_in": m_fade_in,
            "fade_out": m_fade_out,
        }

    mix_audio = bool(audio_mix_labels)
    if mix_audio:
        if src_has_audio:
            orig_ops = ["aformat=sample_rates=48000:channel_layouts=stereo"]
            if duck_terms:
                expr = "1"
                for s, e, d in reversed(duck_terms):
                    expr = f"if(gte(t,{s:.4f})*lt(t,{e:.4f}),{d:.4f},{expr})"
                orig_ops.append(f"volume='{expr}':eval=frame")
            a_filters.insert(0, f"[0:a:0]{','.join(orig_ops)}[orig_a]")
            inputs_str = "[orig_a]" + "".join(audio_mix_labels)
            n_inputs = 1 + len(audio_mix_labels)
            a_filters.append(
                f"{inputs_str}amix=inputs={n_inputs}:duration=first:dropout_transition=0:normalize=0[aout]"
            )
        else:
            inputs_str = "".join(audio_mix_labels)
            a_filters.append(
                f"{inputs_str}amix=inputs={len(audio_mix_labels)}:duration=longest:dropout_transition=0:normalize=0[aout]"
            )

    final_v_label = f"[v{len(cuts) - 1}]"
    if letterbox is not None:
        ratio = LETTERBOX_RATIOS[str(letterbox)]
        target_active_h = even(int(round(width / ratio)))
        if target_active_h < height:
            bar_h = max(2, (height - target_active_h) // 2)
            v_filters.append(
                f"{final_v_label}drawbox=x=0:y=0:w=iw:h={bar_h}:color=black:t=fill,"
                f"drawbox=x=0:y=ih-{bar_h}:w=iw:h={bar_h}:color=black:t=fill[v_lb]"
            )
            final_v_label = "[v_lb]"

    reencode_audio = mix_audio or (effective_normalize and src_has_audio)
    final_a_label = "[aout]"
    if effective_normalize and src_has_audio:
        if mix_audio:
            a_filters.append("[aout]loudnorm=I=-14:TP=-1.5:LRA=11[aout_norm]")
            final_a_label = "[aout_norm]"
        else:
            a_filters.append("[0:a:0]loudnorm=I=-14:TP=-1.5:LRA=11[aout_norm]")
            final_a_label = "[aout_norm]"

    all_filters = v_filters + a_filters
    temp_out = output.with_name(output.stem + ".tmp" + output.suffix)
    cmd.extend([
        "-filter_complex",
        ";".join(all_filters),
        "-map",
        final_v_label,
    ])
    if reencode_audio:
        cmd.extend(["-map", final_a_label, "-c:a", "aac", "-b:a", "192k"])
    else:
        cmd.extend(["-map", "0:a?", "-c:a", "copy"])

    if hwaccel == "auto":
        enc_name, enc_extra = detect_hw_h264_encoder()
    else:
        enc_name, enc_extra = "libx264", []

    cmd.extend(["-map_metadata", "0", "-c:v", enc_name])
    if enc_name == "libx264":
        cmd.extend(["-preset", preset, "-crf", str(crf)])
    else:
        cmd.extend(enc_extra)
    cmd.extend(["-pix_fmt", "yuv420p"])
    if output.suffix.lower() in FASTSTART_EXTS:
        cmd.extend(["-movflags", "+faststart"])
    cmd.append(str(temp_out))

    return {
        "source": str(source),
        "output": str(output),
        "temp_output": str(temp_out),
        "width": width,
        "height": height,
        "rotation": src_rotation,
        "fps": round(src_fps, 3),
        "duration": round(src_duration, 3),
        "encoder": enc_name,
        "draft": draft,
        "letterbox": str(letterbox) if letterbox else None,
        "normalized_audio": bool(effective_normalize and src_has_audio),
        "audio_mode": "mixed" if mix_audio else ("normalized" if (effective_normalize and src_has_audio) else ("copy" if src_has_audio else "none")),
        "music": music_summary,
        "cutaways": cut_summary,
        "warnings": warnings,
        "command": cmd,
    }


def _extract_single_frame(video: Path, ts: float, dest: Path) -> bool:
    for cmd in (
        ["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", f"{ts:.3f}", "-i", str(video), "-frames:v", "1", str(dest)],
        ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(video), "-ss", f"{ts:.3f}", "-frames:v", "1", str(dest)],
    ):
        subprocess.run(cmd, check=False)
        if dest.is_file() and dest.stat().st_size > 0:
            return True
    return False


def generate_qc_frames(output: Path, plan: dict[str, Any], qc_dir: Path) -> dict[str, Any]:
    """Extract before / mid / after frames for each cutaway and stitch a QC contact sheet."""
    qc_dir = qc_dir.expanduser().resolve()
    qc_dir.mkdir(parents=True, exist_ok=True)
    dur = float(plan["duration"])
    fps = float(plan.get("fps") or 30.0)
    safe_end = max(0.0, dur - (1.5 / max(fps, 1.0)))
    frame_paths: list[Path] = []

    for c in plan["cutaways"]:
        idx = c["index"]
        at = float(c["at"])
        cdur = float(c["duration"])
        samples = [
            ("before", min(safe_end, max(0.0, at - 0.25))),
            ("mid", min(safe_end, max(0.0, at + cdur / 2.0))),
            ("after", min(safe_end, max(0.0, at + cdur + 0.25))),
        ]
        for label, ts in samples:
            dest = qc_dir / f"cut{idx:02d}-{label}.png"
            if _extract_single_frame(output, ts, dest):
                frame_paths.append(dest)

    sheet_path = qc_dir / "qc-sheet.jpg"
    if frame_paths:
        n_frames = len(frame_paths)
        cols = min(3, n_frames)
        rows = math.ceil(n_frames / cols)
        inputs: list[str] = []
        for fp in frame_paths:
            inputs.extend(["-i", str(fp)])
        stack_in = "".join(f"[s{i}]" for i in range(n_frames))
        tile_filt = (
            ";".join(f"[{i}:v]scale=320:-2,setsar=1[s{i}]" for i in range(n_frames))
            + f";{stack_in}concat=n={n_frames}:v=1:a=0,tile={cols}x{rows}[sheet]"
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
    auto_even: bool = False,
    draft: bool = False,
    hwaccel: str = "none",
    threads: int | None = None,
    normalize_audio: bool = False,
    qc_dir: str | Path | None = None,
) -> dict[str, Any]:
    if dry_run:
        return build_plan(
            Path(manifest_path),
            Path(output_path),
            force=force,
            auto_even=auto_even,
            draft=draft,
            hwaccel=hwaccel,
            threads=threads,
            normalize_audio=normalize_audio,
        )

    with tempfile.TemporaryDirectory(prefix="uva-text-") as tmp_text:
        plan = build_plan(
            Path(manifest_path),
            Path(output_path),
            force=force,
            auto_even=auto_even,
            draft=draft,
            hwaccel=hwaccel,
            threads=threads,
            normalize_audio=normalize_audio,
            text_dir=Path(tmp_text),
        )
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
    parser.add_argument("--auto-even", action="store_true", help="Pad odd source dimensions by 1px for H.264 compatibility")
    parser.add_argument("--draft", "--preview", action="store_true", dest="draft", help="Fast max-720p ultrafast preview render")
    parser.add_argument("--hwaccel", default="none", choices=["none", "auto"], help="Auto-detect verified GPU H.264 encoder")
    parser.add_argument("--threads", type=int, default=None, help="FFmpeg thread count override")
    parser.add_argument("--normalize-audio", action="store_true", help="Normalize final audio to -14 LUFS (EBU R128)")
    parser.add_argument("--dry-run", action="store_true", help="Validate manifest and print render plan without rendering")
    parser.add_argument("--qc-dir", default=None, help="Generate before/mid/after QC frames and contact sheet")
    parser.add_argument("--json", action="store_true", help="Output structured JSON result")
    args = parser.parse_args(argv)

    try:
        result = run(
            args.manifest,
            args.out,
            force=args.force,
            dry_run=args.dry_run,
            auto_even=args.auto_even,
            draft=args.draft,
            hwaccel=args.hwaccel,
            threads=args.threads,
            normalize_audio=args.normalize_audio,
            qc_dir=args.qc_dir,
        )
    except (KeyError, ValueError, OSError, subprocess.CalledProcessError, json.JSONDecodeError) as exc:
        sys.exit(f"B-roll assembly failed: {exc}")

    if args.json or args.dry_run:
        print(json.dumps(result, indent=2))
    else:
        print(f"B-roll edit: {result['output']} ({len(result['cutaways'])} cutaway(s), audio={result['audio_mode']}, enc={result['encoder']})")
        for w in result.get("warnings", []):
            print(f"[warning] {w}", file=sys.stderr)
        if result.get("qc", {}).get("sheet"):
            print(f"QC sheet:    {result['qc']['sheet']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

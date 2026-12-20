#!/usr/bin/env python3
"""Export cutaway manifests to editable pro NLE timelines (FCPXML, Premiere XMEML, EDL, Markers).

Supports:
  - fcpxml   : Final Cut Pro & DaVinci Resolve (FCPXML v1.10)
  - xmeml    : Adobe Premiere Pro, After Effects & DaVinci Resolve (FCP7 XML v4)
  - edl      : Broadcast CMX 3600 Edit Decision List (.edl)
  - markers  : DaVinci Resolve / Premiere CSV markers + YouTube chapter timestamps (.txt)
  - all      : Export all four formats into an output directory

Examples:
  export_nle.py edit.json --format fcpxml --out timeline.fcpxml
  export_nle.py edit.json --format xmeml --out premiere.xml
  export_nle.py edit.json --format all --out nle_export/ --json
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path
from typing import Any
from xml.dom import minidom

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from _common import display_dimensions, extract_duration, format_short_timestamp, seconds_to_smpte

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}


def _asset_path(value: str, root: Path) -> Path:
    p = Path(value).expanduser()
    return (root / p).resolve() if not p.is_absolute() else p.resolve()


def _parse_fps(raw: str | None) -> float:
    if not raw or raw == "0/0":
        return 30.0
    try:
        val = float(Fraction(raw))
        return val if val > 0 else 30.0
    except Exception:
        return 30.0


def _probe_media(path: Path) -> dict[str, Any]:
    if not shutil.which("ffprobe"):
        return {"width": 1920, "height": 1080, "fps": 30.0, "duration": 0.0, "has_video": True, "has_audio": False}
    raw = subprocess.check_output(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration:stream=codec_type,width,height,duration,r_frame_rate,avg_frame_rate:stream_tags=rotate,DURATION:stream_side_data=rotation",
            "-of", "json", str(path),
        ],
        text=True,
    )
    data = json.loads(raw)
    streams = data.get("streams") or []
    vstream = next((s for s in streams if s.get("codec_type") == "video"), None)
    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    w, h = (1920, 1080)
    fps = 30.0
    if vstream:
        w, h, _ = display_dimensions(vstream)
        fps = _parse_fps(vstream.get("avg_frame_rate") or vstream.get("r_frame_rate"))
    dur = extract_duration(data) or 0.0
    return {
        "width": w,
        "height": h,
        "fps": round(fps, 3),
        "duration": round(dur, 4),
        "has_video": vstream is not None,
        "has_audio": has_audio,
    }


def _rational(seconds: float, timebase: int) -> str:
    frames = max(0, int(round(seconds * timebase)))
    return f"{frames}/{timebase}s"


def _pretty_xml(root: ET.Element, doctype: str | None = None) -> str:
    rough = ET.tostring(root, encoding="utf-8")
    reparsed = minidom.parseString(rough)
    xml_body = reparsed.toprettyxml(indent="  ", encoding="utf-8").decode("utf-8")
    if doctype:
        lines = xml_body.splitlines()
        return "\n".join([lines[0], doctype, *lines[1:]]) + "\n"
    return xml_body


def load_timeline(manifest_path: Path) -> dict[str, Any]:
    manifest_path = manifest_path.expanduser().resolve()
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Manifest not found: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    root = manifest_path.parent

    source_path = _asset_path(manifest["video"], root)
    if not source_path.is_file():
        raise FileNotFoundError(f"Source video not found: {source_path}")
    src_meta = _probe_media(source_path)
    fps = src_meta["fps"] or 30.0
    timebase = max(1, int(round(fps)))

    cutaways: list[dict[str, Any]] = []
    for idx, cut in enumerate(manifest.get("cutaways") or []):
        asset_p = _asset_path(cut["file"], root)
        still = asset_p.suffix.lower() in IMAGE_EXTS
        meta = _probe_media(asset_p) if asset_p.is_file() else {"width": src_meta["width"], "height": src_meta["height"], "duration": float(cut["duration"]), "has_video": True, "has_audio": False}
        at = float(cut["at"])
        dur = float(cut["duration"])
        src_start = float(cut.get("source_start", 0.0)) if not still else 0.0
        note_parts = []
        if cut.get("layout", "full") != "full":
            note_parts.append(f"layout={cut['layout']}")
        if cut.get("grade", "none") != "none":
            note_parts.append(f"grade={cut['grade']}")
        if cut.get("credit") or cut.get("label"):
            note_parts.append(f"credit={cut.get('credit') or cut.get('label')}")
        if cut.get("transition", "cut") != "cut":
            note_parts.append(f"transition={cut['transition']}")
        cutaways.append({
            "index": idx,
            "path": asset_p,
            "name": asset_p.name,
            "still": still,
            "at": at,
            "duration": dur,
            "source_start": src_start,
            "media_duration": dur if still else max(dur + src_start, float(meta.get("duration") or dur)),
            "width": meta["width"],
            "height": meta["height"],
            "has_audio": (not still) and bool(meta.get("has_audio")),
            "note": ", ".join(note_parts) if note_parts else "full-frame cutaway",
        })

    music = None
    music_cfg = manifest.get("music")
    if isinstance(music_cfg, dict) and music_cfg.get("file"):
        mp = _asset_path(str(music_cfg["file"]), root)
        m_meta = _probe_media(mp) if mp.is_file() else {"duration": src_meta["duration"]}
        music = {
            "path": mp,
            "name": mp.name,
            "volume": float(music_cfg.get("volume", 0.15)),
            "start": float(music_cfg.get("start", 0.0)),
            "duration": src_meta["duration"],
            "media_duration": max(src_meta["duration"], float(m_meta.get("duration") or src_meta["duration"])),
        }

    return {
        "title": manifest_path.stem,
        "source": source_path,
        "source_name": source_path.name,
        "width": src_meta["width"],
        "height": src_meta["height"],
        "fps": fps,
        "timebase": timebase,
        "duration": src_meta["duration"],
        "has_audio": src_meta["has_audio"],
        "cutaways": cutaways,
        "music": music,
    }


def render_fcpxml(tl: dict[str, Any]) -> str:
    tb = tl["timebase"]
    root = ET.Element("fcpxml", version="1.10")
    resources = ET.SubElement(root, "resources")

    ET.SubElement(
        resources,
        "format",
        id="r1",
        name=f"FFVideoFormat{tl['height']}p{tb}",
        frameDuration=f"1/{tb}s",
        width=str(tl["width"]),
        height=str(tl["height"]),
    )

    src_asset = ET.SubElement(
        resources,
        "asset",
        id="r2",
        name=tl["source_name"],
        hasVideo="1",
        hasAudio="1" if tl["has_audio"] else "0",
        format="r1",
        start="0s",
        duration=_rational(tl["duration"], tb),
    )
    ET.SubElement(src_asset, "media-rep", kind="original-media", src=tl["source"].as_uri())

    next_id = 3
    for cut in tl["cutaways"]:
        rid = f"r{next_id}"
        cut["rid"] = rid
        next_id += 1
        asset = ET.SubElement(
            resources,
            "asset",
            id=rid,
            name=cut["name"],
            hasVideo="1",
            hasAudio="1" if cut["has_audio"] else "0",
            format="r1",
            start="0s",
            duration=_rational(cut["media_duration"], tb),
        )
        ET.SubElement(asset, "media-rep", kind="original-media", src=cut["path"].as_uri())

    music_rid = None
    if tl["music"]:
        music_rid = f"r{next_id}"
        m_asset = ET.SubElement(
            resources,
            "asset",
            id=music_rid,
            name=tl["music"]["name"],
            hasVideo="0",
            hasAudio="1",
            start="0s",
            duration=_rational(tl["music"]["media_duration"], tb),
        )
        ET.SubElement(m_asset, "media-rep", kind="original-media", src=tl["music"]["path"].as_uri())

    library = ET.SubElement(root, "library")
    event = ET.SubElement(library, "event", name="Unlimited Video Asset")
    project = ET.SubElement(event, "project", name=tl["title"])
    seq = ET.SubElement(
        project,
        "sequence",
        format="r1",
        duration=_rational(tl["duration"], tb),
        tcStart="0s",
        tcFormat="NDF",
    )
    spine = ET.SubElement(seq, "spine")
    main_clip = ET.SubElement(
        spine,
        "asset-clip",
        name=tl["source_name"],
        ref="r2",
        offset="0s",
        start="0s",
        duration=_rational(tl["duration"], tb),
        tcFormat="NDF",
    )

    for cut in tl["cutaways"]:
        clip = ET.SubElement(
            main_clip,
            "asset-clip",
            name=cut["name"],
            ref=cut["rid"],
            lane="1",
            offset=_rational(cut["at"], tb),
            start=_rational(cut["source_start"], tb),
            duration=_rational(cut["duration"], tb),
        )
        ET.SubElement(clip, "marker", start=_rational(cut["source_start"], tb), duration=f"1/{tb}s", value=cut["note"])

    if tl["music"] and music_rid:
        ET.SubElement(
            main_clip,
            "asset-clip",
            name=tl["music"]["name"],
            ref=music_rid,
            lane="-1",
            offset="0s",
            start=_rational(tl["music"]["start"], tb),
            duration=_rational(tl["duration"], tb),
        )

    return _pretty_xml(root, doctype="<!DOCTYPE fcpxml>")


def render_xmeml(tl: dict[str, Any]) -> str:
    tb = tl["timebase"]
    total_frames = max(1, int(round(tl["duration"] * tb)))
    root = ET.Element("xmeml", version="4")
    seq = ET.SubElement(root, "sequence", id="sequence-1")
    ET.SubElement(seq, "name").text = tl["title"]
    ET.SubElement(seq, "duration").text = str(total_frames)
    rate = ET.SubElement(seq, "rate")
    ET.SubElement(rate, "timebase").text = str(tb)
    ET.SubElement(rate, "ntsc").text = "FALSE"

    media = ET.SubElement(seq, "media")
    video = ET.SubElement(media, "video")
    vfmt = ET.SubElement(video, "format")
    sc = ET.SubElement(vfmt, "samplecharacteristics")
    ET.SubElement(sc, "width").text = str(tl["width"])
    ET.SubElement(sc, "height").text = str(tl["height"])
    sc_rate = ET.SubElement(sc, "rate")
    ET.SubElement(sc_rate, "timebase").text = str(tb)
    ET.SubElement(sc_rate, "ntsc").text = "FALSE"

    # Track 1: main source video
    t1 = ET.SubElement(video, "track")
    ci_main = ET.SubElement(t1, "clipitem", id="clipitem-main")
    ET.SubElement(ci_main, "name").text = tl["source_name"]
    ET.SubElement(ci_main, "duration").text = str(total_frames)
    r_m = ET.SubElement(ci_main, "rate")
    ET.SubElement(r_m, "timebase").text = str(tb)
    ET.SubElement(r_m, "ntsc").text = "FALSE"
    ET.SubElement(ci_main, "start").text = "0"
    ET.SubElement(ci_main, "end").text = str(total_frames)
    ET.SubElement(ci_main, "in").text = "0"
    ET.SubElement(ci_main, "out").text = str(total_frames)
    f_main = ET.SubElement(ci_main, "file", id="file-main")
    ET.SubElement(f_main, "name").text = tl["source_name"]
    ET.SubElement(f_main, "pathurl").text = tl["source"].as_uri()

    # Track 2: B-roll cutaways
    t2 = ET.SubElement(video, "track")
    for cut in tl["cutaways"]:
        s_frame = max(0, int(round(cut["at"] * tb)))
        d_frame = max(1, int(round(cut["duration"] * tb)))
        in_frame = max(0, int(round(cut["source_start"] * tb)))
        media_frames = max(in_frame + d_frame, int(round(cut["media_duration"] * tb)))

        ci = ET.SubElement(t2, "clipitem", id=f"clipitem-cut-{cut['index']}")
        ET.SubElement(ci, "name").text = cut["name"]
        ET.SubElement(ci, "duration").text = str(media_frames)
        rc = ET.SubElement(ci, "rate")
        ET.SubElement(rc, "timebase").text = str(tb)
        ET.SubElement(rc, "ntsc").text = "FALSE"
        ET.SubElement(ci, "start").text = str(s_frame)
        ET.SubElement(ci, "end").text = str(s_frame + d_frame)
        ET.SubElement(ci, "in").text = str(in_frame)
        ET.SubElement(ci, "out").text = str(in_frame + d_frame)
        f_cut = ET.SubElement(ci, "file", id=f"file-cut-{cut['index']}")
        ET.SubElement(f_cut, "name").text = cut["name"]
        ET.SubElement(f_cut, "pathurl").text = cut["path"].as_uri()
        marker = ET.SubElement(ci, "marker")
        ET.SubElement(marker, "name").text = f"Cutaway {cut['index'] + 1}"
        ET.SubElement(marker, "comment").text = cut["note"]
        ET.SubElement(marker, "in").text = str(in_frame)
        ET.SubElement(marker, "out").text = "-1"

    audio = ET.SubElement(media, "audio")
    if tl["has_audio"]:
        at1 = ET.SubElement(audio, "track")
        aci = ET.SubElement(at1, "clipitem", id="audio-main")
        ET.SubElement(aci, "name").text = tl["source_name"]
        ET.SubElement(aci, "duration").text = str(total_frames)
        ET.SubElement(aci, "start").text = "0"
        ET.SubElement(aci, "end").text = str(total_frames)
        ET.SubElement(aci, "in").text = "0"
        ET.SubElement(aci, "out").text = str(total_frames)
        ET.SubElement(aci, "file", id="file-main")

    if tl["music"]:
        at2 = ET.SubElement(audio, "track")
        m_in = max(0, int(round(tl["music"]["start"] * tb)))
        m_dur = max(total_frames, int(round(tl["music"]["media_duration"] * tb)))
        mci = ET.SubElement(at2, "clipitem", id="audio-bgm")
        ET.SubElement(mci, "name").text = tl["music"]["name"]
        ET.SubElement(mci, "duration").text = str(m_dur)
        ET.SubElement(mci, "start").text = "0"
        ET.SubElement(mci, "end").text = str(total_frames)
        ET.SubElement(mci, "in").text = str(m_in)
        ET.SubElement(mci, "out").text = str(m_in + total_frames)
        mf = ET.SubElement(mci, "file", id="file-bgm")
        ET.SubElement(mf, "name").text = tl["music"]["name"]
        ET.SubElement(mf, "pathurl").text = tl["music"]["path"].as_uri()

    return _pretty_xml(root, doctype="<!DOCTYPE xmeml>")


def render_edl(tl: dict[str, Any]) -> str:
    fps = tl["fps"]
    lines = [f"TITLE: {tl['title']}", "FCM: NON-DROP FRAME", ""]
    lines.append(
        f"001  AX       AA/V  C        "
        f"{seconds_to_smpte(0, fps)} {seconds_to_smpte(tl['duration'], fps)} "
        f"{seconds_to_smpte(0, fps)} {seconds_to_smpte(tl['duration'], fps)}"
    )
    lines.append(f"* FROM CLIP NAME: {tl['source_name']}")
    lines.append("")
    for idx, cut in enumerate(tl["cutaways"], start=2):
        s_in = seconds_to_smpte(cut["source_start"], fps)
        s_out = seconds_to_smpte(cut["source_start"] + cut["duration"], fps)
        r_in = seconds_to_smpte(cut["at"], fps)
        r_out = seconds_to_smpte(cut["at"] + cut["duration"], fps)
        lines.append(f"{idx:03d}  AX       V     C        {s_in} {s_out} {r_in} {r_out}")
        lines.append(f"* FROM CLIP NAME: {cut['name']}")
        lines.append(f"* COMMENT: {cut['note']}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render_markers_csv(tl: dict[str, Any]) -> str:
    fps = tl["fps"]
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Timecode", "Name", "Color", "Comment"])
    for cut in tl["cutaways"]:
        writer.writerow([
            seconds_to_smpte(cut["at"], fps),
            f"B-Roll {cut['index'] + 1}: {cut['name']}",
            "Cyan",
            cut["note"],
        ])
    return buf.getvalue()


def render_chapters_txt(tl: dict[str, Any]) -> str:
    lines = ["00:00 Intro"]
    for cut in tl["cutaways"]:
        lines.append(f"{format_short_timestamp(cut['at'])} {cut['name']} ({cut['note']})")
    return "\n".join(lines) + "\n"


def export_timeline(manifest_path: Path, output_path: Path, *, fmt: str = "fcpxml") -> dict[str, Any]:
    tl = load_timeline(Path(manifest_path))
    out = Path(output_path).expanduser().resolve()
    written: list[str] = []

    if fmt == "all":
        out.mkdir(parents=True, exist_ok=True)
        targets = {
            "timeline.fcpxml": render_fcpxml(tl),
            "timeline.xml": render_xmeml(tl),
            "timeline.edl": render_edl(tl),
            "markers.csv": render_markers_csv(tl),
            "chapters.txt": render_chapters_txt(tl),
        }
        for fname, content in targets.items():
            dest = out / fname
            dest.write_text(content, encoding="utf-8")
            written.append(str(dest))
    else:
        out.parent.mkdir(parents=True, exist_ok=True)
        renderers = {
            "fcpxml": render_fcpxml,
            "xmeml": render_xmeml,
            "edl": render_edl,
            "markers": render_markers_csv,
        }
        if fmt not in renderers:
            raise ValueError(f"Unsupported format '{fmt}'. Valid: fcpxml, xmeml, edl, markers, all")
        out.write_text(renderers[fmt](tl), encoding="utf-8")
        written.append(str(out))

    return {
        "format": fmt,
        "title": tl["title"],
        "fps": tl["fps"],
        "duration": tl["duration"],
        "cutaway_count": len(tl["cutaways"]),
        "files": written,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("manifest", help="Path to cutaway JSON manifest")
    parser.add_argument("--format", default="fcpxml", choices=["fcpxml", "xmeml", "edl", "markers", "all"])
    parser.add_argument("--out", required=True, help="Output file path (or directory when --format all)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    try:
        res = export_timeline(Path(args.manifest), Path(args.out), fmt=args.format)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(res, indent=2))
    else:
        for f in res["files"]:
            print(f)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

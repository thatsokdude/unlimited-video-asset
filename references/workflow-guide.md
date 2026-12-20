# Creative Workflow Guide (v2.0)

Use this step-by-step workflow to turn a raw talking-head, voiceover, or explainer video into a tightly paced cut with visual B-roll while keeping original audio intact.

## 1. Check the Environment

```bash
python3 <SKILL_DIR>/scripts/uva.py doctor --json
```

Confirm `ffmpeg` and `ffprobe` are installed. Note optional filters (`drawtext` enables credit burn-ins) and which sources are ready.

## 2. Inspect the Source Video & Generate a Starter Manifest

```bash
python3 <SKILL_DIR>/scripts/uva.py analyze input.mp4 \
  --pacing medium \
  --contact-sheet work/source-sheet.jpg \
  --emit-manifest work/edit.json \
  --json
```

This handles rotated vertical phone footage accurately and outputs orientation, scene cuts, silence boundaries, and suggested non-overlapping cutaway slots.

## 3. Draft Concrete Visual Queries

Translate spoken concepts into **concrete, filmable visuals** rather than abstract words:

| Spoken Line | Weak Search Query | Strong Visual Query |
|---|---|---|
| "AI is scaling fast" | `"AI scaling"` | `"server room racks blinking lights dark"` |
| "Cities never sleep" | `"busy economy"` | `"drone aerial highway traffic night timelapse"` |
| "Space exploration changed history" | `"innovation"` | `"saturn v rocket launch pad smoke"` (NASA) |

## 4. Source, Preview & Download Only Selected Clips

### Parallel Stock & Public-Domain Search
```bash
python3 <SKILL_DIR>/scripts/uva.py search "server room racks lights" --type video --orientation landscape --n 6 --pretty
python3 <SKILL_DIR>/scripts/uva.py preview wikimedia:123456 --out work/thumb.jpg
python3 <SKILL_DIR>/scripts/uva.py get pexels:123456 --out-dir broll/
```

### `yt-dlp` Web Video, Transcript Search & Exact Clip Ranges
```bash
python3 <SKILL_DIR>/scripts/uva.py yt search "earth from space nasa" --cc-only --n 5 --json
python3 <SKILL_DIR>/scripts/uva.py yt transcript ytdlp:VIDEO_ID --find "horizon" --json
python3 <SKILL_DIR>/scripts/uva.py yt get ytdlp:VIDEO_ID --start 00:00:42 --end 00:00:48 --max-height 1080 --out-dir broll/
```

## 5. Validate, Render, Visually QC & Export Credits

```bash
python3 <SKILL_DIR>/scripts/uva.py assemble work/edit.json --out output/final.mp4 --dry-run
python3 <SKILL_DIR>/scripts/uva.py assemble work/edit.json --out output/final.mp4 --qc-dir work/qc/
python3 <SKILL_DIR>/scripts/uva.py credits broll/ --format youtube
```

Inspect `work/qc/qc-sheet.jpg`, then deliver the final video alongside the copy-pasteable attribution block.

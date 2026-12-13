# Creative Workflow Guide

Use this step-by-step workflow to turn a raw talking-head, voiceover, or explainer video into a tightly paced cut with visual B-roll while keeping original audio intact.

## 1. Check the Environment

```bash
python3 <SKILL_DIR>/scripts/doctor.py --json
```

Confirm `ffmpeg` and `ffprobe` are installed. Note which asset sources are ready (`wikimedia`, `archive`, `nasa` work without keys; `pexels`, `pixabay`, `unsplash` activate automatically when their API keys are set; `yt-dlp` activates when `yt-dlp` is installed).

## 2. Inspect the Source Video

```bash
python3 <SKILL_DIR>/scripts/analyze.py input.mp4 --pacing medium --contact-sheet work/source-sheet.jpg --json
```

Use the output to learn:
- **Orientation & resolution** (`landscape` 16:9, `portrait` 9:16, or `square` 1:1)
- **Scene changes & silence boundaries** (natural edit points)
- **Suggested cutaway slots** for `fast` (Reels/Shorts/TikTok), `medium` (YouTube explainers), or `cinematic` (documentaries)

If the user provided a script or transcript, align each cutaway with the exact phrase it illustrates.

## 3. Draft a Concrete Visual Shot List

Translate spoken concepts into **concrete, filmable visuals** rather than abstract words:

| Spoken Line | Weak Search Query | Strong Visual Query |
|---|---|---|
| "AI is scaling fast" | `"AI scaling"` | `"server room racks blinking lights dark"` |
| "Cities never sleep" | `"busy economy"` | `"drone aerial highway traffic night timelapse"` |
| "Space exploration changed history" | `"innovation"` | `"saturn v rocket launch pad smoke"` (NASA) |

Decide the right **layout** for each beat:
- **`full`** — dramatic visual shift or establishing shot.
- **`pip-tr` / `pip-br`** — keep the speaker visible while showing evidence, charts, or archival photos.
- **`split-left` / `split-right`** — before/after comparisons or side-by-side commentary.
- **`fit: "contain"`** — place landscape footage cleanly inside a 9:16 vertical short over a blurred backdrop without slicing off the subject.

## 4. Source & Download Only Selected Clips

### Stock & Public-Domain Libraries
```bash
python3 <SKILL_DIR>/scripts/assets.py search "server room racks lights" --type video --orientation landscape --n 6
python3 <SKILL_DIR>/scripts/assets.py get pexels:123456 --out-dir broll/
```

### `yt-dlp` Web Video & Exact Clip Ranges
```bash
python3 <SKILL_DIR>/scripts/ytdlp_fetch.py search "apollo 11 control room" --cc-only --n 5 --json
python3 <SKILL_DIR>/scripts/ytdlp_fetch.py info "https://www.youtube.com/watch?v=VIDEO_ID" --json
python3 <SKILL_DIR>/scripts/ytdlp_fetch.py get "https://www.youtube.com/watch?v=VIDEO_ID" \
  --start 00:00:42 --end 00:00:48 --max-height 1080 --out-dir broll/
```

Every download automatically logs creator, source URL, and license details into `broll/SOURCES.md` and `broll/SOURCES.json`.

## 5. Validate, Render & Visually QC

1. Author `edit.json` (see [manifest-schema.md](manifest-schema.md)).
2. Dry-run to verify every file path, duration, and non-overlapping timestamp:
   ```bash
   python3 <SKILL_DIR>/scripts/assemble.py edit.json --out output/final.mp4 --dry-run
   ```
3. Render and produce before/during/after QC frames:
   ```bash
   python3 <SKILL_DIR>/scripts/assemble.py edit.json --out output/final.mp4 --qc-dir work/qc/
   ```
4. Inspect `work/qc/qc-sheet.jpg` (or individual frame PNGs) to check crop, framing, aspect ratio, and transition cleanliness.
5. Share the finished video along with the attribution credits from `broll/SOURCES.md`.

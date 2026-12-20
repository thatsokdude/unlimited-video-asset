# Assembly Manifest Schema & Creative Recipes (v3.0)

`scripts/assemble.py` (or `uva assemble`) takes a JSON manifest and overlays video clips and still images onto a source video while preserving original audio. The exact same manifest also exports directly to **Final Cut Pro / DaVinci Resolve (`FCPXML`)**, **Premiere Pro / After Effects (`XMEML`)**, **CMX 3600 (`EDL`)**, and **Markers/YouTube Chapters** via `uva export work/edit.json --format all --out-dir work/nle/`.

## Top-Level Fields

| Field | Type | Required | Description |
|---|---|---|---|
| `video` | `string` | Yes | Path to the source video (absolute or relative to the manifest file). Honors mobile rotation metadata automatically. |
| `cutaways` | `array` | Yes | Non-empty, chronologically ordered, non-overlapping list of cutaway objects. Back-to-back zero-gap cutaways are supported cleanly. |
| `auto_even` | `boolean` | No | If `true`, pads odd source dimensions by 1px for H.264 output (equivalent to `--auto-even`). |
| `crf` | `integer` | No | H.264 quality (default `18`, range `0`–`51`). Overridden to `26` when `--draft` is passed. |
| `preset` | `string` | No | x264 encoding preset (default `medium`). Overridden to `ultrafast` when `--draft` is passed. |
| `letterbox` | `string` | No | Optional cinema scope mattes via `drawbox`: `"2.39:1"`, `"2.35:1"`, or `"1.85:1"`. |
| `normalize_audio` | `boolean` | No | If `true`, applies EBU R128 loudness normalization (`loudnorm` to `-14 LUFS`, same as `--normalize-audio`). |
| `music` | `object` | No | Optional background music bed: `{"file": "bgm.mp3", "volume": 0.15, "loop": true, "fade_in": 1.0, "fade_out": 2.0, "start": 0.0}`. |

### CLI Render Flags (`uva assemble`)
- `--draft` / `--preview` — Fast preview render (caps longest edge to 1280px, `ultrafast`, CRF 26, auto-even).
- `--hwaccel auto|none` — Auto-detect a verified GPU H.264 encoder (`h264_videotoolbox`, `h264_nvenc`, `h264_qsv`, `h264_vaapi`), falling back cleanly to `libx264`.
- `--threads N` — FFmpeg thread count override.
- `--normalize-audio` — Normalize final audio to `-14 LUFS` (EBU R128).

## Cutaway Object Fields

| Field | Type | Default | Description |
|---|---|---|---|
| `file` | `string` | *(required)* | Video (`.mp4`, `.mov`, `.mkv`, `.webm`) or still photo (`.jpg`, `.jpeg`, `.png`, `.webp`, `.bmp`, `.tif`, `.tiff`). |
| `at` | `number` | *(required)* | Timestamp in seconds on the source video where the cutaway begins. |
| `duration` | `number` | *(required)* | Length of the cutaway in seconds on the output timeline. |
| `source_start` | `number` | `0.0` | Start offset in seconds inside the B-roll video (validated against clip duration even when `loop: true`). |
| `layout` | `string` | `"full"` | `"full"`, `"pip-tr"`, `"pip-tl"`, `"pip-br"`, `"pip-bl"`, `"split-left"`, `"split-right"`, `"split-top"`, `"split-bottom"`. |
| `fit` | `string` | `"cover"` | `"cover"` (fill & center-crop) or `"contain"` (fit entire frame over a blurred background). |
| `motion` | `string` | `"zoom-in"` (photos) | Ken Burns animation for still photos: `"zoom-in"`, `"zoom-out"`, `"pan-left"`, `"pan-right"`, `"static"`. |
| `transition` | `string` | `"cut"` | `"cut"` (hard cut) or `"fade"` (smooth alpha fade-in and fade-out). |
| `transition_duration` | `number` | `0.35` | Fade duration in seconds (clamped to `<= duration / 2`). |
| `grade` | `string` | `"none"` | Color grading preset: `"none"`, `"cinematic"`, `"vintage"`, `"bw"`, `"vibrant"`, `"cool"`. |
| `mirror` | `boolean` | `false` | Horizontally flip the cutaway (`hflip`). |
| `vignette` | `boolean` | `false` | Apply subtle cinema vignette (`vignette=PI/5`). |
| `opacity` | `number` | `1.0` | Cutaway layer opacity (`0.0`–`1.0`, blended via `colorchannelmixer`). |
| `credit` / `label` | `string` | `null` | Optional on-screen attribution pill (e.g. `"Footage: NASA"`). Gracefully skipped if FFmpeg lacks `drawtext`. |
| `credit_position` | `string` | `"bl"` | Pill position: `"bl"`, `"br"`, `"tl"`, `"tr"`. |
| `speed` | `number` | `1.0` | Playback speed multiplier for video clips (`0.5` = slow-mo, `2.0` = 2x timelapse, max `8.0`). |
| `loop` | `boolean` | `false` | If `true`, seamlessly loops a short video clip to fill `duration`. |
| `pip_scale` | `number` | `0.35` | Relative width (`0.15`–`0.85`) for `pip-*` layouts. |
| `pip_margin` | `integer` | `32` | Margin in pixels from screen edge for `pip-*` layouts. |
| `audio_volume` | `number` | `0.0` | Cutaway audio volume (`0.0`–`2.0`). When all cutaways have `0.0`, no `music` bed is set, and `normalize_audio` is `false`, original audio is stream-copied bit-for-bit (`-c:a copy`). |
| `duck_original` | `number` | `1.0` | Multiplier (`0.0`–`1.0`) applied to original audio while a sound-on cutaway plays. |

---

## Creative Recipes

### 1. Classic Backwards-Compatible Full-Frame B-Roll
```json
{
  "video": "talk.mp4",
  "cutaways": [
    {"file": "broll/city.mp4", "at": 4.0, "source_start": 1.0, "duration": 2.5}
  ]
}
```

### 2. Documentary Polish with Color Grade, Credit Burn-In & Looped Background Music
```json
{
  "video": "explainer.mp4",
  "auto_even": true,
  "music": {
    "file": "audio/ambient-bed.mp3",
    "volume": 0.12,
    "loop": true,
    "fade_in": 1.0,
    "fade_out": 2.0
  },
  "cutaways": [
    {
      "file": "broll/nasa-orbit.mp4",
      "at": 2.0,
      "duration": 3.5,
      "grade": "cinematic",
      "credit": "Footage: NASA",
      "credit_position": "bl",
      "transition": "fade",
      "transition_duration": 0.35
    },
    {
      "file": "broll/apollo-photo.jpg",
      "at": 5.5,
      "duration": 3.0,
      "motion": "zoom-in",
      "grade": "vintage",
      "layout": "pip-tr",
      "pip_scale": 0.42
    }
  ]
}
```

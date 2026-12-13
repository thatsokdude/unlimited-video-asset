# Assembly Manifest Schema & Creative Recipes

`scripts/assemble.py` takes a JSON manifest and overlays video clips and still images onto a source video while preserving original audio.

## Top-Level Fields

| Field | Type | Required | Description |
|---|---|---|---|
| `video` | `string` | Yes | Path to the source video (absolute or relative to the manifest file). Width and height must be even for H.264 output. |
| `cutaways` | `array` | Yes | Non-empty, chronologically ordered, non-overlapping list of cutaway objects. |
| `crf` | `integer` | No | H.264 quality (default `18`, lower = higher quality, range `0`–`51`). |
| `preset` | `string` | No | x264 encoding preset (default `medium`). |

## Cutaway Object Fields

| Field | Type | Default | Description |
|---|---|---|---|
| `file` | `string` | *(required)* | Video (`.mp4`, `.mov`, `.mkv`, `.webm`) or still photo (`.jpg`, `.jpeg`, `.png`, `.webp`). |
| `at` | `number` | *(required)* | Timestamp in seconds on the source video where the cutaway begins. |
| `duration` | `number` | *(required)* | Length of the cutaway in seconds on the output timeline. |
| `source_start` | `number` | `0.0` | Start offset in seconds inside the B-roll video (ignored for still photos). |
| `layout` | `string` | `"full"` | `"full"`, `"pip-tr"`, `"pip-tl"`, `"pip-br"`, `"pip-bl"`, `"split-left"`, `"split-right"`, `"split-top"`, `"split-bottom"`. |
| `fit` | `string` | `"cover"` | `"cover"` (fill & center-crop) or `"contain"` (fit entire frame over a blurred background — great for 16:9 clips in 9:16 vertical videos). |
| `motion` | `string` | `"zoom-in"` (photos) | Ken Burns animation for still photos: `"zoom-in"`, `"zoom-out"`, `"pan-left"`, `"pan-right"`, `"static"`. |
| `transition` | `string` | `"cut"` | `"cut"` (hard cut) or `"fade"` (smooth alpha fade-in and fade-out). |
| `transition_duration` | `number` | `0.35` | Fade duration in seconds (clamped to `<= duration / 2`). |
| `speed` | `number` | `1.0` | Playback speed multiplier for video clips (`0.5` = half-speed slow-mo, `2.0` = 2x timelapse). |
| `loop` | `boolean` | `false` | If `true`, seamlessly loops a short video clip to fill `duration`. |
| `pip_scale` | `number` | `0.35` | Relative width (`0.15`–`0.75`) for `pip-*` layouts. |
| `pip_margin` | `integer` | `32` | Margin in pixels from screen edge for `pip-*` layouts. |
| `audio_volume` | `number` | `0.0` | Cutaway audio volume (`0.0`–`2.0`). When all cutaways have `0.0`, original audio is stream-copied bit-for-bit (`-c:a copy`). |
| `duck_original` | `number` | `1.0` | Multiplier (`0.0`–`1.0`) applied to original video audio while a sound-on cutaway plays (e.g. `0.35` ducks voiceover during an SFX/clip). |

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

### 2. Vertical 9:16 Reel / Short with Landscape Archival Footage + Ken Burns Photo
```json
{
  "video": "reel-vertical.mp4",
  "cutaways": [
    {
      "file": "broll/nasa-launch.mp4",
      "at": 2.0,
      "source_start": 5.0,
      "duration": 3.5,
      "fit": "contain",
      "transition": "fade",
      "transition_duration": 0.3
    },
    {
      "file": "broll/vintage-computer.jpg",
      "at": 8.0,
      "duration": 3.0,
      "motion": "zoom-in",
      "layout": "pip-tr",
      "pip_scale": 0.45
    }
  ]
}
```

### 3. Commentary / Reaction Split-Screen with Audio Ducking
```json
{
  "video": "commentary.mp4",
  "cutaways": [
    {
      "file": "broll/yt-clip.mp4",
      "at": 5.0,
      "source_start": 0.0,
      "duration": 4.0,
      "layout": "split-right",
      "audio_volume": 0.85,
      "duck_original": 0.25
    }
  ]
}
```

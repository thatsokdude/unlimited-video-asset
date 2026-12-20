# Contributing to Unlimited Video Asset

Thank you for helping make open-source video tooling better for editors, motion designers, YouTubers, and AI agents!

## Architecture Rules
1. **Zero external Python dependencies:** All scripts under `scripts/` must run on Python 3.9+ standard library only. External CLI tools are `ffmpeg`/`ffprobe`, `yt-dlp`, and optional `aria2c`.
2. **Thread safety & overwrite safety:** Never silently overwrite user files; always write atomically via temp files and use `record_source()` in `scripts/_common.py` for provenance updates.
3. **Backwards compatibility:** Preserve existing CLI flags, manifest schema keys, and MCP tool names.

## Running Tests & Checkup
```bash
bash -n install.sh
python3 -m py_compile scripts/*.py tests/*.py
python3 scripts/doctor.py --network --json
python3 -m pytest -v
```

Pull requests should include focused pytest tests and pass GitHub Actions CI across both Python `3.10` and `3.12`.

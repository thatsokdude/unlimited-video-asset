#!/usr/bin/env python3
"""Integration tests for scripts/studio.py local Web Studio UI server."""
from __future__ import annotations

import json
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import studio  # noqa: E402


def _req(base: str, path: str, body: dict | None = None) -> tuple[int, str]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if body is not None else {}
    r = urllib.request.Request(f"{base}{path}", data=data, headers=headers, method="POST" if body is not None else "GET")
    try:
        with urllib.request.urlopen(r, timeout=10) as resp:
            return resp.status, resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8")


def test_studio_server_endpoints_and_path_confinement(tmp_path: Path) -> None:
    src = tmp_path / "src.mp4"
    clip = tmp_path / "clip.mp4"
    subprocess.run([
        "ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=blue:size=160x120:rate=15",
        "-t", "1.5", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(src),
    ], check=True)
    subprocess.run([
        "ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=red:size=160x120:rate=15",
        "-t", "0.8", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip),
    ], check=True)
    (tmp_path / "edit.json").write_text(json.dumps({"video": "src.mp4", "cutaways": [{"file": "clip.mp4", "at": 0.2, "duration": 0.6}]}))

    server = studio.create_server(tmp_path, host="127.0.0.1", port=0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    try:
        st, html = _req(base, "/")
        assert st == 200 and "Unlimited Video Asset Studio" in html

        st, doc_raw = _req(base, "/api/doctor")
        assert st == 200 and json.loads(doc_raw)["version"] == "3.0.0"

        st, src_raw = _req(base, "/api/sources")
        assert st == 200 and len(json.loads(src_raw)) == 10

        st, mcp_raw = _req(base, "/api/mcp-config")
        assert st == 200 and "unlimited-video-asset" in json.loads(mcp_raw)["mcpServers"]

        st, lib_raw = _req(base, "/api/library")
        assert st == 200 and json.loads(lib_raw)["files"] == []

        st, nle_raw = _req(base, "/api/export-nle", {"manifest": "edit.json", "format": "edl", "out": "out.edl"})
        assert st == 200 and json.loads(nle_raw)["cutaway_count"] == 1
        assert (tmp_path / "out.edl").is_file()

        # Path traversal must be rejected with HTTP 400
        st_bad, _ = _req(base, "/api/export-nle", {"manifest": "../../etc/passwd", "format": "edl", "out": "x.edl"})
        assert st_bad == 400
    finally:
        server.shutdown()
        server.server_close()

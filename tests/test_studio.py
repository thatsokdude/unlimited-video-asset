#!/usr/bin/env python3
"""Integration tests for scripts/studio.py (Triple A Studio v4.0 Web UI server)."""
from __future__ import annotations

import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import assets  # noqa: E402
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
    server = studio.create_server(tmp_path, host="127.0.0.1", port=0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    try:
        st, html = _req(base, "/")
        assert st == 200 and "Triple A Studio" in html

        st, doc_raw = _req(base, "/api/doctor")
        assert st == 200 and json.loads(doc_raw)["version"] == "4.0.0"

        st, src_raw = _req(base, "/api/sources")
        assert st == 200 and len(json.loads(src_raw)) == 15

        st, mcp_raw = _req(base, "/api/mcp-config")
        assert st == 200 and "unlimited-video-asset" in json.loads(mcp_raw)["mcpServers"]

        st, lib_raw = _req(base, "/api/library")
        assert st == 200 and json.loads(lib_raw)["files"] == []

        st, aud_raw = _req(base, "/api/audit")
        aud = json.loads(aud_raw)
        assert st == 200 and aud["ok"] is True and aud["total"] == 0

        def fake_search(query: str, *, kind: str = "video", **_kwargs):
            return {
                "hits": [{"id": "iconify:mdi-camera", "source": "Iconify", "kind": kind, "title": "mdi:camera", "url": "https://x/cam.svg", "author": "M", "page": "p", "license": "MIT", "needs_license_review": False}],
                "sources": ["iconify"],
                "warnings": [],
                "errors": [],
            }

        def fake_dl(url: str, dest: Path, **_kwargs):
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(b"<svg></svg>")
            return dest

        with mock.patch.object(assets, "search_assets", side_effect=fake_search), mock.patch.object(assets, "http_download", side_effect=fake_dl):
            st, pack_raw = _req(base, "/api/pack", {"shots": "camera:icon", "out_dir": "packs/test", "per_shot": 1})
        assert st == 200 and json.loads(pack_raw)["downloaded_total"] == 1
        assert (tmp_path / "packs" / "test" / "PACK.json").is_file()

        # Path traversal must be rejected with HTTP 400
        st_bad, _ = _req(base, "/api/pack", {"shots": "camera:icon", "out_dir": "../../etc"})
        assert st_bad == 400
    finally:
        server.shutdown()
        server.server_close()

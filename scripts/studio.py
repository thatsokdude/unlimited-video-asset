#!/usr/bin/env python3
"""Local Web Studio UI server for Unlimited Video Asset (zero external dependencies).

Launches a dark-cinema browser dashboard at http://127.0.0.1:8787 for searching
all 10 free asset sources, downloading YouTube/Instagram/TikTok/direct URLs,
inspecting formats/transcripts, managing broll/, exporting NLE timelines, and
copying MCP agent config.

Examples:
  studio.py
  studio.py --port 8787 --work-dir ./my-video --no-open
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import assets as assets_mod
import doctor as doctor_mod
import export_nle as nle_mod
import ytdlp_fetch as ytdlp_mod
from _common import format_credits

STUDIO_HTML = REPO_ROOT / "studio" / "index.html"


def _safe_under(root: Path, raw_path: str) -> Path:
    root = root.resolve()
    candidate = Path(raw_path).expanduser()
    resolved = candidate.resolve() if candidate.is_absolute() else (root / candidate).resolve()
    if resolved != root and root not in resolved.parents:
        raise ValueError(f"Path must stay inside work directory: {root}")
    return resolved


def _capture_cli(fn, argv: list[str]) -> tuple[int, str, str]:
    out_buf = io.StringIO()
    err_buf = io.StringIO()
    with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
        rc = fn(argv)
    return rc, out_buf.getvalue(), err_buf.getvalue()


def create_server(work_dir: Path, host: str = "127.0.0.1", port: int = 8787) -> ThreadingHTTPServer:
    root = Path(work_dir).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    broll_dir = root / "broll"

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, _fmt: str, *_args: Any) -> None:
            return

        def _send_json(self, payload: Any, status: int = 200) -> None:
            raw = json.dumps(payload, indent=2).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or "0")
            body = self.rfile.read(length) if length > 0 else b"{}"
            parsed = json.loads(body.decode("utf-8"))
            return parsed if isinstance(parsed, dict) else {}

        def do_GET(self) -> None:
            try:
                if self.path in ("/", "/index.html"):
                    html_bytes = STUDIO_HTML.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(html_bytes)))
                    self.end_headers()
                    self.wfile.write(html_bytes)
                    return

                if self.path == "/api/doctor":
                    self._send_json(doctor_mod.run_checkup(check_network=False))
                    return

                if self.path == "/api/sources":
                    _, out, _ = _capture_cli(assets_mod.main, ["sources"])
                    self._send_json(json.loads(out))
                    return

                if self.path == "/api/mcp-config":
                    self._send_json({
                        "mcpServers": {
                            "unlimited-video-asset": {
                                "command": "python3",
                                "args": [str(SCRIPT_DIR / "mcp_server.py")],
                            }
                        }
                    })
                    return

                if self.path == "/api/library":
                    files = []
                    sources_by_file: dict[str, dict[str, Any]] = {}
                    sjson = broll_dir / "SOURCES.json"
                    if sjson.is_file():
                        try:
                            for entry in json.loads(sjson.read_text(encoding="utf-8")):
                                sources_by_file[entry.get("file", "")] = entry
                        except Exception:
                            pass
                    if broll_dir.is_dir():
                        for p in sorted(broll_dir.iterdir()):
                            if not p.is_file() or p.name.startswith("SOURCES."):
                                continue
                            meta = sources_by_file.get(p.name) or {}
                            files.append({
                                "name": p.name,
                                "size_bytes": p.stat().st_size,
                                "license": meta.get("license"),
                                "source": meta.get("source"),
                                "dimensions": meta.get("dimensions"),
                            })
                    credits_yt = ""
                    if sjson.is_file():
                        try:
                            credits_yt = format_credits(broll_dir, fmt="youtube")
                        except Exception:
                            credits_yt = ""
                    self._send_json({"broll_dir": str(broll_dir), "files": files, "credits_youtube": credits_yt})
                    return

                self._send_json({"error": f"Not found: {self.path}"}, status=404)
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=500)

        def do_POST(self) -> None:
            try:
                data = self._read_json()

                if self.path == "/api/search":
                    res = assets_mod.search_assets(
                        str(data.get("query", "")),
                        kind=str(data.get("type", "video")),
                        source=str(data.get("source", "auto")),
                        orientation=str(data.get("orientation", "any")),
                        n=int(data.get("n", 6)),
                    )
                    self._send_json(res)
                    return

                if self.path == "/api/download-asset":
                    res = assets_mod.download_cached_asset(str(data["id"]), broll_dir, force=bool(data.get("force", False)))
                    self._send_json(res)
                    return

                if self.path == "/api/download-url":
                    url = str(data.get("url", "")).strip()
                    if not url:
                        self._send_json({"error": "URL is required"}, status=400)
                        return
                    if ytdlp_mod.is_direct_media_url(url):
                        res = assets_mod.fetch_direct_url(url, broll_dir, force=bool(data.get("force", False)))
                        self._send_json(res)
                        return
                    argv = [
                        "get", url, "--out-dir", str(broll_dir),
                        "--max-height", str(int(data.get("max_height", 1080))),
                        "--compat", str(data.get("compat", "editor")),
                        "--json",
                    ]
                    if data.get("reframe"):
                        argv.extend(["--reframe", str(data["reframe"])])
                    if data.get("skip_sponsors"):
                        argv.append("--skip-sponsors")
                    rc, out, err = _capture_cli(ytdlp_mod.main, argv)
                    if rc != 0:
                        self._send_json({"error": err.strip() or out.strip() or "Download failed"}, status=400)
                        return
                    self._send_json(json.loads(out))
                    return

                if self.path == "/api/yt-formats":
                    rc, out, err = _capture_cli(ytdlp_mod.main, ["formats", str(data["url"]), "--json"])
                    if rc != 0:
                        self._send_json({"error": err.strip() or out.strip()}, status=400)
                        return
                    self._send_json(json.loads(out))
                    return

                if self.path == "/api/yt-transcript":
                    argv = ["transcript", str(data["url"]), "--json"]
                    if data.get("find"):
                        argv.extend(["--find", str(data["find"])])
                    rc, out, err = _capture_cli(ytdlp_mod.main, argv)
                    if rc != 0:
                        self._send_json({"error": err.strip() or out.strip()}, status=400)
                        return
                    self._send_json(json.loads(out))
                    return

                if self.path == "/api/export-nle":
                    manifest_p = _safe_under(root, str(data["manifest"]))
                    out_p = _safe_under(root, str(data.get("out", "nle_export")))
                    res = nle_mod.export_timeline(manifest_p, out_p, fmt=str(data.get("format", "all")))
                    self._send_json(res)
                    return

                self._send_json({"error": f"Not found: {self.path}"}, status=404)
            except ValueError as exc:
                self._send_json({"error": str(exc)}, status=400)
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=500)

    return ThreadingHTTPServer((host, port), Handler)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--work-dir", default=".", help="Workspace directory for broll/ and NLE exports")
    parser.add_argument("--no-open", action="store_true", help="Do not auto-open browser")
    args = parser.parse_args(argv)

    server = create_server(Path(args.work_dir), host=args.host, port=args.port)
    url = f"http://{args.host}:{server.server_address[1]}"
    print(f"Unlimited Video Asset Studio running at {url} (work dir: {Path(args.work_dir).resolve()})")
    if not args.no_open:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Studio.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

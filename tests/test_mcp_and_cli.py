#!/usr/bin/env python3
"""Integration tests for 14-tool MCP stdio server, `uva` CLI, and `install.sh` (v4.0)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
MCP_SERVER = REPO_ROOT / "scripts" / "mcp_server.py"
UVA_CLI = REPO_ROOT / "scripts" / "uva.py"
INSTALL_SH = REPO_ROOT / "install.sh"


def _mcp_exchange(requests: list[dict]) -> list[dict]:
    payload = "\n".join(json.dumps(r) for r in requests) + "\n"
    proc = subprocess.run(
        [sys.executable, str(MCP_SERVER)],
        input=payload,
        capture_output=True,
        text=True,
        check=True,
    )
    return [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]


def test_mcp_server_v4_14_tools_and_calls(tmp_path: Path) -> None:
    broll = tmp_path / "broll"
    broll.mkdir()
    (broll / "a.mp4").write_bytes(b"mp4-content")
    (broll / "SOURCES.json").write_text(json.dumps([
        {"file": "a.mp4", "id": "nasa:1", "source": "NASA", "title": "Earth", "author": "NASA", "page": "https://images.nasa.gov", "license": "Public Domain", "needs_license_review": False}
    ]))

    responses = _mcp_exchange([
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "ping"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "doctor", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "list_sources", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "audit_and_credits", "arguments": {"dir": str(broll), "format": "youtube"}}},
        {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "nonexistent_tool", "arguments": {}}},
    ])

    by_id = {r["id"]: r for r in responses}
    assert by_id[1]["result"]["serverInfo"] == {"name": "unlimited-video-asset", "version": "4.0.0"}
    assert by_id[2]["result"] == {}

    tool_names = {t["name"] for t in by_id[3]["result"]["tools"]}
    assert len(tool_names) == 14
    assert {
        "doctor", "list_sources", "search_assets", "download_asset",
        "batch_download_assets", "fetch_direct_url", "build_asset_pack",
        "download_social_or_url", "ytdlp_search", "ytdlp_info",
        "ytdlp_formats", "ytdlp_transcript", "ytdlp_batch", "audit_and_credits",
    } == tool_names
    for removed in ("assemble_cutaways", "analyze_video", "export_nle_timeline", "generate_proxies", "detect_audio_beats"):
        assert removed not in tool_names

    doc = json.loads(by_id[4]["result"]["content"][0]["text"])
    assert doc["ok"] is True and doc["version"] == "4.0.0"

    srcs = json.loads(by_id[5]["result"]["content"][0]["text"])
    assert len(srcs) == 15
    assert {"peertube", "inaturalist", "polyhaven", "ccmixter", "iconify"} <= {s["source"] for s in srcs}

    aud_payload = json.loads(by_id[6]["result"]["content"][0]["text"])
    assert aud_payload["audit"]["ok"] is True
    assert "Footage & Asset Credits:" in aud_payload["credits"]
    assert by_id[7]["result"]["isError"] is True


def test_unified_uva_cli_v4_commands(tmp_path: Path) -> None:
    doc = subprocess.run([sys.executable, str(UVA_CLI), "doctor", "--json"], capture_output=True, text=True, check=True)
    assert json.loads(doc.stdout)["version"] == "4.0.0"

    srcs = subprocess.run([sys.executable, str(UVA_CLI), "sources"], capture_output=True, text=True, check=True)
    assert len(json.loads(srcs.stdout)) == 15

    subprocess.run([sys.executable, str(UVA_CLI), "pack", "--help"], capture_output=True, text=True, check=True)
    subprocess.run([sys.executable, str(UVA_CLI), "download", "--help"], capture_output=True, text=True, check=True)

    broll = tmp_path / "broll"
    broll.mkdir()
    (broll / "clip.mp4").write_bytes(b"ok")
    (broll / "SOURCES.json").write_text(json.dumps([
        {"file": "clip.mp4", "id": "wikimedia:1", "source": "Wikimedia Commons", "title": "Waves", "author": "Alice", "page": "https://commons.wikimedia.org", "license": "CC BY 4.0", "needs_license_review": False}
    ]))
    aud = subprocess.run([sys.executable, str(UVA_CLI), "audit", str(broll), "--json"], capture_output=True, text=True, check=True)
    assert json.loads(aud.stdout)["ok"] is True

    cred = subprocess.run([sys.executable, str(UVA_CLI), "credits", str(broll), "--format", "markdown"], capture_output=True, text=True, check=True)
    assert "Alice" in cred.stdout and "Waves" in cred.stdout

    src = tmp_path / "src.mp4"
    out = tmp_path / "vert.mp4"
    subprocess.run([
        "ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=blue:size=160x90:rate=15",
        "-t", "0.8", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(src),
    ], check=True)
    subprocess.run([sys.executable, str(UVA_CLI), "reframe", str(src), "--out", str(out), "--aspect", "9:16"], check=True, capture_output=True)
    assert out.is_file()


def test_install_sh_safety_guards_mcp_config_and_uninstall(tmp_path: Path) -> None:
    cfg_proc = subprocess.run(["bash", str(INSTALL_SH), "--print-mcp-config"], capture_output=True, text=True, check=True)
    assert "unlimited-video-asset" in json.loads(cfg_proc.stdout)["mcpServers"]

    unsafe_home = subprocess.run(["bash", str(INSTALL_SH), "--dir", str(Path.home()), "--no-doctor"], capture_output=True, text=True)
    assert unsafe_home.returncode != 0

    non_skill = tmp_path / "my-important-folder"
    non_skill.mkdir()
    (non_skill / "keep.txt").write_text("do not delete")
    unsafe_dir = subprocess.run(["bash", str(INSTALL_SH), "--dir", str(non_skill), "--no-doctor"], capture_output=True, text=True)
    assert unsafe_dir.returncode != 0 and (non_skill / "keep.txt").exists()

    dest = tmp_path / "skill-dest"
    subprocess.run(["bash", str(INSTALL_SH), "--dir", str(dest), "--no-doctor"], check=True, capture_output=True)
    for rel in (
        "SKILL.md", "AGENTS.md", "scripts/pack.py", "scripts/mcp_server.py",
        "scripts/uva.py", "studio/index.html", "assets/banner.svg", ".claude-plugin/plugin.json",
    ):
        assert (dest / rel).is_file(), f"Missing {rel}"

    subprocess.run(["bash", str(INSTALL_SH), "--dir", str(dest), "--uninstall"], check=True, capture_output=True)
    assert not dest.exists()

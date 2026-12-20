#!/usr/bin/env python3
"""Integration tests for MCP stdio server, unified `uva` CLI, and `install.sh` safety guards."""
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


def test_mcp_server_initialize_tools_list_and_calls(tmp_path: Path) -> None:
    src = tmp_path / "src.mp4"
    clip = tmp_path / "clip.mp4"
    out = tmp_path / "out.mp4"
    subprocess.run([
        "ffmpeg", "-v", "error", "-y",
        "-f", "lavfi", "-i", "color=blue:size=160x120:rate=15",
        "-t", "2.0", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(src),
    ], check=True)
    subprocess.run([
        "ffmpeg", "-v", "error", "-y",
        "-f", "lavfi", "-i", "color=red:size=160x120:rate=15",
        "-t", "1.0", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip),
    ], check=True)
    manifest = tmp_path / "edit.json"
    manifest.write_text(json.dumps({"video": str(src), "cutaways": [{"file": str(clip), "at": 0.4, "duration": 0.8}]}))

    broll = tmp_path / "broll"
    broll.mkdir()
    (broll / "SOURCES.json").write_text(json.dumps([
        {"file": "a.mp4", "id": "nasa:1", "source": "NASA", "title": "Earth", "author": "NASA", "page": "https://images.nasa.gov", "license": "Public Domain", "needs_license_review": False}
    ]))

    responses = _mcp_exchange([
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "ping"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "doctor_checkup", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "list_asset_sources", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "analyze_video", "arguments": {"video": str(src)}}},
        {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "assemble_cutaways", "arguments": {"manifest": str(manifest), "out": str(out), "dry_run": True}}},
        {"jsonrpc": "2.0", "id": 8, "method": "tools/call", "params": {"name": "format_credits", "arguments": {"dir": str(broll), "format": "youtube"}}},
        {"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": "nonexistent_tool", "arguments": {}}},
    ])

    by_id = {r["id"]: r for r in responses}
    assert by_id[1]["result"]["serverInfo"]["name"] == "unlimited-video-asset"
    assert by_id[2]["result"] == {}
    tool_names = {t["name"] for t in by_id[3]["result"]["tools"]}
    assert len(tool_names) == 20
    assert {
        "doctor_checkup", "analyze_video", "search_assets", "fetch_direct_url",
        "universal_download", "ytdlp_formats", "ytdlp_transcript", "ytdlp_batch",
        "assemble_cutaways", "export_nle_timeline", "generate_proxies",
        "build_moodboard", "detect_audio_beats", "format_credits",
    } <= tool_names

    doc = json.loads(by_id[4]["result"]["content"][0]["text"])
    assert doc["ok"] is True
    assert by_id[4]["result"]["isError"] is False

    srcs = json.loads(by_id[5]["result"]["content"][0]["text"])
    assert len(srcs) == 10
    assert any(s["source"] == "artic" and s["ready"] for s in srcs)

    analysis = json.loads(by_id[6]["result"]["content"][0]["text"])
    assert analysis["width"] == 160

    plan = json.loads(by_id[7]["result"]["content"][0]["text"])
    assert plan["output"] == str(out.resolve())

    assert "Footage & Asset Credits:" in by_id[8]["result"]["content"][0]["text"]
    assert by_id[9]["result"]["isError"] is True


def test_unified_uva_cli_commands(tmp_path: Path) -> None:
    doc = subprocess.run([sys.executable, str(UVA_CLI), "doctor", "--json"], capture_output=True, text=True, check=True)
    assert json.loads(doc.stdout)["ok"] is True

    srcs = subprocess.run([sys.executable, str(UVA_CLI), "sources"], capture_output=True, text=True, check=True)
    assert len(json.loads(srcs.stdout)) == 10

    broll = tmp_path / "broll"
    broll.mkdir()
    (broll / "SOURCES.json").write_text(json.dumps([
        {"file": "clip.mp4", "id": "wikimedia:1", "source": "Wikimedia Commons", "title": "Waves", "author": "Alice", "page": "https://commons.wikimedia.org", "license": "CC BY 4.0", "needs_license_review": False}
    ]))
    cred = subprocess.run([sys.executable, str(UVA_CLI), "credits", str(broll), "--format", "markdown"], capture_output=True, text=True, check=True)
    assert "Alice" in cred.stdout and "Waves" in cred.stdout

    # uva reframe + uva export work cleanly
    src = tmp_path / "src.mp4"
    out = tmp_path / "vert.mp4"
    subprocess.run([
        "ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=blue:size=160x90:rate=15",
        "-t", "0.8", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(src),
    ], check=True)
    subprocess.run([sys.executable, str(UVA_CLI), "reframe", str(src), "--out", str(out), "--aspect", "9:16"], check=True, capture_output=True)
    assert out.is_file()
    mp = tmp_path / "m.json"
    mp.write_text(json.dumps({"video": str(src), "cutaways": [{"file": str(src), "at": 0.1, "duration": 0.4}]}))
    subprocess.run([sys.executable, str(UVA_CLI), "export", str(mp), "--format", "edl", "--out", str(tmp_path / "t.edl")], check=True, capture_output=True)
    assert (tmp_path / "t.edl").is_file()


def test_install_sh_safety_guards_mcp_config_and_uninstall(tmp_path: Path) -> None:
    # Print MCP config outputs valid JSON
    cfg_proc = subprocess.run(["bash", str(INSTALL_SH), "--print-mcp-config"], capture_output=True, text=True, check=True)
    cfg = json.loads(cfg_proc.stdout)
    assert "unlimited-video-asset" in cfg["mcpServers"]

    # Refuse unsafe $HOME or non-skill directory
    unsafe_home = subprocess.run(["bash", str(INSTALL_SH), "--dir", str(Path.home()), "--no-doctor"], capture_output=True, text=True)
    assert unsafe_home.returncode != 0

    non_skill = tmp_path / "my-important-folder"
    non_skill.mkdir()
    (non_skill / "keep.txt").write_text("do not delete")
    unsafe_dir = subprocess.run(["bash", str(INSTALL_SH), "--dir", str(non_skill), "--no-doctor"], capture_output=True, text=True)
    assert unsafe_dir.returncode != 0
    assert (non_skill / "keep.txt").exists()

    # Clean install + uninstall cycle
    dest = tmp_path / "skill-dest"
    subprocess.run(["bash", str(INSTALL_SH), "--dir", str(dest), "--no-doctor"], check=True, capture_output=True)
    assert (dest / "SKILL.md").is_file()
    assert (dest / "AGENTS.md").is_file()
    assert (dest / "scripts" / "mcp_server.py").is_file()
    assert (dest / "scripts" / "uva.py").is_file()
    assert (dest / ".claude-plugin" / "plugin.json").is_file()

    subprocess.run(["bash", str(INSTALL_SH), "--dir", str(dest), "--uninstall"], check=True, capture_output=True)
    assert not dest.exists()

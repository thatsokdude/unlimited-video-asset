#!/usr/bin/env python3
"""Unit tests for scripts/doctor.py (Triple A Studio v4.0)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import doctor  # noqa: E402


def test_doctor_reports_v4_ready_json() -> None:
    report = doctor.run_checkup(check_network=False)
    assert report["ok"] is True
    assert report["version"] == "4.0.0"
    assert report["mcp_server"]["ready"] is True
    assert report["mcp_server"]["tools"] == 14
    assert report["studio"]["ready"] is True
    assert report["pack_builder"]["ready"] is True
    assert set(report["sources"]["zero_key_ready"]) == {
        "wikimedia",
        "nasa",
        "archive",
        "peertube",
        "artic",
        "cleveland",
        "inaturalist",
        "polyhaven",
        "ccmixter",
        "iconify",
    }

    proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "doctor.py"), "--json"],
        capture_output=True,
        text=True,
        check=True,
    )
    cli_report = json.loads(proc.stdout)
    assert cli_report["ok"] is True
    assert cli_report["version"] == "4.0.0"

"""Viewer CLIs must emit UTF-8 even when the inherited stdio encoding is cp932 (Japanese Windows pipes)."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
VIEWER = ROOT / "scripts" / "viewer"
LEDGER = ROOT / "docs" / "viewer" / "sample_nihyakutoka_ledger.yaml"


def _run_cp932(script: str, *args: str) -> str:
    env = {**os.environ, "PYTHONUTF8": "0", "PYTHONIOENCODING": "cp932"}
    proc = subprocess.run([sys.executable, str(VIEWER / script), *args], capture_output=True, env=env)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", errors="replace")
    return proc.stdout.decode("utf-8")


@pytest.mark.parametrize(
    "script, args, expected",
    [
        ("dryrun_impact.py", ("--ledger", str(LEDGER), "--work", "000148_000751", "--list-items"), "懐中時計"),
        ("ledger_structure.py", ("--ledger", str(LEDGER)), "つながりのない項目の一覧"),
    ],
)
def test_ledger_cli_output_is_utf8(script, args, expected):
    assert expected in _run_cp932(script, *args)


def test_dryrun_adopt_cli_output_is_utf8(tmp_path):
    out = _run_cp932(
        "dryrun_adopt.py", "--record", str(tmp_path / "adopt.jsonl"), "--trial-id", "trial-001",
        "--decision", "adopted", "--reason", "第20場面で時計破損の筋を通す",
    )
    assert "第20場面で時計破損の筋を通す" in out

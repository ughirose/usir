"""Tests for Leave Mode (育休モード: 週3〜5時間上限 + WIP制限) - DEV-101."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
LEAVE_MODE_DIR = REPO_ROOT / "scripts" / "leave_mode"
CONFIG_PATH = LEAVE_MODE_DIR / "config.json"
CLI_PATH = LEAVE_MODE_DIR / "leave_mode.py"

sys.path.insert(0, str(LEAVE_MODE_DIR))
import leave_mode as lm  # noqa: E402


def run_cli(ledger: Path, *args: str) -> subprocess.CompletedProcess[str]:
    cmd = [
        sys.executable,
        str(CLI_PATH),
        "--config",
        str(CONFIG_PATH),
        "--ledger",
        str(ledger),
        "--json",
        *args,
    ]
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def test_config_ssot_invariants() -> None:
    cfg = lm.load_config(CONFIG_PATH)
    assert cfg["default_mode"] == "leave"
    leave = lm.build_policy(cfg, "leave")
    assert leave.budget.soft_limit_minutes == 180.0
    assert leave.budget.hard_limit_minutes == 300.0
    assert leave.budget.max_session_minutes == 60.0
    assert leave.budget.stale_session_timeout_minutes == 90.0
    assert leave.wip.max_active_tasks == 1
    assert leave.wip.max_waiting_tasks == 2
    assert leave.wip.max_total_open_wip == 3

    # Hard limit outside 3h-5h bounds must fail in leave mode
    with pytest.raises(ValueError, match="hard_limit_minutes"):
        lm.build_policy(cfg, "leave", {"hard_limit_minutes": 360})
    with pytest.raises(ValueError, match="hard_limit_minutes"):
        lm.build_policy(cfg, "leave", {"hard_limit_minutes": 120})


def test_weekly_budget_soft_warn_and_hard_block_boundaries(tmp_path: Path) -> None:
    ledger = tmp_path / "ledger.jsonl"
    assert run_cli(ledger, "init", "--mode", "leave", "--now", "2027-03-01T09:00:00+09:00").returncode == 0

    # Log 179m -> ALLOW
    r = run_cli(ledger, "log", "--task-id", "DEV-101", "--minutes", "179", "--at", "2027-03-01T12:00:00+09:00")
    assert r.returncode == 0
    c = run_cli(ledger, "check", "--action", "start_session", "--now", "2027-03-01T12:05:00+09:00")
    assert c.returncode == 0
    assert json.loads(c.stdout)["decision"] == "allow"

    # Log +1m (180m = 3.0h soft limit) -> WARN (exit 0 default, exit 2 with --strict-soft)
    assert run_cli(ledger, "log", "--task-id", "DEV-101", "--minutes", "1", "--at", "2027-03-02T10:00:00+09:00").returncode == 0
    c_warn = run_cli(ledger, "check", "--action", "start_session", "--now", "2027-03-02T10:05:00+09:00")
    assert c_warn.returncode == 0
    assert json.loads(c_warn.stdout)["decision"] == "warn"
    c_strict = run_cli(ledger, "check", "--action", "start_session", "--strict-soft", "--now", "2027-03-02T10:05:00+09:00")
    assert c_strict.returncode == 2

    # Log +100m (total 280m): 30m projected exceeds 300m -> BLOCK
    assert run_cli(ledger, "log", "--task-id", "DEV-101", "--minutes", "100", "--at", "2027-03-03T10:00:00+09:00").returncode == 0
    c_proj = run_cli(
        ledger, "check", "--action", "start_session", "--estimated-minutes", "30", "--now", "2027-03-03T11:00:00+09:00"
    )
    assert c_proj.returncode == 1
    data_proj = json.loads(c_proj.stdout)
    assert data_proj["decision"] == "block"
    assert any("PROJECTED_HARD_LIMIT_EXCEEDED" in reason for reason in data_proj["block_reasons"])

    # Log +20m (total 300m = 5.0h hard limit) -> BLOCK even with 0 estimated
    assert run_cli(ledger, "log", "--task-id", "DEV-101", "--minutes", "20", "--at", "2027-03-04T10:00:00+09:00").returncode == 0
    c_hard = run_cli(ledger, "check", "--action", "start_session", "--now", "2027-03-04T10:05:00+09:00")
    assert c_hard.returncode == 1
    assert json.loads(c_hard.stdout)["decision"] == "block"

    # Next ISO week (Monday 2027-03-08) resets budget automatically -> ALLOW
    c_next = run_cli(ledger, "check", "--action", "start_session", "--now", "2027-03-08T00:01:00+09:00")
    assert c_next.returncode == 0
    assert json.loads(c_next.stdout)["usage"]["total_minutes"] == 0.0


def test_wip_limits_and_active_session_guard(tmp_path: Path) -> None:
    ledger = tmp_path / "ledger.jsonl"
    now = "2027-03-01T10:00:00+09:00"
    assert run_cli(ledger, "init", "--mode", "leave", "--now", now).returncode == 0

    # Add 1st active WIP -> OK
    assert run_cli(ledger, "wip", "add", "--task-id", "T-1", "--title", "Task 1", "--status", "active", "--now", now).returncode == 0

    # Add 2nd active WIP -> BLOCK (max_active=1)
    r2 = run_cli(ledger, "wip", "add", "--task-id", "T-2", "--title", "Task 2", "--status", "active", "--now", now)
    assert r2.returncode == 1
    assert any("WIP_ACTIVE_LIMIT_REACHED" in x for x in json.loads(r2.stdout)["block_reasons"])

    # Add 2 waiting WIPs -> OK (total=3/3)
    assert run_cli(ledger, "wip", "add", "--task-id", "T-2", "--title", "Task 2", "--status", "waiting", "--now", now).returncode == 0
    assert run_cli(ledger, "wip", "add", "--task-id", "T-3", "--title", "Task 3", "--status", "waiting", "--now", now).returncode == 0

    # Add 3rd waiting WIP -> BLOCK (waiting=2/2 and total=3/3)
    r4 = run_cli(ledger, "wip", "add", "--task-id", "T-4", "--title", "Task 4", "--status", "waiting", "--now", now)
    assert r4.returncode == 1
    reasons = json.loads(r4.stdout)["block_reasons"]
    assert any("WIP_WAITING_LIMIT_REACHED" in x for x in reasons)
    assert any("WIP_TOTAL_LIMIT_REACHED" in x for x in reasons)

    # Start session on T-1, then try moving T-1 to done before stopping -> BLOCK
    assert run_cli(ledger, "session", "start", "--task-id", "T-1", "--now", "2027-03-01T10:00:00+09:00").returncode == 0
    r_move_busy = run_cli(ledger, "wip", "move", "--task-id", "T-1", "--status", "done", "--now", "2027-03-01T10:20:00+09:00")
    assert r_move_busy.returncode == 1
    assert any("SESSION_ACTIVE_FOR_TASK" in x for x in json.loads(r_move_busy.stdout)["block_reasons"])

    # Stop session, mark T-1 done, then activate T-2 -> OK
    assert run_cli(ledger, "session", "stop", "--now", "2027-03-01T10:20:00+09:00").returncode == 0
    assert run_cli(ledger, "wip", "move", "--task-id", "T-1", "--status", "done", "--now", "2027-03-01T10:21:00+09:00").returncode == 0
    assert run_cli(ledger, "wip", "move", "--task-id", "T-2", "--status", "active", "--now", "2027-03-01T10:22:00+09:00").returncode == 0


def test_cross_week_proration_and_stale_session_clamp(tmp_path: Path) -> None:
    ledger = tmp_path / "ledger.jsonl"
    assert run_cli(ledger, "init", "--mode", "leave", "--now", "2027-03-07T23:00:00+09:00").returncode == 0

    # Session crosses Sunday 23:40 -> Monday 00:10 (20m in W09, 10m in W10)
    assert run_cli(ledger, "session", "start", "--task-id", "T-CROSS", "--now", "2027-03-07T23:40:00+09:00").returncode == 0
    r_stop = run_cli(ledger, "session", "stop", "--now", "2027-03-08T00:10:00+09:00")
    assert r_stop.returncode == 0
    assert json.loads(r_stop.stdout)["duration_minutes"] == 30.0

    w09 = json.loads(run_cli(ledger, "status", "--week", "2027-W09", "--now", "2027-03-08T00:15:00+09:00").stdout)
    w10 = json.loads(run_cli(ledger, "status", "--week", "2027-W10", "--now", "2027-03-08T00:15:00+09:00").stdout)
    assert w09["usage"]["total_minutes"] == 20.0
    assert w10["usage"]["total_minutes"] == 10.0

    # Stale session (forgotten for 8 hours during childcare) clamps to 90m
    assert run_cli(ledger, "session", "start", "--task-id", "T-CROSS", "--now", "2027-03-09T10:00:00+09:00").returncode == 0
    r_clamped = run_cli(ledger, "session", "stop", "--now", "2027-03-09T18:00:00+09:00")
    assert r_clamped.returncode == 0
    payload = json.loads(r_clamped.stdout)
    assert payload["clamped"] is True
    assert payload["raw_minutes"] == 480.0
    assert payload["duration_minutes"] == 90.0
    assert payload["week_total_minutes"] == 100.0


def test_override_audit_and_corrupted_ledger_resilience(tmp_path: Path) -> None:
    ledger = tmp_path / "ledger.jsonl"
    assert run_cli(ledger, "init", "--mode", "leave", "--now", "2027-03-01T09:00:00+09:00").returncode == 0
    assert run_cli(ledger, "log", "--task-id", "T-1", "--minutes", "300", "--at", "2027-03-01T15:00:00+09:00").returncode == 0

    # Empty force-reason must fail with exit 2
    r_empty = run_cli(
        ledger, "session", "start", "--task-id", "INC-1", "--force-reason", "   ", "--now", "2027-03-02T09:00:00+09:00"
    )
    assert r_empty.returncode == 2

    # Valid force-reason allows override and records audit trail
    r_over = run_cli(
        ledger,
        "session",
        "start",
        "--task-id",
        "INC-1",
        "--force-reason",
        "緊急バックアップ復旧",
        "--now",
        "2027-03-02T09:00:00+09:00",
    )
    assert r_over.returncode == 0
    assert json.loads(r_over.stdout)["override_used"] is True
    assert run_cli(ledger, "session", "stop", "--now", "2027-03-02T09:15:00+09:00").returncode == 0

    # Append corrupted JSON line and empty line -> replay must survive and report corrupted_ledger_lines == 1
    with ledger.open("a", encoding="utf-8") as fh:
        fh.write("\n{broken-json-line\n")
    st = json.loads(run_cli(ledger, "status", "--now", "2027-03-02T10:00:00+09:00").stdout)
    assert st["corrupted_ledger_lines"] == 1
    assert st["usage"]["total_minutes"] == 315.0


def test_two_week_simulated_leave_stress_scenario(tmp_path: Path) -> None:
    """Stress test mirroring DEV-103: 2-week fragmented leave-mode workflow."""
    ledger = tmp_path / "ledger.jsonl"
    assert run_cli(ledger, "init", "--mode", "leave", "--now", "2027-03-01T08:00:00+09:00").returncode == 0

    # Week 1 (2027-W09): 6 fragmented sessions totaling 225m (between 3h soft and 5h hard)
    w1_sessions = [
        ("DEV-102", "2027-03-01T09:00:00+09:00", "2027-03-01T09:35:00+09:00"),  # 35m
        ("DEV-102", "2027-03-02T21:00:00+09:00", "2027-03-02T21:40:00+09:00"),  # 40m
        ("DEV-102", "2027-03-03T13:10:00+09:00", "2027-03-03T13:40:00+09:00"),  # 30m
        ("DEV-102", "2027-03-04T22:00:00+09:00", "2027-03-04T22:45:00+09:00"),  # 45m
        ("DEV-102", "2027-03-05T08:15:00+09:00", "2027-03-05T08:45:00+09:00"),  # 30m
        ("DEV-102", "2027-03-06T14:00:00+09:00", "2027-03-06T14:45:00+09:00"),  # 45m
    ]
    for tid, s_at, e_at in w1_sessions:
        assert run_cli(ledger, "session", "start", "--task-id", tid, "--now", s_at).returncode == 0
        assert run_cli(ledger, "session", "stop", "--now", e_at).returncode == 0

    # Attempting to start a 2nd concurrent task while DEV-102 is active must be blocked
    r_dup_wip = run_cli(ledger, "session", "start", "--task-id", "DEV-104", "--now", "2027-03-06T15:00:00+09:00")
    assert r_dup_wip.returncode == 1
    assert run_cli(ledger, "wip", "move", "--task-id", "DEV-102", "--status", "done", "--now", "2027-03-06T15:05:00+09:00").returncode == 0

    # Week 2 (2027-W10): 3 normal sessions (150m) + 1 forgotten session clamped (90m) = 240m (4.0h)
    w2_sessions = [
        ("DEV-104", "2027-03-08T09:00:00+09:00", "2027-03-08T09:50:00+09:00"),  # 50m
        ("DEV-104", "2027-03-10T21:00:00+09:00", "2027-03-10T21:50:00+09:00"),  # 50m
        ("DEV-104", "2027-03-12T10:00:00+09:00", "2027-03-12T10:50:00+09:00"),  # 50m
        ("DEV-104", "2027-03-13T11:00:00+09:00", "2027-03-13T16:00:00+09:00"),  # 300m -> clamped 90m
    ]
    for tid, s_at, e_at in w2_sessions:
        assert run_cli(ledger, "session", "start", "--task-id", tid, "--now", s_at).returncode == 0
        assert run_cli(ledger, "session", "stop", "--now", e_at).returncode == 0

    # Trying to start a 75m session in W10 (240 + 75 = 315 > 300) must be blocked
    r_over = run_cli(
        ledger, "session", "start", "--task-id", "DEV-104", "--estimated-minutes", "75", "--now", "2027-03-14T10:00:00+09:00"
    )
    assert r_over.returncode == 1

    rep = json.loads(run_cli(ledger, "report", "--weeks", "2", "--now", "2027-03-14T20:00:00+09:00").stdout)
    assert rep["weeks_covered"] == 2
    assert rep["weeks"][0]["week_id"] == "2027-W09"
    assert rep["weeks"][0]["total_minutes"] == 225.0
    assert rep["weeks"][0]["status"] == "OVER_SOFT"
    assert rep["weeks"][1]["week_id"] == "2027-W10"
    assert rep["weeks"][1]["total_minutes"] == 240.0
    assert rep["weeks"][1]["clamped_sessions"] == 1
    assert rep["summary"]["weeks_within_hard_limit"] == 2
    assert rep["summary"]["total_clamped_sessions"] == 1

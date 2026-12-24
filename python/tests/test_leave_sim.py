"""育休モード2週間模擬運用の自動確認 (DEV-103) のテスト。

v1 で見つかった GAP 11件は v2 で修正済み。模擬の全項目が PASS であることと、
修正した箇所の境界を確認する。
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts" / "leave_mode"))
import simulate_two_weeks as sim  # noqa: E402

REAL_LEDGER_DIR = REPO_ROOT / ".leave_mode"


def _snapshot() -> list[tuple[str, int, int]]:
    if not REAL_LEDGER_DIR.exists():
        return []
    return [(p.name, p.stat().st_size, p.stat().st_mtime_ns) for p in sorted(REAL_LEDGER_DIR.iterdir())]


@pytest.fixture(scope="module")
def outcome() -> dict[str, Any]:
    before = _snapshot()
    result = sim.run_all()
    result["real_ledger_untouched"] = before == _snapshot()
    return result


def test_all_scenarios_complete(outcome: dict[str, Any]) -> None:
    assert [r for r in outcome["checks"] if r["status"] == "ERROR"] == []
    assert len(outcome["checks"]) == 35


def test_no_gap_from_spec(outcome: dict[str, Any]) -> None:
    assert {r["id"]: r["actual"] for r in outcome["checks"] if r["status"] == "GAP"} == {}


def test_real_ledger_is_not_touched(outcome: dict[str, Any]) -> None:
    assert outcome["real_ledger_untouched"]


def test_cruise_sweep_stays_within_budget(outcome: dict[str, Any]) -> None:
    rows = {(r["planned_minutes"], r["overrun_minutes"]): r for r in outcome["cruise_sweep"]}
    assert len(rows) == 6
    assert (rows[(30, 0)]["sessions_without_warning"], rows[(30, 0)]["sessions_without_block"]) == (5, 10)
    assert (rows[(30, 10)]["sessions_without_warning"], rows[(30, 10)]["sessions_without_block"]) == (4, 7)
    assert all(r["week_minutes_at_block"] <= sim.HARD_MINUTES for r in rows.values())


# --- v2 で直した箇所の境界 (同一プロセスで CLI の main を呼ぶ) ---

MON = "2027-01-04T08:00:00+09:00"


@pytest.fixture
def ledger(tmp_path: Path) -> Path:
    path = tmp_path / "ledger.jsonl"
    sim._quiet_main(path, "init", "--mode", "leave", "--now", MON)
    return path


def _log(ledger: Path, minutes: float, at: str) -> None:
    rc, _ = sim._quiet_main(ledger, "log", "--task-id", "W", "--minutes", str(minutes), "--at", at, "--allow-post-facto")
    assert rc == 0


@pytest.mark.parametrize(("used", "estimate", "rc"), [
    (210, None, 0),    # 210 + 90 = 300: 予定時間なしでも超えない
    (210.5, None, 1),  # 超えうるので予定時間を求める
    (210.5, "30", 0),  # 予定時間があれば開始できる
    (299, "1", 0),
])
def test_start_without_estimate_cannot_exceed_hard_limit(
    ledger: Path, used: float, estimate: str | None, rc: int
) -> None:
    _log(ledger, used, "2027-01-08T20:00:00+09:00")
    args = ["session", "start", "--task-id", "W", "--now", "2027-01-09T21:00:00+09:00"]
    got, out = sim._quiet_main(ledger, *args, *(["--estimated-minutes", estimate] if estimate else []))
    assert got == rc
    if rc:
        assert out["block_reasons"][0].startswith("ESTIMATE_REQUIRED")


def test_report_counts_only_minutes_above_300_as_over_hard(ledger: Path) -> None:
    _log(ledger, 300, "2027-01-08T20:00:00+09:00")
    now = "2027-01-10T22:00:00+09:00"
    assert sim._quiet_main(ledger, "report", "--now", now)[1]["weeks"][1]["status"] == "OVER_SOFT"
    # 300分ちょうどでも新しい開始は拒否したまま
    assert sim._quiet_main(ledger, "check", "--task-id", "W", "--estimated-minutes", "1", "--now", now)[0] == 1
    _log(ledger, 0.5, "2027-01-10T12:00:00+09:00")
    assert sim._quiet_main(ledger, "report", "--now", now)[1]["weeks"][1]["status"] == "OVER_HARD"


def test_two_overrides_with_same_reason_count_twice(ledger: Path) -> None:
    _log(ledger, 300, "2027-01-08T20:00:00+09:00")
    for clock in ("10:00", "12:00"):
        rc, _ = sim._quiet_main(ledger, "session", "start", "--task-id", "INC", "--force-reason", "復旧",
                                "--now", f"2027-01-09T{clock}:00+09:00")
        assert rc == 0
        sim._quiet_main(ledger, "session", "stop", "--now", f"2027-01-09T{clock[:2]}:10:00+09:00")
    rep = sim._quiet_main(ledger, "report", "--now", "2027-01-10T22:00:00+09:00")[1]
    assert [rep["summary"]["total_overrides"], rep["weeks"][1]["overrides"]] == [2, 2]


@pytest.mark.parametrize("line", [
    b'{"type":"session_started","session_id":"x","task_id":"W","started_at":"bad"}',
    b'{"type":"time_logged","logged_at":"2027-01-05T10:00:00+09:00","duration_minutes":"abc"}',
    b'{"type":"time_logged","logged_at":"2027-01-05T10:00:00+09:00","duration_minutes":Infinity}',
    b'{"type":"mode_changed","mode":"unknown"}',
    b'[1]',
])
def test_malformed_event_is_skipped_and_reported(
    ledger: Path, line: bytes, capsys: pytest.CaptureFixture[str]
) -> None:
    _log(ledger, 30, "2027-01-05T21:00:00+09:00")
    with ledger.open("ab") as fh:
        fh.write(line + b"\r\n")
    rc, out = sim._quiet_main(ledger, "status", "--now", "2027-01-06T08:00:00+09:00")
    assert (rc, out["corrupted_ledger_lines"], out["usage"]["total_minutes"], out["active_session"]) == (0, 1, 30.0, None)
    # 飛ばしたことが --json なしの表示でも分かる
    assert sim.lm.main(["--ledger", str(ledger), "status", "--now", "2027-01-06T08:00:00+09:00"]) == 0
    assert "CORRUPTED_LEDGER_LINES: 1" in capsys.readouterr().out

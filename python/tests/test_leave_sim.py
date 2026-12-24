"""育休モード2週間模擬運用の自動確認 (DEV-103) のテスト。

GAP は leave_mode.py (DEV-101) の現状の挙動と仕様との差。合格ではない。
エンジンを直したら KNOWN_GAPS から外す。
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

KNOWN_GAPS = {
    "S2-3": 0,                  # ちょうど300分の週が OVER_HARD になる
    "S2-4": 389.0,              # 予定時間なしの開始は残り時間を超えて計上される
    "S5-3": 2,                  # 週をまたぐ打ち切りを両週で数える
    "S7-6": 2,                  # 緊急解除1回が全体集計で2回になる
    "S7-7": 0,                  # 緊急解除が週別集計に出ない
    "S8-2": [1, None, None],    # 必須キー欠落で CLI が異常終了する
    "S8-3": [2, None, None],    # 不正な UTF-8 で CLI が異常終了する
    "S9-1": [1, True],          # --json なしの session start が記録後に例外終了する
    "S9-2": [1, True],          # --json なしの拒否表示が例外になる
    "S9-4": [1, True],          # --json なしの wip add が記録後に例外終了する
    "S8-4": 30.0,               # 途中で切れた行に次の記録がつながり失われる
}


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


def test_only_known_gaps_differ_from_spec(outcome: dict[str, Any]) -> None:
    gaps = {r["id"]: r["actual"] for r in outcome["checks"] if r["status"] == "GAP"}
    assert gaps == KNOWN_GAPS


def test_real_ledger_is_not_touched(outcome: dict[str, Any]) -> None:
    assert outcome["real_ledger_untouched"]


def test_cruise_sweep_stays_within_budget(outcome: dict[str, Any]) -> None:
    rows = {(r["planned_minutes"], r["overrun_minutes"]): r for r in outcome["cruise_sweep"]}
    assert len(rows) == 6
    assert (rows[(30, 0)]["sessions_without_warning"], rows[(30, 0)]["sessions_without_block"]) == (5, 10)
    assert (rows[(30, 10)]["sessions_without_warning"], rows[(30, 10)]["sessions_without_block"]) == (4, 7)
    assert all(r["week_minutes_at_block"] <= sim.HARD_MINUTES for r in rows.values())

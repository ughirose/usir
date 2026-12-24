#!/usr/bin/env python3
"""育休モード2週間模擬運用の自動確認 (DEV-103).

leave_mode.py の CLI を時刻注入 (--now) と一時台帳 (--ledger) で呼び、仕様との一致を調べる。
実台帳 (.leave_mode/ledger.jsonl) は読まず、書かない。

判定:
- PASS : 仕様どおり
- GAP  : CLI は動いたが仕様と差がある (合格に数えない)
- ERROR: シナリオ自体を最後まで実行できなかった

終了コード: 0 = 全件 PASS / 1 = GAP または ERROR あり
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable

HERE = Path(__file__).resolve().parent
CLI_PATH = HERE / "leave_mode.py"
CONFIG_PATH = HERE / "config.json"

sys.path.insert(0, str(HERE))
import leave_mode as lm  # noqa: E402

HARD_MINUTES = 300.0


class Ledger:
    """一時台帳1つに対する CLI 呼び出し。"""

    def __init__(self, path: Path) -> None:
        self.path = path

    def cli(self, *args: str, as_json: bool = True) -> tuple[int, dict[str, Any], str]:
        proc = subprocess.run(
            # -S: エンジンは標準ライブラリのみ。site の読み込み (環境により約3秒) を省く
            [sys.executable, "-S", str(CLI_PATH), "--config", str(CONFIG_PATH),
             "--ledger", str(self.path), *(["--json"] if as_json else []), *args],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
        )
        try:
            out = json.loads(proc.stdout)
        except json.JSONDecodeError:
            out = {}
        return proc.returncode, out, proc.stderr

    def must(self, *args: str) -> dict[str, Any]:
        """前提となる操作。失敗したらシナリオを ERROR にする。"""
        rc, out, err = self.cli(*args)
        if rc != 0:
            raise RuntimeError(f"rc={rc} args={args} out={out} err={err[-200:]}")
        return out

    def init(self, now: str) -> None:
        self.must("init", "--mode", "leave", "--now", now)

    def start(self, task: str, at: str, est: float | None = None, *extra: str) -> tuple[int, dict[str, Any]]:
        args = ["session", "start", "--task-id", task, "--now", at, *extra]
        if est is not None:
            args += ["--estimated-minutes", str(est)]
        rc, out, _ = self.cli(*args)
        return rc, out

    def work(self, task: str, at: str, minutes: float) -> None:
        rc, out = self.start(task, at, minutes)
        if rc != 0:
            raise RuntimeError(f"start rejected: {task} {at} {out.get('block_reasons')}")
        self.must("session", "stop", "--now", plus(at, minutes))

    def move(self, task: str, status: str, at: str) -> int:
        return self.cli("wip", "move", "--task-id", task, "--status", status, "--now", at)[0]

    def log(self, task: str, minutes: float, at: str) -> None:
        self.must("log", "--task-id", task, "--minutes", str(minutes), "--at", at, "--allow-post-facto")

    def report(self, now: str) -> dict[str, Any]:
        return self.must("report", "--weeks", "2", "--now", now)


def plus(at: str, minutes: float) -> str:
    return (datetime.fromisoformat(at) + timedelta(minutes=minutes)).isoformat()


def t(day: str, clock: str) -> str:
    return f"{day}T{clock}:00+09:00"


class Checks:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    def eq(self, cid: str, what: str, expected: Any, actual: Any) -> None:
        self.add(cid, what, expected, actual, expected == actual)

    def add(self, cid: str, what: str, expected: Any, actual: Any, ok: bool) -> None:
        self.rows.append({"id": cid, "check": what, "expected": expected, "actual": actual,
                          "status": "PASS" if ok else "GAP"})


# --- シナリオ -----------------------------------------------------------------

S1_SESSIONS = [
    # 2027-W01 (01-04 〜 01-10)
    ("WRITE", "2027-01-04", "21:00", 30), ("WRITE", "2027-01-05", "06:10", 15),
    ("WRITE", "2027-01-06", "21:30", 45), ("WRITE", "2027-01-07", "13:00", 20),
    ("RELAY-REVIEW", "2027-01-08", "22:00", 30), ("RELAY-REVIEW", "2027-01-09", "14:00", 15),
    ("WRITE", "2027-01-10", "20:30", 45),
    # 2027-W02 (01-11 〜 01-17)
    ("WRITE", "2027-01-11", "21:00", 25), ("WRITE", "2027-01-12", "05:50", 30),
    ("WRITE", "2027-01-13", "13:10", 15), ("WRITE", "2027-01-14", "21:15", 40),
    ("RELAY-REVIEW", "2027-01-15", "22:00", 30), ("RELAY-REVIEW", "2027-01-16", "14:00", 15),
    ("WRITE", "2027-01-17", "20:30", 45),
]


def s1_standard(ld: Ledger, c: Checks) -> None:
    ld.init(t("2027-01-04", "08:00"))
    current = None
    for task, day, clock, minutes in S1_SESSIONS:
        at = t(day, clock)
        if current and current != task and ld.move(current, "waiting", at) != 0:
            raise RuntimeError(f"cannot park {current}")
        ld.work(task, at, minutes)
        current = task
    rep = ld.report(t("2027-01-17", "22:00"))
    c.eq("S1-1", "週別合計が注入した時間と一致", [200.0, 200.0], [w["total_minutes"] for w in rep["weeks"]])
    c.eq("S1-2", "両週ともハード上限内", 2, rep["summary"]["weeks_within_hard_limit"])
    c.eq("S1-3", "緊急解除と打ち切りが0件", [0, 0],
         [rep["summary"]["total_overrides"], rep["summary"]["total_clamped_sessions"]])


def s2_overdemand(ld: Ledger, c: Checks) -> None:
    ld.init(t("2027-01-04", "08:00"))
    rejected = [0, 0]
    for i in range(14):
        at = plus(t("2027-01-04", "21:00"), i * 1440)
        rc, _ = ld.start("WRITE", at, 60)
        if rc == 0:
            ld.must("session", "stop", "--now", plus(at, 60))
        else:
            rejected[i // 7] += 1
    rep = ld.report(t("2027-01-17", "23:00"))
    totals = [w["total_minutes"] for w in rep["weeks"]]
    c.eq("S2-1", "毎日60分希望でも週300分で止まる", [300.0, 300.0], totals)
    c.eq("S2-2", "超過分の開始を週2回ずつ拒否", [2, 2], rejected)
    c.eq("S2-3", "ちょうど300分の週を上限内と数える", 2, rep["summary"]["weeks_within_hard_limit"])


def s2b_no_estimate(ld: Ledger, c: Checks) -> None:
    ld.init(t("2027-01-04", "08:00"))
    ld.log("WRITE", 299, t("2027-01-08", "20:00"))
    at = t("2027-01-09", "21:00")
    rc, _ = ld.start("WRITE", at)
    if rc == 0:
        ld.must("session", "stop", "--now", plus(at, 90))
    total = ld.report(t("2027-01-10", "22:00"))["weeks"][1]["total_minutes"]
    c.add("S2-4", "予定時間なしの開始でも週300分を超えない", "<=300", total, total <= HARD_MINUTES)


def s3_interrupted(ld: Ledger, c: Checks) -> None:
    ld.init(t("2027-01-04", "08:00"))
    for day in ("2027-01-05", "2027-01-08", "2027-01-13"):
        at = t(day, "21:00")
        if ld.start("WRITE", at, 30)[0] != 0:
            raise RuntimeError(f"start rejected {day}")
        ld.must("session", "stop", "--now", plus(at, 600))
    rep = ld.report(t("2027-01-17", "22:00"))
    c.eq("S3-1", "stop 忘れを1回90分で打ち切る", [180.0, 90.0], [w["total_minutes"] for w in rep["weeks"]])
    c.eq("S3-2", "打ち切り回数を記録", 3, rep["summary"]["total_clamped_sessions"])


def s4_absence(ld: Ledger, c: Checks) -> None:
    ld.init(t("2027-01-04", "08:00"))
    ld.work("WRITE", t("2027-01-04", "21:00"), 30)
    if ld.start("WRITE", t("2027-01-06", "21:00"), 30)[0] != 0:
        raise RuntimeError("start rejected")
    back = t("2027-01-14", "21:00")
    _, st, _ = ld.cli("status", "--now", back)
    stale = any("STALE_ACTIVE_SESSION" in r for r in st.get("warn_reasons", []))
    c.eq("S4-1", "8日後の復帰時に放置セッションを警告", True, stale)
    c.eq("S4-2", "放置セッションを閉じるまで開始を拒否", 1, ld.start("WRITE", back, 30)[0])
    ld.must("session", "stop", "--now", back)
    ld.work("WRITE", plus(back, 5), 30)
    rep = ld.report(t("2027-01-17", "22:00"))
    c.eq("S4-3", "放置分は開始した週に90分だけ計上し、再開できる", [120.0, 30.0],
         [w["total_minutes"] for w in rep["weeks"]])


def s5_year_boundary(ld: Ledger, c: Checks) -> None:
    ld.init(t("2026-12-28", "08:00"))
    ld.work("WRITE", t("2026-12-30", "21:00"), 30)
    ld.work("WRITE", t("2027-01-03", "23:40"), 30)
    ld.work("WRITE", t("2027-01-05", "21:00"), 30)
    rep = ld.report(t("2027-01-10", "22:00"))
    c.eq("S5-1", "年越しの週番号", ["2026-W53", "2027-W01"], [w["week_id"] for w in rep["weeks"]])
    c.eq("S5-2", "日曜深夜の30分を20分と10分に按分", [50.0, 40.0], [w["total_minutes"] for w in rep["weeks"]])


def s5b_clamp_boundary(ld: Ledger, c: Checks) -> None:
    ld.init(t("2026-12-28", "08:00"))
    at = t("2027-01-03", "23:30")
    if ld.start("WRITE", at, 30)[0] != 0:
        raise RuntimeError("start rejected")
    ld.must("session", "stop", "--now", plus(at, 480))
    rep = ld.report(t("2027-01-10", "22:00"))
    c.eq("S5-3", "週をまたぐ打ち切り1件が週別の合計でも1件", 1, sum(w["clamped_sessions"] for w in rep["weeks"]))


def s6_wip(ld: Ledger, c: Checks) -> None:
    ld.init(t("2027-01-04", "08:00"))
    for i, task in enumerate(("PR-A", "PR-B")):
        at = plus(t("2027-01-04", "21:00"), i * 1440)
        ld.work(task, at, 15)
        if ld.move(task, "waiting", plus(at, 16)) != 0:
            raise RuntimeError("cannot park")
    ld.work("WRITE", t("2027-01-06", "21:00"), 15)
    at = t("2027-01-07", "21:00")
    c.eq("S6-1", "レビュー待ち2件＋作業中1件で割り込みを拒否", 1, ld.start("URGENT", at, 15)[0])
    c.eq("S6-2", "3件目の待ちへの退避を拒否", 1, ld.move("WRITE", "waiting", at))
    c.eq("S6-3", "作業中がある間は待ちからの復帰を拒否", 1, ld.move("PR-A", "active", at))
    done = ld.move("WRITE", "done", plus(at, 1))
    c.eq("S6-4", "完了にすると割り込みを開始できる", [0, 0], [done, ld.start("URGENT", plus(at, 2), 15)[0]])


def s7_override(ld: Ledger, c: Checks) -> None:
    ld.init(t("2027-01-04", "08:00"))
    for i in range(5):
        ld.log("WRITE", 60, plus(t("2027-01-04", "22:00"), i * 1440))
    if ld.move("WRITE", "done", t("2027-01-09", "08:00")) not in (0, 1):
        raise RuntimeError("move failed")
    at = t("2027-01-09", "21:00")
    c.eq("S7-1", "300分到達後の開始を拒否", 1, ld.start("INC-1", at, 30)[0])
    c.eq("S7-2", "空の解除理由を拒否", 2, ld.start("INC-1", at, 30, "--force-reason", " ")[0])
    c.eq("S7-3", "理由つきの緊急解除で開始できる", 0, ld.start("INC-1", at, 30, "--force-reason", "復旧")[0])
    ld.must("session", "stop", "--now", plus(at, 30))
    ld.log("INC-1", 20, t("2027-01-10", "12:00"))
    events = [json.loads(x) for x in ld.path.read_text(encoding="utf-8").splitlines()]
    reasons = {e.get("override_reason") for e in events if e.get("override_used")}
    c.eq("S7-4", "解除理由が台帳に残る", ["復旧"], sorted(reasons))
    rep = ld.report(t("2027-01-10", "22:00"))
    c.eq("S7-5", "上限超過後の事後記録も合計に入る", 350.0, rep["weeks"][1]["total_minutes"])
    c.eq("S7-6", "緊急解除1回を全体集計で1回と数える", 1, rep["summary"]["total_overrides"])
    c.eq("S7-7", "緊急解除1回を週別集計で1回と数える", 1, rep["weeks"][1]["overrides"])


def _corruption(cid: str, what: str, payload: bytes) -> Callable[[Ledger, Checks], None]:
    def run(ld: Ledger, c: Checks) -> None:
        ld.init(t("2027-01-04", "08:00"))
        ld.log("WRITE", 30, t("2027-01-05", "21:00"))
        with ld.path.open("ab") as fh:
            fh.write(payload)
        rc, out, _ = ld.cli("status", "--now", t("2027-01-06", "08:00"))
        actual = [rc, out.get("corrupted_ledger_lines"), out.get("usage", {}).get("total_minutes")]
        c.eq(cid, f"{what}: 停止せず [終了コード, 破損件数, 合計分] を返す", [0, 1, 30.0], actual)
    return run


def s8_truncated(ld: Ledger, c: Checks) -> None:
    ld.init(t("2027-01-04", "08:00"))
    ld.log("WRITE", 30, t("2027-01-05", "21:00"))
    with ld.path.open("ab") as fh:
        fh.write(b'{"type":"time_log')  # 書き込み中の電源断を想定 (改行なし)
    ld.log("WRITE", 20, t("2027-01-06", "21:00"))
    total = ld.report(t("2027-01-10", "22:00"))["weeks"][1]["total_minutes"]
    c.eq("S8-4", "途中で切れた行の後の記録が失われない", 50.0, total)


def s9_human_output(ld: Ledger, c: Checks) -> None:
    """--json なし (人が手で打つ形)。[終了コード, 例外終了したか] を見る。"""
    def human(*args: str) -> list[Any]:
        rc, _, err = ld.cli(*args, as_json=False)
        return [rc, "Traceback" in err]

    ld.init(t("2027-01-04", "08:00"))
    at = t("2027-01-04", "21:00")
    c.eq("S9-1", "--json なしの session start が正常終了", [0, False],
         human("session", "start", "--task-id", "WRITE", "--estimated-minutes", "30", "--now", at))
    c.eq("S9-2", "--json なしの wip move の拒否が理由を表示", [1, False],
         human("wip", "move", "--task-id", "WRITE", "--status", "waiting", "--now", at))
    c.eq("S9-3", "--json なしの session stop が正常終了", [0, False], human("session", "stop", "--now", plus(at, 30)))
    c.eq("S9-4", "--json なしの wip add が正常終了", [0, False],
         human("wip", "add", "--task-id", "PR-A", "--title", "A", "--status", "waiting", "--now", plus(at, 31)))
    c.eq("S9-5", "--json なしの status と report が正常終了", [[0, False], [0, False]],
         [human("status", "--now", plus(at, 32)), human("report", "--weeks", "2", "--now", plus(at, 32))])


SCENARIOS: list[tuple[str, Callable[[Ledger, Checks], None]]] = [
    ("S1 標準の2週間", s1_standard),
    ("S2 需要過多", s2_overdemand),
    ("S2 予定時間なし", s2b_no_estimate),
    ("S3 中断が多い", s3_interrupted),
    ("S4 途中から不在", s4_absence),
    ("S5 年越し", s5_year_boundary),
    ("S5 週またぎの打ち切り", s5b_clamp_boundary),
    ("S6 WIP の詰まり", s6_wip),
    ("S7 緊急解除と事後記録", s7_override),
    ("S8 不正な JSON", _corruption("S8-1", "不正な JSON", b"{broken\n")),
    ("S8 必須キー欠落", _corruption("S8-2", "必須キー欠落", b'{"type":"session_stopped"}\n')),
    ("S8 不正な UTF-8", _corruption("S8-3", "不正な UTF-8", b"\xff\xfe\x00bad\n")),
    ("S8 途中で切れた行", s8_truncated),
    ("S9 人が手で打つ形", s9_human_output),
]


# --- 巡航値の総当たり -----------------------------------------------------------

def _quiet_main(ledger: Path, *args: str) -> tuple[int, dict[str, Any]]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = lm.main(["--config", str(CONFIG_PATH), "--ledger", str(ledger), "--json", *args])
    return rc, json.loads(buf.getvalue())


def cruise_sweep(tmp: Path) -> list[dict[str, Any]]:
    """1回の長さと延長時間ごとに、1週間に警告なし/拒否なしで入る回数を求める。"""
    rows = []
    for planned in (15, 30, 45):
        for overrun in (0, 10):
            ledger = tmp / f"sweep-{planned}-{overrun}.jsonl"
            _quiet_main(ledger, "init", "--mode", "leave", "--now", t("2027-01-04", "00:00"))
            no_warn = no_block = 0
            total = 0.0
            for i in range(40):
                at = plus(t("2027-01-04", "05:00"), i * 240)
                rc, out = _quiet_main(ledger, "session", "start", "--task-id", "W", "--now", at,
                                      "--estimated-minutes", str(planned))
                if rc != 0:
                    break
                no_block += 1
                if out["decision"] == "allow":
                    no_warn += 1
                _, stop = _quiet_main(ledger, "session", "stop", "--now", plus(at, planned + overrun))
                total = stop["week_total_minutes"]
            rows.append({"planned_minutes": planned, "overrun_minutes": overrun,
                         "sessions_without_warning": no_warn, "sessions_without_block": no_block,
                         "week_minutes_at_block": total})
    return rows


def _run_scenario(name: str, fn: Callable[[Ledger, Checks], None], path: Path) -> list[dict[str, Any]]:
    checks = Checks()
    try:
        fn(Ledger(path), checks)
    except Exception as exc:  # シナリオ1件の失敗で残りを止めない
        checks.rows.append({"id": name, "check": "シナリオの実行", "expected": "完走",
                            "actual": f"{type(exc).__name__}: {exc}"[:300], "status": "ERROR"})
    return checks.rows


def run_all() -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="leave-sim-") as d:
        tmp = Path(d)
        # 台帳はシナリオごとに別なので並列に実行できる。結果の順序は SCENARIOS の順に保つ
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = [pool.submit(_run_scenario, name, fn, tmp / f"s{i}.jsonl")
                       for i, (name, fn) in enumerate(SCENARIOS)]
            rows = [r for f in futures for r in f.result()]
        sweep = cruise_sweep(tmp)
    counts = {s: sum(r["status"] == s for r in rows) for s in ("PASS", "GAP", "ERROR")}
    return {"counts": counts, "checks": rows, "cruise_sweep": sweep}

def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="育休モード2週間模擬運用の自動確認 (DEV-103)")
    p.add_argument("--json", action="store_true", help="JSON で出力")
    args = p.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    result = run_all()
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        for r in result["checks"]:
            line = f"{r['status']:5} {r['id']} {r['check']}"
            print(line if r["status"] == "PASS" else f"{line} | 期待 {r['expected']} 実測 {r['actual']}")
        for s in result["cruise_sweep"]:
            print(f"SWEEP {s['planned_minutes']}分+延長{s['overrun_minutes']}分: 警告なし{s['sessions_without_warning']}回"
                  f" 拒否なし{s['sessions_without_block']}回 停止時{s['week_minutes_at_block']}分")
        print(" ".join(f"{k}={v}" for k, v in result["counts"].items()))
    return 0 if result["counts"]["GAP"] == result["counts"]["ERROR"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

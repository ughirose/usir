"""Tests for scripts/viewer/dryrun_adopt.py."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "viewer"))
import dryrun_adopt as da  # noqa: E402

FORBIDDEN_JUDGMENT_TOKENS = (
    "矛盾",
    "エラー",
    "違反",
    "警告",
    "破綻",
    "修正案",
    "書き直し",
    "不整合",
    "漏れ",
    "孤児",
    "孤立",
    "問題",
    "欠落",
    "不足",
    "異常",
    "不備",
    "欠陥",
    "要確認",
    "要修正",
    "⚠",
    "🚨",
    "❗",
)


def _assert_no_judgment_vocab(text: str) -> None:
    for tok in FORBIDDEN_JUDGMENT_TOKENS:
        assert tok not in text, f"Forbidden token found: {tok}"
    lowered = text.lower()
    assert "warning" not in lowered
    assert "error" not in lowered


def test_record_append_only_list_open_and_close_idempotent(tmp_path):
    rec_path = tmp_path / "records" / "adopt.jsonl"

    # Empty / missing record file returns 0 open tickets
    empty_res = da.list_open_tickets(rec_path)
    assert empty_res["summary"]["decisionCount"] == 0
    assert empty_res["openTickets"] == []

    ev1 = da.record_decision(
        rec_path,
        trial_id="20261202T105501Z-111111",
        decision="adopted",
        reason="山中迷走の緊張を高めるため第20場面で破損させる",
        ledger_ticket="item-watch の stateIntervals を場面20で区切る",
    )
    line1_snapshot = rec_path.read_text(encoding="utf-8").splitlines()[0]

    ev2 = da.record_decision(
        rec_path,
        trial_id="20261202T105502Z-222222",
        decision="rejected",
        reason="終幕の議論が弱くなるため現行案を維持する",
    )
    lines_after_two = rec_path.read_text(encoding="utf-8").splitlines()
    assert len(lines_after_two) == 2
    assert lines_after_two[0] == line1_snapshot
    assert ev1["event"] == "decision"
    assert ev2["ledgerTicket"] == ""

    open_res = da.list_open_tickets(rec_path)
    assert open_res["summary"] == {
        "decisionCount": 2,
        "adoptedCount": 1,
        "rejectedCount": 1,
        "closeEventCount": 0,
        "openTicketCount": 1,
    }
    assert len(open_res["openTickets"]) == 1
    assert open_res["openTickets"][0]["trialId"] == "20261202T105501Z-111111"
    assert open_res["openTickets"][0]["ledgerTicket"] == "item-watch の stateIntervals を場面20で区切る"

    open_txt = da.format_open_list_text(open_res, record_path=rec_path)
    _assert_no_judgment_vocab(open_txt)
    _assert_no_judgment_vocab(json.dumps(open_res, ensure_ascii=False))

    # Closing appends a `close` event without touching prior lines
    close_res = da.close_ticket(
        rec_path,
        trial_id="20261202T105501Z-111111",
        close_note="台帳の stateIntervals 更新済み",
    )
    assert close_res["status"] == "closed"
    lines_after_close = rec_path.read_text(encoding="utf-8").splitlines()
    assert len(lines_after_close) == 3
    assert lines_after_close[:2] == lines_after_two
    close_obj = json.loads(lines_after_close[2])
    assert close_obj["event"] == "close"
    assert close_obj["trialId"] == "20261202T105501Z-111111"
    assert close_obj["closeNote"] == "台帳の stateIntervals 更新済み"

    # Re-closing is idempotent and does not append a duplicate line
    reclose_res = da.close_ticket(rec_path, trial_id="20261202T105501Z-111111")
    assert reclose_res["status"] == "already_closed"
    assert reclose_res["event"] is None
    assert rec_path.read_text(encoding="utf-8").splitlines() == lines_after_close

    after_close_list = da.list_open_tickets(rec_path)
    assert after_close_list["summary"]["openTicketCount"] == 0
    assert after_close_list["summary"]["closeEventCount"] == 1
    assert after_close_list["openTickets"] == []
    _assert_no_judgment_vocab(da.format_open_list_text(after_close_list))


def test_re_recording_same_trial_id_reopens_and_uses_latest(tmp_path):
    rec_path = tmp_path / "adopt.jsonl"
    da.record_decision(
        rec_path,
        trial_id="t-1",
        decision="adopted",
        reason="初回記録",
        ledger_ticket="初回タスク",
    )
    da.close_ticket(rec_path, trial_id="t-1")
    assert da.list_open_tickets(rec_path)["summary"]["openTicketCount"] == 0

    da.record_decision(
        rec_path,
        trial_id="t-1",
        decision="adopted",
        reason="追加調整のため再起票",
        ledger_ticket="再調整タスク",
    )
    res = da.list_open_tickets(rec_path)
    assert res["summary"]["openTicketCount"] == 1
    assert res["openTickets"][0]["ledgerTicket"] == "再調整タスク"
    assert res["openTickets"][0]["reason"] == "追加調整のため再起票"


def test_cli_subprocess_e2e_and_validation_errors(tmp_path):
    script = ROOT / "scripts" / "viewer" / "dryrun_adopt.py"
    rec_path = tmp_path / "adopt_cli.jsonl"

    # Record adopted with ticket
    p1 = subprocess.run(
        [
            sys.executable,
            str(script),
            "--record",
            str(rec_path),
            "--trial-id",
            "trial-001",
            "--decision",
            "adopted",
            "--reason",
            "第20場面で時計破損の筋を通す",
            "--ledger-ticket",
            "item-watch に破損区間を追加",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert p1.returncode == 0, p1.stderr
    _assert_no_judgment_vocab(p1.stdout)

    # Record rejected without ticket
    p2 = subprocess.run(
        [
            sys.executable,
            str(script),
            "--record",
            str(rec_path),
            "--trial-id",
            "trial-002",
            "--decision",
            "rejected",
            "--reason",
            "終盤のテーマが薄れるため見送り",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert p2.returncode == 0, p2.stderr
    _assert_no_judgment_vocab(p2.stdout)

    # --list-open JSON & text
    p_list_json = subprocess.run(
        [sys.executable, str(script), "--record", str(rec_path), "--list-open", "--format", "json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert p_list_json.returncode == 0, p_list_json.stderr
    _assert_no_judgment_vocab(p_list_json.stdout)
    payload = json.loads(p_list_json.stdout)
    assert payload["summary"]["openTicketCount"] == 1
    assert payload["openTickets"][0]["trialId"] == "trial-001"

    out_md = tmp_path / "open_list.md"
    p_list_txt = subprocess.run(
        [sys.executable, str(script), "--record", str(rec_path), "--list-open", "-o", str(out_md)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert p_list_txt.returncode == 0, p_list_txt.stderr
    md_body = out_md.read_text(encoding="utf-8")
    assert "trial-001" in md_body
    assert "trial-002" not in md_body
    _assert_no_judgment_vocab(md_body)

    # Validation error cases (exit code 2, file untouched)
    before_bytes = rec_path.read_bytes()
    bad_invocations = [
        ["--record", str(rec_path)],  # no mode
        ["--record", str(rec_path), "--list-open", "--close", "trial-001"],  # mixed modes
        ["--record", str(rec_path), "--trial-id", "trial-003", "--decision", "adopted", "--reason", "   "],  # blank reason
        ["--record", str(rec_path), "--close", "unknown-trial"],  # missing trial
        ["--record", str(rec_path), "--close", "trial-002"],  # rejected without ticket
        ["--record", str(rec_path), "--list-open", "--close-note", "orphan note"],
    ]
    for argv in bad_invocations:
        res = subprocess.run(
            [sys.executable, str(script), *argv],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        assert res.returncode == 2, f"Expected exit 2 for {argv}, got {res.returncode}"
    assert rec_path.read_bytes() == before_bytes

    # Close trial-001 via CLI and confirm original lines preserved
    p_close = subprocess.run(
        [sys.executable, str(script), "--record", str(rec_path), "--close", "trial-001", "--close-note", "反映完了"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert p_close.returncode == 0, p_close.stderr
    _assert_no_judgment_vocab(p_close.stdout)
    lines = rec_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 3
    assert json.loads(lines[2])["event"] == "close"

    p_list_after = subprocess.run(
        [sys.executable, str(script), "--record", str(rec_path), "--list-open", "--format", "json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert p_list_after.returncode == 0
    assert json.loads(p_list_after.stdout)["summary"]["openTicketCount"] == 0

    # Malformed JSON line fails cleanly
    bad_file = tmp_path / "broken.jsonl"
    bad_file.write_text("{not-json\n", encoding="utf-8")
    p_broken = subprocess.run(
        [sys.executable, str(script), "--record", str(bad_file), "--list-open"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert p_broken.returncode == 2

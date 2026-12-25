"""Speed, all-or-nothing saves and repair of the state transition ledger (DEV-140)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
VIEWER_DIR = ROOT / "scripts" / "viewer"
if str(VIEWER_DIR) not in sys.path:
    sys.path.insert(0, str(VIEWER_DIR))

import state_ledger as sl  # noqa: E402
import viewer_cli  # noqa: E402

WORK = "001801_001786"
NOTE = {"work": "w", "kind": "writing_log", "action": "note", "target_type": "work", "target_id": "w", "reason": "r"}


@pytest.fixture()
def p(tmp_path: Path) -> Path:
    return tmp_path / "state_ledger.jsonl"


def _notes(path: Path, n: int) -> list[dict]:
    return [sl.append_entry(path, **NOTE) for _ in range(n)]


def _doc(status: str, n: int = 3) -> dict:
    return {"characters": [{"id": f"c{i}", "name": f"人物{i}", "status": status} for i in range(n)], "entries": []}


def _save(path: Path, n: int = 3, **op) -> list[dict]:
    ops = [{"op": "upsert", "kind": "character", "id": f"c{i}", "fields": {}} for i in range(n)]
    ops[-1].update(op)
    return sl.record_ops_transitions(path, work="w", before_doc=_doc("candidate", n), after_doc=_doc("confirmed", n), ops=ops)


def _count_checks(monkeypatch) -> list:
    calls: list = []
    real = sl._compute_entry_sha
    monkeypatch.setattr(sl, "_compute_entry_sha", lambda e: calls.append(1) or real(e))
    return calls


# ---- speed: work per append does not grow with the ledger

def test_next_append_does_not_recheck_old_records(p, monkeypatch):
    _notes(p, 30)
    calls = _count_checks(monkeypatch)
    _notes(p, 1)
    assert len(calls) <= 2


def test_one_save_checks_the_ledger_once(p, monkeypatch):
    _notes(p, 30)
    calls = _count_checks(monkeypatch)
    assert len(_save(p, 5)) == 5
    assert len(calls) <= 31 + 5


# ---- reuse must not hide any change made behind this process's back

def _same_size_edit(b: bytes) -> bytes:
    return b.replace(b'"reason":"r"', b'"reason":"x"', 1)


def _swap(b: bytes) -> bytes:
    x = b.splitlines(keepends=True)
    return b"".join([x[1], x[0], *x[2:]])


@pytest.mark.parametrize("tamper", [
    _same_size_edit,
    _swap,
    lambda b: b"".join(b.splitlines(keepends=True)[1:]),
    lambda b: b"".join(b.splitlines(keepends=True)[:-1]),
    lambda b: b + b"{broken\n",
    lambda b: b + b"\n",
    lambda b: b + b"\xff\n",
    lambda b: b"",
])
def test_changes_between_appends_are_refused(p, tamper):
    _notes(p, 5)
    good = p.read_bytes()
    bad = tamper(good)
    assert bad != good
    p.write_bytes(bad)
    for _ in range(2):  # a refusal is not forgotten
        with pytest.raises(sl.StateLedgerIntegrityError):
            _notes(p, 1)
    assert p.read_bytes() == bad
    p.write_bytes(good)
    assert _notes(p, 1)[0]["seq"] == 6


def test_head_mismatch_between_appends_is_refused(p):
    _notes(p, 3)
    head = json.loads(sl.head_path(p).read_text(encoding="utf-8"))
    for bad in ({**head, "last_sha256": "0" * 63 + "1"}, {**head, "count": 9}):
        sl.head_path(p).write_text(json.dumps(bad), encoding="utf-8")
        with pytest.raises(sl.StateLedgerIntegrityError):
            _notes(p, 1)


def test_records_of_another_process_are_continued(p):
    code = ("import sys; sys.path.insert(0, sys.argv[1]); import state_ledger as sl\n"
            "sl.append_entry(sys.argv[2], work='w', kind='writing_log', action='note', target_type='work', target_id='w', reason='o')")
    for _ in range(2):
        _notes(p, 2)
        subprocess.run([sys.executable, "-S", "-c", code, str(VIEWER_DIR), str(p)], check=True, timeout=60)
    e = sl.append_entry(p, **NOTE, caused_by=["stl-000003", "stl-000006"])
    assert e["seq"] == 7 and sl.verify_ledger(p)["ok"]


def test_missing_line_end_does_not_break_the_next_record(p):
    _notes(p, 2)
    p.write_bytes(p.read_bytes().rstrip(b"\n"))
    assert sl.verify_ledger(p)["ok"]
    _notes(p, 2)
    v = sl.verify_ledger(p)
    assert v["ok"] and v["count"] == 4


# ---- one save is recorded as a whole or not at all

def test_failed_save_records_nothing(p):
    _notes(p, 2)
    before = p.read_bytes(), sl.head_path(p).read_bytes()
    with pytest.raises(sl.StateLedgerValidationError):
        _save(p, causedBy=["stl-009999"])
    assert (p.read_bytes(), sl.head_path(p).read_bytes()) == before
    assert [e["id"] for e in _save(p)] == ["stl-000003", "stl-000004", "stl-000005"]


def test_failed_save_through_the_viewer_says_that_nothing_was_recorded(tmp_path: Path):
    path = tmp_path / "characters.yaml"
    path.write_text("characters:\n  - {id: c1, name: 甲, status: candidate}\n  - {id: c2, name: 乙, status: candidate}\nentries: []\n",
                    encoding="utf-8")
    srv = viewer_cli.make_server(WORK, path, port=0)
    try:
        ops = [{"op": "upsert", "kind": "character", "id": c, "fields": {"status": "confirmed"}} for c in ("c1", "c2")]
        ops[1]["causedBy"] = ["stl-009999"]
        code, out = viewer_cli.apply_and_save(srv, ops)
        assert code == 200 and "stateEntries" not in out
        assert any("1 件も記録していません" in c for c in out["cautions"])
        assert sl.load_entries(srv.state_ledger_path) == []
    finally:
        srv.server_close()


def test_write_failure_leaves_no_half_line(p, monkeypatch):
    _notes(p, 2)
    before = p.read_bytes()

    def fail(fd):
        raise OSError("disk full")

    monkeypatch.setattr(sl.os, "fsync", fail)
    with pytest.raises(sl.StateLedgerIntegrityError):
        _save(p)
    assert p.read_bytes() == before
    monkeypatch.undo()
    assert len(_save(p)) == 3 and sl.verify_ledger(p)["ok"]


# ---- repair

def _break_last(b: bytes) -> bytes:
    return b[:-30]


@pytest.mark.parametrize("damage,keep,dropped,missing", [
    (_break_last, 4, 1, 0),
    (lambda b: b.replace(b'"seq":3', b'"seq":8', 1), 2, 3, 0),
    (lambda b: b"".join(b.splitlines(keepends=True)[:3]), 3, 0, 2),
    (lambda b: b + b"\xff\xfe\n", 5, 1, 0),
])
def test_repair(p, damage, keep, dropped, missing):
    _notes(p, 5)
    bad, head = damage(p.read_bytes()), sl.head_path(p).read_bytes()
    good_lines = p.read_bytes().splitlines(keepends=True)[:keep]
    p.write_bytes(bad)
    files = set(p.parent.iterdir())

    plan = sl.repair_ledger(p)
    assert (plan["ok"], plan["applied"], plan["keep_records"], plan["dropped_lines"], plan["missing_records"]) == (
        False, False, keep, dropped, missing)
    assert p.read_bytes() == bad and set(p.parent.iterdir()) == files  # showing the plan writes nothing

    done = sl.repair_ledger(p, apply=True, accept_ledger=missing > 0)  # a lost tail needs confirmation since v5
    assert [Path(b).read_bytes() for b in done["backups"]] == [bad, head]
    assert p.read_bytes().splitlines(keepends=True)[:keep] == good_lines
    entries = sl.load_entries(p)
    assert len(entries) == keep + 1 and entries[-1]["id"] == done["note_id"]
    assert f"{dropped} 行" in entries[-1]["cause"]["reason"]
    assert sl.verify_ledger(p)["tail_checked"] and _notes(p, 1)[0]["seq"] == keep + 2


def test_repair_leaves_a_sound_ledger_alone(p):
    _notes(p, 2)
    before = p.read_bytes()
    assert sl.repair_ledger(p, apply=True)["ok"] and p.read_bytes() == before
    assert not list(p.parent.glob("*broken*"))


def test_repair_twice_keeps_both_backups(p, monkeypatch):
    monkeypatch.setattr(sl, "_now", lambda: "2026-12-25T00:00:00Z")
    _notes(p, 3)
    for _ in range(2):
        p.write_bytes(p.read_bytes() + b"{x\n")
        sl.repair_ledger(p, apply=True)
    assert len(list(p.parent.glob("*.broken-*.jsonl"))) == 2 and sl.verify_ledger(p)["ok"]


def test_repair_without_any_valid_record_needs_the_work(p, capsys):
    p.write_bytes(b"{broken\n")
    assert sl.main(["repair", str(p)]) == 1
    assert sl.main(["repair", str(p), "--apply"]) == 2
    assert sl.main(["repair", str(p), "--apply", "--work", "長" * 200]) == 2
    assert p.read_bytes() == b"{broken\n" and not list(p.parent.glob("*broken*"))
    assert sl.main(["repair", str(p), "--apply", "--work", "w"]) == 0
    assert sl.verify_ledger(p)["count"] == 1
    assert sl.main(["repair", str(p)]) == 0
    capsys.readouterr()

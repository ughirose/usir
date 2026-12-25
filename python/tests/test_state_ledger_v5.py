"""Anchor in another place, confirmed repair and account of dropped lines of the state transition ledger (DEV-146)."""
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

NOTE = {"work": "w", "kind": "writing_log", "action": "note", "target_type": "work", "target_id": "w", "reason": "r"}
ENV = "USIR_STATE_LEDGER_ANCHOR_DIR"


@pytest.fixture()
def p(tmp_path: Path, monkeypatch) -> Path:
    monkeypatch.delenv(ENV, raising=False)
    (tmp_path / "work").mkdir()
    return tmp_path / "work" / "state_ledger.jsonl"


@pytest.fixture()
def anchors(tmp_path: Path, p, monkeypatch) -> Path:
    monkeypatch.setenv(ENV, str(tmp_path / "anchors"))
    return tmp_path / "anchors"


def _notes(path: Path, n: int, **kw) -> list[dict]:
    return [sl.append_entry(path, **{**NOTE, **kw}) for _ in range(n)]


def _forge(path: Path, n: int, reason: str = "forged") -> None:
    """Replace ledger and head by a consistent pair, as someone who knows the format could."""
    other = path.parent / "forge" / path.name
    other.parent.mkdir()
    with pytest.MonkeyPatch.context() as m:
        m.delenv(ENV, raising=False)
        _notes(other, n, reason=reason)
    path.write_bytes(other.read_bytes())
    sl.head_path(path).write_bytes(sl.head_path(other).read_bytes())


def _cut(path: Path, keep: int) -> None:
    lines = path.read_bytes().splitlines(keepends=True)[:keep]
    path.write_bytes(b"".join(lines))
    sl.head_path(path).write_text(json.dumps({"count": keep, "last_sha256": json.loads(lines[-1])["entry_sha256"]}),
                                  encoding="utf-8")


# ---- anchor

def test_without_the_setting_nothing_is_added(p):
    _notes(p, 2)
    assert {f.name for f in p.parent.iterdir()} == {"state_ledger.jsonl", "state_ledger.head.json", "state_ledger.jsonl.lock"}
    assert not any(k.startswith("anchor") for k in sl.verify_ledger(p))


def test_anchor_gets_one_line_per_write(p, anchors):
    _notes(p, 3)
    f = sl.anchor_path(p)
    assert f.parent == anchors
    points = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()]
    assert [(x["count"], x["last_sha256"]) for x in points] == [(e["seq"], e["entry_sha256"]) for e in sl.load_entries(p)]
    v = sl.verify_ledger(p)
    assert v["ok"] and v["anchor_checked"] and v["anchor_count"] == 3


def test_ledgers_of_different_works_have_different_anchors(tmp_path, anchors):
    a, b = (tmp_path / x / "same" / "state_ledger.jsonl" for x in "ab")
    _notes(a, 1), _notes(b, 1)
    assert sl.anchor_path(a) != sl.anchor_path(b) and len(list(anchors.iterdir())) == 2


@pytest.mark.parametrize("fresh", [False, True])
@pytest.mark.parametrize("tamper", [lambda p: _forge(p, 5), lambda p: _forge(p, 8), lambda p: _cut(p, 3)])
def test_consistent_change_of_ledger_and_head_is_found(p, anchors, tamper, fresh):
    _notes(p, 5)
    tamper(p)
    if fresh:
        sl._VERIFIED.clear()
    bad = p.read_bytes()
    with pytest.MonkeyPatch.context() as m:
        m.delenv(ENV)
        assert sl.verify_ledger(p)["ok"]  # the ledger and its head alone do not show it
    assert not sl.verify_ledger(p)["ok"]
    with pytest.raises(sl.StateLedgerIntegrityError):
        _notes(p, 1)
    assert p.read_bytes() == bad


def test_removed_ledger_and_head_are_found(p, anchors):
    _notes(p, 2)
    p.unlink(), sl.head_path(p).unlink()
    assert not sl.verify_ledger(p)["ok"]
    with pytest.raises(sl.StateLedgerIntegrityError):
        _notes(p, 1)


def test_existing_ledger_is_anchored_from_the_next_record(p, tmp_path, monkeypatch):
    _notes(p, 3)
    monkeypatch.setenv(ENV, str(tmp_path / "anchors"))
    v = sl.verify_ledger(p)
    assert v["ok"] and not v["anchor_checked"]
    _notes(p, 1)
    v = sl.verify_ledger(p)
    assert v["ok"] and v["anchor_checked"] and v["anchor_count"] == 4


def test_records_written_without_the_setting_leave_a_valid_lag(p, anchors):
    _notes(p, 2)
    with pytest.MonkeyPatch.context() as m:
        m.delenv(ENV)
        _notes(p, 2)
    v = sl.verify_ledger(p)
    assert v["ok"] and v["anchor_count"] == 2 and v["count"] == 4
    _notes(p, 1)
    assert sl.verify_ledger(p)["anchor_count"] == 5


def test_unwritable_anchor_does_not_fail_the_record(p, tmp_path, monkeypatch):
    (tmp_path / "file").write_text("x", encoding="utf-8")
    monkeypatch.setenv(ENV, str(tmp_path / "file" / "sub"))  # cannot be created
    assert _notes(p, 2)[-1]["seq"] == 2
    v = sl.verify_ledger(p)
    assert v["ok"] and not v["anchor_checked"]


@pytest.mark.parametrize("damage", [b"{x\n", b"\xff\n", b"[]\n", b'{"count":-1,"last_sha256":"0"}\n'])
def test_damaged_anchor_is_refused(p, anchors, damage):
    _notes(p, 2)
    f = sl.anchor_path(p)
    f.write_bytes(f.read_bytes() + damage)
    assert not sl.verify_ledger(p)["ok"]
    with pytest.raises(sl.StateLedgerIntegrityError):
        _notes(p, 1)


def test_anchor_does_not_bring_back_the_full_check(p, anchors, monkeypatch):
    _notes(p, 30)
    calls: list = []
    real = sl._compute_entry_sha
    monkeypatch.setattr(sl, "_compute_entry_sha", lambda e: calls.append(1) or real(e))
    _notes(p, 1)
    assert len(calls) <= 2


def test_records_of_another_process_are_continued(p, anchors):
    code = ("import sys; sys.path.insert(0, sys.argv[1]); import state_ledger as sl\n"
            "sl.append_entry(sys.argv[2], work='w', kind='writing_log', action='note', target_type='work', target_id='w', reason='o')")
    _notes(p, 2)
    subprocess.run([sys.executable, "-S", "-c", code, str(VIEWER_DIR), str(p)], check=True, timeout=60)
    assert _notes(p, 1)[0]["seq"] == 4
    assert sl.verify_ledger(p)["anchor_count"] == 4


# ---- repair

def test_repair_does_not_accept_a_ledger_that_only_disagrees_with_the_head(p, capsys):
    _notes(p, 4)
    p.write_bytes(b"".join(p.read_bytes().splitlines(keepends=True)[:2]))
    bad = p.read_bytes()
    assert sl.repair_ledger(p)["needs_accept_ledger"]
    assert sl.main(["repair", str(p), "--apply"]) == 2
    assert "--accept-ledger" in capsys.readouterr().err
    assert p.read_bytes() == bad and not list(p.parent.glob("*broken*"))
    assert sl.main(["repair", str(p), "--apply", "--accept-ledger"]) == 0
    v = sl.verify_ledger(p)
    assert v["ok"] and v["count"] == 3


def test_garbage_after_a_cut_does_not_avoid_the_confirmation(p):
    _notes(p, 5)
    p.write_bytes(b"".join(p.read_bytes().splitlines(keepends=True)[:2]) + b"{x\n")
    assert sl.repair_ledger(p)["needs_accept_ledger"]
    with pytest.raises(sl.StateLedgerValidationError):
        sl.repair_ledger(p, apply=True)


def test_broken_line_and_unreadable_anchor_need_confirmation(p, anchors):
    _notes(p, 5)
    p.write_bytes(p.read_bytes()[:-30])
    sl.anchor_path(p).write_bytes(b"{x\n")
    assert sl.repair_ledger(p)["needs_accept_ledger"]


def test_repair_of_a_broken_line_needs_no_confirmation(p, anchors):
    _notes(p, 5)
    p.write_bytes(p.read_bytes()[:-30])
    assert not sl.repair_ledger(p)["needs_accept_ledger"]
    assert sl.repair_ledger(p, apply=True)["applied"]
    v = sl.verify_ledger(p)
    assert v["ok"] and v["count"] == 5 and v["anchor_count"] == 5
    assert _notes(p, 1)[0]["seq"] == 6


@pytest.mark.parametrize("tamper", [lambda p: _forge(p, 5), lambda p: _cut(p, 3)])
def test_repair_after_a_change_only_the_anchor_shows(p, anchors, tamper):
    _notes(p, 5)
    old = sl.anchor_path(p).read_bytes()
    tamper(p)
    with pytest.raises(sl.StateLedgerValidationError):
        sl.repair_ledger(p, apply=True)
    assert sl.anchor_path(p).read_bytes() == old
    sl.repair_ledger(p, apply=True, accept_ledger=True)
    assert sl.anchor_path(p).read_bytes().startswith(old)  # the earlier points stay readable
    assert sl.verify_ledger(p)["ok"] and _notes(p, 1)
    _cut(p, 2)
    assert not sl.verify_ledger(p)["ok"]  # still guarded afterwards


def test_repair_replaces_a_damaged_anchor_and_keeps_it(p, anchors):
    _notes(p, 3)
    f = sl.anchor_path(p)
    f.write_bytes(f.read_bytes() + b"{x\n")
    bad = f.read_bytes()
    done = sl.repair_ledger(p, apply=True, accept_ledger=True)
    assert bad in [Path(b).read_bytes() for b in done["backups"]]
    assert sl.verify_ledger(p)["ok"] and sl.verify_ledger(p)["anchor_count"] == 4


def test_repair_changes_nothing_when_the_anchor_cannot_be_written(p, anchors, monkeypatch):
    _notes(p, 3)
    _cut(p, 2)
    bad = p.read_bytes(), sl.head_path(p).read_bytes()
    monkeypatch.setattr(sl, "_add_anchor", lambda *a, **k: None)
    with pytest.raises(sl.StateLedgerIntegrityError):
        sl.repair_ledger(p, apply=True, accept_ledger=True)
    assert (p.read_bytes(), sl.head_path(p).read_bytes()) == bad


def test_repair_reports_dropped_lines_that_are_whole(p):
    _notes(p, 30)
    lines = p.read_bytes().splitlines(keepends=True)
    lines[2] = lines[2].replace(b'"reason":"r"', b'"reason":"x"')
    lines[5] = b"{x\n"
    p.write_bytes(b"".join(lines))
    plan = sl.repair_ledger(p)
    assert (plan["keep_records"], plan["dropped_lines"], plan["intact_dropped"]) == (2, 28, 26)
    assert plan["intact_dropped_lines"] == [4, 5, *range(7, 25)]

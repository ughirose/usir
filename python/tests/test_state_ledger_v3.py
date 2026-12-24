"""Remaining limits of the state transition ledger v2 (DEV-130)."""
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
CHARS = """characters:
  - id: c1
    name: 人物1
    status: confirmed
    foreshadowings:
      - id: fs-1
        label: 釘
        state: open
  - id: c2
    name: 人物2
    status: confirmed
entries: []
sceneAnnotations:
  - scene: 1
    present: [c1, c2]
"""
NOTE = {"work": "w", "kind": "writing_log", "action": "note", "target_type": "work", "target_id": "w", "reason": "r"}


@pytest.fixture()
def srv(tmp_path: Path):
    path = tmp_path / "characters.yaml"
    path.write_text(CHARS, encoding="utf-8")
    s = viewer_cli.make_server(WORK, path, port=0)
    yield s
    s.server_close()


def _notes(path: Path, n: int, **kw) -> list[dict]:
    return [sl.append_entry(path, **{**NOTE, **kw}) for _ in range(n)]


def _chain(path: Path, n: int) -> list[dict]:
    out: list[dict] = []
    for _ in range(n):
        out.append(sl.append_entry(path, **NOTE, caused_by=[out[-1]["id"]] if out else None))
    return out


def test_cascade_of_a_character_delete_is_recorded_with_its_cause(srv):
    code, out = viewer_cli.apply_and_save(srv, [{"op": "delete", "kind": "character", "id": "c1"}], reason="統合")
    assert code == 200 and out["cautions"] == [c for c in out["cautions"] if "失敗" not in c]
    got = {(e["target_type"], e["target_id"]): e for e in sl.load_entries(srv.state_ledger_path)}
    assert {k: e["action"] for k, e in got.items()} == {
        ("character", "c1"): "delete", ("foreshadowing", "fs-1"): "delete", ("scene_annotation", "scene:1"): "revise"}
    root = got[("character", "c1")]
    assert root["cause"]["trigger"] == "viewer_ops"
    for key in (("foreshadowing", "fs-1"), ("scene_annotation", "scene:1")):
        assert got[key]["cause"]["caused_by"] == [root["id"]] and got[key]["cause"]["trigger"] == "cascade"


def test_cascade_points_at_the_delete_that_caused_it(srv):
    ops = [{"op": "delete", "kind": "character", "id": i} for i in ("c2", "c1")]
    assert viewer_cli.apply_and_save(srv, ops)[0] == 200
    got = {(e["target_type"], e["target_id"]): e for e in sl.load_entries(srv.state_ledger_path)}
    assert got[("foreshadowing", "fs-1")]["cause"]["caused_by"] == [got[("character", "c1")]["id"]]
    assert set(got[("scene_annotation", "scene:1")]["cause"]["caused_by"]) == {
        got[("character", c)]["id"] for c in ("c1", "c2")}


def test_foreshadowing_edit_is_not_recorded_twice(srv):
    ops = [{"op": "upsert", "kind": "foreshadowing", "id": "fs-1", "host": "c1", "fields": {"state": "shelved"}}]
    assert viewer_cli.apply_and_save(srv, ops)[0] == 200
    assert [(e["target_type"], e["action"]) for e in sl.load_entries(srv.state_ledger_path)] == [("foreshadowing", "shelve")]


def test_trace_reports_truncation(srv):
    ids = [e["id"] for e in _chain(srv.state_ledger_path, 23)]
    entries = sl.load_entries(srv.state_ledger_path)
    cut = sl.trace_causality(entries, ids[-1])
    assert cut["truncated"] is True and cut["max_depth"] == 20 and len(cut["ancestors"]) == 20
    assert sl.trace_causality(entries, ids[20])["truncated"] is False  # exactly 20 ancestors: nothing is left out
    code, body = viewer_cli.read_state_log(srv, {"trace": [ids[-1]]})
    assert code == 200 and body["trace"]["truncated"] is True
    code, body = viewer_cli.read_state_log(srv, {"trace": [ids[-1]], "max_depth": ["100"]})
    assert code == 200 and body["trace"]["truncated"] is False and len(body["trace"]["ancestors"]) == 22
    for bad in ("0", "x", "-1"):
        assert viewer_cli.read_state_log(srv, {"trace": [ids[-1]], "max_depth": [bad]})[0] == 400


def test_removed_tail_is_detected(tmp_path: Path):
    p = tmp_path / "state_ledger.jsonl"
    _notes(p, 5)
    assert sl.verify_ledger(p)["ok"] and sl.verify_ledger(p)["tail_checked"]
    whole = p.read_bytes()
    p.write_bytes(b"".join(whole.splitlines(keepends=True)[:3]))
    assert not sl.verify_ledger(p)["ok"]
    with pytest.raises(sl.StateLedgerIntegrityError):
        _notes(p, 1)
    p.unlink()  # the whole file is gone
    assert not sl.verify_ledger(p)["ok"]
    with pytest.raises(sl.StateLedgerIntegrityError):
        sl.load_entries(p)
    p.write_bytes(whole)
    assert sl.verify_ledger(p)["ok"]


def test_ledger_without_or_ahead_of_the_head_file_is_accepted(tmp_path: Path):
    p = tmp_path / "state_ledger.jsonl"
    _notes(p, 2)
    head = sl.head_path(p)
    old = head.read_bytes()
    _notes(p, 1)
    head.write_bytes(old)  # crash between the append and the head update
    assert sl.verify_ledger(p)["ok"]
    head.unlink()  # a ledger written by v2
    v = sl.verify_ledger(p)
    assert v["ok"] and v["tail_checked"] is False
    _notes(p, 1)
    assert sl.verify_ledger(p)["tail_checked"] is True and json.loads(head.read_text(encoding="utf-8"))["count"] == 4


@pytest.mark.parametrize("broken", [b"{broken\n", b"\xff\xfe\x00\n"])
def test_broken_ledger_does_not_block_saving(srv, broken):
    srv.state_ledger_path.write_bytes(broken)
    code, out = viewer_cli.apply_and_save(srv, [{"op": "upsert", "kind": "character", "id": "c1", "fields": {"role": "語り手"}}])
    assert code == 200 and any("状態遷移台帳への記録に失敗" in c for c in out["cautions"])
    assert "語り手" in srv.ledger.read_text(encoding="utf-8")
    assert srv.state_ledger_path.read_bytes() == broken  # nothing is appended onto a broken history


@pytest.mark.parametrize("before,after", [
    (["甲", "乙"], ["甲", "丙"]),
    ({"state": "open"}, {"state": "done"}),
    (["長" * 200, "乙"], ["長" * 200, "丙"]),
    ("長" * 200 + "乙", "長" * 200 + "丙"),
])
def test_changed_values_never_look_the_same(tmp_path: Path, before, after):
    e = sl.append_entry(tmp_path / "s.jsonl", **NOTE, changes={"x": {"before": before, "after": after}})
    got = e["changes"]["x"]
    assert got["before"] != got["after"]
    assert all(len(v) <= sl.MAX_VALUE_PREVIEW for v in got.values())


def test_deleted_scene_annotation_keeps_what_was_deleted(srv):
    assert viewer_cli.apply_and_save(srv, [{"op": "delete", "kind": "scene", "id": 1}])[0] == 200
    change = sl.load_entries(srv.state_ledger_path)[0]["changes"]["deleted"]
    assert "c1" in change["before"] and change["after"] is None


def test_summary_without_work_keeps_works_apart(tmp_path: Path):
    p = tmp_path / "s.jsonl"
    for w in ("w1", "w2"):
        sl.append_entry(p, work=w, kind="transition", action="confirm", target_type="character", target_id="c1", to_state="confirmed")
    entries = sl.load_entries(p)
    assert set(sl.summarize_ledger(entries)["latest_states"]) == {"w1/character:c1", "w2/character:c1"}
    assert set(sl.summarize_ledger(entries, work="w1")["latest_states"]) == {"character:c1"}
    assert set(sl.summarize_ledger(entries[:1])["latest_states"]) == {"character:c1"}


def test_concurrent_processes_do_not_lose_records(tmp_path: Path):
    p = tmp_path / "state_ledger.jsonl"
    code = ("import sys; sys.path.insert(0, sys.argv[1]); import state_ledger as sl\n"
            "for i in range(15): sl.append_entry(sys.argv[2], work='w', kind='writing_log', action='note',"
            " target_type='work', target_id=sys.argv[3], reason='r')")
    procs = [subprocess.Popen([sys.executable, "-S", "-c", code, str(VIEWER_DIR), str(p), f"p{i}"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for i in range(4)]
    assert [q.wait(timeout=120) for q in procs] == [0] * 4
    v = sl.verify_ledger(p)
    assert v["ok"] and v["count"] == 60

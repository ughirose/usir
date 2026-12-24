"""Real-data verification of the state transition ledger (DEV-117)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
VIEWER_DIR = ROOT / "scripts" / "viewer"
if str(VIEWER_DIR) not in sys.path:
    sys.path.insert(0, str(VIEWER_DIR))

import state_ledger as sl  # noqa: E402
import state_ledger_v2_eval as ev  # noqa: E402
import viewer_cli  # noqa: E402

WORK = "001801_001786"
CHARS = ("characters:\n" + "".join(f"  - id: c{i}\n    name: 人物{i}\n    status: candidate\n" for i in (1, 2, 3)) + "entries: []\n")
needs_data = pytest.mark.skipif(not ev.REV_PAIRS_PATH.exists(), reason="data/ is not checked out")


@pytest.fixture()
def srv(tmp_path: Path):
    path = tmp_path / "characters.yaml"
    path.write_text(CHARS, encoding="utf-8")
    s = viewer_cli.make_server(WORK, path, port=0)
    yield s
    s.server_close()


def _upsert(kind: str, oid, **fields) -> dict:
    return {"op": "upsert", "kind": kind, "id": oid, "fields": fields}


@pytest.fixture(scope="module")
def result(tmp_path_factory):
    out = tmp_path_factory.mktemp("v2") / "ledger.jsonl"
    return ev.run_all(out), out


@needs_data
def test_real_replay_records_every_direct_edit(result):
    a = result[0]["phase_a"]
    assert a["works"] == 9
    assert a["expected_direct"] == a["correct_direct"] == 282
    assert a["missing_direct"] == {} and a["wrong_action"] == []
    assert a["extra"] == a["duplicate"] == 0
    assert a["negative_added"] == a["negative_linked"] == 1
    assert a["expected_cascade"] == a["correct_cascade"] == 10 and a["opaque_change_records"] == 0


@needs_data
def test_real_revision_pairs_and_causality(result):
    r = result[0]
    assert r["phase_b"]["fields_match"] == r["phase_b"]["pairs"] == 439
    assert r["phase_b"]["raw_text_leaks"] == 0
    c = r["phase_c"]
    assert c["trace_full_match"] == c["entries"] and c["trace_cross_work"] == 0
    assert c["supersede_restored"] == c["supersede_cases"] == 20
    d = r["phase_d"]
    assert c["latest_state_match"] == c["latest_state_total"] == c["targets_without_work_filter"]
    assert d["ok"] and d["prefix_unchanged"] and d["whole_tail_removed_detected"]
    assert d["edit_detected"] == d["drop_detected"] == d["swap_detected"] == d["tamper_trials"]


@needs_data
def test_committed_ledger_is_reproducible(result):
    assert result[1].read_bytes() == ev.DEFAULT_LEDGER_OUT.read_bytes()


def test_scene_annotation_revise_and_delete_are_recorded(srv):
    steps = [[_upsert("character", "c1", status="confirmed")], [_upsert("scene", 1, present=["c1"])],
             [_upsert("scene", "1", present=[])], [{"op": "delete", "kind": "scene", "id": 1}]]
    for ops in steps:
        assert viewer_cli.apply_and_save(srv, ops, reason="場面1")[0] == 200
    got = [e for e in sl.load_entries(srv.state_ledger_path) if e["target_type"] == "scene_annotation"]
    assert [(e["target_id"], e["action"]) for e in got] == [("scene:1", "annotate"), ("scene:1", "revise"), ("scene:1", "delete")]
    assert {e["cause"]["reason"] for e in got} == {"場面1"}


@pytest.mark.parametrize("name,reason", [("長" * 121, ""), ("人物2", "理" * 401)])
def test_long_label_or_reason_does_not_drop_records(srv, name, reason):
    ops = [_upsert("character", "c1", status="confirmed"), _upsert("character", "c2", name=name, status="confirmed"),
           _upsert("character", "c3", status="confirmed")]
    code, out = viewer_cli.apply_and_save(srv, ops, reason=reason)
    assert code == 200 and len(out["stateEntries"]) == 3
    for e in sl.load_entries(srv.state_ledger_path):
        assert len(e["target_label"]) <= sl.LABEL_MAX and len(e["cause"]["reason"]) <= sl.REASON_MAX


def test_failed_recording_is_reported_and_edit_is_kept(srv):
    code, out = viewer_cli.apply_and_save(srv, [_upsert("character", "c1", role="語り手")], caused_by=["stl-999999"])
    assert code == 200 and "stateEntries" not in out
    assert any("状態遷移台帳への記録に失敗" in c for c in out["cautions"])
    assert "語り手" in srv.ledger.read_text(encoding="utf-8")


def test_nel_in_reason_keeps_the_ledger_readable(tmp_path: Path):
    p = tmp_path / "s.jsonl"
    for reason in ("前\u0085後", "次の記録"):
        sl.append_entry(p, work="w", kind="writing_log", action="note", target_type="work", target_id="w", reason=reason)
    assert sl.verify_ledger(p)["ok"]
    assert sl.load_entries(p)[0]["cause"]["reason"] == "前\u0085後"
    p.write_text(p.read_text(encoding="utf-8") + "\n", encoding="utf-8", newline="\n")
    assert not sl.verify_ledger(p)["ok"]  # an empty line is still an error
    assert json.loads(p.read_text(encoding="utf-8").split("\n")[0])["seq"] == 1

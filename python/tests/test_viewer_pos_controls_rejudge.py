"""pos_controls_rejudge (scripts/viewer/pos_controls_rejudge.py): which positive-control answer is valid for the
CURRENT batch_P0. Mechanical only, never judges; pending controls get a blind sheet with neutral ids."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "viewer"))
import pos_controls_rejudge as pc  # noqa: E402


def _a(i, v="real", c=2):
    return {"id": i, "verdict": v, "confidence": c, "reason": "r", "evidence": ""}


def test_blind_ids_are_neutral_and_in_order():
    assert pc.blind_ids(["P03", "P04", "P05"]) == {"P03": "X01", "P04": "X02", "P05": "X03"}


def test_check_answers_maps_back_to_control_ids():
    got = pc.check_answers([_a("X02", "not_real"), _a("X01")], {"P03": "X01", "P05": "X02"})
    assert got["P03"]["verdict"] == "real" and got["P03"]["sheet_id"] == "X01"
    assert got["P05"]["id"] == "P05" and got["P05"]["verdict"] == "not_real"


@pytest.mark.parametrize("answers,msg", [
    ([_a("X01")], "missing"),
    ([_a("X01"), _a("X01"), _a("X02")], "duplicate"),
    ([_a("X01"), _a("P05")], "unknown"),
    ([_a("X01", ""), _a("X02")], "verdict"),
    ([_a("X01", c=4), _a("X02")], "confidence"),
    ([_a("X01", c=True), _a("X02")], "confidence"),
])
def test_check_answers_rejects(answers, msg):
    with pytest.raises(pc.ApplyError, match=msg):
        pc.check_answers(answers, {"P03": "X01", "P05": "X02"})


def test_committed_batch_equals_unchanged_builder_on_current_items():
    """batch_P0.json must be exactly what build_positive_controls.py makes from the current items.json."""
    src = (ROOT / "scripts" / "viewer" / "build_positive_controls.py").read_text(encoding="utf-8")
    ins = json.loads("[" + src.split("INS = [", 1)[1].split("]", 1)[0] + "]")
    items = json.loads((pc.M / "items.json").read_text(encoding="utf-8"))["items"]
    srcs = [i for i in items if i["stratum"] == "S1" and i["rule"] in ("move_destination_mismatch", "place_conflict")][:6]
    expect = []
    for n, it in enumerate(srcs):
        ctx = [dict(c) for c in it["context"]]
        ctx[-1]["text"] = ins[n % 2] + "\n" + ctx[-1]["text"]
        expect.append({"id": f"P{n:02d}", "claim": it["claim"], "context": ctx})
    assert json.loads(pc.BATCH.read_text(encoding="utf-8"))["items"] == expect


def test_real_data_status_old_answers_valid_only_where_input_unchanged():
    items, current, sources, _p = pc.load()
    res = pc.resolve(current, sources)
    assert {i: r["status"] for i, r in res.items()} == {
        "P00": "valid", "P01": "valid", "P02": "valid", "P03": "pending", "P04": "pending", "P05": "pending"}
    assert all(res[i]["answer"]["verdict"] == "real" for i in ("P00", "P01", "P02"))
    assert all(res[i]["stale_sources"] == ["answers_pos"] for i in ("P03", "P04", "P05"))


def test_shallow_history_is_refused_not_read_as_current(monkeypatch):
    """CI checkout depth 1: git log would answer the shallow tip and make every old answer look valid."""
    import answers_rejudge as ar
    real = ar._git
    monkeypatch.setattr(ar, "_git", lambda *a: "true\n" if a[:2] == ("rev-parse", "--is-shallow-repository") else real(*a))
    with pytest.raises(ar.ShallowHistory, match="shallow"):
        pc.load()

"""Judge sensitivity check v1: the stored key, batches and answers reproduce the reported result."""
import json
import sys
from pathlib import Path

VIEWER = Path(__file__).resolve().parents[2] / "scripts" / "viewer"
sys.path.insert(0, str(VIEWER))
import judge_check as jc  # noqa: E402


def _stored(name):
    return json.loads((jc.OUT / name).read_text(encoding="utf-8"))


def test_build_is_reproducible_and_blind():
    key, batches = jc.build()
    assert key == _stored("key.json")
    for name, b in batches.items():
        assert b == _stored(f"batches/{name}.json")
        assert len(b["items"]) == 6 and all(set(i) == {"id", "claim", "context"} for i in b["items"])
        assert sum(k["batch"] == name and k["group"] == "positive" for k in key["items"]) == 1


def test_stored_answers_give_the_reported_tally():
    res = jc.score()
    assert res["tally"] == {"positive": {"real": 2, "not_real": 4}, "rejected": {"not_real": 20},
                            "control": {"not_real": 10}}
    assert res["pass"] is False
    assert {p for p, a in res["positives"].items() if a["verdict"] == "real"} == {"P01", "P04"}


def test_standard_key_is_v8_without_the_faulty_question_and_is_accepted(tmp_path):
    import judge_pipeline as jp
    std = json.loads((VIEWER / "positives_standard.json").read_text(encoding="utf-8"))
    v8 = json.loads((VIEWER / "measure_ledger_v8" / "positives.json").read_text(encoding="utf-8"))
    assert std["positives"] == [p for p in v8["positives"] if p["id"] != "I012"] and len(std["positives"]) == 23
    assert std["pass_min"] == v8["pass_min"] == 20 and std["recheck"] == v8["recheck"]
    ledger = VIEWER.parents[1] / "docs" / "viewer" / "real_negative_ledger.jsonl"
    m = jp.prepare(ledger, tmp_path / "r", positives=VIEWER / "positives_standard.json")
    assert (m["positives"], m["recheck"]) == (23, 24)

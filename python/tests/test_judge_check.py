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

"""answers_rejudge (scripts/viewer/answers_rejudge.py): which stored answer is valid for the CURRENT judge input.
Mechanical only: an answer is used only if the claim+excerpt it was given equals the current one. Never judges."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "viewer"))
import answers_rejudge as ar  # noqa: E402


def _a(i, v="not_real"):
    return {"id": i, "verdict": v, "confidence": 3, "reason": "r", "evidence": ""}


def test_valid_base_answer_is_used():
    r = ar.resolve({"I1": "h1"}, [("answers", {"I1": (_a("I1"), "h1")})])
    assert r["I1"]["status"] == "valid" and r["I1"]["source"] == "answers" and r["I1"]["stale_sources"] == []


def test_stale_base_is_superseded_by_later_source_with_same_input():
    r = ar.resolve({"I1": "h1"}, [("answers_rejudge", {}), ("answers_A", {"I1": (_a("I1", "unclear"), "h1")}),
                                  ("answers", {"I1": (_a("I1"), "old")})])
    assert r["I1"]["source"] == "answers_A" and r["I1"]["answer"]["verdict"] == "unclear"
    assert r["I1"]["stale_sources"] == ["answers"]


def test_all_stale_is_pending_without_answer():
    r = ar.resolve({"I1": "h1"}, [("answers", {"I1": (_a("I1"), "old")})])
    assert r["I1"] == {"status": "pending", "source": None, "answer": None, "stale_sources": ["answers"]}


def test_priority_follows_source_order():
    r = ar.resolve({"I1": "h1"}, [("answers_rejudge", {"I1": (_a("I1", "real"), "h1")}),
                                  ("answers", {"I1": (_a("I1"), "h1")})])
    assert r["I1"]["source"] == "answers_rejudge" and r["I1"]["answer"]["verdict"] == "real"


def test_aggregate_formula_reproduces_committed_results_json():
    """Same tally as aggregate.py: feeding every answers/ answer (validity ignored) gives the committed results.json."""
    m = ROOT / "scripts" / "viewer" / "measure"
    items = json.loads((m / "items.json").read_text(encoding="utf-8"))["items"]
    ans = {}
    for f in sorted((m / "answers").glob("batch_*.json")):
        for a in json.loads(f.read_text(encoding="utf-8"))["answers"]:
            ans[a["id"]] = a
    assert ar.aggregate(items, ans) == json.loads((m / "results.json").read_text(encoding="utf-8"))


def test_aggregate_lists_unanswered_items_as_missing():
    items = [{"id": "I1", "stratum": "S1", "work": "w", "rule": "r"}, {"id": "I2", "stratum": "S1", "work": "w", "rule": "r"}]
    out = ar.aggregate(items, {"I1": _a("I1", "real")})
    assert out["missing"] == ["I2"]
    assert out["overall"]["S1"] == {"n": 1, "real": 1, "unclear": 0, "not_real": 0, "strict": 1.0, "lenient": 1.0}


def _expanded(*rows):
    return [{"key": k, "id": k.split(":")[1], "verdict": "not_real", "confidence": 2, "reason": "", "evidence": "",
             "question": "Q01", "copied_from": None} for k in rows]


def test_rejudge_answers_must_cover_exactly_the_pending_items():
    pending = {"measure:I1", "measure_E:I2"}
    out = ar.split_rejudge(_expanded("measure:I1", "measure_E:I2"), pending)
    assert [a["id"] for a in out["measure"]] == ["I1"] and [a["id"] for a in out["measure_E"]] == ["I2"]
    with pytest.raises(ar.ApplyError, match="not pending"):
        ar.split_rejudge(_expanded("measure:I1", "measure_E:I2", "measure:I9"), pending)
    with pytest.raises(ar.ApplyError, match="missing"):
        ar.split_rejudge(_expanded("measure:I1"), pending)

"""Re-judge dedup (scripts/viewer/rejudge_dedup.py). Items whose judge input (claim + excerpt) is identical
are one question; the human answers it once and the answer is copied mechanically. Never produces a verdict."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import rejudge_dedup as rd  # noqa: E402


def _e(key, texts, claim="場面1で指摘", labels=None):
    labels = labels or [f"場面{k}" for k in range(len(texts))]
    return {"key": key, "id": key.split(":")[1], "claim": claim,
            "context": [{"label": lb, "text": t} for lb, t in zip(labels, texts)]}


def _ans(i, verdict="not_real", conf=3):
    return {"id": i, "verdict": verdict, "confidence": conf, "reason": "r", "evidence": ""}


def test_crlf_only_difference_is_same_question():
    qs = rd.assign_questions([_e("measure:I001", ["a\r\nb"]), _e("measure:I002", ["a\nb"])])
    assert qs["measure:I002"]["role"] == "copy" and qs["measure:I002"]["copied_from"] == "measure:I001"
    assert qs["measure:I001"]["judge_input_sha256"] == qs["measure:I002"]["judge_input_sha256"]


@pytest.mark.parametrize("other", [
    _e("measure:I002", ["a"], claim="場面2で指摘"),
    _e("measure:I002", ["a"], labels=["場面9"]),
    _e("measure:I002", ["a", "a"]),
])
def test_any_difference_in_judge_input_is_a_separate_question(other):
    qs = rd.assign_questions([_e("measure:I001", ["a"]), other])
    assert qs["measure:I002"]["role"] == "judge" and qs["measure:I002"]["copied_from"] is None
    assert qs["measure:I001"]["question"] != qs["measure:I002"]["question"]


def test_first_item_is_representative_and_questions_are_numbered_in_order():
    qs = rd.assign_questions([_e("measure:I005", ["x"]), _e("measure:I001", ["y"]), _e("measure:I009", ["x"])])
    assert qs["measure:I005"] == {**qs["measure:I005"], "role": "judge", "question": "Q01"}
    assert qs["measure:I001"]["question"] == "Q02"
    assert qs["measure:I009"]["copied_from"] == "measure:I005" and qs["measure:I009"]["question"] == "Q01"
    assert qs["measure:I009"]["reason"] == "identical_judge_input"


def _plan():
    qs = rd.assign_questions([_e("measure:I001", ["x"]), _e("measure:I002", ["x"]), _e("measure_E:I000", ["y"])])
    return qs


def test_expand_copies_representative_answer():
    out = rd.expand_answers(_plan(), {"measure": [_ans("I001")], "measure_E": [_ans("I000", "unclear", 1)]})
    by = {a["key"]: a for a in out}
    assert len(out) == 3
    assert by["measure:I002"]["verdict"] == "not_real" and by["measure:I002"]["copied_from"] == "measure:I001"
    assert by["measure:I002"]["id"] == "I002"
    assert by["measure:I001"]["copied_from"] is None
    assert by["measure_E:I000"]["verdict"] == "unclear"


@pytest.mark.parametrize("answers,msg", [
    ({"measure": [_ans("I001")], "measure_E": []}, "missing"),
    ({"measure": [_ans("I001", "maybe")], "measure_E": [_ans("I000")]}, "verdict"),
    ({"measure": [_ans("I001", conf=4)], "measure_E": [_ans("I000")]}, "confidence"),
    ({"measure": [_ans("I001"), _ans("I777")], "measure_E": [_ans("I000")]}, "unknown"),
    ({"measure": [_ans("I001"), _ans("I002", "real")], "measure_E": [_ans("I000")]}, "conflict"),
    ({"measure": [_ans("I001"), _ans("I001")], "measure_E": [_ans("I000")]}, "duplicate"),
])
def test_expand_rejects_bad_answers(answers, msg):
    with pytest.raises(rd.AnswerError, match=msg):
        rd.expand_answers(_plan(), answers)


def test_expand_accepts_matching_answer_on_copy_item():
    out = rd.expand_answers(_plan(), {"measure": [_ans("I001"), _ans("I002")], "measure_E": [_ans("I000")]})
    assert {a["key"]: a["copied_from"] for a in out}["measure:I002"] == "measure:I001"

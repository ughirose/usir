"""Re-judge inheritance check (scripts/viewer/rejudge_inherit.py). Mechanical sorting only; never produces a verdict for residual items."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import rejudge_inherit as ri  # noqa: E402

FP = {"judge_prompt": "a", "diagnose": "b"}
ANS = {"id": "I001", "verdict": "not_real", "confidence": 3, "reason": "r", "evidence": "湯槽"}


def _item(texts, claim="場面1で指摘", labels=None):
    labels = labels or [f"場面{k}" for k in range(len(texts))]
    return {"claim": claim, "stratum": "S1", "rule": "move_destination_mismatch", "scene": 1,
            "context": [{"label": lb, "text": t} for lb, t in zip(labels, texts)]}


def test_identical_is_inherited_with_old_verdict():
    r = ri.classify(_item(["湯槽のなか"]), _item(["湯槽のなか"]), ANS, FP, FP)
    assert r["category"] == "inherit" and r["verdict"] == "not_real" and r["confidence"] == 3
    assert r["reasons"] == []


def test_crlf_only_difference_is_inherited():
    r = ri.classify(_item(["a\r\nb"]), _item(["a\nb"]), ANS, FP, FP)
    assert r["category"] == "inherit"


def test_excerpt_change_is_residual_without_verdict():
    r = ri.classify(_item(["湯槽のなか"]), _item(["湯槽のなか。庭"]), ANS, FP, FP)
    assert r["category"] == "residual"
    assert "excerpt_changed" in r["reasons"]
    assert r["verdict"] is None and r["confidence"] is None
    assert r["facts"]["blocks"][0]["old_in_new"] is True
    assert r["facts"]["old_evidence_in_new_excerpt"] is True


def test_marked_span_change_is_reported():
    r = ri.classify(_item(["x【あ】y"]), _item(["x【い】y"]), ANS, FP, FP)
    assert {"excerpt_changed", "marked_span_changed"} <= set(r["reasons"])


def test_rule_side_changes_block_inheritance():
    same = _item(["t"])
    assert "claim_changed" in ri.classify(same, _item(["t"], claim="別"), ANS, FP, FP)["reasons"]
    r = ri.classify(same, same, ANS, FP, {"judge_prompt": "z", "diagnose": "b"})
    assert r["category"] == "residual" and r["reasons"] == ["judge_prompt_changed"]
    r = ri.classify(same, same, ANS, FP, {"judge_prompt": "a", "diagnose": "z"})
    assert r["reasons"] == ["diagnose_changed"]
    assert ri.classify(same, same, None, FP, FP)["reasons"] == ["old_answer_missing"]
    assert ri.classify(same, same, ANS, FP, FP, answer_changed=True)["category"] == "residual"


def test_block_count_change_is_residual():
    r = ri.classify(_item(["a", "b"]), _item(["a"]), ANS, FP, FP)
    assert "excerpt_block_count_changed" in r["reasons"]


class _Rule:
    id = "R-test"

    def applies(self, old, new, fp_old, fp_new):
        return True

    def outcome(self, old, new):
        return {"outcome": "hidden_by_rule"}


def test_registered_rule_gives_rule_determined_only_for_excerpt_change():
    r = ri.classify(_item(["a"]), _item(["b"]), ANS, FP, FP, rules=[_Rule()])
    assert r["category"] == "rule_determined" and r["rule_id"] == "R-test" and r["verdict"] is None
    r = ri.classify(_item(["a"]), _item(["b"], claim="別"), ANS, FP, FP, rules=[_Rule()])
    assert r["category"] == "residual"


def test_no_mechanical_rules_registered():
    assert ri.MECHANICAL_RULES == []


def test_parse_prep_ids_reads_summary_table_only():
    md = "| 項目ID | バッチ |\n| --- | --- |\n| I028 | batch_11 |\n| I029 | batch_14 |\n\n- **項目ID**: `I028`\n"
    assert ri.parse_prep_ids(md) == ["I028", "I029"]


def test_group_shared_excerpts():
    es = [{"key": "a", "context": [{"label": "L", "text": "x"}]},
          {"key": "b", "context": [{"label": "L", "text": "y"}]},
          {"key": "c", "context": [{"label": "L", "text": "x\r\n"[:1]}]}]
    assert ri.group_shared_excerpts(es) == [["a", "c"], ["b"]]

"""Flags whose rule the viewer has no wording for (sycophancy etc.) must not stop the build: not shown, but counted. Synthetic text only."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import build_items  # noqa: E402
import build_viewer as bv  # noqa: E402

UNSUPPORTED = ["sycophancy", "stagnation", "carryover_max", "future_rule"]
TEXT = "別「閉じ忘れ\n地の文。\n"


@pytest.fixture(autouse=True)
def _restore_data():
    orig = build_items.DATA
    yield
    build_items.DATA = orig


def _work(root, name, rules):
    d = root / name
    d.mkdir()
    (d / "text.txt").write_bytes(TEXT.encode("utf-8"))
    p = TEXT.index("「")
    lenses = [{"id": "sasae", "spans": [{"rule": "quote_bracket", "scene": 0, "score": 1.0, "start": p, "end": p + 1, "basis": {"kind": "unclosed_at_eof"}}]},
              {"id": "kamae", "spans": [{"rule": r, "scene": 0, "score": 1.0, "start": 0, "end": 1, "basis": {}} for r in rules]}]
    diag = {"schema": "test", "scenes": [{"span": {"start": 0, "end": len(TEXT)}}], "lenses": lenses, "span_candidates": []}
    (d / "diagnose.json").write_text(json.dumps(diag), encoding="utf-8")
    (d / "annotations.json").write_text("[]", encoding="utf-8")
    (d / "characters.json").write_text("[]", encoding="utf-8")


@pytest.mark.parametrize("rule", UNSUPPORTED)
def test_unsupported_rule_does_not_stop_build(tmp_path, rule):
    _work(tmp_path, "w", [rule])
    page = bv.build("w", tmp_path)
    st = bv.STATS["w"]
    assert st["unsupported"] == 1 and st["unsupported_refs"] == ["kamae#0"]
    assert f"表示対象外の指摘が 1 件あります（{rule} 1件）" in page
    assert 'data-refs="kamae#0"' not in page


def test_other_counts_are_unchanged(tmp_path):
    _work(tmp_path, "plain", [])
    _work(tmp_path, "mixed", ["sycophancy", "sycophancy", "stagnation"])
    plain_page = bv.build("plain", tmp_path)
    mixed_page = bv.build("mixed", tmp_path)
    plain, mixed = bv.STATS["plain"], bv.STATS["mixed"]
    for key in ("confirmed", "rejoin_hidden", "candidates", "candidate_cards", "observation", "arbitration"):
        assert plain[key] == mixed[key], key
    assert plain["confirmed"] == 1
    assert plain["unsupported"] == 0 and plain["unsupported_refs"] == []
    assert "表示対象外" not in plain_page
    assert "表示対象外の指摘が 3 件あります（stagnation 1件、sycophancy 2件）" in mixed_page


def test_unsupported_rule_in_another_work_does_not_stop_build(tmp_path):
    _work(tmp_path, "target", [])
    _work(tmp_path, "other", ["sycophancy"])
    page = bv.build("target", tmp_path)
    assert bv.STATS["target"]["unsupported"] == 0
    assert "表示対象外" not in page

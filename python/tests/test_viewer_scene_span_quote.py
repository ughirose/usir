"""B2-5: display-side demotion of long quotations cut by 2-5 scene boundaries (scripts/viewer/build_viewer.py). No diagnose logic involved."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import build_items  # noqa: E402
import build_viewer as bv  # noqa: E402


def _scenes(parts):
    out, pos = [], 0
    for p in parts:
        out.append({"span": {"start": pos, "end": pos + len(p)}})
        pos += len(p)
    return "".join(parts), out


def _check(parts, ch, kind):
    t, sc = _scenes(parts)
    o2c, c2o = bv.pair_brackets(t)
    pos = t.index(ch)
    return bv.long_quote_across_scenes(t, sc, o2c, c2o, {"start": pos, "basis": {"kind": kind}})


def _parts(gap, middle="地の文。\n", first="前「語り\n", last="終り」後\n"):
    return [first, *[middle] * (gap - 1), last]


@pytest.mark.parametrize("gap", [2, 3, 5])
@pytest.mark.parametrize("ch,kind", [("「", "unclosed_at_eof"), ("「", "unclosed_recovered"), ("」", "stray_closer")])
def test_two_to_five_scenes_without_same_bracket_is_demoted(gap, ch, kind):
    assert _check(_parts(gap), ch, kind)


def test_other_kind_of_bracket_inside_does_not_block():
    assert _check(_parts(3, middle="『書名』\n"), "「", "unclosed_at_eof")


def test_double_bracket_pair_uses_its_own_kind():
    parts = _parts(2, middle="「会話」\n", first="前『語り\n", last="終り』後\n")
    assert _check(parts, "『", "unclosed_at_eof")


@pytest.mark.parametrize("gap", [1, 6])
def test_gap_outside_range_is_not_demoted(gap):
    assert not _check(_parts(gap), "「", "unclosed_at_eof")
    assert not _check(_parts(gap), "」", "stray_closer")


def test_same_bracket_in_between_stays_confirmed():
    assert not _check(_parts(3, middle="「会話」\n"), "「", "unclosed_at_eof")
    assert not _check(_parts(3, middle="「会話」\n"), "」", "stray_closer")


def test_no_partner_or_other_kind_stays_confirmed():
    assert not _check(["前「語り\n", "地\n", "終り\n"], "「", "unclosed_at_eof")
    assert not _check(_parts(3), "」", "mismatched_closer")


def test_build_lists_demoted_flags_as_own_candidate_group(tmp_path):
    # pair A: 3 scenes apart, no bracket in between -> candidate. B: never closed -> confirmed.
    parts = ["前「語り\n", "地の文。\n", "地の文。\n", "終り」後\n", "別「閉じ忘れ\n"]
    t, sc = _scenes(parts)
    pos = [(t.index("「"), "unclosed_at_eof"), (t.index("」"), "stray_closer"), (t.rindex("「"), "unclosed_at_eof")]
    scene_no = [0, 3, 4]
    spans = [{"rule": "quote_bracket", "scene": s, "score": 1.0, "start": p, "end": p + 1, "basis": {"kind": k}}
             for (p, k), s in zip(pos, scene_no)]
    d = tmp_path / "w"
    d.mkdir()
    (d / "text.txt").write_bytes(t.encode("utf-8"))
    diag = {"schema": "test", "scenes": sc, "lenses": [{"id": "sasae", "spans": spans}], "span_candidates": []}
    (d / "diagnose.json").write_text(json.dumps(diag), encoding="utf-8")
    (d / "annotations.json").write_text("[]", encoding="utf-8")
    (d / "characters.json").write_text("[]", encoding="utf-8")
    orig = build_items.DATA
    try:
        page = bv.build("w", tmp_path)
    finally:
        build_items.DATA = orig
    st = bv.STATS["w"]
    assert st["confirmed"] == 1 and st["rejoin_hidden"] == 0
    assert st["candidates"]["quote_bracket"] == 2 and st["candidate_cards"] == 2
    refs = {r for b in st["arbitration"]["bundles"] if b["tier"] == "candidate" for r in b["refs"]}
    assert refs == {"sasae#0", "sasae#1"}
    assert 'data-refs="sasae#0"' in page and 'data-refs="sasae#1"' in page
    assert "かぎ括弧（複数場面にまたがる長台詞の候補） 2件" in page
    assert "かぎ括弧（複数段落引用の候補）" not in page

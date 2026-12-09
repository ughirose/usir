"""Move candidates v2 (2026-12-09): non-actual verb endings and quoted speech are dropped, narrator words.

  - a move whose verb is followed by volition / request / plan / wish / negation / condition / habit is not a move
    in the scene (行こう・帰れ・行くつもり・行きたい・行かない・行けば・行くこともある …);
  - a move inside 「…」 is reported speech, not a candidate;
  - a ledger character may carry `pronouns` (words that refer to it as a subject in narration: 自分・私・彼 …);
    a first-person pronoun makes it the narrator, the default subject of a narration sentence naming nobody else;
  - without a ledger, a dominant first-person subject in narration becomes the person candidate 語り手.
Synthetic text only. diagnose.json, calibration values, thresholds and judging logic are not touched.
"""
import json
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import annotation_suggest as A  # noqa: E402
import build_items  # noqa: E402
import build_viewer as bv  # noqa: E402
import ledger_edit as le  # noqa: E402


def _moves(text, people=()):
    return [(m["kind"], m["place"], m["subject"]) for m in A.moves([(0, text)], list(people))[0]]


@pytest.mark.parametrize("tail", [
    "行こうと思った。", "帰ろう。", "行ってみよう。", "行くつもりだった。", "行くために支度した。", "行くことになった。",
    "行きたいと言った。", "帰りたくなった。", "行かなかった。", "帰らずにいた。", "行けば分かる。", "帰ったらば会える。",
    "行っても無駄だ。", "行ったこともあった。", "行くとか言っていた。", "行くだろう。", "行こうかと迷った。", "帰れ。",
])
def test_non_actual_endings_are_dropped(tail):
    assert _moves("その日は東京へ" + tail) == []


@pytest.mark.parametrize("tail", ["行った。", "帰って来た。", "行ってみると誰もいない。", "着いた。", "入ると暗かった。", "行くのであった。"])
def test_actual_moves_stay(tail):
    verb = "に" if tail.startswith("着") else "へ"
    assert [p for _k, p, _s in _moves("その日は東京" + verb + tail)] == ["東京"]


def test_quoted_moves_are_dropped_and_unclosed_quotes_end_at_line_end():
    assert _moves("「東京へ行った。」と彼は言った。") == []
    assert _moves("「東京へ行った。\n叔父は京都へ帰った。") == [("to", "京都", None)]


def test_wear_is_not_arrival_and_counted_prefix_is_trimmed():
    assert _moves("祝いの席に着た振袖。") == []
    assert [p for _k, p, _s in _moves("葉子は一度田舎へ帰った。二度目に移った。")] == ["田舎"]


NARR = {"key": "p01", "name": "秀", "aliases": [], "pronouns": ["自分"]}
UNCLE = {"key": "p02", "name": "叔父", "aliases": []}


def test_narrator_subject_explicit_default_and_blocked():
    text = ("自分は奥へはいった。その夜家へ帰った。叔父は江戸へ帰った。船は向うの岸へ着いた。"
            "気がふさいで、すぐに室へ戻った。「自分は京都へ行った。」")
    got = _moves(text, [NARR, UNCLE])
    assert got == [("to", "奥", "p01"), ("to", "家", "p01"), ("to", "江戸", "p02"), ("to", "岸", None), ("to", "室", "p01")]
    # a third-person pronoun maps a character but gives no default subject
    he = {"key": "p03", "name": "庸三", "aliases": [], "pronouns": ["彼"]}
    assert _moves("彼は東京へ行った。彼女は京都へ行った。その夜家へ帰った。", [he]) == [("to", "東京", "p03"), ("to", "京都", None), ("to", "家", None)]


def test_pronoun_boundaries():
    mask = A.quote_mask("公私は別だ。私は行く。彼女は来た。彼は来た。「私は」")
    s = "公私は別だ。私は行く。彼女は来た。彼は来た。「私は」"
    assert A.pronoun_spans(s, ["私"], mask) == [(6, 7)]
    assert A.pronoun_spans(s, ["彼"], mask) == [(17, 18)]
    s = "ある日私は山へ行った。"
    assert A.pronoun_spans(s, ["私"], A.quote_mask(s)) == [(3, 4)]


def test_narrator_candidate_first_vs_third_person():
    first = "私は町へ行った。" * 6 + "彼は笑った。"
    assert A.narrator_candidate(first) == ("私", 6)
    third = "私は町へ行った。" * 6 + "彼は笑った。" * 7
    assert A.narrator_candidate(third) is None
    assert A.narrator_candidate("私は町へ行った。" * 4) is None  # below NARRATOR_MIN
    r = A.suggest(first, [{"span": {"start": 0, "end": len(first)}}])
    nar = [p for p in r["people"] if p["key"] == A.NARRATOR_KEY]
    assert nar and nar[0]["pronouns"] == ["私"] and nar[0]["evidence"] == ["narrator"]
    assert r["moves"][0][0]["subject"] == A.NARRATOR_KEY
    # not proposed once a ledger character carries a first-person pronoun, or once 語り手 was rejected
    r = A.suggest(first, [{"span": {"start": 0, "end": len(first)}}], [{"id": "p01", "name": "秀", "aliases": [], "pronouns": ["私"]}])
    assert all(p["key"] != A.NARRATOR_KEY for p in r["people"]) and r["moves"][0][0]["subject"] == "p01"
    r = A.suggest(first, [{"span": {"start": 0, "end": len(first)}}], [], {"語り手"})
    assert all(p["key"] != A.NARRATOR_KEY for p in r["people"])


def test_presence_counts_pronouns_only_in_narration():
    p = dict(NARR)
    row = A.presence([(0, "自分は行った。「自分は」")], [p])[0]
    assert row == [{"key": "p01", "count": 1, "first": 0}]


def _doc(tmp_path, chars):
    path = tmp_path / "characters.yaml"
    path.write_text(yaml.safe_dump({"characters": chars, "entries": []}, allow_unicode=True), encoding="utf-8")
    return le.load_ledger_doc(path)


def test_ledger_pronouns_saved_validated_and_dropped(tmp_path):
    chars = [{"id": "p01", "name": "秀", "status": "confirmed"}, {"id": "p02", "name": "庸三", "status": "confirmed", "pronouns": ["彼"]}]
    doc = _doc(tmp_path, chars)
    res = le.apply_ops(doc, [{"op": "upsert", "kind": "character", "id": "p01", "fields": {"pronouns": "自分、私"}}], 3)
    assert res["ok"] and doc.data["characters"][0]["pronouns"] == ["自分", "私"]
    res = le.apply_ops(doc, [{"op": "upsert", "kind": "character", "id": "p01", "fields": {"pronouns": ["彼"]}}], 3)
    assert not res["ok"] and "彼 は人物 p02" in " ".join(res["errors"])
    res = le.apply_ops(doc, [{"op": "upsert", "kind": "character", "id": "p01", "fields": {"pronouns": ["とても長い呼び名です"]}}], 3)
    assert not res["ok"] and "6 字以内" in " ".join(res["errors"])
    res = le.apply_ops(doc, [{"op": "upsert", "kind": "character", "id": "p02", "fields": {"pronouns": []}}], 3)
    assert res["ok"] and "pronouns" not in doc.data["characters"][1]
    res = le.apply_ops(doc, [{"op": "upsert", "kind": "character", "id": None,
                              "fields": {"id": "p03", "name": "語り手", "pronouns": ["僕"], "status": "confirmed"}}], 3)
    assert res["ok"] and doc.data["characters"][2]["pronouns"] == ["僕"]
    assert le.ledger_to_edit_json(doc)["characters"][2]["pronouns"] == ["僕"]


TEXT = "私は町へ出た。私は家へ帰った。私は寺へ行った。\n\n私は山へ登った。私は川へ降りた。その夜宿へ帰った。\n"


@pytest.fixture
def work(tmp_path):
    root = tmp_path / "root"
    d = root / "w"
    d.mkdir(parents=True)
    (d / "text.txt").write_bytes(TEXT.encode("utf-8"))
    cut = TEXT.index("\n\n") + 2
    diag = {"schema": "nishiki.diagnose/3", "input": {"chars": len(TEXT)},
            "scenes": [{"index": 0, "span": {"start": 0, "end": cut}}, {"index": 1, "span": {"start": cut, "end": len(TEXT)}}],
            "lenses": [], "ledger_candidates": [], "span_candidates": [], "anomaly": {}, "warnings": []}
    (d / "diagnose.json").write_text(json.dumps(diag, ensure_ascii=False), encoding="utf-8")
    (d / "annotations.json").write_text("[]\n", encoding="utf-8")
    (d / "characters.json").write_text("[]\n", encoding="utf-8")
    orig = build_items.DATA
    yield root
    build_items.DATA = orig


def _payload(page):
    return json.loads(page.split('<script type="application/json" id="ed-data">', 1)[1].split("</script>", 1)[0])


def test_editable_page_offers_narrator_and_uses_ledger_pronouns(work):
    led = work / "w" / "characters.yaml"
    led.write_text(yaml.safe_dump({"characters": [], "entries": []}), encoding="utf-8")
    ann = _payload(bv.build("w", work, ledger_path=led, editable=True))["annot"]
    nar = [p for p in ann["people"] if p["key"] == A.NARRATOR_KEY][0]
    assert nar["pronouns"] == ["私"] and nar["count"] == 5 and nar["examples"][0].startswith("私は町")
    assert ann["scenes"][1]["moves"][-1] == {"kind": "to", "place": "宿", "subject": A.NARRATOR_KEY, "excerpt": "その夜宿へ帰った。"}
    led.write_text(yaml.safe_dump({"characters": [{"id": "p01", "name": "語り手", "status": "confirmed", "pronouns": ["私"]}],
                                   "entries": []}, allow_unicode=True), encoding="utf-8")
    page = bv.build("w", work, ledger_path=led, editable=True)
    pl = _payload(page)
    assert all(p["key"] != A.NARRATOR_KEY for p in pl["annot"]["people"])
    assert {m["subject"] for s in pl["annot"]["scenes"] for m in s["moves"]} == {"p01"}
    assert pl["annot"]["scenes"][0]["present"] == ["p01"]
    assert pl["characters"][0]["pronouns"] == ["私"]
    assert "function anOpenNarrator" in page and "地の文で指す語" in page


def test_mode_switch_clears_the_hidden_form():
    """Both forms use the same field ids (f-name …); a form left open in the hidden mode was read on save."""
    import viewer_editor
    body = viewer_editor.EDITOR_JS.split("function edMode", 1)[1].split("\nfunction ", 1)[0]
    assert "edCancel()" in body and "anClose()" in body

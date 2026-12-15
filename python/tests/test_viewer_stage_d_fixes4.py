"""Stage D fixes 4: moves past the cap stay reachable (U-001), a selected word can be added as a move (U-002),
a person named once and not as a subject is flagged for a check (U-007). Candidates are unchanged (stage D fixes 8 later unchecked the flagged ones)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import annotation_suggest as ann  # noqa: E402
import viewer_editor  # noqa: E402

PLACES = ["東京", "京都", "大阪", "奈良", "神戸", "横浜", "仙台", "札幌"]
MOVES_TEXT = "".join(f"彼は{p}へ行った。" for p in PLACES)
TARO = {"key": "t", "name": "太郎", "aliases": []}


def payload(text, ledger=None):
    scenes = [{"span": {"start": 0, "end": len(text)}}]
    return ann.edit_payload(text, scenes, ann.suggest(text, scenes, ledger or []), [False])


def test_moves_past_the_cap_are_kept_aside():
    scene = payload(MOVES_TEXT)["scenes"][0]
    assert [m["place"] for m in scene["moves"]] == PLACES[:6]
    assert [m["place"] for m in scene["movesExtra"]] == PLACES[6:]


def test_default_moves_output_is_still_capped():
    assert len(ann.moves([(0, MOVES_TEXT)], [])[0]) == ann.MAX_MOVES_PER_SCENE
    assert len(ann.moves([(0, MOVES_TEXT)], [], cap=None)[0]) == len(PLACES)


def single(text):
    return bool(ann.presence([(0, text)], [TARO])[0][0].get("single"))


def test_one_mention_that_is_not_a_subject_is_flagged():
    assert single("花子は太郎の手紙を読んだ。")


def test_subject_repeated_or_quoted_mentions_are_not_flagged():
    assert not single("太郎は手紙を読んだ。")
    assert not single("太郎の手紙を読んだ。太郎の字だった。")
    assert not single("「太郎の手紙だ」")


def test_flag_reaches_the_edit_form_without_changing_presence():
    scene = payload("花子は太郎の手紙を読んだ。", [{"id": "t", "name": "太郎", "aliases": []}])["scenes"][0]
    assert scene["single"] == ["t"] and "t" in scene["present"]


def test_edit_form_has_the_controls():
    js = viewer_editor.EDITOR_JS
    assert "movesExtra" in js and "選択した語を移動に追加" in js and "言及1回・主語でない" in js

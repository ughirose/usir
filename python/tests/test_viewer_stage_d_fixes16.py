"""Stage D fixes 16 (U-002): a display-only list of words before motion phrases (placeDropped). Move candidates are
unchanged; one-character words, demonstratives and time words are left out; the page offers the list with its
direction."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import annotation_suggest as ann  # noqa: E402
import viewer_editor  # noqa: E402

TEXT = "八幡を過ぎ、船橋へ出た。宿を立った。其処へ行き、紅葉の頃まで居た。頭からびしょ濡れになった。「本郷へ行く」"


def lists(text=TEXT, taken=()):
    sugg = {"moves": [[{"place": p} for p in taken]], "movesExtra": [[]], "placeDropped": [[]]}
    return ann._place_lists(text, sugg, 0, set())


def test_lists_words_before_motion_phrases_with_direction():
    drop = {x["place"]: x["kind"] for x in lists()["placeDropped"]}
    assert drop.get("八幡") == "to" and drop.get("船橋") == "to"


def test_leaves_out_short_demonstrative_time_and_quoted_words():
    words = [x["place"] for x in lists()["placeDropped"]]
    for w in ("宿", "其処", "紅葉の頃", "頭", "本郷"):
        assert w not in words


def test_does_not_repeat_move_candidates_and_is_capped():
    assert "八幡" not in [x["place"] for x in lists(taken=("八幡",))["placeDropped"]]
    many = "".join(f"甲{chr(0x4e00 + i)}村へ行き、" for i in range(30))
    assert len(lists(many)["placeDropped"]) == ann.MAX_PLACE_DROPPED


def test_dropped_ok_rules():
    assert ann._dropped_ok("停車場") and not ann._dropped_ok("家") and not ann._dropped_ok("何処")
    assert not ann._dropped_ok("其の日") and not ann._dropped_ok("人達")


def test_page_script_offers_the_list_with_direction():
    js = viewer_editor.EDITOR_JS
    assert "移動の言い回しの前の語" in js and "placeDropped" in js
    assert "anAddPlace(this.dataset.place,this.dataset.kind)" in js and "function anAddPlace(w,k)" in js

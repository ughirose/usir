"""Stage D U-002 (2026-12-17): the display-only lists take more motion cues (に泊る・を訪ねる・を上がる・をまわる, with
old kana spellings) and the place word list leaves out verbal nouns (上京する) and 心地. Move candidates are unchanged."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import annotation_suggest as ann  # noqa: E402


def lists(text, taken=()):
    sugg = {"moves": [[{"place": p} for p in taken]], "movesExtra": [[]], "placeDropped": [[]]}
    return ann._place_lists(text, sugg, 0, set())


def test_stay_visit_and_go_round_cues():
    text = "其夜は西岡村の旅籠に泊った。翌日は本郷の叔父をたづねた。渡舟を上がって、環礁の外側をまはった。"
    words = [x["place"] for x in lists(text)["placeDropped"]]
    for w in ("西岡村の旅籠", "本郷の叔父", "渡舟", "環礁の外側"):
        assert w in words


def test_place_words_leave_out_verbal_nouns_and_kokochi():
    words = ann.place_words("古河で帰京する人々。心地がした。停車場に着いた。", set(), set())
    assert "帰京" not in words and "心地" not in words and "停車場" in words


def test_move_candidates_unchanged_by_display_cues():
    scenes = [(0, "彼は旅籠に泊った。")]
    assert ann.moves(scenes, [], cap=None) == [[]]

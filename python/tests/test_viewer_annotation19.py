"""v19: recall of real moves (passing a place, Sino arrival verbs, lodging, へついた, に出で)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import annotation_suggest as ann  # noqa: E402


def places(text):
    return [(m["kind"], m["place"]) for m in ann.moves([(0, text)], [])[0]]


def test_passing_a_place():
    assert places("蘇州を経て、鍛冶橋を渡って帰った。")[:2] == [("to", "蘇州"), ("to", "鍛冶橋")]
    assert places("尾張町の交叉点を通りすぎて歩いた。") == [("to", "尾張町の交叉点")]
    assert places("長い審議を経て決まった。") == []


def test_arrival_verbs():
    assert places("一行は台南へ上陸した。") == [("to", "台南")]
    assert places("船は平野の港に到着した。") == [("to", "平野の港")]
    assert places("揚州で一泊した。") == [("to", "揚州")]
    assert places("夜、浄瑠璃寺へついた。") == [("to", "浄瑠璃寺")]
    assert places("彼はインド洋に出で、島を見た。") == [("to", "インド洋")]


def test_new_patterns_keep_the_actual_check_and_their_own_conditions():
    assert places("来月、台南へ上陸する予定だ。") == []
    assert places("横浜に入港しなかった。") == []
    assert places("啓吉はそっと席へついた。") == []
    assert places("そのまま帰路についた。") == []
    assert places("王は平和的な態度に出で、取引した。") == []


def test_existing_candidates_are_not_doubled():
    assert places("伊豆へ旅行した。") == [("to", "伊豆")]

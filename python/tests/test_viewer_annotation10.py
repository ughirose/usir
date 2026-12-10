"""Move candidates v10 (2026-12-10): Xの所へ行った, へ廻った・歩き出した, Xを訪れた (not a person), Xから飛び出した;
an animal with の子 as the topic (狸の子は), an adverb before the place (ヒョッコリ応接間・早速郵便局).
Synthetic text only; calibration values, thresholds and judging logic are not touched."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import annotation_suggest as A  # noqa: E402


def _places(text):
    return [m["place"] for m in A.moves([(0, text)], [])[0]]


def test_version():
    assert int(A.VERSION.rsplit(".v", 1)[1]) >= 10


@pytest.mark.parametrize("text, place", [
    ("渠は斑衣婆の所へ行った。", "斑衣婆の所"), ("池田は萩野を促して裏口の方へ廻った。", "裏口の方"),
    ("湯河は又新橋の方へ歩き出した。", "新橋の方"), ("津留木は平服で丸山家を訪れた。", "丸山家"),
    ("渡守は小屋から飛び出した。", "小屋"), ("徳市がヒョッコリ応接間から出て来た。", "応接間"),
    ("拾ったとき早速郵便局へ駆けつけた。", "郵便局"),
])
def test_v10_keeps(text, place):
    assert place in _places(text)


@pytest.mark.parametrize("text", ["狸の子は急いで外へ出て行った。", "彼はその友達を訪ねた。", "彼は杉山書記官を訪ねた。"])
def test_v10_drops(text):
    assert _places(text) == []

"""Move candidates v5 (2026-12-10): a nominalised move (帰ることに決めた・行くのを見合せ・帰る身・行く話・行く国道),
たらいい／ていたら and graduation from 帝大・文科 are dropped; a move under way (行く途中) and a perceived move
(帰るのを見た) stay. Synthetic text only; calibration values, thresholds and judging logic are not touched.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import annotation_suggest as A  # noqa: E402


def _places(text):
    return [m["place"] for m in A.moves([(0, text)], [])[0]]


def test_version():
    assert int(A.VERSION.rsplit(".v", 1)[1]) >= 5  # later versions keep the v5 rules


@pytest.mark.parametrize("text", [
    "ひとまず私も家へ帰ることに決めました。", "寄居へ行くのを見合せて、寺に寄った。".replace("、寺に寄った", ""),
    "新さんは東京へ帰る身だから。", "私達は郊外に行く話をした。", "坂は村から奥地へ行く国道にある。",
    "山へ登るのもいいことです。", "あたらしい町へはいるのは夜にかぎる。", "満洲に行くことさえできれば満足だ。",
    "ひとまず東京へ帰ったらいいと言われた。", "そのまま学校へ行っていたら、偉くなった。",
    "彼は帝大を出た癖に遊んでいる。", "文科を出て困る者が多かった。",
])
def test_v5_drops(text):
    assert _places(text) == []


@pytest.mark.parametrize("text, place", [
    ("秀麿はベルリンへ行く途中で、パリイに滞在した。", "ベルリン"),
    ("彼ははるばる本郷へ帰る途中、本を抱えていた。", "本郷"),
    ("葉子が妹と宿へ帰って来るのを見ると、一色が飛びついた。", "宿"),
    ("彼女が部屋へ入るのを見た。", "部屋"),
    ("部屋に入って行くのが厭だった。", "部屋"),
    ("牧場へ行ったことを覚えている。", "牧場"),
    ("帰ったら母がいた。家へ帰ったら母がいた。", "家"),
])
def test_v5_keeps(text, place):
    assert place in _places(text)

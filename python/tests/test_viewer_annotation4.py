"""Move candidates v4 (2026-12-10): the potential form in the negative, entering a school (enrolment), a purpose
before に (Xへ Yに行く), たび／ついで／方が多い, 行われる・行き渡る・着かえる and adverbial nouns (不意に・元気に) are dropped.
Synthetic text only; calibration values, thresholds and judging logic are not touched.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import annotation_suggest as A  # noqa: E402


def _places(text):
    return [m["place"] for m in A.moves([(0, text)], [])[0]]


def test_version():
    assert int(A.VERSION.rsplit(".v", 1)[1]) >= 4  # later versions keep the v4 rules


@pytest.mark.parametrize("text", [
    "彼は鎌倉へ行かれなかった。", "もう山へも行かれず、海へも出られない。", "私は東京へ帰れない。", "そこへは来られなかった。",
    "信輔は中学へはいった春、牧場へ行った。".replace("、牧場へ行った", ""), "やっと小学へ入った坊ちゃん。", "当時もう女学校へ上っていた信子。",
    "天理様へ御礼に行って来いと言われた。",  # v9: 銀座のスタジオへ撮影に行った keeps 銀座のスタジオ (test_viewer_annotation9)
    "峻は城跡へ登るたび、入江を見た。", "用事に町へ行ったついでに、草を摘んだ。", "家へ帰すよりも泊らせる方が多かった。",
    "それは簡単に行われた。", "注意が隅々まで行き渡っていた。", "家へ帰ると銘仙に着かえた。".replace("家へ帰ると", ""),
    "医者も元気に帰って行った。", "ああして不意に帰った。",
])
def test_v4_drops(text):
    assert _places(text) == []


@pytest.mark.parametrize("text, place", [
    ("峻は学校へ入って行った。", "学校"),  # physically entering: て行く
    ("子供が学校から帰って来た。それから学校へ行った。", "学校"),  # 学校へ行く is not enrolment
    ("彼は東京へ行った。", "東京"),
    ("鎌倉へ行かれた。", "鎌倉"),  # honorific, not the potential negative
    ("その日は自宅に帰った。", "自宅"),  # に with no へ before it
    ("銀座へ出て、本屋に寄った。", "本屋"),  # the へ is in another clause
    ("新橋へ着いた。", "新橋"),
])
def test_v4_keeps(text, place):
    assert place in _places(text)

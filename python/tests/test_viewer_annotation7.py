"""Move candidates v6/v7 (2026-12-10, recall): Xへ出る, place + positional noun, やって来る, 辿り着く,
乗り込む, へ近づく／でる, 家／門を出る, Xの中を出る, Xから帰る. Synthetic text only."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import annotation_suggest as A  # noqa: E402


def _places(text):
    return [m["place"] for m in A.moves([(0, text)], [])[0]]


def test_version():
    assert int(A.VERSION.rsplit(".v", 1)[1]) >= 7


@pytest.mark.parametrize("text, place", [
    ("自分はすぐ縁側へ出た。", "縁側"), ("自分は食事をしに茶の間へ行った。", "茶の間"),
    ("オレは部屋の前へ行った。", "部屋の前"), ("憲兵が病院へやって来た。", "病院"),
    ("彼は京の住居へ辿りついた。", "京の住居"), ("喬介は操縦室へ乗り込んだ。", "操縦室"),
    ("昨日、拾った場所へ近づいた。", "場所"), ("大納言はわが家をでた。", "家"),
    ("私は熊笹の中を出た。", "熊笹の中"), ("彼は門を出た。", "門"), ("彼は銀行から帰った。", "銀行"),
])
def test_v6_v7_keeps(text, place):
    assert place in _places(text)


@pytest.mark.parametrize("text", ["彼は母の方へ向いた。", "彼は仕事から帰ってきた。", "皆が参詣にやって来た。"])
def test_v6_v7_drops(text):
    assert _places(text) == []

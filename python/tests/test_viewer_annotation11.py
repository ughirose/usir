"""Move candidates v11 (2026-12-10): not a wish, a question, a condition or a denied plan; not a thing moving;
玄関迄, Xより来る, Xに賊が這入る, Xをおとずれる・見舞う, 部屋へ導かれた, Xの家に持ちゆく, 室から.
Synthetic text only; calibration values, thresholds and judging logic are not touched."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import annotation_suggest as A  # noqa: E402


def _places(text):
    return [m["place"] for m in A.moves([(0, text)], [])[0]]


def test_version():
    assert int(A.VERSION.rsplit(".v", 1)[1]) >= 11


@pytest.mark.parametrize("text, place", [
    ("智子は建物の玄関迄出て見た。", "建物の玄関"), ("赤島家に賊が這入って大金を奪った。", "赤島家"),
    ("久四郎は素早く室から飛び出した。", "室"), ("或るとき彼の部屋をおとずれた。", "彼の部屋"),
    ("竹馬を寡婦の家に持ちゆきて言った。", "寡婦の家"), ("助手を連れて新田家を見舞った。", "新田家"),
    ("二人は客の部屋へ導かれた。", "客の部屋"), ("彼は東京より帰った。", "東京"),
    ("宿へ着いたかと思うと眠ってしまった。", "宿"), ("何のために大阪へ行ったのか分からない。", "大阪"),
    ("この分では水が十日ぐらい続くだろうと思ってまた書斎へ帰った。", "書斎"),
])
def test_v11_keeps(text, place):
    assert place in _places(text)


@pytest.mark.parametrize("text", [
    "彼は刑事の傍を離れたくないと思っていた。", "あなた、湖水の方へ行ってごらんなされましたかと聞く。",
    "巴里まで辿りつきさえすれば困らない。", "早速郵便局へ駆けつける用意ではあるまいけれども、通帳を持っていた。",
    "柄がやっと二寸ばかり傷口から出ています。", "坑内から出る水は澄んでいた。", "女が政治の表面に出て来る。",
    "伯父は怪我の工合をたずねた。", "子路は孔子の門に入った。", "それ以来病院を見舞う気もしなかった。",
])
def test_v11_drops(text):
    assert _places(text) == []


def test_v12_thing_word_that_is_a_person_name_is_kept():
    people = [{"key": "yuki", "name": "雪", "aliases": []}]
    out = A.moves([(0, "秀麿は戸口を這入った雪を見た。")], people)[0]
    assert [m["place"] for m in out] == ["戸口"]

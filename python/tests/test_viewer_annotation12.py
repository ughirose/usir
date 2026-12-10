"""Move candidates v12 (2026-12-10): Xに出る for going-out places (外に出た・廊下に出て・川岸に出て), Xには行った,
a numeral inside a place name (六郷川尻の方 is not cut to 方), counter prefixes trimmed (一歩村の外 → 村の外).
Synthetic text only; calibration values, thresholds and judging logic are not touched."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import annotation_suggest as A  # noqa: E402


def _places(text):
    return [m["place"] for m in A.moves([(0, text)], [])[0]]


def test_version():
    assert int(A.VERSION.rsplit(".v", 1)[1]) >= 12


@pytest.mark.parametrize("text, place", [
    ("舟が六郷川尻の方へ廻って来た。", "六郷川尻の方"), ("彼は庸三の家を訪れた。", "庸三の家"),
    ("市助と共に川岸に出て、青蘆を分けた。", "川岸"), ("池田は帽子を冠って外に出た。", "外"),
    ("足音を忍ばせて廊下に出た。", "廊下"), ("銭湯には往って来た。", "銭湯"), ("一歩村の外へ出ると声が聞えた。", "村の外"),
    ("十五里の江戸へ出た。", "江戸"), ("敏子は風呂に出かけた。", "風呂"), ("忠州屋の門をくぐり酒を飲んだ。", "忠州屋の門"),
])
def test_v12_keeps(text, place):
    assert place in _places(text)


@pytest.mark.parametrize("text", [
    "辞令が官報に出た。", "彼は思いがけない行動に出た。", "青年は社会に出てしまった。", "試験に出る問題。",
    "聞く事ごとに意表に出たので黙った。", "良人の許から来た端書を見られた。", "女は外へは出ていなかった。", "誰もこの書斎へははいって来ない。",
])
def test_v12_drops(text):
    assert _places(text) == []

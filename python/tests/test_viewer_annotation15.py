"""Move candidates v15 (2026-12-10): Xへ V-て行く／来る for any verb (溯って行った・漕いで行った・運んで行った),
except verbs of things, light, sound, carrying and the mind (浮んで来た・響いて行った・持っていった・惹かれて行った);
へ避難した・引上げ・踊り出て. Synthetic text only; calibration values, thresholds and judging logic are not touched."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import annotation_suggest as A  # noqa: E402


def _places(text):
    return [m["place"] for m in A.moves([(0, text)], [])[0]]


def test_version():
    assert int(A.VERSION.rsplit(".v", 1)[1]) >= 15


@pytest.mark.parametrize("text, place", [
    ("私と兄とは渡舟を求めて上流の方へ溯って行った。", "上流の方"), ("私達は向岸の方へ漕いで行った。", "向岸の方"),
    ("甥を夜具のまま抱えて、母屋の方へ運んで行った。", "母屋の方"), ("生徒達がぞろぞろ表の方へ引上げ、路上に整列した。", "表の方"),
    ("男達が真中へ踊り出て乱舞となった。", "真中"), ("次兄達は母屋の方へ避難した。", "母屋の方"),
    ("警部は二人を導いて、台所へ連れて行った。", "台所"), ("糟谷はこの外手町へ越してきた。", "外手町"),
])
def test_v15_keeps(text, place):
    assert place in _places(text)


@pytest.mark.parametrize("text", [
    "眼の前へ浮んで来た。", "遠くの方へ響いて行った。", "水が足もとへ流れて来た。", "話は妙な方へ逸れて行った。",
    "女はさかずきを口元まで持っていった。", "彼女の心は渡の方へ惹かれて行った。", "灯取虫が蝋燭へ集って来た。",
    "追手の鯨波はもう間近まで寄せて来た。", "彼の夢想は次から次へと実現されて行った。",
])
def test_v15_drops(text):
    assert _places(text) == []

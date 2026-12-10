"""Move candidates v8 (2026-12-10, recall): an adverb between へ and the verb (ツカツカと入って), hiragana verbs
after へ (かえった・おりて), 外へ出た, Xを降りた (from; not a staircase), Xから … Yへ (from X), Xの前まで.
Synthetic text only; calibration values, thresholds and judging logic are not touched."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import annotation_suggest as A  # noqa: E402


def _moves(text):
    return [(m["kind"], m["place"]) for m in A.moves([(0, text)], [])[0]]


def test_version():
    assert int(A.VERSION.rsplit(".v", 1)[1]) >= 8


@pytest.mark.parametrize("text, move", [
    ("帆村は研究室の裡へツカツカと入って行った。", ("to", "研究室の裡")),
    ("彼は急いで家へ帰った。", ("to", "家")),
    ("おのぶは、そっと土間へおりてから、声を変えた。", ("to", "土間")),
    ("私は寺へかえると、雪駄を出した。", ("to", "寺")),
    ("とも子はパンを噛り外へ出た。", ("to", "外")),
    ("荻原が二階を降りたのは、朝であった。", ("from", "二階")),
    ("私が須田町でタクシーを降りた。", ("from", "タクシー")),
    ("自分は配電室から本屋の詰所へ戻る途中で見た。", ("from", "配電室")),
    ("オレは部屋の前まで走って行った。", ("to", "部屋の前")),
])
def test_v8_keeps(text, move):
    assert move in _moves(text)


@pytest.mark.parametrize("text", ["伯父は階段を下りて行った。", "お花は梯子を降りて行った。", "夏頃まで帰らなかった。".replace("帰らなかった", "来た")])
def test_v8_drops(text):
    assert _moves(text) == []

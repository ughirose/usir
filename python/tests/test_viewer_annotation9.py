"""Move candidates v9 (2026-12-10): Xへ Yに行く keeps X (the purpose Y stays dropped, v4), 駈出した・飛び出した,
に出て来た; Xをくぐる only for a gate-like X; an animal topic before the place is not a person's move.
Synthetic text only; calibration values, thresholds and judging logic are not touched."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import annotation_suggest as A  # noqa: E402


def _places(text):
    return [m["place"] for m in A.moves([(0, text)], [])[0]]


def test_version():
    assert int(A.VERSION.rsplit(".v", 1)[1]) >= 9


@pytest.mark.parametrize("text, place", [
    ("私は温泉地へ遊びに出かけた。", "温泉地"), ("銀座のスタジオへ撮影に行った帰りだった。", "銀座のスタジオ"),
    ("私は前のめりに木戸口へ駈出した。", "木戸口"), ("子供は庭へ飛び出した。", "庭"),
    ("父は東京に出て来て働いた。", "東京"), ("彼は大門をくぐった。", "大門"),
])
def test_v9_keeps(text, place):
    assert place in _places(text)


@pytest.mark.parametrize("text", ["父は銃火をくぐった。", "雀は樋竹の中へ這入った。", "犬が庭へ出た。"])
def test_v9_drops(text):
    assert _places(text) == []

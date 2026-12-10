"""Move candidates v16 (2026-12-11): in a scene over the limit of 6, a candidate that another one covers is dropped
before the cut. Synthetic data only; calibration values, thresholds and judging logic are not touched."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import annotation_suggest as A  # noqa: E402


def _m(place, kind="to", subject=None):
    return {"kind": kind, "place": place, "subject": subject}


def _places(row):
    return [m["place"] for m in A._drop_redundant(row)[:A.MAX_MOVES_PER_SCENE]]


FILL = [_m(p) for p in ("銀行", "公園", "病院", "市場", "工場")]


def test_version_and_limit():
    assert int(A.VERSION.rsplit(".v", 1)[1]) >= 16
    assert A.MAX_MOVES_PER_SCENE == 6


def test_bare_word_gives_way():
    row = [_m("部屋"), _m("彼女の部屋")] + FILL  # 7
    assert _places(row) == ["彼女の部屋", "銀行", "公園", "病院", "市場", "工場"]


def test_within_limit_unchanged():
    row = [_m("部屋"), _m("彼女の部屋")] + FILL[:4]  # 6
    assert A._drop_redundant(row) == row


def test_only_as_many_as_needed():
    row = [_m("部屋"), _m("彼女の部屋"), _m("庭"), _m("父の庭")] + FILL[:3]  # 7: one drop is enough
    assert _places(row) == ["部屋", "彼女の部屋", "父の庭", "銀行", "公園", "病院"]  # the later bare 庭 goes
    assert len(A._drop_redundant(row)) == 6


def test_same_place_keeps_the_one_with_a_subject():
    row = [_m("寺"), _m("寺", subject="a")] + FILL
    out = A._drop_redundant(row)
    assert out[0] == _m("寺", subject="a") and len(out) == 6


def test_different_things_stay():
    for pair in ([_m("父の部屋"), _m("母の部屋")], [_m("部屋"), _m("彼女の部屋", kind="from")],
                 [_m("寺", subject="a"), _m("寺", subject="b")], [_m("部屋", subject="a"), _m("彼女の部屋", subject="b")],
                 [_m("前"), _m("門の前")]):
        row = pair + FILL
        assert A._drop_redundant(row) == row


def test_through_moves():
    text = "".join(f"{p}へ行った。" for p in ("部屋", "銀行", "公園", "病院", "市場", "彼女の部屋", "工場"))
    got = [m["place"] for m in A.moves([(0, text)], [])[0]]
    assert got == ["銀行", "公園", "病院", "市場", "彼女の部屋", "工場"]

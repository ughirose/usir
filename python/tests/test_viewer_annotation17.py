"""Move candidates v17 (2026-12-11): drop moves that only occupy slots of the per-scene limit — a plan stated with a
reservation, school attendance, a description of the lie of the land and set phrases of the 気に入る kind.
Synthetic text only; calibration values, thresholds, judging logic and the limit of 6 are not touched."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import annotation_suggest as A  # noqa: E402


def _places(text):
    return [m["place"] for m in A.moves([(0, text)], [])[0]]


def test_version():
    assert int(A.VERSION.rsplit(".v", 1)[1]) >= 17


@pytest.mark.parametrize("text", [
    "また田舎へかえるのだけれども、切符がない。",
    "来週は京都へ行くんですが、支度がまだだ。",
    "女子大に行つているお嬢さんが二人。",
    "たまには山を越して隣国へ通った人もある。",
    "川を渡って東岸に出るかの外には路も無い。",
    "下流へ行けば、やがて広い街道へ出るのだ。",
    "その着物がお眼鏡に入ったらしい。",
])
def test_dropped(text):
    assert _places(text) == []


@pytest.mark.parametrize("text, place", [
    ("田舎へ帰ったのだけれど、誰もいなかった。", "田舎"),
    ("茶の間へ行くと、膳が出ている。", "茶の間"),
    ("彼は大学へ行って教授に会った。", "大学"),
    ("道は暗かったが、急いで宿へ帰った。", "宿"),
    ("駅へ行けば会えると聞き、すぐ駅へ向かった。", "駅"),
])
def test_kept(text, place):
    assert place in _places(text)

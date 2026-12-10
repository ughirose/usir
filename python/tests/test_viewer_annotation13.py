"""Move candidates v13 (2026-12-10): へ進んだ・歩み寄った・通った, Xに上った for high places, 都に出られた, 庭から,
Xのなか／そば／まえ (hiragana position words); not a wish after the comma, not a container (手のなか・封筒のなか).
Synthetic text only; calibration values, thresholds and judging logic are not touched."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import annotation_suggest as A  # noqa: E402


def _places(text):
    return [m["place"] for m in A.moves([(0, text)], [])[0]]


def test_version():
    assert int(A.VERSION.rsplit(".v", 1)[1]) >= 13


@pytest.mark.parametrize("text, place", [
    ("彼が飄然とこの屋上庭園に上ってきた。", "屋上庭園"), ("童子はしょんぼり庭から出られました。", "庭"),
    ("須利耶さまは都に出られた。", "都"), ("保吉は大股に中尉の側へ歩み寄った。", "中尉の側"),
    ("保吉は長廊下を新しい会葬者席へ通った。", "会葬者席"), ("校長はおもむろに少佐の寝棺の前へ進んだ。", "寝棺の前"),
    ("峻は窓を離れて部屋のなかへ這入った。", "部屋のなか"), ("この温泉地へ来て、一週間目には、まったくのんきになっていた。", "温泉地"),
    ("家へ帰ったが、眠りたかった。", "家"),
])
def test_v13_keeps(text, place):
    assert place in _places(text)


@pytest.mark.parametrize("text", [
    "その事が話題に上った。", "話は食膳に上った。", "交渉は次の段階へ進んだ。", "長友先生は東京に出て、音楽家になりたい。",
    "勝子は峻の手のなかへ手を入れた。", "一羽のからすが浜のほうへ飛んで行った。", "その匕首が柄際までズブッと通ってしまった。",
    "明日の遠泳会にも出られそうでない。",
])
def test_v13_drops(text):
    assert _places(text) == []

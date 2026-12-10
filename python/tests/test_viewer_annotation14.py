"""Move candidates v14 (2026-12-10): へ漕ぎ出した・押し上がった・飛び込んだ・曲った・隠れた・移転した・忍び入った,
銀座へ出、, 甲板の上に出て, 貴賓席に上り込んで, 寺を引き払って, 大川の真ん中, 戦争以来伊東 → 伊東;
not 断片に帰する, not 右・彼方此方・横道. Synthetic text only; calibration values, thresholds and judging logic are not touched."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import annotation_suggest as A  # noqa: E402


def _places(text):
    return [m["place"] for m in A.moves([(0, text)], [])[0]]


def test_version():
    assert int(A.VERSION.rsplit(".v", 1)[1]) >= 14


@pytest.mark.parametrize("text, place", [
    ("一艘の花見船が大川の真ん中へ漕ぎ出した。", "大川の真ん中"), ("一隊が庭の芝生へ押し上がりました。", "庭の芝生"),
    ("男は夜毎に女の命じる邸宅へ忍び入りました。", "邸宅"), ("ある晩甲板の上に出て、一人で星を眺めていた。", "甲板の上"),
    ("思い切って海の中へ飛び込んだ。", "海の中"), ("三友館の二階の貴賓席に上り込んで居た。", "二階の貴賓席"),
    ("代地河岸を柳橋の方へ曲って行った。", "柳橋の方"), ("やがて静かに障子の蔭へ隠れて了った。", "障子の蔭"),
    ("急に私は寺を引き払って田端の方へ移転した。", "寺"), ("急に私は寺を引き払って田端の方へ移転した。", "田端の方"),
    ("有楽町で途中下車して銀座へ出、茶を買った。", "銀座"), ("戦争以来伊東へ疎開している彫刻家がいる。", "伊東"),
])
def test_v14_keeps(text, place):
    assert place in _places(text)


@pytest.mark.parametrize("text", [
    "無意味なる断片に帰する。", "無茶苦茶に彼方此方へ駈け廻る。", "小島町の先を右へ右へと進んだ。", "話は横道へ曲った。",
    "その石が池の中へ隠れた。", "やがて日は西へ落ちた。",
])
def test_v14_drops(text):
    assert _places(text) == []

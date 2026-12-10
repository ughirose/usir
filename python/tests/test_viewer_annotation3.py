"""Move candidates v3 (2026-12-09): habitual and simile moves are dropped.

  - a habit adverb (いつも・しばしば・毎日 …, not いつもの) in the clause before the place, with no verb between them;
  - ては・ことが多い・のが常 after the verb, and a conditional と followed by a habit adverb (はいると、いつも);
  - こと(が|も) + habit adverb + ある later in the sentence;
  - a simile right after the verb (往ったような・入ったように).
Rules that were measured and rejected (たり・よく・a habit adverb anywhere in the sentence・まるで before the place)
must keep the move. Synthetic text only; calibration values, thresholds and judging logic are not touched.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import annotation_suggest as A  # noqa: E402


def _places(text):
    return [m["place"] for m in A.moves([(0, text)], [])[0]]


def test_version():
    assert int(A.VERSION.rsplit(".v", 1)[1]) >= 3  # later versions keep the v3 rules


@pytest.mark.parametrize("text", [
    "私はいつも奥へ這入った。",
    "彼はしばしば庭を出て行った。",
    "朝子は毎日役所へ行った。",
    "表は公園へ行ってはお玉さんを誘い出した。",
    "要領だけ言って奥へ這入ることが多かった。",
    "それにこの廓町へはいると、いつもからだが震えた。",
    "若い人を誘って小料理屋へ入って、料理を食べることもたびたびあった。",
    "とんと山奥へでも往ったようで物寂しい。",
    "奥山へはいったような静けさがあった。",
    "風船玉が雲へ入ったように、もうどうにもならない。",
    "監獄へ行く罪人のような戦慄を覚えた。",
])
def test_habitual_and_simile_moves_are_dropped(text):
    assert _places(text) == []


@pytest.mark.parametrize("text, place", [
    ("庸三はいつもの小間にいたが、二階座敷へ行ってみた。", "二階座敷"),  # いつもの
    ("門を出ていつも取り次いでくれている電話室へ入って行った。", "電話室"),  # verb between adverb and place
    ("いつも中の間にいた、姉も田舎へ帰ってしまった。", "田舎"),  # another clause
    ("家へ帰って書斎へ入ると、医者にいつものように来てもらった。", "書斎"),  # adverb later, not after と
    ("表はそわそわと階下へ降りたり上ったりしていた。", "階下"),  # たり (rejected rule)
    ("どんな家へ入って行ったかは、よく見極められなかった。", "家"),  # よく (rejected rule)
    ("まるで内輪の人のようになって、青年も部屋へ来ていた。", "部屋"),  # まるで before (rejected rule)
    ("峻は城へ登った。", "城"),
])
def test_actual_moves_stay(text, place):
    assert place in _places(text)


def test_built_in_rules_unchanged_for_v2_cases():
    assert _places("その日は東京へ行こうと思った。") == []
    assert _places("「東京へ行った」と言った。") == []
    assert _places("その日は東京へ行った。") == ["東京"]

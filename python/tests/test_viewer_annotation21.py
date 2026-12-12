"""v21: which candidates stay when a scene has more than MAX_MOVES_PER_SCENE."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import annotation_suggest as ann  # noqa: E402

SIX = "男は大阪へ行った。神戸へ行った。京都へ行った。奈良へ行った。広島へ行った。長崎へ行った。"
NAMES = ["大阪", "神戸", "京都", "奈良", "広島", "長崎"]


def places(text):
    return [m["place"] for m in ann.moves([(0, text)], [])[0]]


def test_cap_value_and_version():
    assert ann.MAX_MOVES_PER_SCENE == 6
    assert ann.VERSION == "annotation_suggest.v21"


def test_at_or_under_the_cap_nothing_changes():
    assert places("兄の傍へ行った。東京へ行く要事が出来た。大阪へ行った。大阪へ男は行った。")[:3] == ["兄の傍", "東京", "大阪"]
    assert places(SIX) == NAMES


def test_without_doubts_the_first_six_stay():
    assert places(SIX + "福岡へ行った。") == NAMES


def test_doubtful_candidates_go_last_and_order_is_by_position():
    for first in ("東京へ行く要事が出来た。", "東京へ行ったり遊んだりした。", "東京へ行ったかも知れぬ。", "兄の傍へ行った。", "北へ行った。"):
        assert places(first) and places(first + SIX) == NAMES, first
    assert places("東京へ行く要事が出来た。" + SIX[:-len("長崎へ行った。")]) == ["東京"] + NAMES[:5]


def test_real_moves_are_not_doubted():
    for s in ("東京へ行った。", "東京へ行く。", "東京へ行く時、雨が降った。", "門の外へ出でたり。", "東京から来た人に会った。"):
        row = ann.moves([(0, s)], [])[0]
        assert row, s
        end = s.index(row[0]["place"]) + len(row[0]["place"]) + (3 if "から" in s else 2)
        assert ann.cap_doubts(s, row[0], end) == set(), s


def test_the_same_place_again_goes_last():
    row = [{"kind": "to", "place": p, "offset": i} for i, p in enumerate(["大阪", "大阪", "神戸", "京都", "奈良", "広島", "長崎"])]
    assert [m["place"] for m in ann.cap_moves("。" * 40, row, {id(m): 20 for m in row})] == NAMES

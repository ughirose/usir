"""v20: recall of real moves (へ抜ける・折れる・赴く・引き返す, walking a path, getting on a vehicle, staying the night,
a place name with に出る, a listed pair with を経て, and Xから before these)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import annotation_suggest as ann  # noqa: E402


def places(text):
    return [(m["kind"], m["place"]) for m in ann.moves([(0, text)], [])[0]]


def test_version():
    assert ann.VERSION == "annotation_suggest.v20"


def test_he_verbs_and_the_start_before_them():
    assert places("彼は円山公園から知恩院の前へ抜けた。") == [("from", "円山公園"), ("to", "知恩院の前")]
    assert places("彼は旅館へ引返した。") == [("to", "旅館")]
    assert places("林はチャタムへ赴いた。") == [("to", "チャタム")]
    assert places("彼女は二階へあがって行った。") == [("to", "二階")]


def test_path_vehicle_and_lodging():
    assert places("彼は神楽坂を登って帰った。") == [("to", "神楽坂")]
    assert places("彼は暗い坂道を降りて行った。") == []  # v8: a path walked down is not a candidate
    assert places("彼は東の廊下を通った。") == [("to", "東の廊下")]
    assert places("彼女は町角からタクシーに乗った。") == [("from", "町角"), ("to", "タクシー")]
    assert places("その夜は老人の家に泊った。") == [("to", "老人の家")]


def test_place_name_with_ni_de_and_a_listed_pair():
    assert places("彼は大阪に出て、三日いた。") == [("to", "大阪")]
    assert places("それから西宮、兵庫を経て帰った。") == [("to", "西宮"), ("to", "兵庫")]
    assert places("長い審議、討論を経て決まった。") == []  # neither looks like a place


def test_conditions_of_the_new_patterns():
    assert places("彼は調子に乗った。") == []  # not a vehicle
    assert places("彼は相談に乗った。") == []
    assert places("町を西へ折れて歩いた。") == []  # a direction
    assert places("宿屋に泊るのに金が要る。") == []  # not a stay that happened
    assert places("こんな男が日本にも出て来た。") == []  # appeared
    assert places("「タクシーに乗ってくれ」と言った。") == []  # speech
    assert places("彼は汽車に乗らなかった。") == []  # denied

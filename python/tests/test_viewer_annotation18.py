"""v18: time / thing words read as places, and routines told in the non-past."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import annotation_suggest as ann  # noqa: E402


def places(text):
    return [(m["kind"], m["place"]) for m in ann.moves([(0, text)], [])[0]]


def test_time_state_and_book_words_are_not_places():
    assert places("土曜日の午後から出かけた。") == []
    assert places("花の満開に行き合わせた。") == []
    assert places("絵本から抜け出した。") == []


def test_time_word_is_cut_from_the_place():
    assert places("明くる日上本町へ出かけた。") == [("to", "上本町")]
    assert places("夕方宿へ帰った。") == [("to", "宿")]


def test_bathing_is_not_a_move_but_the_bath_house_is():
    assert places("風呂へはいって鬚を剃った。") == []
    assert places("風呂を出た。") == []
    assert places("夕方、風呂から帰った。") == [("from", "風呂")]
    assert places("風呂へ行った。") == [("to", "風呂")]


def test_routine_told_in_the_non_past():
    assert places("毎朝ゴスは朝食を済ますと、二階へ上って行く。") == []
    assert places("彼は毎日いそいで会社から帰る。") == []


def test_routine_named_once_covers_the_following_sentences():
    text = "散歩は大抵道筋が極まっていた。坂を降りて、池の北側へ廻る。それから境内に這入る。"
    assert places(text) == []


def test_run_ends_at_a_past_sentence_or_a_particular_day():
    assert places("道筋は極まっていた。その人は来なかった。私は駅へ行く。") == [("to", "駅")]
    assert places("道筋は極まっていた。ある日、私は駅へ行く。") == [("to", "駅")]


def test_past_events_and_unmarked_present_tense_stay():
    assert places("毎日待っていたが、私は駅へ行った。") == [("to", "駅")]
    assert places("食堂を出て、牛込まで歩く。") == [("from", "食堂"), ("to", "牛込")]
    assert places("毎日の記録を持って、研究室へ行く。") == [("to", "研究室")]


def test_one_temita_is_an_event_two_are_a_habit():
    assert places("纏向山のほうへも往ってみたりしました。") == [("to", "纏向山のほう")]
    assert places("支那へ行ってみたり、欧洲へ行ってみたりした。") == []

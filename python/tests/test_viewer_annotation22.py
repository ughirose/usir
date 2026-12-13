"""v22 (U-007): a candidate never used the way a person is gets `doubtful`; the candidate set is unchanged."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import annotation_suggest as ann  # noqa: E402

TEXT = "トロッコは走った。" * 6 + "ジャネットは笑った。ジャネットは歩いた。" * 3 + "お星さまが光る。お星さまは遠い。お星さまを見た。"


def marks(text):
    return {c["name"]: bool(c.get("doubtful")) for c in ann.person_candidates(text)}


def test_things_are_marked_and_people_are_not():
    m = marks(TEXT)
    assert m["トロッコ"] and m["お星さま"]
    assert not m["ジャネット"]


def test_a_person_use_removes_the_mark():
    assert not marks(TEXT + "「急げ」トロッコは言った。")["トロッコ"]
    assert not marks(TEXT + "お星さまは「こんばんは」と言いました。")["お星さま"]


def test_mark_reaches_the_edit_form():
    scenes = [{"span": {"start": 0, "end": len(TEXT)}}]
    sugg = ann.suggest(TEXT, scenes)
    people = {p["name"]: p for p in ann.edit_payload(TEXT, scenes, sugg, [False])["people"]}
    assert people["トロッコ"]["doubtful"] is True and people["ジャネット"]["doubtful"] is False

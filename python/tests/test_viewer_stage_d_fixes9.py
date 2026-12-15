"""Stage D fixes 9: place-like words that no move candidate covers are offered on request (U-002); people flagged as
possibly not persons are grouped apart in the candidate list (U-007). Extraction rules and the candidate set are
unchanged. The page script is run with node."""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import annotation_suggest as ann  # noqa: E402
import viewer_editor  # noqa: E402

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="node is not installed")

TEXT = "彼は東京へ行った。それから博物館の前を通り、隅田川の橋を眺めた。「箱根の山は高い」と彼は言った。道具を持って町を出た。"


def scene_payload(text):
    scenes = [{"span": {"start": 0, "end": len(text)}}]
    sugg = ann.suggest(text, scenes, [])
    return sugg, ann.edit_payload(text, scenes, sugg, [False])["scenes"][0]


def test_place_words_list_uncovered_places_outside_quotes():
    sugg, scene = scene_payload(TEXT)
    words = scene["placeWords"]
    assert "博物館" in words and "隅田川の橋" in words
    assert "東京" not in words  # already a move candidate
    assert not any("箱根" in w for w in words)  # inside a quotation
    assert "道" not in words and "町" not in words  # one character, or part of a longer word (道具)


def test_place_words_do_not_change_moves_or_their_order():
    sugg, scene = scene_payload(TEXT)
    assert [m["place"] for m in scene["moves"]] == [m["place"] for m in sugg["moves"][0]]
    assert [m["place"] for m in scene["movesExtra"]] == [m["place"] for m in sugg["movesExtra"][0]]


def test_place_words_are_unique_ordered_and_capped():
    text = "".join(f"第{n}の{name}を見た。" for n, name in enumerate(["博物館", "図書館", "美術館", "体育館"] * 6)) 
    words = scene_payload(text)[1]["placeWords"]
    assert len(words) == len(set(words)) and len(words) <= ann.MAX_PLACE_WORDS


def run(source):
    out = subprocess.run([NODE, "-e", source], capture_output=True, text=True, encoding="utf-8", check=True).stdout
    return json.loads(out)


def fn(name):
    m = re.search(rf"^function {name}\(.*?(?=^(?:function|var|document)\b|\Z)", viewer_editor.EDITOR_JS, re.M | re.S)
    assert m, f"{name} is not in the page script"
    return m.group(0)


@needs_node
def test_doubtful_candidates_are_grouped_apart_and_filtered():
    people = [{"key": "cand:a", "name": "アリス", "aliases": []},
              {"key": "cand:b", "name": "トロッコ", "aliases": [], "doubtful": True},
              {"key": "cand:c", "name": "お星さま", "aliases": ["お月さま"], "doubtful": True},
              {"key": "k1", "name": "太郎", "aliases": [], "confirmed": True}]
    src = fn("anCandGroups") + f"console.log(JSON.stringify(anCandGroups({json.dumps(people)}, q)));"
    names = lambda g: [[p["name"] for p in g["likely"]], [p["name"] for p in g["doubtful"]]]  # noqa: E731
    assert names(run("var q='';" + src)) == [["アリス"], ["トロッコ", "お星さま"]]
    assert names(run("var q='月';" + src)) == [[], ["お星さま"]]


def test_page_script_offers_place_words_and_the_doubtful_group():
    js = viewer_editor.EDITOR_JS
    assert "抽出されていない場所らしい語" in js and "placeWords" in js and "anAddPlace" in js
    assert "人物でない可能性（" in js

"""Stage D fixes 8: a person named once and not as a subject starts unchecked (U-007); a selected itinerary adds one
move per place (U-002). Extraction rules and candidates are unchanged. The page script is run with node."""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import viewer_editor  # noqa: E402

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node is not installed")


def fn(name):
    """The source of one top-level function of the page script (up to the next top-level declaration)."""
    m = re.search(rf"^function {name}\(.*?(?=^(?:function|var|document)\b|\Z)", viewer_editor.EDITOR_JS, re.M | re.S)
    assert m, f"{name} is not in the page script"
    return m.group(0)


def run(source):
    out = subprocess.run([NODE, "-e", source], capture_output=True, text=True, encoding="utf-8", check=True).stdout
    return json.loads(out)


def split(selected):
    return run(fn("anSplitPlaces") + f"console.log(JSON.stringify(anSplitPlaces({json.dumps(selected)})));")


def test_single_non_subject_people_start_unchecked():
    scene = {"present": ["a", "b", "c", "cand:x"], "quoted": ["c"], "single": ["b"]}
    src = "function anConfIds(){return {a:1,b:1,c:1};}" + fn("anCandPresent")
    assert run(src + f"console.log(JSON.stringify(anCandPresent({json.dumps(scene)})));") == ["a"]


def places(selected):
    return [(p["place"], p["kind"]) for p in split(selected)]


def test_itinerary_is_split_into_places():
    assert places("東京から京都、大阪を経て神戸まで") == [
        ("東京", "from"), ("京都", "to"), ("大阪", "to"), ("神戸", "to")]
    assert places("仙台→盛岡・青森") == [("仙台", "to"), ("盛岡", "to"), ("青森", "to")]


def test_one_place_and_names_with_separators_stay_whole():
    assert places("東京") == [("東京", "to")]
    assert places("サン・ピエトロ") == [("サン・ピエトロ", "to")]
    assert places("からす森") == [("からす森", "to")]
    assert places("、、") == []

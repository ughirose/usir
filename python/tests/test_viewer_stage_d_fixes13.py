"""Stage D fixes 13 (U-007): person candidates can be picked and rejected together. Nothing is picked at first,
the narrator candidate and confirmed people are never picked, and the extraction rules are unchanged.
The page script is run with node."""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import ledger_edit  # noqa: E402
import viewer_editor  # noqa: E402

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="node is not installed")

PEOPLE = [{"key": "cand:a", "name": "アリス", "aliases": []},
          {"key": "cand:b", "name": "トロッコ", "aliases": [], "doubtful": True},
          {"key": "cand:c", "name": "お星さま", "aliases": ["お月さま"], "doubtful": True},
          {"key": "cand:語り手", "name": "語り手", "aliases": [], "doubtful": True},
          {"key": "k1", "name": "太郎", "aliases": [], "confirmed": True}]


def run(source):
    out = subprocess.run([NODE, "-e", source], capture_output=True, text=True, encoding="utf-8", check=True).stdout
    return json.loads(out)


def fn(name):
    m = re.search(rf"^function {name}\(.*?(?=^(?:function|var|document)\b|\Z)", viewer_editor.EDITOR_JS, re.M | re.S)
    assert m, f"{name} is not in the page script"
    return m.group(0)


def prelude(picked):
    return (f"var AN={{people:{json.dumps(PEOPLE, ensure_ascii=False)}}},AN_NARR='cand:語り手',"
            f"anRej={json.dumps({k: 1 for k in picked})};")


@needs_node
def test_nothing_is_picked_at_first():
    m = re.search(r"var AN_NARR='cand:語り手',anRej=\{\};", viewer_editor.EDITOR_JS)
    assert m, "anRej must start empty"
    assert run(prelude([]) + fn("anPicked") + "console.log(JSON.stringify(anPicked()));") == []


@needs_node
def test_picked_candidates_become_one_rejected_op_each():
    src = prelude(["cand:b", "cand:c", "cand:語り手", "k1"]) + fn("anPicked") + fn("anRejectOps") + \
        "console.log(JSON.stringify(anRejectOps(anPicked())));"
    ops = run(src)
    assert [o["fields"]["name"] for o in ops] == ["トロッコ", "お星さま"]  # narrator and confirmed are left out
    for o in ops:
        assert o["op"] == "upsert" and o["kind"] == "character" and o["id"] is None
        assert o["fields"]["status"] == "rejected" and o["fields"]["id"] == ""
    assert ops[1]["fields"]["aliases"] == ["お月さま"]


@needs_node
def test_rejected_ops_apply_together_with_auto_ids():
    ops = run(prelude(["cand:b", "cand:c"]) + fn("anPicked") + fn("anRejectOps") +
              "console.log(JSON.stringify(anRejectOps(anPicked())));")
    doc = ledger_edit.LedgerDoc.__new__(ledger_edit.LedgerDoc)
    doc.data = {"characters": [{"id": "p01", "name": "太郎", "status": "confirmed"}], "entries": []}
    res = ledger_edit.apply_ops(doc, ops)
    assert res["ok"], res
    added = doc.data["characters"][1:]
    assert [(c["name"], c["status"]) for c in added] == [("トロッコ", "rejected"), ("お星さま", "rejected")]
    assert len({c["id"] for c in doc.data["characters"]}) == 3


def test_page_script_offers_the_bulk_reject():
    js = viewer_editor.EDITOR_JS
    assert "anRejectPicked" in js and "この中をすべて選ぶ" in js and "選んだ候補を人物ではない（却下）" in js
    assert "edPostOps(anRejectOps(ps)" in js


# U-002 (fixes13): the place-word list also takes 場・室・堀・沼 and shows up to 20 words; move rules are unchanged.
import annotation_suggest as ann  # noqa: E402


def test_place_words_take_the_added_suffixes():
    text = "彼は停車場を出た。茶の室に入り、横堀の端を歩いて、津田沼で降りた。立場の話をした。"
    words = ann.place_words(text, set(), set())
    for w in ("停車場", "茶の室", "横堀", "津田沼"):
        assert w in words, (w, words)


def test_place_word_suffixes_do_not_change_the_move_rules():
    assert "場" not in ann._GEO_SUFFIX and "沼" not in ann._GEO_SUFFIX
    assert ann.MAX_PLACE_WORDS == 20

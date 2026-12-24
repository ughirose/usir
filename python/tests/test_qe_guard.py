"""Tests for the over-editing QE guard PoC (DEV-87)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

VIEWER = Path(__file__).resolve().parents[2] / "scripts" / "viewer"
sys.path.insert(0, str(VIEWER))

from qe_guard import assess_edit, split_sentences  # noqa: E402

BASE = "彼は駅へ行った。田中は三人の客を待っていた。雨が静かに降っていた。"


def checks(result):
    return {f["check"] for f in result["findings"]}


def test_identical_and_empty_text_pass():
    assert assess_edit(BASE, BASE)["verdict"] == "pass"
    assert assess_edit("", "")["verdict"] == "pass"
    assert assess_edit("", "雨が降った。")["verdict"] != "pass"
    assert assess_edit("雨が降った。", "")["verdict"] != "pass"


def test_single_typo_fix_passes():
    broken = BASE.replace("静かに", "静かにに")
    assert assess_edit(broken, BASE, [split_sentences(broken)[2]])["verdict"] == "pass"


def test_change_outside_allowed_span_blocks():
    first = split_sentences(BASE)[0]
    r = assess_edit(BASE, BASE.replace("雨", "雪"), [first])
    assert r["verdict"] == "block" and "out_of_scope" in checks(r)
    inside = assess_edit(BASE, BASE.replace("駅", "町"), [first])
    assert "out_of_scope" not in checks(inside)


def test_insert_at_span_boundary_is_inside():
    s, e = split_sentences(BASE)[0]
    r = assess_edit(BASE, BASE[:e] + "そして" + BASE[e:], [(s, e)])
    assert "out_of_scope" not in checks(r)


@pytest.mark.parametrize("old,new,check", [
    ("行った", "行かなかった", "negation"),
    ("三人", "五人", "number"),
    ("田中", "佐藤", "proper_noun"),
])
def test_meaning_changes_block(old, new, check):
    r = assess_edit(BASE, BASE.replace(old, new))
    assert r["verdict"] == "block" and check in checks(r)


def test_sentence_add_delete_and_ending_are_review_checks():
    assert "sentence_deleted" in checks(assess_edit(BASE, BASE.replace("雨が静かに降っていた。", "")))
    assert "sentence_added" in checks(assess_edit(BASE, BASE + "空は暗い。"))
    assert "ending" in checks(assess_edit("雨が降った。", "雨が降ったのだ。"))


def test_respelling_is_detected_by_reading():
    assert "respelling" in checks(assess_edit("静かな所に居る。", "静かなところに居る。"))


def test_crlf_and_span_offsets_and_surrogates():
    before = "𠮷野は笑った。\r\n雨が降った。\r\n風が吹いた。"
    start = before.index("風")
    same = before.replace("\r\n", "\n")
    assert assess_edit(before, same)["verdict"] == "pass"
    r = assess_edit(before, same.replace("風", "嵐"), [(start, len(before))])
    assert "out_of_scope" not in checks(r)
    r = assess_edit(before, same.replace("𠮷", "吉"), [(start, len(before))])
    assert "out_of_scope" in checks(r)


def test_invalid_span_is_rejected():
    with pytest.raises(ValueError):
        assess_edit("雨。", "雪。", [(0, 99)])


def test_deterministic_and_cli_exit_code(tmp_path):
    after = BASE.replace("三人", "五人")
    assert assess_edit(BASE, after) == assess_edit(BASE, after)
    b, a = tmp_path / "b.txt", tmp_path / "a.txt"
    b.write_text(BASE, encoding="utf-8")
    a.write_text(after, encoding="utf-8")
    p = subprocess.run([sys.executable, str(VIEWER / "qe_guard.py"), "--before", str(b), "--after", str(a)],
                       capture_output=True, text=True, encoding="utf-8")
    assert p.returncode == 2 and json.loads(p.stdout)["verdict"] == "block"

"""Decisions of 2026-12-25 (DEV-124, docs/viewer/data_conventions.md section 7).

1. A rejected candidate comes back when its sentence changes, even by one character. This is the specification, not a
   miss: a tolerant match would hide candidates nobody judged. Do not relax these tests to make a tolerant match pass.
2. The two bundled works that lost characters at import stay as they are, so that past measurements stay comparable.
"""
from __future__ import annotations

import hashlib
import sys
from functools import lru_cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
VIEWER = ROOT / "scripts" / "viewer"
sys.path.insert(0, str(VIEWER))

import annotation_suggest as asug  # noqa: E402
import build_items  # noqa: E402
import negative_ledger as nl  # noqa: E402

LEDGER = ROOT / "docs" / "viewer" / "real_negative_ledger.jsonl"
EDITS = {
    "add": lambda s: s + "、",
    "delete": lambda s: s[:-1],
    "replace": lambda s: s[:-1] + ("！" if s[-1] != "！" else "？"),
}
each_edit = pytest.mark.parametrize("edit", EDITS.values(), ids=EDITS.keys())


@lru_cache(maxsize=None)
def _entries() -> tuple:
    return tuple(nl.load_entries(LEDGER))


@lru_cache(maxsize=None)
def _rules(work: str):
    return nl.compile_exclusions(list(_entries()), work=work)


def _active(target_type: str) -> list[dict]:
    gone = {e.get("supersedes_id") for e in _entries()}
    return [e for e in _entries() if e["kind"] == "rejection" and e["target_type"] == target_type and e["id"] not in gone]


@lru_cache(maxsize=None)
def _rejected_moves() -> tuple:
    """(work, candidate) for every move the real ledger excludes from the current texts."""
    out = []
    for w in sorted({e["work"] for e in _active("move")}):
        res = asug.suggest(*asug.load_work(w))
        scenes = [list(a) + list(b) for a, b in zip(res["moves"], res["movesExtra"])]
        out += [(w, d["move"]) for d in _rules(w).filter_moves(scenes)[1]]
    return tuple(out)


@lru_cache(maxsize=None)
def _rejected_items() -> tuple:
    items, _presence, _pool = build_items.build(None, build_items.N_PRESENCE_SAMPLE, build_items.N_CONTROL)
    return tuple(i for i in items if i["stratum"] != "C" and _rules(i["work"]).filter_judgment_items([i])[1])


# ---------------------------------------------------------------- 1. re-presentation is the specification

def test_every_active_rejection_of_the_real_ledger_is_pinned():
    """Without a hash a record would follow a running number instead of the sentence."""
    assert all(e["match"].get("excerpt_sha256") for e in _active("move"))
    assert all(e["match"].get("input_sha256") for e in _active("diagnostic"))
    assert (len(_rejected_moves()), len(_rejected_items())) == (7, 89)


@each_edit
def test_real_move_rejections_come_back_after_one_character(edit):
    for work, row in _rejected_moves():
        changed = {**row, "excerpt": edit(row["excerpt"])}
        assert _rules(work).filter_moves([[changed]]) == ([[changed]], [])


@each_edit
def test_real_diagnostic_rejections_come_back_after_one_character(edit):
    for it in _rejected_items():
        n = next(k for k, c in enumerate(it["context"]) if c["text"])
        ctx = [{**c, "text": edit(c["text"])} if k == n else c for k, c in enumerate(it["context"])]
        changed = {**it, "context": ctx}
        assert _rules(it["work"]).filter_judgment_items([changed]) == ([changed], [])


@each_edit
def test_rejecting_again_covers_both_versions(tmp_path, edit):
    p = tmp_path / "l.jsonl"
    old = {"kind": "to", "place": "北", "subject": None, "excerpt": "北へ行った。", "offset": 0}
    new = {**old, "excerpt": edit(old["excerpt"])}

    def reject(row):
        nl.append_entry(p, kind="rejection", target_type="move", reason_code="not_a_place", reason="x", work="w",
                        match={"place": "北", "kind": "to", "scene": 1}, move_scenes=[[row]])

    def excluded(row):
        return bool(nl.load_exclusions(p, work="w").filter_moves([[row]])[1])

    reject(old)
    assert excluded(old) and not excluded(new)
    reject(new)
    assert excluded(old) and excluded(new)


# ---------------------------------------------------------------- 2. the two works are kept as they were imported

@pytest.mark.parametrize("path,sha", [
    ("data_E/000119_001738", "3b914bf9007695ddee243c41fb5a7a4d72d6d35b3cf9c3efe5833d08879aac93"),
    ("data/000129_000689", "a5280e9afe6aeb1d262be85844a698e64b09e37ab1711ec57564b17e92709b67"),
])
def test_works_with_lost_characters_are_not_rebuilt(path, sha):
    text = (VIEWER / path / "text.txt").read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(text).hexdigest() == sha

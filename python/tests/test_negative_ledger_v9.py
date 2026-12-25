"""v9: move rejections match by place + kind + excerpt hash, not by the running scene number (DEV-145)."""
from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
VIEWER = ROOT / "scripts" / "viewer"
sys.path.insert(0, str(VIEWER))

import annotation_suggest as asug  # noqa: E402
import negative_ledger as nl  # noqa: E402
import repin_ledger as rp  # noqa: E402

LEDGER = ROOT / "docs" / "viewer" / "real_negative_ledger.jsonl"
V8_COUNT = 277
V8_HEAD_PREFIX = "6a6d87c0"  # entry_sha256 of the last v8 record
SANSHO = "000129_000689"  # 北 and 南 are rejected in one scene and are candidates in another


@lru_cache(maxsize=None)
def _moves(work: str) -> tuple:
    res = asug.suggest(*asug.load_work(work))
    return tuple(tuple(a + b) for a, b in zip(res["moves"], res["movesExtra"]))


def _rows(work: str) -> list[list[dict]]:
    return [list(r) for r in _moves(work)]


def _v8() -> list[dict]:
    return nl.load_entries(LEDGER)[:V8_COUNT]


def _v8_moves() -> list[dict]:
    return [e for e in _v8() if e["kind"] == "rejection" and e["target_type"] == "move"]


def _row(place="北", kind="to", excerpt="北へ行った。", subject=None) -> dict:
    return {"kind": kind, "place": place, "subject": subject, "excerpt": excerpt, "offset": 0}


def _add(path: Path, match: dict, work="w") -> dict:
    return nl.append_entry(path, kind="rejection", target_type="move", reason_code="not_a_place", reason="x",
                           match=match, work=work, evidence="e")


def _dropped(path: Path, scenes: list[list[dict]], work="w") -> list[tuple[int, str]]:
    _kept, out = nl.load_exclusions(path, work=work).filter_moves(scenes)
    return [(d["scene"], d["move"]["excerpt"]) for d in out]


# ---------------------------------------------------------------- matching

def test_pinned_record_follows_the_excerpt_not_the_scene(tmp_path):
    p, target, other = tmp_path / "l.jsonl", _row(), _row(excerpt="北へ帰った。")
    _add(p, {"place": "北", "kind": "to", "scene": 1, "excerpt_sha256": nl.move_excerpt_sha256(target)})
    assert _dropped(p, [[target]]) == [(1, "北へ行った。")]
    assert _dropped(p, [[], [target]]) == [(2, "北へ行った。")]
    assert _dropped(p, [[other]]) == []
    assert _dropped(p, [[_row(place="南")], [_row(kind="from")]]) == []


def test_pinned_record_stays_in_its_work_and_keeps_the_subject_condition(tmp_path):
    p, target = tmp_path / "l.jsonl", _row(subject="cand:a")
    _add(p, {"place": "北", "subject": "cand:a", "excerpt_sha256": nl.move_excerpt_sha256(target)})
    assert len(_dropped(p, [[target]])) == 1
    assert _dropped(p, [[_row(subject="cand:b")]]) == []
    assert _dropped(p, [[target]], work="other") == []


def test_record_without_hash_matches_as_before(tmp_path):
    p = tmp_path / "l.jsonl"
    _add(p, {"place": "北", "kind": "to", "scene": 1})
    assert _dropped(p, [[_row(excerpt="a")], [_row(excerpt="b")]]) == [(1, "a")]
    q = tmp_path / "all.jsonl"
    _add(q, {"place": "北"})
    assert len(_dropped(q, [[_row(excerpt="a")], [_row(excerpt="b")]])) == 2


def test_hash_ignores_line_endings_only():
    h = nl.move_excerpt_sha256
    assert h(_row(excerpt="a\r\nb")) == h(_row(excerpt="a\nb"))
    assert h(_row(excerpt="a\nb")) != h(_row(excerpt="a b"))


@pytest.mark.parametrize("bad", ["xyz", "A" * 64, 5, ["a"]])
def test_malformed_hash_is_refused(tmp_path, bad):
    p = tmp_path / "l.jsonl"
    with pytest.raises(nl.LedgerValidationError):
        _add(p, {"place": "北", "excerpt_sha256": bad})
    assert not p.exists()


# ---------------------------------------------------------------- replacing the legacy records

def _fake(monkeypatch, scenes: list[list[dict]]) -> None:
    monkeypatch.setattr(rp, "_move_candidates", lambda work, data_root=None: scenes)


def test_replaces_a_record_with_exactly_one_candidate(tmp_path, monkeypatch):
    p = tmp_path / "l.jsonl"
    old = _add(p, {"place": "北", "kind": "to", "scene": 1})
    _fake(monkeypatch, [[_row()], [_row(excerpt="北へ帰った。")]])
    assert rp.apply_moves(p, rp.plan_moves(nl.load_entries(p))) == {"moves_added": 1, "moves_retracted": 1}
    entries = nl.load_entries(p)
    assert entries[1]["match"] == {"place": "北", "kind": "to", "scene": 1,
                                   "excerpt_sha256": nl.move_excerpt_sha256(_row())}
    assert entries[2]["supersedes_id"] == old["id"]
    assert rp.plan_moves(entries) == []


@pytest.mark.parametrize("scenes", [[], [[]], [[], [_row()]], [[_row(excerpt="a"), _row(excerpt="b", subject="s")]]])
def test_leaves_a_record_without_a_unique_candidate(tmp_path, monkeypatch, scenes):
    p = tmp_path / "l.jsonl"
    _add(p, {"place": "北", "kind": "to", "scene": 1})
    before = p.read_bytes()
    _fake(monkeypatch, scenes)
    rows = rp.plan_moves(nl.load_entries(p))
    assert rows[0]["pin"] is None and rows[0]["why"]
    assert rp.apply_moves(p, rows) == {"moves_added": 0, "moves_retracted": 0}
    assert p.read_bytes() == before


def test_interrupted_run_is_finished_by_the_next(tmp_path, monkeypatch):
    p = tmp_path / "l.jsonl"
    _add(p, {"place": "北", "kind": "to", "scene": 1})
    _add(p, {"place": "北", "kind": "to", "scene": 1, "excerpt_sha256": nl.move_excerpt_sha256(_row())})
    _fake(monkeypatch, [[_row()]])
    assert rp.apply_moves(p, rp.plan_moves(nl.load_entries(p))) == {"moves_added": 0, "moves_retracted": 1}


def test_record_without_a_scene_is_not_a_target(tmp_path):
    p = tmp_path / "l.jsonl"
    _add(p, {"place": "北"})
    assert rp.plan_moves(nl.load_entries(p)) == []


# ---------------------------------------------------------------- the real ledger

def test_v8_records_are_untouched_and_only_the_seven_were_replaced():
    entries = nl.load_entries(LEDGER)
    assert nl.verify_ledger(LEDGER)["ok"]
    assert entries[V8_COUNT - 1]["entry_sha256"].startswith(V8_HEAD_PREFIX)
    new, old = entries[V8_COUNT:V8_COUNT + 14], _v8_moves()
    assert len(old) == 7
    assert {e["supersedes_id"] for e in new if e["kind"] == "supersede"} == {e["id"] for e in old}
    added = [e for e in new if e["kind"] == "rejection"]
    assert [(e["work"], e["reason"], e["reason_code"]) for e in added] == [
        (e["work"], e["reason"], e["reason_code"]) for e in old]
    for a, o in zip(added, old):
        assert {k: v for k, v in a["match"].items() if k != "excerpt_sha256"} == o["match"]
    assert rp.plan_moves(entries) == []


def test_same_seven_candidates_are_excluded_before_and_after():
    def hits(entries):
        return [(w, d["scene"], d["move"]["excerpt"]) for w in sorted({e["work"] for e in _v8_moves()})
                for d in nl.compile_exclusions(entries, work=w).filter_moves(_rows(w))[1]]
    now = hits(nl.load_entries(LEDGER))
    assert len(now) == 7
    assert now == hits(_v8())


def test_exclusions_survive_a_scene_shift():
    """One scene inserted at the front: v8 loses all seven, v9 none."""
    lost = {"v8": 0, "v9": 0}
    for name, entries in (("v8", _v8()), ("v9", nl.load_entries(LEDGER))):
        for w in {e["work"] for e in _v8_moves()}:
            rules = nl.compile_exclusions(entries, work=w)
            base = {d["move"]["excerpt"] for d in rules.filter_moves(_rows(w))[1]}
            moved = {d["move"]["excerpt"] for d in rules.filter_moves([[], *_rows(w)])[1]}
            lost[name] += len(base - moved)
    assert lost == {"v8": 7, "v9": 0}


@pytest.mark.parametrize("place,rejected_scene,other_scene", [("北", 1, 5), ("南", 2, 4)])
def test_another_move_to_the_same_word_is_kept(place, rejected_scene, other_scene):
    """The other scene's candidate placed under the rejected number: v8 drops it without a judgement, v9 keeps it."""
    row = next(r for r in _rows(SANSHO)[other_scene - 1] if r["place"] == place)
    scenes = [[] for _ in range(rejected_scene - 1)] + [[row]]
    assert len(nl.compile_exclusions(_v8(), work=SANSHO).filter_moves(scenes)[1]) == 1
    assert nl.compile_exclusions(nl.load_entries(LEDGER), work=SANSHO).filter_moves(scenes)[1] == []

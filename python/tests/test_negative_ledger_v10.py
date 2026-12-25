"""v10: a move rejection is pinned to its excerpt when it is appended; I012 of the v8 key is refused (DEV-158)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
VIEWER = ROOT / "scripts" / "viewer"
sys.path.insert(0, str(VIEWER))

import annotation_suggest as asug  # noqa: E402
import build_items  # noqa: E402
import excerpt_pin_eval as ev  # noqa: E402
import judge_pipeline as jp  # noqa: E402
import natural_error_inventory as inv  # noqa: E402
import negative_ledger as nl  # noqa: E402
import repin_ledger as rp  # noqa: E402
import viewer_cli  # noqa: E402

LEDGER = ROOT / "docs" / "viewer" / "real_negative_ledger.jsonl"
RUN = VIEWER / "measure_ledger_v10"
SANSHO = "000129_000689"
NORTH = {"place": "北", "kind": "to", "scene": 1}
HAS_PAIRS = pytest.mark.skipif(not ev.PAIRS.exists(), reason="data/ not checked out")


def _row(excerpt="北へ行った。", **over) -> dict:
    return {"kind": "to", "place": "北", "subject": None, "excerpt": excerpt, "offset": 0, **over}


def _add(path: Path, match=NORTH, **over) -> tuple[dict, list[str]]:
    warnings: list[str] = []
    kw = {"kind": "rejection", "target_type": "move", "reason_code": "not_a_place", "reason": "x", "match": match,
          "work": "w", "warnings": warnings, **over}
    return nl.append_entry(path, **kw), warnings


# ---------------------------------------------------------------- append

def test_append_pins_from_the_bundled_text(tmp_path):
    e, warnings = _add(tmp_path / "l.jsonl", work=SANSHO)
    row = next(r for r in asug.move_rows(SANSHO)[0] if r["place"] == "北")
    assert e["match"] == {**NORTH, "excerpt_sha256": nl.move_excerpt_sha256(row)}
    assert warnings == [] and nl.verify_ledger(tmp_path / "l.jsonl")["ok"]


def test_append_reproduces_the_seven_hashes_of_v9(tmp_path):
    entries = nl.load_entries(LEDGER)
    gone = {e.get("supersedes_id") for e in entries}
    v9 = [e for e in entries if e["target_type"] == "move" and e["id"] not in gone and e["kind"] == "rejection"]
    assert len(v9) == 7
    for e in v9:
        bare = {k: v for k, v in e["match"].items() if k != "excerpt_sha256"}
        assert _add(tmp_path / "l.jsonl", bare, work=e["work"])[0]["match"] == e["match"]


def test_given_candidates_are_used_and_a_given_hash_is_kept(tmp_path):
    p = tmp_path / "l.jsonl"
    assert _add(p, move_scenes=[[_row()]])[0]["match"]["excerpt_sha256"] == nl.move_excerpt_sha256(_row())
    assert _add(p, {**NORTH, "excerpt_sha256": "a" * 64}, move_scenes=[[_row()]])[0]["match"]["excerpt_sha256"] == "a" * 64


@pytest.mark.parametrize("scenes", [[], [[]], [[], [_row()]], [[_row("a"), _row("b", subject="s")]]])
def test_without_a_single_excerpt_the_record_is_kept_with_a_warning(tmp_path, scenes):
    e, warnings = _add(tmp_path / "l.jsonl", move_scenes=scenes)
    assert e["match"] == NORTH and len(warnings) == 1


def test_two_subjects_with_one_excerpt_are_pinned(tmp_path):
    e, warnings = _add(tmp_path / "l.jsonl", move_scenes=[[_row(), _row(subject="s")]])
    assert e["match"]["excerpt_sha256"] and not warnings


def test_unknown_work_keeps_the_record_and_warns(tmp_path):
    e, warnings = _add(tmp_path / "l.jsonl", work="no_such_work")
    assert e["match"] == NORTH and len(warnings) == 1
    assert len(_add(tmp_path / "l.jsonl", work=None, scope="global")[1]) == 1


def test_other_records_never_read_the_text(tmp_path, monkeypatch):
    monkeypatch.setattr(asug, "move_rows", lambda *a, **k: pytest.fail("read"))
    p = tmp_path / "l.jsonl"
    assert _add(p, {"place": "北"}) [0]["match"] == {"place": "北"}  # work-wide on purpose
    _add(p, {"term": "北"}, target_type="person", reason_code="not_a_person")
    assert nl.verify_ledger(p)["ok"]


def test_cli_pins_and_reports_a_failure(tmp_path, capsys):
    args = ["append", str(tmp_path / "l.jsonl"), "--kind", "rejection", "--target-type", "move", "--reason", "x",
            "--match-json", json.dumps(NORTH)]
    assert nl.main([*args, "--work", SANSHO]) == 0
    out = json.loads(capsys.readouterr().out)
    assert len(out["entry"]["match"]["excerpt_sha256"]) == 64 and "warnings" not in out
    assert nl.main([*args, "--work", SANSHO, "--data-root", str(tmp_path)]) == 0
    assert len(json.loads(capsys.readouterr().out)["warnings"]) == 1


def test_viewer_request_is_pinned(tmp_path):
    chars = tmp_path / "characters.yaml"
    chars.write_text("characters: []\nentries: []\n", encoding="utf-8")
    srv = viewer_cli.ViewerServer(0, SANSHO, chars)
    try:
        req = {"kind": "rejection", "target_type": "move", "reason": "x", "match": NORTH}
        status, body = viewer_cli.append_negative(srv, req)
        assert status == 200 and len(body["entry"]["match"]["excerpt_sha256"]) == 64 and "cautions" not in body
        status, body = viewer_cli.append_negative(srv, {**req, "match": {**NORTH, "place": "無い所"}})
        assert status == 200 and "excerpt_sha256" not in body["entry"]["match"] and body["cautions"]
    finally:
        srv.server_close()


def test_real_ledger_has_nothing_left_to_move():
    assert rp.plan_moves(nl.load_entries(LEDGER)) == []


# ---------------------------------------------------------------- the measurement

@HAS_PAIRS
def test_stored_results_follow_the_fixed_criteria():
    crit = json.loads((RUN / "criteria.json").read_text(encoding="utf-8"))["pass"]
    res = json.loads((RUN / "results.json").read_text(encoding="utf-8"))
    assert ev.verdict(res["total"], res["pinned"], res["candidates"],
                      res["unpinned_records_changed_behaviour"], crit) == res["pass"]
    assert res["all_pass"] is all(res["pass"].values())
    job = next(j for j in ev.jobs() if j[0] == SANSHO)  # one work again, to see that the stored run is reproducible
    assert ev.measure(job)["candidates"] == next(d for d in res["docs"] if d["doc"] == SANSHO)["candidates"]


def test_the_scorer_can_see_misses_and_false_exclusions():
    a, b = _row("a", abs=0), _row("b", abs=9)
    legacy = {"place": "北", "kind": "to", "scene": 1}
    moved = ev.score(a, legacy, [[b], [a]], lambda p: p)
    assert (moved["miss"], moved["false_exclusion_other"]) == (1, 1)
    pinned = ev.score(a, {**legacy, "excerpt_sha256": nl.move_excerpt_sha256(a)}, [[b], [a]], lambda p: p)
    assert (pinned["miss"], pinned["false_exclusion_other"]) == (0, 0)


@pytest.mark.parametrize("change", ev.SYNTHETIC)
def test_changed_texts_keep_every_position(change):
    text, scenes = asug.load_work(SANSHO)
    t, s, where = ev.synthetic(change, text, scenes)
    for p in range(0, scenes[-1]["span"]["end"], 97):
        assert t[where(p)] == text[p]
    assert s[-1]["span"]["end"] <= len(t)


# ---------------------------------------------------------------- I012

@pytest.mark.parametrize("text,paired", [
    ("【「】a」b", True), ("【「】a b", False), ("【「】a「b」c", False), ("「a【」】", True), ("a【」】", False), ("「a」", None)])
def test_flagged_bracket(text, paired):
    assert jp.flagged_bracket_is_paired(text) is paired


def test_v8_key_entry_i012_is_refused_and_the_corrected_one_is_accepted():
    item = next(i for i in build_items.build()[0] if i["id"] == "I012")
    old = next(p for p in json.loads((VIEWER / "measure_ledger_v8" / "positives.json").read_text(encoding="utf-8"))
               ["positives"] if p["id"] == "I012")
    with pytest.raises(jp.PipelineError):
        jp._with_contradiction(item, old)
    new = json.loads((RUN / "positive_I012.json").read_text(encoding="utf-8"))["positive"]
    text = jp._with_contradiction(item, new)["context"][0]["text"]
    assert jp.flagged_bracket_is_paired(item["context"][0]["text"]) is True
    assert jp.flagged_bracket_is_paired(text) is False


# ---------------------------------------------------------------- candidates of natural errors

def test_inventory_patterns():
    found = {c for c, _, _ in inv.surface("急にと豚とを抛り出し、を見た。。「閉じない")}
    assert found == {"particle_pair", "orphan_particle", "double_mark", "bracket"}
    assert inv.surface("彼は駅へ行った。「はい」と言った。／がさがさした。") == []


@HAS_PAIRS
def test_stored_inventory_is_current():
    stored = json.loads((RUN / "natural_error_candidates.json").read_text(encoding="utf-8"))["candidates"]
    rows = inv.build()
    assert stored == rows
    assert (ROOT / "docs" / "viewer" / "human_review_queue_v10.md").read_text(encoding="utf-8") == inv.queue(rows)
    assert any(c["doc"] == "000119_001738" and "豚とを" in c["text"] for c in stored)

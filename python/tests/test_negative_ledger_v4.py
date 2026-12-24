"""Negative ledger v4: the exclusion conditions drive the real judging round trip (judge_pipeline.py)."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
VIEWER_DIR = ROOT / "scripts" / "viewer"
if str(VIEWER_DIR) not in sys.path:
    sys.path.insert(0, str(VIEWER_DIR))

import build_items  # noqa: E402
import judge_pipeline as jp  # noqa: E402
import negative_ledger as nl  # noqa: E402

REAL_LEDGER = ROOT / "docs" / "viewer" / "real_negative_ledger.jsonl"
WORK_E = "000119_001738"


def _item(work: str, ref: str, stratum: str = "S1", text: str = "本文", rule: str = "place_conflict") -> dict:
    return {"work": work, "stratum": stratum, "lens": "sasae", "rule": rule, "scene": 2, "ref": ref, "score": 0.5,
            "claim": f"場面2の指摘 {ref}", "context": [{"label": "場面2", "text": text}]}


@pytest.fixture()
def fake(monkeypatch):
    """Replace the item builder; returns the mutable list of items it will produce."""
    items = [_item("w1", "sasae#0"), _item("w1", "sasae#1"), _item("w1", "sasae#2"), _item("w2", "sasae#0"),
             _item("w1", "control#0", "C", rule="control")]

    def build(*_a, **_k):
        return [{**json.loads(json.dumps(it)), "id": f"I{n:03d}"} for n, it in enumerate(items)], 0, 1

    monkeypatch.setattr(build_items, "build", build)
    return items


def _ledger(tmp_path: Path) -> Path:
    p = tmp_path / "n.jsonl"
    nl.append_entry(p, kind="rejection", target_type="person", reason="種", match={"term": "種"}, work="other")
    return p


def _answers(tmp_path: Path, rows: list[tuple[str, str]], name: str = "answers") -> Path:
    d = tmp_path / name
    d.mkdir()
    (d / "batch_00.json").write_text(json.dumps({"batch": "batch_00", "answers": [
        {"id": i, "verdict": v, "confidence": 3, "reason": "理由\u0085あり", "evidence": ""} for i, v in rows]},
        ensure_ascii=False), encoding="utf-8")
    return d


ROWS = [("I000", "not_real"), ("I001", "real"), ("I002", "unclear"), ("I003", "real"), ("I004", "not_real")]


def _ids(run: Path) -> set[str]:
    return {i["id"] for i in json.loads((run / "items.json").read_text(encoding="utf-8"))["items"]}


def test_round_trip_excludes_only_the_rejected_item(tmp_path, fake):
    led = _ledger(tmp_path)
    assert jp.prepare(led, tmp_path / "r1")["excluded"] == 0
    assert jp.record(tmp_path / "r1", _answers(tmp_path, ROWS), led)["appended"] == 1
    m = jp.prepare(led, tmp_path / "r2")
    # real / unclear / control stay, and the same ref of another work is not touched
    assert m["excluded"] == 1 and _ids(tmp_path / "r2") == {"I001", "I002", "I003", "I004"}
    assert nl.verify_ledger(led)["ok"]


def test_batches_are_blind_and_cover_every_kept_item(tmp_path, fake):
    jp.prepare(_ledger(tmp_path), tmp_path / "r")
    got = [i for p in (tmp_path / "r" / "batches").glob("*.json")
           for i in json.loads(p.read_text(encoding="utf-8"))["items"]]
    assert {i["id"] for i in got} == _ids(tmp_path / "r") and len(got) == 5
    assert all(set(i) == {"id", "claim", "context"} for i in got)


def test_changed_input_goes_back_to_the_judge(tmp_path, fake):
    led = _ledger(tmp_path)
    jp.prepare(led, tmp_path / "r1")
    jp.record(tmp_path / "r1", _answers(tmp_path, ROWS), led)
    fake[0]["context"][0]["text"] = "書き換えた本文"
    m = jp.prepare(led, tmp_path / "r2")
    assert m["excluded"] == 0 and m["changed_input_rejudge"] == ["I000"]


def test_record_without_a_pin_still_matches_after_the_input_changed(tmp_path, fake):
    """Known limit of the records written before v4: they match by rule + ref only, and are reported as unpinned."""
    led = _ledger(tmp_path)
    nl.append_entry(led, kind="rejection", target_type="diagnostic", reason="r", work="w1",
                    match={"rule": "place_conflict", "ref": "sasae#0"})
    fake[0]["context"][0]["text"] = "書き換えた本文"
    m = jp.prepare(led, tmp_path / "r")
    assert (m["excluded"], m["excluded_unpinned"]) == (1, 1)


def test_control_is_never_excluded(tmp_path, fake):
    led = _ledger(tmp_path)
    nl.append_entry(led, kind="rejection", target_type="diagnostic", reason="r", match={"rule": "control"}, work="w1")
    assert jp.prepare(led, tmp_path / "r")["excluded"] == 0


def test_broken_or_missing_ledger_writes_nothing(tmp_path, fake):
    led = _ledger(tmp_path)
    led.write_text(led.read_text(encoding="utf-8").replace("種", "改"), encoding="utf-8")
    for p in (led, tmp_path / "none.jsonl"):
        with pytest.raises(jp.PipelineError):
            jp.prepare(p, tmp_path / "r")
        assert jp.main(["prepare", "--ledger", str(p), "--out", str(tmp_path / "r")]) == 2
    assert not (tmp_path / "r").exists()


@pytest.mark.parametrize("rows", [
    ROWS[:-1],
    [*ROWS, ("I999", "not_real")],
    [*ROWS, ("I000", "not_real")],
    [("I000", "not_real"), ("I001", "maybe"), *ROWS[2:]],
])
def test_invalid_answers_append_nothing(tmp_path, fake, rows):
    led = _ledger(tmp_path)
    jp.prepare(led, tmp_path / "r")
    before = led.read_bytes()
    with pytest.raises(jp.PipelineError):
        jp.record(tmp_path / "r", _answers(tmp_path, rows), led)
    assert led.read_bytes() == before


def test_edited_run_or_other_ledger_is_refused(tmp_path, fake):
    led = _ledger(tmp_path)
    ans = _answers(tmp_path, ROWS)
    jp.prepare(led, tmp_path / "r")
    other = tmp_path / "other.jsonl"
    nl.append_entry(other, kind="rejection", target_type="person", reason="別", match={"term": "別"}, work="w1")
    with pytest.raises(jp.PipelineError):
        jp.record(tmp_path / "r", ans, other)
    f = next((tmp_path / "r" / "batches").glob("*.json"))
    f.write_text(f.read_text(encoding="utf-8").replace("本文", "別文"), encoding="utf-8")
    with pytest.raises(jp.PipelineError):
        jp.record(tmp_path / "r", ans, led)
    assert nl.verify_ledger(led)["count"] == 1


def test_record_twice_is_idempotent_even_after_a_retraction(tmp_path, fake):
    led = _ledger(tmp_path)
    ans = _answers(tmp_path, ROWS)
    jp.prepare(led, tmp_path / "r")
    eid = jp.record(tmp_path / "r", ans, led)["entry_ids"][0]
    nl.append_entry(led, kind="supersede", reason="撤回", supersedes_id=eid)
    res = jp.record(tmp_path / "r", ans, led)
    assert res["appended"] == 0 and res["already_recorded"] == 1
    assert jp.prepare(led, tmp_path / "r2")["excluded"] == 0


def test_bad_pin_is_rejected(tmp_path):
    with pytest.raises(nl.LedgerValidationError):
        nl.append_entry(tmp_path / "n.jsonl", kind="rejection", target_type="diagnostic", reason="r", work="w1",
                        match={"rule": "x", "input_sha256": "abc"})


def test_real_ledger_leaves_controls_and_unclear_only(tmp_path):
    before = REAL_LEDGER.read_bytes()
    m = jp.prepare(REAL_LEDGER, tmp_path / "r")
    kept = json.loads((tmp_path / "r" / "items.json").read_text(encoding="utf-8"))["items"]
    assert (m["total"], m["excluded"], m["excluded_unpinned"], m["kept"]) == (103, 88, 88, 15)
    assert sum(i["stratum"] == "C" for i in kept) == 14
    assert REAL_LEDGER.read_bytes() == before


def test_unregistered_work_round_trip_and_viewer_numbering(tmp_path):
    """data_E with the stored verdicts: mechanics only (those verdicts were given on older excerpts)."""
    led = tmp_path / "n.jsonl"
    shutil.copyfile(REAL_LEDGER, led)
    root = VIEWER_DIR / "data_E"
    kw = {"data_root": root, "work": WORK_E, "n_presence": 20, "n_control": 8}
    m1 = jp.prepare(led, tmp_path / "r1", **kw)
    assert (m1["total"], m1["excluded"]) == (38, 0)
    res = jp.record(tmp_path / "r1", VIEWER_DIR / "measure_E" / "answers", led)
    m2 = jp.prepare(led, tmp_path / "r2", **kw)
    assert res["appended"] > 0 and m2["excluded"] == res["appended"] and m2["excluded_unpinned"] == 0
    # the viewer numbers scenes from 1: the same records must still match there
    dropped: list = []
    build_items.build({WORK_E}, 20, 8, scene_base=1, data_root=root, excluded_items=dropped,
                      negative_exclusions=nl.load_exclusions(led, work=WORK_E))
    assert len(dropped) == res["appended"]

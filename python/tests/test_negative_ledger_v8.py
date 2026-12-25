"""v8: positive controls (a contradiction written into an already rejected item) gate what a judging run may record."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
VIEWER = ROOT / "scripts" / "viewer"
sys.path.insert(0, str(VIEWER))

import build_items  # noqa: E402
import judge_pipeline as jp  # noqa: E402
import negative_ledger as nl  # noqa: E402

# I000, I001: positives / I002, I003 (identical input): recheck and its twin / I004: not judged yet / I005: control
TEXTS = ["甲の本文。続き。", "乙の本文。続き。", "丙の本文。", "丙の本文。", "丁の本文。", "戊の本文。"]


def _items() -> list[dict]:
    return [{"id": f"I{n:03d}", "work": "w1", "stratum": "C" if n == 5 else "S1", "lens": "sasae",
             "rule": "control" if n == 5 else "r1", "scene": 2, "ref": f"sasae#{n}", "score": 0.5,
             "claim": "場面2の指摘", "context": [{"label": "場面2", "text": t}]} for n, t in enumerate(TEXTS)]


@pytest.fixture()
def led(tmp_path, monkeypatch) -> Path:
    monkeypatch.setattr(build_items, "build", lambda *a, **k: (_items(), 0, 0))
    p = tmp_path / "n.jsonl"
    for it in _items()[:4]:
        nl.append_entry(p, kind="rejection", target_type="diagnostic", reason="r", work="w1",
                        match={"rule": "r1", "ref": it["ref"], "input_sha256": nl.diagnostic_input_sha256(it)})
    return p


def _key(tmp_path: Path, **over) -> Path:
    key = {"pass_min": 2, "recheck": ["I002"], "positives": [
        {"id": i, "context": 0, "find": "本文。", "replace": "本文。矛盾する一文。", "note": "答え"} for i in ("I000", "I001")]}
    p = tmp_path / "key.json"
    p.write_text(json.dumps({**key, **over}, ensure_ascii=False), encoding="utf-8")
    return p


def _answers(tmp_path: Path, **over) -> Path:
    v = {"I000": "real", "I001": "real", "I002": "not_real", "I004": "not_real", "I005": "not_real", **over}
    d = tmp_path / "answers"
    d.mkdir(exist_ok=True)
    (d / "b.json").write_text(json.dumps({"answers": [
        {"id": i, "verdict": x, "confidence": 3, "reason": "理由", "evidence": ""} for i, x in v.items()]},
        ensure_ascii=False), encoding="utf-8")
    return d


def test_batches_hold_the_edited_text_and_nothing_of_the_key(tmp_path, led):
    m = jp.prepare(led, tmp_path / "r", positives=_key(tmp_path))
    raw = "".join(p.read_text(encoding="utf-8") for p in (tmp_path / "r" / "batches").glob("*.json"))
    got = {i["id"]: i for p in (tmp_path / "r" / "batches").glob("*.json")
           for i in json.loads(p.read_text(encoding="utf-8"))["items"]}
    assert set(got) == {"I000", "I001", "I002", "I004", "I005"}
    assert all(set(i) == {"id", "claim", "context"} for i in got.values()) and "答え" not in raw
    assert got["I000"]["context"][0]["text"] == "甲の本文。矛盾する一文。続き。"
    assert got["I000"]["claim"] == "場面2の指摘" and got["I002"]["context"][0]["text"] == TEXTS[2]
    assert (m["positives"], m["recheck"], m["excluded"], "positives.json" in m["files"]) == (2, 1, 1, True)


def test_passing_run_records_only_the_new_item(tmp_path, led):
    jp.prepare(led, tmp_path / "r", positives=_key(tmp_path))
    res = jp.record(tmp_path / "r", _answers(tmp_path), led)
    assert (res["positives_found"], res["appended"], res["reconfirmed"], res["overturned"]) == (2, 1, 1, [])
    assert nl.load_entries(led)[-1]["match"]["ref"] == "sasae#4"


@pytest.mark.parametrize("miss", ["not_real", "unclear"])
def test_run_that_misses_the_controls_records_nothing(tmp_path, led, miss):
    jp.prepare(led, tmp_path / "r", positives=_key(tmp_path))
    before = led.read_bytes()
    ans = _answers(tmp_path, I001=miss, I002="real")
    with pytest.raises(jp.PipelineError, match="陽性対照"):
        jp.record(tmp_path / "r", ans, led)
    assert jp.main(["record", "--ledger", str(led), "--run", str(tmp_path / "r"), "--answers", str(ans)]) == 2
    assert led.read_bytes() == before


def test_rejected_item_now_answered_real_is_retracted_with_its_twin(tmp_path, led):
    jp.prepare(led, tmp_path / "r", positives=_key(tmp_path))
    ans = _answers(tmp_path, I002="real")
    res = jp.record(tmp_path / "r", ans, led)
    assert res["overturned"] == ["I002"] and res["retracted"] == 2
    again = jp.record(tmp_path / "r", ans, led)
    assert (again["retracted"], again["appended"], again["already_recorded"]) == (0, 0, 1)
    kept = jp.prepare(led, tmp_path / "r2")["kept"]
    assert kept == 3 and nl.verify_ledger(led)["ok"]  # I002, I003 and the control


def test_edited_key_is_refused(tmp_path, led):
    jp.prepare(led, tmp_path / "r", positives=_key(tmp_path))
    k = tmp_path / "r" / "positives.json"
    k.write_text(k.read_text(encoding="utf-8").replace('"pass_min": 2', '"pass_min": 1'), encoding="utf-8")
    with pytest.raises(jp.PipelineError):
        jp.record(tmp_path / "r", _answers(tmp_path, I001="not_real"), led)


@pytest.mark.parametrize("over", [
    {"pass_min": 0}, {"pass_min": 3}, {"positives": []},
    {"positives": [{"find": "本文。"}], "pass_min": 1}, {"recheck": [2]},
    {"recheck": ["I000"]}, {"recheck": ["I999"]}, {"recheck": ["I005"]},
    {"recheck": ["I004"]},  # not rejected yet: it is judged anyway
    {"positives": [{"id": "I004", "context": 0, "find": "本文。", "replace": "x"}], "pass_min": 1},
    {"positives": [{"id": "I000", "context": 0, "find": "無い語", "replace": "x"}], "pass_min": 1},
    {"positives": [{"id": "I000", "context": 0, "find": "。", "replace": "x"}], "pass_min": 1},
    {"positives": [{"id": "I000", "context": 0, "find": "本文。", "replace": "本文。"}], "pass_min": 1},
])
def test_bad_key_writes_nothing(tmp_path, led, over):
    with pytest.raises(jp.PipelineError):
        jp.prepare(led, tmp_path / "r", positives=_key(tmp_path, **over))
    assert not (tmp_path / "r").exists()


def test_without_positives_the_output_is_as_before(tmp_path, led):
    m = jp.prepare(led, tmp_path / "r")
    assert set(m) == {"ledger_count", "ledger_head_sha256", "total", "excluded", "excluded_unpinned", "kept",
                      "changed_input_rejudge", "batches", "files"}
    assert set(m["files"]) == {"items.json", "excluded.json", "batches/batch_00.json"}
    d = _answers(tmp_path)
    (d / "b.json").write_text(json.dumps({"answers": [
        {"id": i, "verdict": "not_real", "reason": "理由"} for i in ("I004", "I005")]}, ensure_ascii=False), encoding="utf-8")
    assert set(jp.record(tmp_path / "r", d, led)) == {"answers", "appended", "already_recorded", "conflicts", "entry_ids"}


def test_stored_measurement_scores_as_reported(tmp_path):
    """measure_ledger_v8: 21 of 24 positives found, all 24 unedited items `not_real`, so the ledger did not change."""
    run = VIEWER / "measure_ledger_v8"
    real = ROOT / "docs" / "viewer" / "real_negative_ledger.jsonl"
    led = tmp_path / "n.jsonl"
    led.write_bytes(real.read_bytes())
    res = jp.record(run, run / "answers", led)
    assert (res["positives"], res["positives_found"], res["reconfirmed"], res["overturned"]) == (24, 21, 24, [])
    assert led.read_bytes() == real.read_bytes()
    # the batches are the current excerpts with exactly the keyed edits
    key = json.loads((run / "positives.json").read_text(encoding="utf-8"))
    pos = {p["id"]: p for p in key["positives"]}
    now = {i["id"]: i for i in build_items.build()[0]}
    shown = [i for p in (run / "batches").glob("*.json") for i in json.loads(p.read_text(encoding="utf-8"))["items"]]
    assert len(shown) == 48 and {i["id"] for i in shown} == set(pos) | set(key["recheck"])
    for i in shown:
        if i["id"] in pos:
            p = pos[i["id"]]
            c = i["context"][p["context"]]
            c["text"] = c["text"].replace(p["replace"], p["find"])
        assert (i["claim"], i["context"]) == (now[i["id"]]["claim"], now[i["id"]]["context"])

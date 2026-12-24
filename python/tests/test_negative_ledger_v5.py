"""v5: the 46 rejections without backing were retracted and judged again on the current excerpts (DEV, 2026-12-25)."""
from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VIEWER = ROOT / "scripts" / "viewer"
sys.path.insert(0, str(VIEWER))

import build_items  # noqa: E402
import negative_ledger as nl  # noqa: E402

LEDGER = ROOT / "docs" / "viewer" / "real_negative_ledger.jsonl"
RUN = VIEWER / "measure_ledger_v5"
WORK = "000148_000751"
V4_COUNT = 101
V4_HEAD_PREFIX = "3902f6f2"


def _json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _targets() -> set[str]:
    rows = _json(VIEWER / "answers_rejudge" / "status_20261209.json")["items"]
    pending = {r["id"] for r in rows if r["set"] == "measure" and r["status"] == "pending"}
    old = nl.load_entries(LEDGER)[:V4_COUNT]
    return pending & {e["evidence"].split("/")[0] for e in old if e["target_type"] == "diagnostic"}


def _answers() -> dict[str, dict]:
    return {a["id"]: a for p in sorted((RUN / "answers").glob("*.json")) for a in _json(p)["answers"]}


def _v5_entries() -> list[dict]:
    # Later versions only append, so v5 is the block of 46 retractions plus the records of its own run.
    n = V4_COUNT + 46 + sum(_answers()[i]["verdict"] == "not_real" for i in _targets())
    return nl.load_entries(LEDGER)[V4_COUNT:n]


def test_v4_records_are_untouched():
    assert nl.verify_ledger(LEDGER)["ok"]
    assert nl.load_entries(LEDGER)[V4_COUNT - 1]["entry_sha256"].startswith(V4_HEAD_PREFIX)


def test_exactly_the_46_unbacked_records_are_retracted():
    entries = nl.load_entries(LEDGER)
    by_id = {e["id"]: e for e in entries[:V4_COUNT]}
    old = [by_id[e["supersedes_id"]] for e in _v5_entries() if e["kind"] == "supersede"]
    targets = _targets()
    assert len(targets) == len(old) == 46
    assert {e["evidence"].split("/")[0] for e in old} == targets
    assert {e["work"] for e in old} == {WORK}
    assert Counter(e["evidence"].split(":")[0].split("/")[1] for e in old) == {"S1": 9, "S2": 8, "S3": 29}


def test_only_not_real_targets_are_recorded_and_pinned_to_the_current_input():
    answers, targets = _answers(), _targets()
    items = {i["id"]: i for i in build_items.build()[0]}
    new = {e["evidence"].split("/")[0]: e for e in _v5_entries() if e["kind"] == "rejection"}
    assert set(new) == {i for i in targets if answers[i]["verdict"] == "not_real"}
    for iid, e in new.items():
        assert e["match"] == {"rule": items[iid]["rule"], "ref": items[iid]["ref"],
                              "input_sha256": nl.diagnostic_input_sha256(items[iid])}


def test_run_covers_the_targets_and_controls_and_is_intact():
    items = _json(RUN / "items.json")["items"]
    assert {i["id"] for i in items if i["stratum"] != "C"} == _targets()
    assert sum(i["stratum"] == "C" for i in items) == 14
    assert set(_answers()) == {i["id"] for i in items}
    for name, sha in _json(RUN / "manifest.json")["files"].items():
        data = (RUN / name).read_bytes().replace(b"\r\n", b"\n")
        assert hashlib.sha256(data).hexdigest() == sha, name
    for p in (RUN / "batches").glob("*.json"):
        assert all(set(i) == {"id", "claim", "context"} for i in _json(p)["items"])

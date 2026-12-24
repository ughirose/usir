"""v6: the 42 legacy diagnostic records were replaced with hash-pinned ones (DEV, 2026-12-25)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VIEWER = ROOT / "scripts" / "viewer"
sys.path.insert(0, str(VIEWER))

import build_items  # noqa: E402
import judge_pipeline as jp  # noqa: E402
import negative_ledger as nl  # noqa: E402
import repin_ledger as rp  # noqa: E402

LEDGER = ROOT / "docs" / "viewer" / "real_negative_ledger.jsonl"
V5_COUNT = 193
V5_HEAD_PREFIX = "b3db1ad4"  # prev_sha256 of the last v5 record


def test_earlier_records_are_untouched():
    entries = nl.load_entries(LEDGER)
    assert nl.verify_ledger(LEDGER)["ok"]
    assert entries[V5_COUNT - 1]["prev_sha256"].startswith(V5_HEAD_PREFIX)


def test_no_legacy_diagnostic_record_is_active():
    entries = nl.load_entries(LEDGER)
    assert rp.legacy_records(entries) == []
    old = rp.legacy_records(entries[:V5_COUNT])
    new = entries[V5_COUNT:V5_COUNT + 2 * len(old)]
    assert len(old) == 42
    assert {e["supersedes_id"] for e in new if e["kind"] == "supersede"} == {e["id"] for e in old}
    added = {(e["work"], e["match"]["rule"], e["match"]["ref"]) for e in new if e["kind"] == "rejection"}
    assert added == {(e["work"], e["match"]["rule"], e["match"]["ref"]) for e in old}


def test_second_run_appends_nothing(tmp_path):
    copy = tmp_path / "ledger.jsonl"
    copy.write_bytes(LEDGER.read_bytes())
    assert rp.main([str(copy), "--apply"]) == 0
    assert copy.read_bytes() == LEDGER.read_bytes()


def test_unbacked_record_is_only_retracted(tmp_path):
    copy = tmp_path / "ledger.jsonl"
    nl.append_entry(copy, kind="rejection", target_type="diagnostic", reason_code="false_positive_rule",
                    reason="x", match={"rule": "no_such_rule", "ref": "x#0"}, work="w", evidence="I999/S1: x")
    rows = rp.plan(nl.load_entries(copy))
    assert rows[0]["pin"] is None
    assert rp.apply(copy, rows) == {"added": 0, "retracted": 1}
    assert rp.legacy_records(nl.load_entries(copy)) == []


def test_prepare_excludes_only_pinned_records(tmp_path):
    out = tmp_path / "run"
    manifest = jp.prepare(LEDGER, out)
    assert (manifest["excluded"], manifest["excluded_unpinned"], manifest["kept"]) == (88, 0, 15)


def test_shifted_refs_exclude_nothing_wrong():
    """Move every ref of a lens by one: a record may only hit the item whose claim and excerpt it was made on."""
    entries = nl.load_entries(LEDGER)
    items, _presence, _pool = build_items.build(None, build_items.N_PRESENCE_SAMPLE, build_items.N_CONTROL)
    by_ref: dict[tuple[str, str], str] = {
        (i["work"], i["ref"]): nl.diagnostic_input_sha256(i) for i in items if i["stratum"] != "C"}
    wrong = 0
    for it in items:
        if it["stratum"] == "C":
            continue
        head, _, n = it["ref"].rpartition("#")
        if not n.isdigit():
            continue
        shifted = {**it, "ref": f"{head}#{int(n) + 1}"}
        _kept, dropped = nl.compile_exclusions(entries, work=it["work"]).filter_judgment_items([shifted])
        wrong += bool(dropped) and by_ref.get((it["work"], shifted["ref"])) != nl.diagnostic_input_sha256(it)
    assert wrong == 0

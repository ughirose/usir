"""Verification tests for Negative Knowledge Ledger v2 real-data ingestion & exclusions (DEV-107)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
VIEWER = ROOT / "scripts" / "viewer"
sys.path.insert(0, str(VIEWER))

import negative_ledger as nl  # noqa: E402
import negative_ledger_v2_eval as v2  # noqa: E402

REAL_LEDGER = ROOT / "docs" / "viewer" / "real_negative_ledger.jsonl"
# relay's worktrees and CI check out without data/; phase C reads the real revision pairs there.
REVISION_PAIRS = ROOT / "data" / "usir_v5_eval" / "real_revision_pairs_v1_1.jsonl"


def test_real_ledger_artifact_exists_and_verifies():
    assert REAL_LEDGER.exists(), "docs/viewer/real_negative_ledger.jsonl must be committed"
    ver = nl.verify_ledger(REAL_LEDGER)
    assert ver["ok"] is True
    # 101 (v1-v2) + v5: 46 retractions + 46 records; v6: 42 retractions + 42 records; v9: 7 + 7 (moves)
    assert ver["count"] == 291
    assert ver["active_count"] == 101
    assert ver["superseded_count"] == 95


def test_phase_a_diagnostics_zero_fp_and_zero_cross_work_leakage():
    res = v2.verify_phase_a_diagnostics(REAL_LEDGER)
    # Ref-keyed entries match 100% identically under both scene_base=0 and scene_base=1
    for key in ("scene_base_0", "scene_base_1"):
        row = res["ref_keyed_consistency"][key]
        assert row["excluded_target"] == 88
        assert row["missed_target"] == 0
        # v7: the one is I070 (`unclear`), whose claim and excerpt equal three rejected items (see test_negative_ledger_v7)
        assert row["fp_control_or_unclear"] == 1
        assert row["kept_control_or_unclear"] == 14

    # Live viewer integration matches build_items count
    live = res["live_000148_000751"]
    assert live["dropped_items"] == live["viewer_stats_excluded"]
    assert live["dropped_items"] >= 17  # 9 S1 + 8 S2 guaranteed for 000148_000751

    # Coordinate-mismatch audit confirms scene0 recorded entries miss at scene_base=1
    audit = res["scene_base_mismatch_audit"]
    assert audit["s1_total"] == 35
    assert audit["scene0_recorded_hit_at_base0"] == 35
    assert audit["scene0_recorded_hit_at_base1"] == 0

    # Holdout work (data_E/000119_001738) has zero leakage
    ho = res["holdout_zero_leakage"]
    assert ho["active_work_diagnostics"] == 0
    assert ho["holdout_excluded"] == 0
    assert ho["holdout_items_total"] > 0


def test_phase_b_real_candidate_exclusions_without_false_positives():
    res = v2.verify_phase_b_candidates(REAL_LEDGER)
    assert res["people_excluded"] == res["expected_person_exclusions"] == 1
    assert res["moves_excluded"] == res["expected_move_exclusions"] == 7
    assert res["total_people_after"] == res["total_people_before"] - 1
    assert res["total_moves_after"] == res["total_moves_before"] - 7


@pytest.mark.skipif(not REVISION_PAIRS.exists(), reason="data/ not checked out")
def test_phase_c_over_edit_guards_precision_and_fn_boundaries():
    res = v2.verify_phase_c_over_edit(REAL_LEDGER)
    assert res["real_revision_pairs_total"] == 439

    # Precision-tuned guards have 0% FP on all 439 real revisions (general mode) and 100 typo fixes
    fp = res["precision_guards_fp"]
    assert fp["global_general_mode"] == 0
    assert fp["soseki_work_general_mode"] == 0
    assert fp["single_typo_fixes"]["n"] == 100
    assert fp["single_typo_fixes"]["fp"] == 0

    # Coarse naive guards trigger substantial FP on real revisions
    assert res["naive_coarse_guards_fp"]["all439"] > 100

    # True positives caught 100%, while structural FN boundaries are honestly verified
    tp = res["true_positive_and_fn_audit"]
    assert tp["ai_voice_injection"]["caught"] == tp["ai_voice_injection"]["n"] == 30
    assert tp["archaic_hairu_normalized"]["caught"] == tp["archaic_hairu_normalized"]["n"] == 18
    assert tp["excessive_rewrite_local_proofread"]["caught"] == tp["excessive_rewrite_local_proofread"]["n"] == 30
    assert tp["subtle_negation_flip_fn"]["n"] > 0
    assert tp["subtle_negation_flip_fn"]["caught"] == 0


def test_phase_d_append_only_supersede_tamper_and_scaling():
    res = v2.verify_phase_d_stress(REAL_LEDGER)
    assert res["byte_prefix_preserved"] is True
    assert res["supersede_verify_ok"] is True
    assert res["supersede_active_count"] == 100
    assert res["retracted_term_absent"] is True
    assert res["tamper_detected"] is True
    assert res["scaling_500"]["verify_ok"] is True
    assert res["scaling_500"]["compiled_terms"] == 500

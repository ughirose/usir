"""Step 3 remainder: display-side arbitration of diagnostic flags (scripts/viewer/arbitration.py).

Arbitration only groups flags for display. These tests check that it bundles the same cause at the
same place, refuses to bundle anything else, never crosses tiers, and loses no flag.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "viewer"))
import arbitration as ar  # noqa: E402
import build_viewer as bv  # noqa: E402


def _e(ref, rule, scene, start, end, **basis):
    return ({"ref": ref, "rule": rule, "scene": scene}, {"start": start, "end": end, "basis": basis})


def _refs(bundles):
    return [[it["ref"] for it, _sp in b] for b in bundles]


MOVE = dict(check="location_timeline", known_location="A", known_scene="5", location="B", scene_gap="1")


def test_same_span_same_cause_different_character_is_bundled():
    es = [_e("s#0", "move_destination_mismatch", 6, 10, 20, character="x", **MOVE),
          _e("s#1", "move_destination_mismatch", 6, 10, 20, character="y", **MOVE)]
    assert _refs(ar.bundle(es)) == [["s#0", "s#1"]]


def test_any_other_basis_difference_keeps_flags_apart():
    other = dict(MOVE, known_location="C")
    es = [_e("s#0", "move_destination_mismatch", 6, 10, 20, character="x", **MOVE),
          _e("s#1", "move_destination_mismatch", 6, 10, 20, character="y", **other)]
    assert _refs(ar.bundle(es)) == [["s#0"], ["s#1"]]


def test_different_rule_or_scene_is_not_bundled():
    es = [_e("s#0", "move_destination_mismatch", 6, 10, 20, character="x", **MOVE),
          _e("s#1", "place_conflict", 6, 10, 20, character="x", **MOVE),
          _e("s#2", "move_destination_mismatch", 7, 10, 20, character="x", **MOVE)]
    assert _refs(ar.bundle(es)) == [["s#0"], ["s#1"], ["s#2"]]


def test_adjacent_spans_with_same_cause_are_chained_gap_is_not():
    es = [_e("p#0", "pov_contamination", 2, 0, 10, pov="a", attributed_to="b"),
          _e("p#1", "pov_contamination", 2, 10, 25, pov="a", attributed_to="b"),
          _e("p#2", "pov_contamination", 2, 25, 30, pov="a", attributed_to="b"),
          _e("p#3", "pov_contamination", 2, 31, 40, pov="a", attributed_to="b")]
    assert _refs(ar.bundle(es)) == [["p#0", "p#1", "p#2"], ["p#3"]]


def test_pov_attributed_to_is_part_of_the_cause():
    es = [_e("p#0", "pov_contamination", 4, 0, 10, pov="a", attributed_to="b"),
          _e("p#1", "pov_contamination", 4, 10, 20, pov="a", attributed_to="c")]
    assert _refs(ar.bundle(es)) == [["p#0"], ["p#1"]]


def test_overlapping_but_different_spans_are_not_bundled():
    es = [_e("p#0", "pov_contamination", 1, 0, 10, pov="a", attributed_to="b"),
          _e("p#1", "pov_contamination", 1, 5, 15, pov="a", attributed_to="b")]
    assert _refs(ar.bundle(es)) == [["p#0"], ["p#1"]]


def test_every_flag_lands_in_exactly_one_bundle_and_order_is_kept():
    es = [_e("p#9", "pov_contamination", 9, 50, 60, pov="a", attributed_to="b"),
          _e("m#0", "move_destination_mismatch", 1, 0, 10, character="x", **MOVE),
          _e("p#8", "pov_contamination", 9, 40, 50, pov="a", attributed_to="b"),
          _e("m#1", "move_destination_mismatch", 1, 0, 10, character="y", **MOVE)]
    bs = ar.bundle(es)
    flat = [r for b in _refs(bs) for r in b]
    assert sorted(flat) == sorted(it["ref"] for it, _ in es) and len(flat) == len(set(flat))
    # representative = earliest input; bundles ordered by representative input position
    assert _refs(bs) == [["p#9", "p#8"], ["m#0", "m#1"]]


def test_subject_of():
    assert ar.subject_of("place_conflict", {"character": "k"}) == "k"
    assert ar.subject_of("off_stage_speaker", {"speaker": "f", "utterance_index": 0}) == "f"
    assert ar.subject_of("pov_contamination", {"pov": "a", "attributed_to": "b"}) is None


# --- real public data (scripts/viewer/data, committed diagnose.json snapshots) ---

def _all_works():
    d = ROOT / "scripts" / "viewer" / "data"
    return sorted(p.name for p in d.iterdir() if p.is_dir())


def test_arbitration_counts_on_nine_public_works():
    tot = {"raw": {"confirmed": 0, "candidate": 0, "observation": 0}, "shown": {"confirmed": 0, "candidate": 0, "observation": 0}}
    for w in _all_works():
        bv.build(w, show_pov_candidates=True)  # pov_contamination is dormant by default (D3)
        a = bv.STATS[w]["arbitration"]
        for k in ("raw", "shown"):
            for t in tot[k]:
                tot[k][t] += a[k][t]
        # traceability: every raw ref is in exactly one shown bundle
        refs = [r for b in a["bundles"] for r in b["refs"]]
        assert len(refs) == len(set(refs)) == sum(a["raw"].values())
        # tiers never mix inside a bundle
        assert all(len({b["tier"]}) == 1 for b in a["bundles"])
    assert tot["raw"] == {"confirmed": 0, "candidate": 27, "observation": 4}
    assert tot["shown"] == {"confirmed": 0, "candidate": 23, "observation": 4}


def test_nihyakutoka_move_scene6_is_one_card_with_both_refs():
    html_out = bv.build("000148_000751")
    a = bv.STATS["000148_000751"]["arbitration"]
    multi = [b for b in a["bundles"] if len(b["refs"]) > 1]
    rules = sorted(b["rule"] for b in multi)
    assert rules == ["move_destination_mismatch", "place_conflict"]
    for b in multi:
        assert f'data-refs="{" ".join(b["refs"])}"' in html_out
    assert len(re.findall(r'<details class="members">', html_out)) == 2
    assert 'id="arb-summary"' in html_out

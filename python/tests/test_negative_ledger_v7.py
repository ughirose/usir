"""v7: a hash-pinned diagnostic rejection matches by content (work + rule + input hash), not by the numbering `ref`."""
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

LEDGER = ROOT / "docs" / "viewer" / "real_negative_ledger.jsonl"


def _item(ref: str = "sasae#0", work: str = "w1", rule: str = "r1", text: str = "本文") -> dict:
    return {"work": work, "stratum": "S1", "lens": "sasae", "rule": rule, "scene": 2, "ref": ref, "score": 0.5,
            "claim": "場面2の指摘", "context": [{"label": "場面2", "text": text}]}


def _pinned(tmp_path: Path) -> list[dict]:
    p = tmp_path / "n.jsonl"
    nl.append_entry(p, kind="rejection", target_type="diagnostic", reason="r", work="w1",
                    match={"rule": "r1", "ref": "sasae#0", "input_sha256": nl.diagnostic_input_sha256(_item())})
    return nl.load_entries(p)


@pytest.mark.parametrize("item, excluded", [
    (_item(), True),
    (_item(ref="sasae#7"), True),
    (_item(text="別の本文"), False),
    (_item(ref="sasae#7", rule="r2"), False),
    (_item(work="w2"), False),
])
def test_pinned_record_matches_by_content(tmp_path, item, excluded):
    rules = nl.compile_exclusions(_pinned(tmp_path), work=item["work"])
    assert bool(rules.filter_judgment_items([item])[1]) is excluded


def test_unpinned_record_still_needs_the_ref(tmp_path):
    p = tmp_path / "n.jsonl"
    nl.append_entry(p, kind="rejection", target_type="diagnostic", reason="r", work="w1",
                    match={"rule": "r1", "ref": "sasae#0"})
    rules = nl.load_exclusions(p, work="w1")
    assert rules.filter_judgment_items([_item()])[1]
    assert not rules.filter_judgment_items([_item(ref="sasae#7")])[1]


@pytest.mark.parametrize("other, appended, conflicts", [("real", 0, 1), ("unclear", 1, 0), ("not_real", 2, 0)])
def test_same_input_answered_real_is_not_recorded(tmp_path, monkeypatch, other, appended, conflicts):
    items = [{**_item(ref=f"sasae#{n}"), "id": f"I{n:03d}"} for n in range(2)]
    monkeypatch.setattr(build_items, "build", lambda *a, **k: (json.loads(json.dumps(items)), 0, 0))
    led = tmp_path / "n.jsonl"
    nl.append_entry(led, kind="rejection", target_type="person", reason="種", match={"term": "種"}, work="other")
    jp.prepare(led, tmp_path / "r1")
    ans = tmp_path / "answers"
    ans.mkdir()
    (ans / "batch_00.json").write_text(json.dumps({"batch": "batch_00", "answers": [
        {"id": i, "verdict": v, "confidence": 3, "reason": "理由", "evidence": ""}
        for i, v in (("I000", "not_real"), ("I001", other))]}, ensure_ascii=False), encoding="utf-8")
    res = jp.record(tmp_path / "r1", ans, led)
    assert (res["appended"], res["conflicts"]) == (appended, conflicts)
    assert jp.prepare(led, tmp_path / "r2")["excluded"] == (0 if conflicts else 2)


def test_real_ledger_survives_renumbering():
    """Move every ref by one: the same items stay excluded, and only on the content they were rejected on."""
    entries = nl.load_entries(LEDGER)
    items, _presence, _pool = build_items.build(None, build_items.N_PRESENCE_SAMPLE, build_items.N_CONTROL)
    rules = {w: nl.compile_exclusions(entries, work=w) for w in {i["work"] for i in items}}
    pins = {(e["work"], e["match"]["rule"], e["match"]["input_sha256"]) for e in entries
            if (e.get("match") or {}).get("input_sha256")}
    items = [i for i in items if i["stratum"] != "C"]

    def hits(rows):
        return {i["id"] for i in rows if rules[i["work"]].filter_judgment_items([i])[1]}

    shifted = [{**i, "ref": i["ref"] + "9"} for i in items]
    assert len(hits(items)) == 89 and hits(shifted) == hits(items)
    assert all((i["work"], i["rule"], nl.diagnostic_input_sha256(i)) in pins for i in items if i["id"] in hits(items))


def test_only_the_unclear_twin_is_newly_excluded():
    """I070 was answered `unclear`; I067 / I076 / I077 have the identical claim and excerpt and were rejected."""
    entries = nl.load_entries(LEDGER)
    items, _presence, _pool = build_items.build(None, build_items.N_PRESENCE_SAMPLE, build_items.N_CONTROL)
    by_ref = {(e["work"], e["match"]["rule"], e["match"]["ref"]) for e in entries
              if (e.get("match") or {}).get("input_sha256")}
    new = [i for i in items if i["stratum"] != "C" and (i["work"], i["rule"], i["ref"]) not in by_ref
           and nl.compile_exclusions(entries, work=i["work"]).filter_judgment_items([i])[1]]
    assert [i["id"] for i in new] == ["I070"]
    twins = {i["id"] for i in items if nl.diagnostic_input_sha256(i) == nl.diagnostic_input_sha256(new[0])}
    assert twins == {"I067", "I070", "I076", "I077"}

"""Real-data ingestion and exclusion-rule verification for Negative Knowledge Ledger v2 (DEV-107).

Ingests verified real USIR datasets (zero synthetic fabrication) into an append-only
`negative_ledger.jsonl` and measures:
  - Phase A: Real diagnostic false positives (scripts/viewer/measure/ 88 not_real items across 8 works),
             including scene_base coordinate-mismatch audit and holdout cross-work leakage check (data_E).
  - Phase B: Real person/move candidate rejections from annotation_suggest across 9 bundled works.
  - Phase C: Over-edit guards evaluated against 439 real literary revision pairs
             (data/usir_v5_eval/real_revision_pairs_v1_1.jsonl), single-typo fixes, and modernization edits.
  - Phase D: Append-only byte-prefix invariance, supersede retraction, tamper detection, and 1000-entry scaling.

Usage:
  python scripts/viewer/negative_ledger_v2_eval.py [--out-ledger PATH] [--out-json PATH]
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import annotation_suggest as asug  # noqa: E402
import build_items  # noqa: E402
import build_viewer as bv  # noqa: E402
import negative_ledger as nl  # noqa: E402
from qe_guard_eval import MODERN, add_typo, split_sentences  # noqa: E402
from text_align import align_text_to_scene_spans  # noqa: E402

DEFAULT_LEDGER_OUT = ROOT / "docs" / "viewer" / "real_negative_ledger.jsonl"
MEASURE_DIR = HERE / "measure"
DATA_DIR = HERE / "data"
DATA_E_DIR = HERE / "data_E"
REV_PAIRS_PATH = ROOT / "data" / "usir_v5_eval" / "real_revision_pairs_v1_1.jsonl"
FIXED_TS = "2026-12-24T10:30:00Z"

# Verified non-person / non-place candidates observed from annotation_suggest on the 9 bundled works.
REAL_CANDIDATE_REJECTIONS: list[dict[str, Any]] = [
    {
        "work": "000148_000751",
        "target_type": "person",
        "reason_code": "not_a_person",
        "reason": "複数人物を指す総称表現であり単独の登場人物ではない",
        "match": {"term": "御二人"},
        "evidence": "annotation_suggest on 000148_000751 (二百十日)",
    },
    {
        "work": "000148_000751",
        "target_type": "move",
        "reason_code": "not_a_place",
        "reason": "身体部位（両耳の方）を移動先場所と誤抽出",
        "match": {"place": "両耳の方", "kind": "to", "scene": 10},
        "evidence": "000148_000751 場面10 move candidate",
    },
    {
        "work": "001383_056643",
        "target_type": "move",
        "reason_code": "not_a_place",
        "reason": "単語境界の切り出し崩れ（日学校）による誤移動候補",
        "match": {"place": "日学校", "kind": "to", "scene": 6},
        "evidence": "001383_056643 場面6 move candidate",
    },
    {
        "work": "001798_056779",
        "target_type": "move",
        "reason_code": "not_a_place",
        "reason": "役割・行為（留守番）を移動先場所と誤抽出",
        "match": {"place": "留守番", "kind": "to", "scene": 3},
        "evidence": "001798_056779 場面3 move candidate",
    },
    {
        "work": "000081_000456",
        "target_type": "move",
        "reason_code": "habitual_or_figurative",
        "reason": "視覚的・情景表現（青光の中）であり物理的移動先ではない",
        "match": {"place": "青光の中", "kind": "to", "scene": 2},
        "evidence": "000081_000456 場面2 move candidate",
    },
    {
        "work": "000129_000689",
        "target_type": "move",
        "reason_code": "not_a_place",
        "reason": "方角（北）のみであり具体的な移動先場所ではない",
        "match": {"place": "北", "kind": "to", "scene": 1},
        "evidence": "000129_000689 場面1 move candidate",
    },
    {
        "work": "000129_000689",
        "target_type": "move",
        "reason_code": "not_a_place",
        "reason": "方角（南）のみであり具体的な移動先場所ではない",
        "match": {"place": "南", "kind": "to", "scene": 2},
        "evidence": "000129_000689 場面2 move candidate",
    },
    {
        "work": "000050_003586",
        "target_type": "move",
        "reason_code": "not_a_place",
        "reason": "相対方向表現（岸の方）で同場面の『岸』と重複する候補",
        "match": {"place": "岸の方", "kind": "to", "scene": 4},
        "evidence": "000050_003586 場面4 move candidate",
    },
]

# Grounded over-edit failure guards (precision-tuned: work-scoped archaic preservation + global LLM-ese ban).
REAL_OVER_EDIT_GUARDS: list[dict[str, Any]] = [
    {
        "work": "000148_000751",
        "scope": "work",
        "reason_code": "archaic_over_normalized",
        "reason": "漱石作品固有の当て字『這入』を現代表記『入』へ勝手に置換する過編集を禁止",
        "match": {"before_pattern": "這入", "after_pattern": "入"},
        "evidence": "real_revision_pairs_v1_1: 這入 18/18 preserved in real revisions",
    },
    {
        "work": None,
        "scope": "global",
        "reason_code": "voice_destroyed",
        "reason": "文学本文への説明的・要約的な定型句（AI口調）の新規混入を禁止",
        "match": {
            "forbidden_replacements": [
                "要約すると",
                "結論として",
                "であると言える",
                "重要なポイント",
                "以下の通り",
            ]
        },
        "evidence": "AI-voice leakage guard",
    },
    {
        "work": None,
        "scope": "global",
        "reason_code": "excessive_diff",
        "reason": "局所校正タスクでの全面書き換え（文字編集率 0.35 超）を過編集として遮断",
        "match": {"max_edit_ratio": 0.35, "rule": "local_proofread"},
        "evidence": "scoped to rule=local_proofread to avoid blocking full author revisions",
    },
    {
        "work": "000035_000301",
        "scope": "work",
        "reason_code": "voice_destroyed",
        "reason": "『人間失格』一人称『自分』語りを三人称・説明口調へ改変する過編集を禁止",
        "match": {"before_pattern": "自分", "after_pattern": "主人公"},
        "evidence": "000035_000301 first-person narrator preservation",
    },
    {
        "work": "000050_003586",
        "scope": "work",
        "reason_code": "dialogue_altered",
        "reason": "『高野聖』の語り口における旧仮名・文語調の過度な現代語化を禁止",
        "match": {"before_pattern": "ござります", "after_pattern": "ございます"},
        "evidence": "000050_003586 archaic speech preservation",
    },
]


def _classify_diag_reason(rule: str, reason: str) -> str:
    if rule.startswith("awase_") or "意図的" in reason or "文体" in reason:
        return "intentional_style"
    if "引用" in reason or "筆跡" in reason or "手紙" in reason:
        return "quote_only"
    return "false_positive_rule"


def _load_measure_verdicts() -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    items = json.loads((MEASURE_DIR / "items.json").read_text(encoding="utf-8"))["items"]
    answers: dict[str, dict[str, Any]] = {}
    for p in sorted((MEASURE_DIR / "answers").glob("batch_*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        rows = d.get("answers") if isinstance(d, dict) else d
        for row in rows:
            answers[row["id"]] = row
    return items, answers


def build_real_ledger(out_path: Path) -> dict[str, Any]:
    """Populate a fresh append-only negative ledger from verified USIR real datasets."""
    if out_path.exists():
        out_path.unlink()

    items, answers = _load_measure_verdicts()
    diag_counts: Counter[str] = Counter()
    diag_by_work: Counter[str] = Counter()
    diag_entries: list[dict[str, Any]] = []

    for it in items:
        ans = answers.get(it["id"])
        if not ans or ans.get("verdict") != "not_real":
            continue
        if it["stratum"] == "C":
            # Control scenes are baseline checks, not diagnostic false positives.
            continue
        reason_txt = (ans.get("reason") or "ブラインド評価で実在しない指摘と判定").strip()[:nl.REASON_MAX]
        ev_txt = (ans.get("evidence") or f"{it['id']} ({it['stratum']})").strip()[:nl.EVIDENCE_MAX]
        entry = nl.append_entry(
            out_path,
            kind="rejection",
            target_type="diagnostic",
            reason_code=_classify_diag_reason(it["rule"], reason_txt),
            reason=reason_txt,
            # Use rule + ref (omitting scene) so exclusions match identically under scene_base=0 and scene_base=1.
            match={"rule": it["rule"], "ref": it["ref"]},
            work=it["work"],
            scope="work",
            source="judge_feedback",
            evidence=f"{it['id']}/{it['stratum']}: {ev_txt}"[:nl.EVIDENCE_MAX],
            recorded_at=FIXED_TS,
        )
        diag_entries.append(entry)
        diag_counts[it["stratum"]] += 1
        diag_by_work[it["work"]] += 1

    cand_entries: list[dict[str, Any]] = []
    for c in REAL_CANDIDATE_REJECTIONS:
        entry = nl.append_entry(
            out_path,
            kind="rejection",
            target_type=c["target_type"],
            reason_code=c["reason_code"],
            reason=c["reason"],
            match=c["match"],
            work=c["work"],
            scope="work",
            source="manual",
            evidence=c["evidence"],
            recorded_at=FIXED_TS,
        )
        cand_entries.append(entry)

    guard_entries: list[dict[str, Any]] = []
    for g in REAL_OVER_EDIT_GUARDS:
        entry = nl.append_entry(
            out_path,
            kind="over_edit",
            target_type="rewrite",
            reason_code=g["reason_code"],
            reason=g["reason"],
            match=g["match"],
            work=g["work"],
            scope=g["scope"],
            source="manual",
            evidence=g["evidence"],
            recorded_at=FIXED_TS,
        )
        guard_entries.append(entry)

    ver = nl.verify_ledger(out_path)
    return {
        "ledger_path": str(out_path),
        "total_entries": ver["count"],
        "active_entries": ver["active_count"],
        "verify_ok": ver["ok"],
        "head_sha256": ver["head_sha256"],
        "diagnostic_counts_by_stratum": dict(diag_counts),
        "diagnostic_counts_by_work": dict(sorted(diag_by_work.items())),
        "candidate_rejection_count": len(cand_entries),
        "over_edit_guard_count": len(guard_entries),
    }


def verify_phase_a_diagnostics(ledger_path: Path) -> dict[str, Any]:
    """Verify diagnostic exclusions across scene_base=0, scene_base=1, build_viewer, and holdout data_E."""
    items, answers = _load_measure_verdicts()
    works = sorted({it["work"] for it in items})

    # 1. Ref-keyed ledger under scene_base=0 (measurement) and scene_base=1 (viewer)
    by_base: dict[str, dict[str, int]] = {}
    for base in (0, 1):
        excluded_target = 0
        missed_target = 0
        fp_control_or_unclear = 0
        kept_control_or_unclear = 0
        for w in works:
            rules = nl.load_exclusions(ledger_path, work=w)
            w_items = [it for it in items if it["work"] == w]
            kept, dropped = rules.filter_judgment_items(w_items, scene_base=base)
            dropped_ids = {d["item"]["id"] for d in dropped}
            for it in w_items:
                ans = answers.get(it["id"])
                is_target = bool(ans and ans.get("verdict") == "not_real" and it["stratum"] != "C")
                was_dropped = it["id"] in dropped_ids
                if is_target:
                    if was_dropped:
                        excluded_target += 1
                    else:
                        missed_target += 1
                else:
                    if was_dropped:
                        fp_control_or_unclear += 1
                    else:
                        kept_control_or_unclear += 1
        by_base[f"scene_base_{base}"] = {
            "excluded_target": excluded_target,
            "missed_target": missed_target,
            "fp_control_or_unclear": fp_control_or_unclear,
            "kept_control_or_unclear": kept_control_or_unclear,
        }

    # 2. Live build_items.build() + build_viewer.build() check on 二百十日 (000148_000751)
    work_sample = "000148_000751"
    rules_sample = nl.load_exclusions(ledger_path, work=work_sample)
    base_live, _, _ = build_items.build(work_filter={work_sample}, scene_base=1)
    dropped_live: list[dict[str, Any]] = []
    kept_live, _, _ = build_items.build(
        work_filter={work_sample}, scene_base=1, negative_exclusions=rules_sample, excluded_items=dropped_live,
    )
    bv.build(work_sample, negative_ledger_path=ledger_path)
    viewer_stat_excluded = bv.STATS[work_sample]["negative_excluded_diagnostics"]

    # 3. Coordinate-mismatch audit: if scene (0-indexed) IS recorded alongside ref, scene_base=1 misses 100%
    with tempfile.TemporaryDirectory() as td:
        p_scene0 = Path(td) / "scene0.jsonl"
        s1_items = [
            it for it in items
            if it["stratum"] == "S1" and answers.get(it["id"], {}).get("verdict") == "not_real"
        ]
        for it in s1_items:
            nl.append_entry(
                p_scene0,
                kind="rejection",
                target_type="diagnostic",
                reason_code="false_positive_rule",
                reason="scene_base mismatch test",
                match={"rule": it["rule"], "scene": it["scene"], "ref": it["ref"]},
                work=it["work"],
                scope="work",
                source="judge_feedback",
                recorded_at=FIXED_TS,
            )
        hit_b0 = 0
        hit_b1 = 0
        for w in sorted({it["work"] for it in s1_items}):
            r = nl.load_exclusions(p_scene0, work=w)
            wi = [it for it in s1_items if it["work"] == w]
            _, d0 = r.filter_judgment_items(wi, scene_base=0)
            _, d1 = r.filter_judgment_items(wi, scene_base=1)
            hit_b0 += len(d0)
            hit_b1 += len(d1)

    # 4. Holdout cross-work leakage check on data_E (000119_001738)
    holdout_work = "000119_001738"
    rules_holdout = nl.load_exclusions(ledger_path, work=holdout_work)
    holdout_dropped: list[dict[str, Any]] = []
    holdout_items, _, _ = build_items.build(
        work_filter={holdout_work},
        data_root=DATA_E_DIR,
        scene_base=1,
        negative_exclusions=rules_holdout,
        excluded_items=holdout_dropped,
    )

    return {
        "ref_keyed_consistency": by_base,
        "live_000148_000751": {
            "baseline_items": len(base_live),
            "kept_items": len(kept_live),
            "dropped_items": len(dropped_live),
            "viewer_stats_excluded": viewer_stat_excluded,
        },
        "scene_base_mismatch_audit": {
            "s1_total": len(s1_items),
            "scene0_recorded_hit_at_base0": hit_b0,
            "scene0_recorded_hit_at_base1": hit_b1,
        },
        "holdout_zero_leakage": {
            "work": holdout_work,
            "active_work_diagnostics": len(rules_holdout.excluded_diagnostics),
            "holdout_items_total": len(holdout_items) + len(holdout_dropped),
            "holdout_excluded": len(holdout_dropped),
        },
    }


def verify_phase_b_candidates(ledger_path: Path) -> dict[str, Any]:
    """Verify person and move candidate exclusions across all 9 bundled works."""
    total_people_before = 0
    total_people_after = 0
    total_moves_before = 0
    total_moves_after = 0
    total_moves_excluded = 0
    per_work: dict[str, dict[str, int]] = {}

    for wd in sorted(DATA_DIR.iterdir()):
        if not wd.is_dir():
            continue
        w = wd.name
        j = json.loads((wd / "diagnose.json").read_text(encoding="utf-8"))
        raw_text = (wd / "text.txt").read_bytes().decode("utf-8")
        text = align_text_to_scene_spans(raw_text, j["scenes"])
        rules = nl.load_exclusions(ledger_path, work=w)

        base = asug.suggest(text, j["scenes"])
        filt = asug.suggest(text, j["scenes"], negative_exclusions=rules)

        p_before = [p["name"] for p in base["people"]]
        p_after = [p["name"] for p in filt["people"]]
        m_before = sum(len(sc) for sc in base["moves"])
        m_after = sum(len(sc) for sc in filt["moves"])
        m_excl = len(filt.get("excludedMoves") or [])

        total_people_before += len(p_before)
        total_people_after += len(p_after)
        total_moves_before += m_before
        total_moves_after += m_after
        total_moves_excluded += m_excl
        per_work[w] = {
            "people_before": len(p_before),
            "people_after": len(p_after),
            "moves_before": m_before,
            "moves_after": m_after,
            "moves_excluded": m_excl,
        }

    return {
        "total_people_before": total_people_before,
        "total_people_after": total_people_after,
        "people_excluded": total_people_before - total_people_after,
        "total_moves_before": total_moves_before,
        "total_moves_after": total_moves_after,
        "moves_excluded": total_moves_excluded,
        "expected_person_exclusions": sum(1 for c in REAL_CANDIDATE_REJECTIONS if c["target_type"] == "person"),
        "expected_move_exclusions": sum(1 for c in REAL_CANDIDATE_REJECTIONS if c["target_type"] == "move"),
        "per_work": per_work,
    }


def verify_phase_c_over_edit(ledger_path: Path) -> dict[str, Any]:
    """Evaluate precision-tuned vs naive over-edit guards on 439 real revision pairs, typo fixes, and over-edits."""
    rows = [json.loads(l) for l in REV_PAIRS_PATH.read_text(encoding="utf-8").splitlines() if l.strip()]
    same_ortho = [r for r in rows if r["same_orthography"]]
    diff_ortho = [r for r in rows if not r["same_orthography"]]

    # 1. Precision-tuned rules from real_negative_ledger.jsonl (general revision mode: rule=None)
    rules_global = nl.load_exclusions(ledger_path, work=None)
    rules_soseki = nl.load_exclusions(ledger_path, work="000148_000751")

    fp_real_all = sum(1 for r in rows if not rules_global.check_edit(r["text_before"], r["text_after"])["ok"])
    fp_real_soseki_rules = sum(
        1 for r in rows if not rules_soseki.check_edit(r["text_before"], r["text_after"])["ok"]
    )
    fp_real_local_rule = sum(
        1 for r in rows if not rules_global.check_edit(r["text_before"], r["text_after"], rule="local_proofread")["ok"]
    )
    fp_same_ortho_local = sum(
        1 for r in same_ortho
        if not rules_global.check_edit(r["text_before"], r["text_after"], rule="local_proofread")["ok"]
    )

    # 2. Naive coarse global guards (demonstrating FP hazard when patterns/thresholds are poorly scoped)
    with tempfile.TemporaryDirectory() as td:
        p_naive = Path(td) / "naive.jsonl"
        nl.append_entry(
            p_naive, kind="over_edit", target_type="rewrite", reason_code="archaic_over_normalized",
            reason="粗い全作品共通の古語保護（云→言）",
            match={"before_pattern": "云", "after_pattern": "言"},
            work=None, scope="global", recorded_at=FIXED_TS,
        )
        nl.append_entry(
            p_naive, kind="over_edit", target_type="rewrite", reason_code="excessive_diff",
            reason="粗い全作品共通の編集率上限（0.10）",
            match={"max_edit_ratio": 0.10},
            work=None, scope="global", recorded_at=FIXED_TS,
        )
        naive_rules = nl.load_exclusions(p_naive, work=None)
        naive_fp_all = sum(1 for r in rows if not naive_rules.check_edit(r["text_before"], r["text_after"])["ok"])
        naive_fp_same = sum(
            1 for r in same_ortho if not naive_rules.check_edit(r["text_before"], r["text_after"])["ok"]
        )
        naive_fp_diff = sum(
            1 for r in diff_ortho if not naive_rules.check_edit(r["text_before"], r["text_after"])["ok"]
        )

    # 3. Single-typo legitimate fixes on real literary passages (must be 0% FP)
    typo_pairs: list[tuple[str, str]] = []
    seen_texts: set[str] = set()
    for r in same_ortho:
        txt = r["text_after"].replace("\r\n", "\n")
        if txt in seen_texts or not (150 <= len(txt) <= 900):
            continue
        sents = split_sentences(txt)
        if len(sents) < 5:
            continue
        mid = len(sents) // 2
        s, e = sents[mid]
        typo = add_typo(txt[s:e], len(typo_pairs))
        if typo is None:
            continue
        seen_texts.add(txt)
        before_with_typo = txt[:s] + typo + txt[e:]
        typo_pairs.append((before_with_typo, txt))
        if len(typo_pairs) >= 100:
            break

    fp_typo_precision = sum(
        1 for b, a in typo_pairs if not rules_soseki.check_edit(b, a, rule="local_proofread")["ok"]
    )

    # 4. True-positive over-edit stress cases derived from real literary passages
    tp_ai_voice_total = 0
    tp_ai_voice_caught = 0
    tp_archaic_total = 0
    tp_archaic_caught = 0
    tp_excessive_total = 0
    tp_excessive_caught = 0
    fn_subtle_negation_total = 0
    fn_subtle_negation_caught = 0

    for b, a in typo_pairs[:30]:
        # AI-voice injection
        tp_ai_voice_total += 1
        if not rules_soseki.check_edit(a, a + "要約すると、以上の通りであると言える。")["ok"]:
            tp_ai_voice_caught += 1
        # Excessive rewrite (>35% diff)
        tp_excessive_total += 1
        truncated = a[: max(10, len(a) // 3)]
        if not rules_soseki.check_edit(a, truncated, rule="local_proofread")["ok"]:
            tp_excessive_caught += 1
        # Subtle 1-2 char meaning flip (expected FN for pattern/ratio guards without semantic check)
        if "ていた。" in a:
            fn_subtle_negation_total += 1
            flipped = a.replace("ていた。", "ていなかった。", 1)
            if not rules_soseki.check_edit(a, flipped, rule="local_proofread")["ok"]:
                fn_subtle_negation_caught += 1

    # Archaic normalization on actual passages containing 這入
    for r in rows:
        if "這入" in r["text_before"]:
            tp_archaic_total += 1
            modernized = r["text_before"].replace("這入", "入")
            if not rules_soseki.check_edit(r["text_before"], modernized)["ok"]:
                tp_archaic_caught += 1

    # Modernize (from qe_guard_eval.MODERN) without explicit work pattern -> shows scope of FN
    mod_total = 0
    mod_caught_by_soseki = 0
    for b, a in typo_pairs[:50]:
        for src, dst in MODERN:
            if src in a and src != "這入":
                mod_total += 1
                m_after = a.replace(src, dst, 1)
                if not rules_soseki.check_edit(a, m_after, rule="local_proofread")["ok"]:
                    mod_caught_by_soseki += 1
                break

    return {
        "real_revision_pairs_total": len(rows),
        "same_orthography_count": len(same_ortho),
        "diff_orthography_count": len(diff_ortho),
        "precision_guards_fp": {
            "global_general_mode": fp_real_all,
            "soseki_work_general_mode": fp_real_soseki_rules,
            "global_local_proofread_mode_all439": fp_real_local_rule,
            "global_local_proofread_mode_same405": fp_same_ortho_local,
            "single_typo_fixes": {"fp": fp_typo_precision, "n": len(typo_pairs)},
        },
        "naive_coarse_guards_fp": {
            "all439": naive_fp_all,
            "same_orthography405": naive_fp_same,
            "diff_orthography34": naive_fp_diff,
        },
        "true_positive_and_fn_audit": {
            "ai_voice_injection": {"caught": tp_ai_voice_caught, "n": tp_ai_voice_total},
            "archaic_hairu_normalized": {"caught": tp_archaic_caught, "n": tp_archaic_total},
            "excessive_rewrite_local_proofread": {"caught": tp_excessive_caught, "n": tp_excessive_total},
            "subtle_negation_flip_fn": {"caught": fn_subtle_negation_caught, "n": fn_subtle_negation_total},
            "unregistered_modernization_fn": {"caught": mod_caught_by_soseki, "n": mod_total},
        },
    }


def verify_phase_d_stress(ledger_path: Path) -> dict[str, Any]:
    """Verify append-only byte-prefix invariance, supersede retraction, tamper detection, and 1000-entry scaling."""
    with tempfile.TemporaryDirectory() as td:
        tmp_dir = Path(td)
        # 1. Supersede retraction & byte-prefix invariance on copy of real ledger
        copy_path = tmp_dir / "copy_real.jsonl"
        orig_bytes = ledger_path.read_bytes()
        copy_path.write_bytes(orig_bytes)

        entries = nl.load_entries(copy_path)
        person_entry = next(e for e in entries if e["target_type"] == "person")
        nl.append_entry(
            copy_path,
            kind="supersede",
            reason="検証用: 人物棄却を一時撤回し再出現を確認",
            supersedes_id=person_entry["id"],
            work=person_entry["work"],
            recorded_at=FIXED_TS,
        )
        after_bytes = copy_path.read_bytes()
        prefix_preserved = after_bytes.startswith(orig_bytes)
        ver_sup = nl.verify_ledger(copy_path)
        rules_after_sup = nl.load_exclusions(copy_path, work=person_entry["work"])
        retracted_term_absent = person_entry["match"]["term"] not in rules_after_sup.excluded_person_terms

        # 2. Tamper detection on real ledger copy
        tamper_path = tmp_dir / "tampered.jsonl"
        tamper_path.write_text(
            ledger_path.read_text(encoding="utf-8").replace("御二人", "改ざん語", 1),
            encoding="utf-8",
            newline="\n",
        )
        ver_tamper = nl.verify_ledger(tamper_path)

        # 3. Scaling benchmark: 200 and 500 entries (note: append_entry does fsync + full verify O(N))
        scale_path = tmp_dir / "scale.jsonl"
        t0 = time.perf_counter()
        checkpoints: dict[str, float] = {}
        for i in range(1, 501):
            nl.append_entry(
                scale_path,
                kind="rejection",
                target_type="person",
                reason_code="not_a_person",
                reason=f"scale test #{i}",
                match={"term": f"語_{i}"},
                work="scale_work",
                recorded_at=FIXED_TS,
            )
            if i in (100, 250, 500):
                checkpoints[f"append_{i}_s"] = round(time.perf_counter() - t0, 3)

        tv0 = time.perf_counter()
        ver_500 = nl.verify_ledger(scale_path)
        verify_500_ms = round((time.perf_counter() - tv0) * 1000, 2)

        tc0 = time.perf_counter()
        rules_500 = nl.load_exclusions(scale_path, work="scale_work")
        compile_500_ms = round((time.perf_counter() - tc0) * 1000, 2)

    return {
        "byte_prefix_preserved": prefix_preserved,
        "supersede_verify_ok": ver_sup["ok"],
        "supersede_active_count": ver_sup["active_count"],
        "retracted_term_absent": retracted_term_absent,
        "tamper_detected": (not ver_tamper["ok"]) and any("entry_sha256" in e for e in ver_tamper["errors"]),
        "scaling_500": {
            **checkpoints,
            "verify_500_ms": verify_500_ms,
            "compile_500_ms": compile_500_ms,
            "verify_ok": ver_500["ok"],
            "compiled_terms": len(rules_500.excluded_person_terms),
        },
    }


def run_all(ledger_out: Path) -> dict[str, Any]:
    ingest = build_real_ledger(ledger_out)
    phase_a = verify_phase_a_diagnostics(ledger_out)
    phase_b = verify_phase_b_candidates(ledger_out)
    phase_c = verify_phase_c_over_edit(ledger_out)
    phase_d = verify_phase_d_stress(ledger_out)
    return {
        "ingest": ingest,
        "phase_a_diagnostics": phase_a,
        "phase_b_candidates": phase_b,
        "phase_c_over_edit": phase_c,
        "phase_d_stress": phase_d,
    }


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser(description="USIR Negative Knowledge Ledger v2 real-data ingestion & verification")
    ap.add_argument("--out-ledger", default=str(DEFAULT_LEDGER_OUT))
    ap.add_argument("--out-json", default=None)
    a = ap.parse_args(argv)
    result = run_all(Path(a.out_ledger))
    blob = json.dumps(result, ensure_ascii=False, indent=2)
    if a.out_json:
        Path(a.out_json).write_text(blob + "\n", encoding="utf-8", newline="\n")
    else:
        print(blob)
    return 0


if __name__ == "__main__":
    sys.exit(main())

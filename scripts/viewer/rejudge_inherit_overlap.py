"""Overlap-based inheritance check for the 93 re-judgments (2026-12-06). Mechanical only; no judging.

Question: is the part of the excerpt that the flagged item is about unchanged inside the region where the
old and new excerpts overlap? If yes, the old judgment is marked inheritable (old verdict recorded as audit only).

Definitions (fixed before running; one run, no tuning):
- Overlap: per block, difflib.SequenceMatcher(autojunk=False) on CRLF-normalized old/new text; the "equal" opcodes
  are the overlap. Block count, block labels, claim, stratum/rule/scene, JUDGE_PROMPT, diagnose.json, answers files
  and old-answer presence must be unchanged (same hard conditions as rejudge_inherit.py).
- Target locator (what the item is about), by rule:
    * pov_contamination: the 【…】 span in the old excerpt.
    * awase_detachment / awase_irony / control (scene-level claims, no location in the claim): the whole
      flagged-scene block (label contains 「指摘された場面」; a single-block excerpt is the flagged scene itself). Unchanged only if that block is identical.
    * other rules: every literal occurrence of each 『…』 phrase (len >= 2) of the claim in any excerpt block.
      Phrases that do not occur literally in the old excerpt (e.g. internal IDs) are ignored.
  The old judgment's `evidence` string (if it occurs literally in the old excerpt) is an additional anchor.
- Window: anchor occurrence [s,e) widened to [s-W, e+W), W = 60 characters, clipped at the block ends.
- Unchanged: old[window] equals new at the position mapped through the overlap (exact string equality), the
  number of occurrences of the anchor in the block is equal in old and new.
- Result per item:
    inherit      >= 1 claim/mark/scene anchor, all anchors unchanged, no window clipped differently, hard conditions OK.
    needs_review windows unchanged but a boundary case: window clipped at a block end in old but new continues
                 (or the reverse), occurrence count differs, evidence anchor changed while claim anchors are
                 unchanged, or only the evidence anchor could be located.
    residual     any claim/mark/scene anchor window changed or missing in new, no locator found, or hard condition changed.
"""
import argparse
import difflib
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rejudge_inherit as R  # noqa: E402
import rejudge_inherit_relaxed as X  # noqa: E402

W = 60
SCENE_RULES = {"awase_detachment", "awase_irony", "control"}
SOFT = {"excerpt_changed", "marked_span_changed"}


def occurrences(text, phrase):
    out, k = [], text.find(phrase)
    while k >= 0:
        out.append((k, k + len(phrase)))
        k = text.find(phrase, k + 1)
    return out


def map_index(ops, i):
    """Old index -> new index if i lies in an equal opcode, else None."""
    for tag, i1, i2, j1, j2 in ops:
        if tag == "equal" and i1 <= i < i2:
            return j1 + (i - i1)
    return None


def window_check(old, new, ops, s, e):
    """Return (status, detail). status: unchanged | changed | boundary."""
    a, b = max(0, s - W), min(len(old), e + W)
    na, nb_last = map_index(ops, a), map_index(ops, b - 1)
    if na is None or nb_last is None:
        return "changed", "window_not_in_overlap"
    nb = nb_last + 1
    if nb - na != b - a or old[a:b] != new[na:nb]:
        return "changed", "window_text_differs"
    # clipped window: boundary case if the new block does not end/start at the same place
    start_clip = (s - W < 0)
    end_clip = (e + W > len(old))
    if start_clip != (na == 0) or end_clip != (nb == len(new)):
        return "boundary", "window_clipped_differently"
    return "unchanged", None


def anchors_for(entry_old, entry_new, answer):
    """List of (kind, phrase). kind: mark | claim | scene | evidence."""
    rule = entry_new["rule"]
    out = []
    if rule in SCENE_RULES:
        out.append(("scene", None))
    else:
        for b in entry_old["context"]:
            m = re.search(r"【(.*?)】", b["text"].replace("\r\n", "\n"), re.S)
            if m:
                out.append(("mark", "【" + m.group(1) + "】"))
        for q in re.findall(r"『(.*?)』", entry_new["claim"].replace("\r\n", "\n")):
            if len(q) >= 2:
                out.append(("claim", q))
    ev = ((answer or {}).get("evidence") or "").replace("\r\n", "\n")
    if ev:
        out.append(("evidence", ev))
    return out


def analyse(old, nw, answer, strict_res):
    hard = [r for r in strict_res["reasons"] if r not in SOFT]
    ob = [(b["label"].replace("\r\n", "\n"), b["text"].replace("\r\n", "\n")) for b in old["context"]]
    nb = [(b["label"].replace("\r\n", "\n"), b["text"].replace("\r\n", "\n")) for b in nw["context"]]
    res = {"hard_reasons": hard, "anchors": [], "category": None, "flags": []}
    if hard or len(ob) != len(nb):
        res["category"] = "residual"
        res["flags"].append("hard_condition_changed")
        return res
    ops = [difflib.SequenceMatcher(None, o[1], n[1], autojunk=False).get_opcodes() for o, n in zip(ob, nb)]
    for kind, phrase in anchors_for(old, nw, answer):
        rec = {"kind": kind, "phrase": phrase, "occurrences": []}
        if kind == "scene":
            flagged = [k for k, (ol, _t) in enumerate(ob) if "指摘された場面" in ol] or [len(ob) - 1]
            for k, ((ol, ot), (nl, nt)) in enumerate(zip(ob, nb)):
                if k in flagged:
                    rec["occurrences"].append({"block": k, "status": "unchanged" if ot == nt else "changed",
                                               "detail": None if ot == nt else "scene_block_differs"})
        else:
            for k, ((ol, ot), (nl, nt)) in enumerate(zip(ob, nb)):
                occ = occurrences(ot, phrase)
                if len(occ) != len(occurrences(nt, phrase)):
                    rec["occurrences"].append({"block": k, "status": "boundary", "detail": "occurrence_count_differs"})
                for s, e in occ:
                    st, dt = window_check(ot, nt, ops[k], s, e)
                    rec["occurrences"].append({"block": k, "status": st, "detail": dt})
        rec["located"] = bool(rec["occurrences"])
        res["anchors"].append(rec)
    main = [a for a in res["anchors"] if a["kind"] != "evidence" and a["located"]]
    ev = [a for a in res["anchors"] if a["kind"] == "evidence" and a["located"]]
    st = lambda recs: {o["status"] for a in recs for o in a["occurrences"]}
    if not main:
        res["category"] = "needs_review" if ev and st(ev) == {"unchanged"} else "residual"
        res["flags"].append("no_claim_anchor_located" + ("_evidence_only_unchanged" if res["category"] == "needs_review" else ""))
        return res
    ms = st(main)
    if "changed" in ms:
        res["category"] = "residual"
        res["flags"].append("target_window_changed")
    elif "boundary" in ms:
        res["category"] = "needs_review"
        res["flags"] += sorted({o["detail"] for a in main for o in a["occurrences"] if o["status"] == "boundary"})
    elif ev and st(ev) != {"unchanged"}:
        res["category"] = "needs_review"
        res["flags"].append("evidence_window_not_unchanged")
    else:
        res["category"] = "inherit"
    return res


def render_md(entries, date):
    groups = R.group_shared_excerpts(entries)
    gid = {k: n for n, g in enumerate(groups, 1) for k in g}
    L = [f"# 残件・要確認リスト（重なり条件・{date}）", "",
         "- 生成: `scripts/viewer/rejudge_inherit_overlap.py`（機械的な切り分けのみ。AI は判定していない）",
         f"- 定義はスクリプト冒頭の docstring と `result_overlap_{date}.json` の summary を参照（窓 W={W} 文字）。",
         "- 旧判定は盲検性のため載せていない（監査用に result JSON の `old_judgment_audit`）。",
         "- 抜粋本文は準備シートの該当節を参照。グループは新抜粋が完全に同じ項目。", ""]
    for title, cat in (("A. 残件", "residual"), ("B. 要確認（継承可に含めない）", "needs_review")):
        es = [e for e in entries if e["category"] == cat]
        L += [f"# {title}（{len(es)} 件 / {len({gid[e['key']] for e in es})} グループ）", ""]
        order = []
        for e in es:
            if gid[e["key"]] not in order:
                order.append(gid[e["key"]])
        for g in order:
            mem = [e for e in es if gid[e["key"]] == g]
            e0 = mem[0]
            L += [f"## G{g:02d}（{e0['set']} / 場面 {e0['scene']} / {len(mem)} 件）", "",
                  f"準備シート: `{R.SETS[e0['set']]['prep']}`", "",
                  "| 項目ID | 層 | 規則 | 場面 | 理由 |", "| --- | --- | --- | --- | --- |"]
            for e in mem:
                L.append(f"| {e['id']} | {e['stratum']} | {e['rule']} | {e['scene']} | {' '.join(e['flags'])} |")
            L.append("")
            for e in mem:
                L.append(f"- {e['id']} 指摘: {e['claim']}")
            L.append("")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="20261206")
    args = ap.parse_args()
    entries = []
    for name, cfg in R.SETS.items():
        for (nm, i, old, nw, ans, fpo, fpn, ach, ref) in X.load_set(name, cfg):
            sr = R.classify(old, nw, ans, fpo, fpn, answer_changed=ach)
            r = analyse(old, nw, ans, sr)
            a = ans or {}
            entries.append({"set": nm, "id": i, "key": f"{nm}:{i}", "work": nw["work"], "stratum": nw["stratum"],
                            "rule": nw["rule"], "scene": nw["scene"], "claim": nw["claim"], "context": nw["context"],
                            "old_ref": ref, "old_judgment_audit": {"verdict": a.get("verdict"), "confidence": a.get("confidence")},
                            **r})
    groups = R.group_shared_excerpts(entries)
    gid = {k: n for n, g in enumerate(groups, 1) for k in g}
    cat = Counter(e["category"] for e in entries)
    by_rule = {}
    for e in entries:
        by_rule.setdefault(e["rule"], Counter())[e["category"]] += 1
    flags = Counter(f for e in entries if e["category"] != "inherit" for f in e["flags"])
    ng = lambda c: len({gid[e["key"]] for e in entries if e["category"] == c})
    summary = {"date": args.date, "total": len(entries), "window_W": W, "category_counts": dict(cat),
               "by_rule": {k: dict(v) for k, v in by_rule.items()}, "flag_counts": dict(flags),
               "residual_groups": ng("residual"), "needs_review_groups": ng("needs_review"),
               "inherit_groups": ng("inherit")}
    print(json.dumps(summary, ensure_ascii=False))
    for e in entries:
        e["excerpt_group"] = f"G{gid[e['key']]:02d}"
    slim = [{k: v for k, v in e.items() if k != "context"} for e in entries]
    jp = R.OUT_DIR / f"result_overlap_{args.date}.json"
    mp = R.OUT_DIR / f"residual_overlap_{args.date}.md"
    for p in (jp, mp):
        if p.exists():
            raise SystemExit(f"refusing to overwrite {p}")
    jp.write_text(json.dumps({"summary": summary, "items": slim}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    mp.write_text(render_md(entries, args.date) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

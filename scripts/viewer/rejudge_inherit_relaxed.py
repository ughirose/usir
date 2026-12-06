"""Relaxed inheritance check for the 93 re-judgments (2026-12-06). Mechanical triage only; no judging.

Decision (2026-12-06): an old judgment is inherited when the old and new excerpts differ only in
whitespace and/or light punctuation. Everything else stays a residual for human judgment.
Differences that might affect a judgment (quotes, ?!, dashes, ellipses, middle dots, whitespace between
ASCII alphanumerics, differences inside a marked 【…】 span other than whitespace) are not inherited;
they are reported separately as "needs_review".

All non-excerpt conditions are unchanged from rejudge_inherit.py: claim, stratum/rule/scene,
JUDGE_PROMPT, diagnose.json, answers files, old answer present, block count and block labels.
This script never produces a verdict: for inherited items it only records the old verdict (audit field).

Usage: python scripts/viewer/rejudge_inherit_relaxed.py [--date 20261206] [--strict]
  --strict applies the old (exact) condition, to reproduce the 2026-12-05 result as a regression check.
"""
import argparse
import difflib
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rejudge_inherit as R  # noqa: E402

OUT_DIR = R.OUT_DIR
LIGHT_PUNCT = set("、。，．,.")
KEEP = set("【】")  # structure markers, never stripped
EXTRA_HEAVY = set("ー―－—–…‥・〜~")  # dash / ellipsis / long-vowel / middle dot: treated as meaningful
WS_RE = re.compile(r"\s+", re.U)
ASCII_ALNUM = re.compile(r"[0-9A-Za-z]")


def strip_ws(t):
    return WS_RE.sub("", t)


def strip_light(t):
    return "".join(c for c in t if c not in LIGHT_PUNCT)


def is_punct(c):
    return c not in KEEP and (unicodedata.category(c)[0] in "PS" or c in EXTRA_HEAVY)


def strip_all_punct(t):
    return "".join(c for c in t if not is_punct(c))


def span(t):
    m = re.search(r"【(.*?)】", t, re.S)
    return None if m is None else m.group(1)


def ws_between_ascii(t):
    return re.search(r"[0-9A-Za-z]\s+[0-9A-Za-z]", t) is not None


def diff_fragments(a, b):
    out = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag != "equal":
            out.append([tag, a[i1:i2], b[j1:j2]])
    return out


def block_kind(old, new):
    """Return (kind, detail) for one block text pair (both already CRLF-normalized).
    kind: same | space | punct | both  -> inheritable
          review                       -> not inheritable, flagged for review
          real                         -> real text difference"""
    if old == new:
        return "same", None
    so, sn = span(old), span(new)
    wo, wn = strip_ws(old), strip_ws(new)
    if wo == wn:
        # whitespace only. Flag if whitespace removal joins ASCII alphanumerics on either side.
        if ws_between_ascii(old) or ws_between_ascii(new):
            return "review", "ws_between_ascii_alnum"
        return "space", None
    lo, ln = strip_light(wo), strip_light(wn)
    if lo == ln:
        if span_changed_beyond_ws(so, sn):
            return "review", "punct_inside_marked_span"
        if ws_between_ascii(old) or ws_between_ascii(new):
            return "review", "ws_between_ascii_alnum"
        # punct only if the whitespace-free texts differ only by light punct and whitespace layout is equal
        return ("punct" if strip_light(old) == strip_light(new) else "both"), None
    if strip_all_punct(lo) == strip_all_punct(ln):
        return "review", "heavy_punct_difference"
    return "real", None


def span_changed_beyond_ws(so, sn):
    if so is None and sn is None:
        return False
    if so is None or sn is None:
        return True
    return strip_ws(so) != strip_ws(sn)


def classify_relaxed(old, new, strict_res, strict_mode=False):
    """strict_res: result of R.classify (exact condition)."""
    reasons = list(strict_res["reasons"])
    if strict_mode:
        return {"category": strict_res["category"], "relaxed_kind": None, "review_flags": [],
                "blocks_relaxed": [], "diff_fragments": [], "hard_reasons": reasons}
    fo, fn = R.excerpt_fingerprint(old["context"]), R.excerpt_fingerprint(new["context"])
    soft = {"excerpt_changed", "marked_span_changed"}
    hard = [r for r in reasons if r not in soft]
    blocks, flags, frags = [], [], []
    if len(fo) == len(fn):
        for k, (bo, bn) in enumerate(zip(fo, fn)):
            kind, detail = block_kind(bo[1], bn[1])
            blocks.append({"block": k, "kind": kind, "detail": detail})
            if kind == "review":
                flags.append(detail)
            if kind != "same":
                frags.append({"block": k, "frags": diff_fragments(bo[1], bn[1])})
    kinds = [b["kind"] for b in blocks]
    res = {"relaxed_kind": None, "review_flags": sorted(set(flags)), "blocks_relaxed": blocks,
           "diff_fragments": frags, "hard_reasons": hard}
    if hard or "real" in kinds or not blocks:
        res["category"] = "residual"
    elif "review" in kinds:
        res["category"] = "needs_review"
    else:
        used = {k for k in kinds if k != "same"}
        sp = "space" in used or "both" in used
        pu = "punct" in used or "both" in used
        res["category"] = "inherit"
        res["relaxed_kind"] = "both" if (sp and pu) else ("space" if sp else "punct")
    return res


def load_set(name, cfg):
    """Mirror of rejudge_inherit.run_set that also keeps the old context (needed for the diff)."""
    import json as _j
    ids = R.parse_prep_ids(R.read(cfg["prep"]))
    if len(ids) != cfg["expected"] or len(set(ids)) != len(ids):
        raise SystemExit(f"{name}: prep sheet has {len(ids)} ids (expected {cfg['expected']})")
    ref = cfg["old_ref"]
    seen = {}
    for f in R.git_ls(ref, cfg["batches"]):
        for it in _j.loads(R.git_show(ref, f))["items"]:
            seen[it["id"]] = it
    old_meta = {i["id"]: i for i in _j.loads(R.git_show(ref, cfg["items"]))["items"]}
    new_items = {i["id"]: i for i in _j.loads(R.read(cfg["items"]))["items"]}
    answers = {}
    for f in sorted((R.ROOT / cfg["answers"]).glob("*.json")):
        for a in _j.loads(f.read_text(encoding="utf-8"))["answers"]:
            answers[a["id"]] = a
    answer_changed = R.changed_since(ref, cfg["answers"])
    jp_old, jp_new = R.sha(R.git_show(ref, cfg["judge_prompt"])), R.sha(R.read(cfg["judge_prompt"]))
    rows = []
    for i in ids:
        nw = new_items[i]
        dpath = f"{cfg['data']}/{nw['work']}/diagnose.json"
        fp_old = {"judge_prompt": jp_old, "diagnose": R.sha(R.git_show(ref, dpath))}
        fp_new = {"judge_prompt": jp_new, "diagnose": R.sha(R.read(dpath))}
        om = old_meta[i]
        old = {"claim": seen[i]["claim"], "context": seen[i]["context"],
               "stratum": om["stratum"], "rule": om["rule"], "scene": om["scene"]}
        rows.append((name, i, old, nw, answers.get(i), fp_old, fp_new, answer_changed, ref))
    return rows


def render_md(entries, date, strict_n):
    by = {e["key"]: e for e in entries}
    groups = R.group_shared_excerpts(entries)
    gid = {k: n for n, g in enumerate(groups, 1) for k in g}
    res = [e for e in entries if e["category"] == "residual"]
    rev = [e for e in entries if e["category"] == "needs_review"]

    def ngroups(es):
        return len({gid[e["key"]] for e in es})

    L = [f"# 残件リスト（継承条件緩和後・{date}）", "",
         "- 生成: `scripts/viewer/rejudge_inherit_relaxed.py`（機械的な切り分けのみ。AI は判定していない）",
         "- 緩和条件: 新旧抜粋の差が空白・軽い句読点（、。，．,.）のみなら旧判定を継承。それ以外の差は人の判定対象。",
         "- 旧判定は盲検性のため載せていない（監査用に `result_relaxed_" + date + ".json` の `old_judgment_audit`）。",
         "- 抜粋本文は準備シートの該当節（`## <項目ID>`）を参照。グループは新抜粋が完全に同じ項目。",
         f"- 継承可 {sum(1 for e in entries if e['category']=='inherit')} 件 / 要確認 {len(rev)} 件（{ngroups(rev)} グループ）"
         f" / 残件 {len(res)} 件（{ngroups(res)} グループ）",
         "- 既存の `residual_20261205.md` は変更していない。", ""]
    for title, es in (("A. 残件（空白・軽い句読点以外の差、または他の条件が不変でない）", res),
                      ("B. 要確認（判定に影響しうる差があり、継承可に含めない）", rev)):
        L += [f"# {title}", ""]
        seen = []
        for e in es:
            if gid[e["key"]] not in seen:
                seen.append(gid[e["key"]])
        for g in seen:
            mem = [e for e in es if gid[e["key"]] == g]
            e0 = mem[0]
            L += [f"## G{g:02d}（{e0['set']} / 場面 {e0['scene']} / {len(mem)} 件）", "",
                  f"準備シート: `{R.SETS[e0['set']]['prep']}`", "",
                  "| 項目ID | 層 | 規則 | 場面 | 理由 | 要確認の種類 |", "| --- | --- | --- | --- | --- | --- |"]
            for e in mem:
                L.append(f"| {e['id']} | {e['stratum']} | {e['rule']} | {e['scene']} | "
                         f"{' '.join(e['hard_reasons']) or 'excerpt_text_differs'} | {' '.join(e['review_flags']) or '-'} |")
            L.append("")
            for e in mem:
                L.append(f"- {e['id']} 指摘: {e['claim']}")
            L.append("")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="20261206")
    ap.add_argument("--strict", action="store_true", help="exact condition (regression check); writes nothing")
    args = ap.parse_args()
    entries = []
    for name, cfg in R.SETS.items():
        for (nm, i, old, nw, ans, fpo, fpn, ach, ref) in load_set(name, cfg):
            sr = R.classify(old, nw, ans, fpo, fpn, answer_changed=ach)
            rr = classify_relaxed(old, nw, sr, strict_mode=args.strict)
            a = ans or {}
            entries.append({"set": nm, "id": i, "key": f"{nm}:{i}", "work": nw["work"], "stratum": nw["stratum"],
                            "rule": nw["rule"], "scene": nw["scene"], "claim": nw["claim"], "context": nw["context"],
                            "old_ref": ref, "strict_category": sr["category"], "strict_reasons": sr["reasons"],
                            "old_judgment_audit": {"verdict": a.get("verdict"), "confidence": a.get("confidence")},
                            **rr})
    cat = Counter(e["category"] for e in entries)
    strict_n = sum(1 for e in entries if e["strict_category"] == "inherit")
    kinds = Counter(e["relaxed_kind"] for e in entries if e["category"] == "inherit")
    flags = Counter(f for e in entries if e["category"] == "needs_review" for f in e["review_flags"])
    groups = R.group_shared_excerpts(entries)
    gid = {k: n for n, g in enumerate(groups, 1) for k in g}

    def ng(c):
        return len({gid[e["key"]] for e in entries if e["category"] == c})

    summary = {"date": args.date, "mode": "strict" if args.strict else "relaxed", "total": len(entries),
               "strict_inherit_count": strict_n, "category_counts": dict(cat),
               "inherit_breakdown": dict(kinds), "needs_review_flags": dict(flags),
               "residual_groups": ng("residual"), "needs_review_groups": ng("needs_review"),
               "light_punct": "".join(sorted(LIGHT_PUNCT)), "normalization": "CRLF->LF; whitespace; light punct"}
    print(json.dumps(summary, ensure_ascii=False))
    if args.strict:
        return
    for e in entries:
        e["excerpt_group"] = f"G{gid[e['key']]:02d}"
    slim = [{k: v for k, v in e.items() if k != "context"} for e in entries]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    jp, mp = OUT_DIR / f"result_relaxed_{args.date}.json", OUT_DIR / f"residual_relaxed_{args.date}.md"
    for p in (jp, mp):
        if p.exists():
            raise SystemExit(f"refusing to overwrite {p}")
    jp.write_text(json.dumps({"summary": summary, "items": slim}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    mp.write_text(render_md(entries, args.date, strict_n) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

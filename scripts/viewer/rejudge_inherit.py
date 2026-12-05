"""Re-judge inheritance check (2026-12-05).

For items whose excerpt may have changed since the last (blind) judgment, decide MECHANICALLY whether the
old verdict can be inherited. This script never judges an item; it only sorts items into:

- inherit          : excerpt (context blocks) AND rule fingerprint are unchanged -> old verdict copied as is.
- rule_determined  : excerpt changed, but a registered mechanical rule (MECHANICAL_RULES) decides the outcome.
- residual         : everything else -> a human must look. No verdict is produced for these.

"Unchanged" definitions
- Excerpt: every context block's (label, text) is identical after normalizing "\\r\\n" -> "\\n" only
  (the same normalization the 2026-12-03 prep sheets used). Block count and order must match.
- Rule fingerprint: claim text, stratum, rule, scene, SHA-256 of JUDGE_PROMPT.md and of the work's
  diagnose.json (both CRLF-normalized), old side at the judgment commit, new side from the working tree.

MECHANICAL_RULES is empty on purpose: as of 2026-12-05 no judgment criterion in the repository is defined
mechanically for these rules (JUDGE_PROMPT.md relies on a reader; docs/viewer/step3_unfreeze_v1.md's
bracket re-join applies only to quote_bracket, which is outside the 93 items; judge_record_v1.md §3 is a
bulk decision, explicitly not an item-level judgment). It is kept only as an extension point.

usage: python scripts/viewer/rejudge_inherit.py [--date 20261205]
  -> scripts/viewer/rejudge_inherit/result_<date>.json, residual_<date>.md (new derived files only)
"""
import argparse
import difflib
import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "scripts" / "viewer" / "rejudge_inherit"

SETS = {
    "measure": {
        "title": "夏目漱石『二百十日』",
        "prep": "scripts/viewer/measure/rejudge_prep_20261203.md",
        "old_ref": "318a6d4",  # commit whose batches/ the judge read (identical to a419a89 items.json)
        "items": "scripts/viewer/measure/items.json",
        "batches": "scripts/viewer/measure/batches",
        "answers": "scripts/viewer/measure/answers",
        "judge_prompt": "scripts/viewer/measure/JUDGE_PROMPT.md",
        "data": "scripts/viewer/data",
        "expected": 55,
    },
    "measure_E": {
        "title": "中島敦『弟子』",
        "prep": "scripts/viewer/measure_E/rejudge_prep_20261203.md",
        "old_ref": "f40907c",
        "items": "scripts/viewer/measure_E/items.json",
        "batches": "scripts/viewer/measure_E/batches",
        "answers": "scripts/viewer/measure_E/answers",
        "judge_prompt": "scripts/viewer/measure/JUDGE_PROMPT.md",
        "data": "scripts/viewer/data_E",
        "expected": 38,
    },
}

MECHANICAL_RULES = []  # each: object with .id, .applies(old, new, fp_old, fp_new) -> bool, .outcome(old, new) -> dict

REASON_TEXT = {
    "excerpt_changed": "抜粋テキストが変わった",
    "excerpt_block_count_changed": "抜粋のブロック数が変わった",
    "label_changed": "抜粋ブロックの見出しが変わった",
    "marked_span_changed": "【】指摘範囲の文字列が変わった",
    "claim_changed": "指摘文が変わった",
    "meta_changed": "層・規則・場面のいずれかが変わった",
    "judge_prompt_changed": "判定基準（JUDGE_PROMPT.md）が変わった",
    "diagnose_changed": "診断出力（diagnose.json）が変わった",
    "old_answer_missing": "旧判定が見つからない",
    "old_answer_changed": "旧判定ファイルが判定後に変更されている",
}


def normalize(t):
    return t.replace("\r\n", "\n")


def sha(text):
    return hashlib.sha256(normalize(text).encode("utf-8")).hexdigest()


def excerpt_fingerprint(context):
    return tuple((normalize(c["label"]), normalize(c["text"])) for c in context)


def marked_span(text):
    m = re.search(r"【(.*?)】", normalize(text), re.S)
    return m.group(1) if m else None


def parse_prep_ids(md):
    """Item IDs from the summary table of a prep sheet (rows like '| I028 | batch_11 | ...')."""
    ids = []
    for line in md.splitlines():
        m = re.match(r"^\|\s*(I\d{3})\s*\|", line)
        if m:
            ids.append(m.group(1))
    return ids


def classify(old, new, old_answer, fp_old, fp_new, rules=MECHANICAL_RULES, answer_changed=False):
    """old/new: {claim, context, stratum, rule, scene}; fp_*: {judge_prompt, diagnose} hashes."""
    reasons = []
    fo, fn = excerpt_fingerprint(old["context"]), excerpt_fingerprint(new["context"])
    blocks = []
    if len(fo) != len(fn):
        reasons.append("excerpt_block_count_changed")
    for k, (bo, bn) in enumerate(zip(fo, fn)):
        b = {"block": k, "label": bn[0], "label_same": bo[0] == bn[0], "text_same": bo[1] == bn[1],
             "ratio": round(difflib.SequenceMatcher(None, bo[1], bn[1], autojunk=False).ratio(), 3),
             "old_in_new": bo[1] in bn[1]}
        mo, mn = marked_span(bo[1]), marked_span(bn[1])
        b["marked_span"] = None if mo is None and mn is None else ("same" if mo == mn else "changed")
        blocks.append(b)
    if any(not b["label_same"] for b in blocks):
        reasons.append("label_changed")
    if any(not b["text_same"] for b in blocks):
        reasons.append("excerpt_changed")
    if any(b["marked_span"] == "changed" for b in blocks):
        reasons.append("marked_span_changed")
    if normalize(old["claim"]) != normalize(new["claim"]):
        reasons.append("claim_changed")
    if any(old.get(f) != new.get(f) for f in ("stratum", "rule", "scene")):
        reasons.append("meta_changed")
    if fp_old["judge_prompt"] != fp_new["judge_prompt"]:
        reasons.append("judge_prompt_changed")
    if fp_old["diagnose"] != fp_new["diagnose"]:
        reasons.append("diagnose_changed")
    if old_answer is None:
        reasons.append("old_answer_missing")
    if answer_changed:
        reasons.append("old_answer_changed")

    ev = (old_answer or {}).get("evidence") or ""
    facts = {"blocks": blocks,
             "old_evidence_in_new_excerpt": (any(ev in t for _l, t in fn) if ev else None)}
    res = {"reasons": reasons, "facts": facts, "verdict": None, "confidence": None, "rule_id": None}
    if not reasons:
        res.update(category="inherit", verdict=old_answer["verdict"], confidence=old_answer["confidence"])
        return res
    rule_side = {"claim_changed", "meta_changed", "judge_prompt_changed", "diagnose_changed",
                 "old_answer_missing", "old_answer_changed"}
    if not (set(reasons) & rule_side):
        for r in rules:
            if r.applies(old, new, fp_old, fp_new):
                res.update(category="rule_determined", rule_id=r.id, rule_outcome=r.outcome(old, new))
                return res
    res["category"] = "residual"
    return res


def group_shared_excerpts(entries):
    """Group entries (dicts with 'key' and 'context') whose new excerpt is identical. Order of first appearance."""
    groups, index = [], {}
    for e in entries:
        fp = excerpt_fingerprint(e["context"])
        if fp not in index:
            index[fp] = len(groups)
            groups.append([])
        groups[index[fp]].append(e["key"])
    return groups


# ---------------- I/O ----------------

def git_show(ref, path):
    return subprocess.run(["git", "show", f"{ref}:{path}"], cwd=ROOT, capture_output=True, check=True).stdout.decode("utf-8")


def git_ls(ref, path):
    out = subprocess.run(["git", "ls-tree", "--name-only", ref, path + "/"], cwd=ROOT, capture_output=True, check=True)
    return out.stdout.decode().split()


def changed_since(ref, path):
    return subprocess.run(["git", "diff", "--quiet", ref, "--", path], cwd=ROOT).returncode != 0


def read(path):
    return (ROOT / path).read_bytes().decode("utf-8")


def run_set(name, cfg):
    ids = parse_prep_ids(read(cfg["prep"]))
    if len(ids) != cfg["expected"] or len(set(ids)) != len(ids):
        raise SystemExit(f"{name}: prep sheet has {len(ids)} ids (expected {cfg['expected']})")
    ref = cfg["old_ref"]
    seen = {}  # what the judge read
    for f in git_ls(ref, cfg["batches"]):
        for it in json.loads(git_show(ref, f))["items"]:
            seen[it["id"]] = it
    old_meta = {i["id"]: i for i in json.loads(git_show(ref, cfg["items"]))["items"]}
    new_items = {i["id"]: i for i in json.loads(read(cfg["items"]))["items"]}
    answers = {}
    for f in sorted((ROOT / cfg["answers"]).glob("*.json")):
        for a in json.loads(f.read_text(encoding="utf-8"))["answers"]:
            answers[a["id"]] = a
    answer_changed = changed_since(ref, cfg["answers"])
    jp_old, jp_new = sha(git_show(ref, cfg["judge_prompt"])), sha(read(cfg["judge_prompt"]))
    out = []
    for i in ids:
        nw = new_items[i]
        dpath = f"{cfg['data']}/{nw['work']}/diagnose.json"
        fp_old = {"judge_prompt": jp_old, "diagnose": sha(git_show(ref, dpath))}
        fp_new = {"judge_prompt": jp_new, "diagnose": sha(read(dpath))}
        om = old_meta[i]
        old = {"claim": seen[i]["claim"], "context": seen[i]["context"],
               "stratum": om["stratum"], "rule": om["rule"], "scene": om["scene"]}
        r = classify(old, nw, answers.get(i), fp_old, fp_new, answer_changed=answer_changed)
        a = answers.get(i) or {}
        out.append({"set": name, "id": i, "key": f"{name}:{i}", "work": nw["work"], "stratum": nw["stratum"],
                    "rule": nw["rule"], "scene": nw["scene"], "claim": nw["claim"], "context": nw["context"],
                    "old_ref": ref, "fp_old": fp_old, "fp_new": fp_new,
                    "old_judgment_audit": {"verdict": a.get("verdict"), "confidence": a.get("confidence")}, **r})
    return out


def render_md(entries, groups, date):
    by = {e["key"]: e for e in entries}
    res = [e for e in entries if e["category"] == "residual"]
    lines = [f"# 残件リスト（判定やり直し・継承チェック {date}）", "",
             "- 生成: `scripts/viewer/rejudge_inherit.py`（機械的な切り分けのみ。AI は判定していない）",
             "- この表の項目は、継承の条件（抜粋と規則の両方が不変）を満たさず、登録済みの機械規則も無いため、人の判定が要る。",
             "- 旧判定は盲検性のため載せていない（監査用に `result_" + date + ".json` の `old_judgment_audit` にある）。",
             "- 抜粋本文は準備シートの該当節（`## <項目ID>`）を参照。下の「同一抜粋グループ」は新抜粋が完全に同じ項目で、本文を 1 回読めば足りる。",
             f"- 残件 {len(res)} 件 / 同一抜粋グループ {sum(1 for g in groups if by[g[0]]['category'] == 'residual')} 個", "",
             "## 理由コード", ""]
    for k, v in REASON_TEXT.items():
        lines.append(f"- `{k}`: {v}")
    lines.append("")
    for gn, g in enumerate(groups, 1):
        g = [k for k in g if by[k]["category"] == "residual"]
        if not g:
            continue
        e0 = by[g[0]]
        lines += [f"## G{gn:02d}（{e0['set']} / 場面 {e0['scene']} / {len(g)} 件）", "",
                  f"準備シート: `{SETS[e0['set']]['prep']}`", "",
                  "| 項目ID | 層 | 規則 | 場面 | 理由コード | ブロック別一致率 | 【】範囲 | 旧根拠語句が新抜粋に有るか |",
                  "| --- | --- | --- | --- | --- | --- | --- | --- |"]
        for k in g:
            e = by[k]
            bl = e["facts"]["blocks"]
            ms = ",".join(b["marked_span"] or "-" for b in bl)
            ev = e["facts"]["old_evidence_in_new_excerpt"]
            lines.append(f"| {e['id']} | {e['stratum']} | {e['rule']} | {e['scene']} | {' '.join(e['reasons'])} | "
                         f"{' / '.join(str(b['ratio']) for b in bl)} | {ms} | {'-' if ev is None else ('有' if ev else '無')} |")
        lines.append("")
        for k in g:
            lines.append(f"- {by[k]['id']} 指摘: {by[k]['claim']}")
        lines.append("")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="20261205")
    args = ap.parse_args()
    entries = []
    for name, cfg in SETS.items():
        entries += run_set(name, cfg)
    groups = group_shared_excerpts(entries)
    gid = {k: f"G{n:02d}" for n, g in enumerate(groups, 1) for k in g}
    counts = {}
    for e in entries:
        e["excerpt_group"] = gid[e["key"]]
        counts.setdefault(e["set"], {}).setdefault(e["category"], 0)
        counts[e["set"]][e["category"]] += 1
    reason_counts = {}
    for e in entries:
        for r in e["reasons"]:
            reason_counts[r] = reason_counts.get(r, 0) + 1
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    summary = {"date": args.date, "total": len(entries), "by_set_category": counts, "reason_counts": reason_counts,
               "excerpt_groups": len(groups), "mechanical_rules": [r.id for r in MECHANICAL_RULES],
               "normalization": "CRLF->LF only"}
    slim = [{k: v for k, v in e.items() if k != "context"} for e in entries]
    (OUT_DIR / f"result_{args.date}.json").write_text(
        json.dumps({"summary": summary, "items": slim}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (OUT_DIR / f"residual_{args.date}.md").write_text(render_md(entries, groups, args.date) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()

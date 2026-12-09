"""Re-judge dedup (2026-12-09): cut the human re-judge load of the 93 context-shifted items MECHANICALLY.

The judge reads only {id, claim, context} (scripts/viewer/measure/JUDGE_PROMPT.md, step 1). Items whose claim and
excerpt are identical (after CRLF->LF, the normalization of rejudge_inherit.py) therefore pose the same question.
This script never judges. It only:

- build : numbers the distinct questions (Q01..), picks the first item of each as the one a human answers
          ("judge"), marks the rest "copy" with reason `identical_judge_input` and the SHA-256 of the judge input,
          and writes a blind sheet that prints each excerpt group (G01.., same numbering as rejudge_inherit) once.
- verify: re-reads the sheet and checks every excerpt / claim against items.json and every copy's judge input
          against its representative. Exit code 1 on any mismatch.
- apply : validates the human answers for the "judge" items and expands them to all items (copy items get the
          representative's answer and `copied_from`). Existing answers/ files are never touched.

usage:
  python scripts/viewer/rejudge_dedup.py build  [--date 20261209]
  python scripts/viewer/rejudge_dedup.py verify [--date 20261209]
  python scripts/viewer/rejudge_dedup.py apply  [--date 20261209] --answers <file.json>
     answers file: {"measure": [5-key answers], "measure_E": [5-key answers]}  (ids as in each set, e.g. "I028")
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rejudge_inherit import ROOT, OUT_DIR, SETS, excerpt_fingerprint, group_shared_excerpts, normalize  # noqa: E402

SOURCE_RESULT = "result_20261205.json"  # the 93 items and their excerpt groups (rejudge_inherit.py)
VERDICTS = ("real", "not_real", "unclear")
FENCE = "````"


class AnswerError(ValueError):
    pass


def judge_input_sha(entry):
    payload = {"claim": normalize(entry["claim"]), "context": [list(b) for b in excerpt_fingerprint(entry["context"])]}
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def assign_questions(entries):
    """entries: dicts with key, claim, context (in canonical order). -> {key: question record}."""
    first, out = {}, {}
    for e in entries:
        k = (excerpt_fingerprint(e["context"]), normalize(e["claim"]))
        h = judge_input_sha(e)
        if k not in first:
            first[k] = (e["key"], f"Q{len(first) + 1:02d}")
            out[e["key"]] = {"question": first[k][1], "role": "judge", "copied_from": None, "reason": None,
                             "judge_input_sha256": h}
        else:
            out[e["key"]] = {"question": first[k][1], "role": "copy", "copied_from": first[k][0],
                             "reason": "identical_judge_input", "judge_input_sha256": h}
    return out


def expand_answers(plan, answers_by_set):
    """plan: output of assign_questions (keys 'set:id'). answers_by_set: {set: [5-key answers]}."""
    given = {}
    for s, lst in answers_by_set.items():
        for a in lst:
            key = f"{s}:{a.get('id')}"
            if key not in plan:
                raise AnswerError(f"unknown id: {key}")
            if key in given:
                raise AnswerError(f"duplicate answer: {key}")
            if a.get("verdict") not in VERDICTS:
                raise AnswerError(f"verdict must be one of {VERDICTS}: {key} -> {a.get('verdict')!r}")
            if a.get("confidence") not in (1, 2, 3) or isinstance(a.get("confidence"), bool):
                raise AnswerError(f"confidence must be 1..3: {key} -> {a.get('confidence')!r}")
            given[key] = a
    missing = [k for k, p in plan.items() if p["role"] == "judge" and k not in given]
    if missing:
        raise AnswerError(f"missing answers for {len(missing)} question(s): {', '.join(missing)}")
    for k, p in plan.items():
        if p["role"] == "copy" and k in given:
            rep, own = given[p["copied_from"]], given[k]
            if (own["verdict"], own["confidence"]) != (rep["verdict"], rep["confidence"]):
                raise AnswerError(f"conflict: {k} answered differently from its representative {p['copied_from']}")
    out = []
    for k, p in plan.items():
        src = given[k] if p["role"] == "judge" else given[p["copied_from"]]
        out.append({"key": k, "id": k.split(":", 1)[1], "verdict": src["verdict"], "confidence": src["confidence"],
                    "reason": src.get("reason", ""), "evidence": src.get("evidence", ""),
                    "question": p["question"], "copied_from": p["copied_from"]})
    return out


# ---------------- I/O ----------------

def load_entries():
    src = json.loads((OUT_DIR / SOURCE_RESULT).read_text(encoding="utf-8"))["items"]
    items = {}
    for name, cfg in SETS.items():
        for i in json.loads((ROOT / cfg["items"]).read_text(encoding="utf-8"))["items"]:
            items[f"{name}:{i['id']}"] = i
    entries = []
    for r in src:
        it = items[r["key"]]
        entries.append({"key": r["key"], "set": r["set"], "id": r["id"], "claim": it["claim"],
                        "context": it["context"], "rule": it["rule"], "stratum": it["stratum"], "scene": it["scene"],
                        "ref": it.get("ref"), "excerpt_group": r["excerpt_group"]})
    # the excerpt groups must be the ones rejudge_inherit.py recorded
    groups = group_shared_excerpts(entries)
    gid = {k: f"G{n:02d}" for n, g in enumerate(groups, 1) for k in g}
    bad = [e["key"] for e in entries if gid[e["key"]] != e["excerpt_group"]]
    if bad:
        raise SystemExit(f"excerpt groups differ from {SOURCE_RESULT}: {bad}")
    return entries


def render_sheet(entries, plan, date):
    by_group, order = {}, []
    for e in entries:
        if e["excerpt_group"] not in by_group:
            order.append(e["excerpt_group"])
            by_group[e["excerpt_group"]] = []
        by_group[e["excerpt_group"]].append(e)
    n_q = len({p["question"] for p in plan.values()})
    lines = [f"# 再判定シート（同一の問いを束ねた版 {date}）", "",
             "- 生成: `scripts/viewer/rejudge_dedup.py build`（機械的な切り分けのみ。AI は判定していない）",
             "- 判定基準: `scripts/viewer/measure/JUDGE_PROMPT.md`（判定者は指摘文と抜粋だけを見る）。旧判定・規則名・スコアは載せていない（盲検）。",
             f"- 対象 {len(entries)} 件 / 抜粋グループ {len(order)} 個 / 答える問い {n_q} 個。抜粋は各グループで 1 回だけ載せている。",
             "- 指摘文と抜粋が完全に同じ項目は同じ問いとし、代表の 1 件だけに答える。回答は「複写先」の項目へ機械的に写される"
             "（根拠: 判定入力の SHA-256 が一致。`dedup_" + date + ".json` の `judge_input_sha256`）。",
             "- 回答は `dedup_answers_template_" + date + ".json` に記入し、`rejudge_dedup.py apply --answers <file>` で検証・展開する。", ""]
    for g in order:
        es = by_group[g]
        e0 = es[0]
        qs = [e for e in es if plan[e["key"]]["role"] == "judge"]
        lines += [f"## {g}（{e0['set']} / 場面 {e0['scene']} / 問い {len(qs)} 個・項目 {len(es)} 件）", ""]
        for bi, (label, text) in enumerate(excerpt_fingerprint(e0["context"])):
            lines += [f"#### 箇所 {bi}: {label}", "", FENCE + "text", text, FENCE, ""]
        for e in qs:
            p = plan[e["key"]]
            copies = [k for k, q in plan.items() if q["copied_from"] == e["key"]]
            lines += [f"### {p['question']}（{e['key']}）", "", f"指摘: {normalize(e['claim'])}", ""]
            if copies:
                lines += [f"複写先: {', '.join(copies)}（判定入力が同一）", ""]
            lines += ["```json", json.dumps({"id": e["id"], "verdict": "", "confidence": None, "reason": "", "evidence": ""},
                                            ensure_ascii=False), "```", ""]
    return "\n".join(lines)


def paths(date):
    return (OUT_DIR / f"dedup_{date}.json", OUT_DIR / f"dedup_sheet_{date}.md",
            OUT_DIR / f"dedup_answers_template_{date}.json")


def cmd_build(date):
    entries = load_entries()
    plan = assign_questions(entries)
    by_rule = {}
    for e in entries:
        d = by_rule.setdefault(e["rule"], {"items": 0, "judge": 0, "copy": 0})
        d["items"] += 1
        d[plan[e["key"]]["role"]] += 1
    summary = {"date": date, "source": SOURCE_RESULT, "total": len(entries),
               "questions": sum(1 for p in plan.values() if p["role"] == "judge"),
               "copies": sum(1 for p in plan.values() if p["role"] == "copy"),
               "excerpt_groups": len({e["excerpt_group"] for e in entries}), "by_rule": by_rule,
               "equivalence": "normalize(claim) and every context block's (label, text) identical; normalize = CRLF->LF"}
    items = [{"key": e["key"], "set": e["set"], "id": e["id"], "excerpt_group": e["excerpt_group"], "rule": e["rule"],
              "stratum": e["stratum"], "scene": e["scene"], "ref": e["ref"], **plan[e["key"]]} for e in entries]
    pj, pm, pt = paths(date)
    pj.write_text(json.dumps({"summary": summary, "items": items}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    pm.write_text(render_sheet(entries, plan, date) + "\n", encoding="utf-8")
    tmpl = {s: [{"id": e["id"], "verdict": "", "confidence": None, "reason": "", "evidence": ""}
                for e in entries if e["set"] == s and plan[e["key"]]["role"] == "judge"] for s in SETS}
    pt.write_text(json.dumps(tmpl, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


def parse_sheet(md):
    """-> {group: [(label, text), ...]}, {question: (key, claim)}"""
    groups, questions, g = {}, {}, None
    lines = md.split("\n")
    i = 0
    while i < len(lines):
        ln = lines[i]
        m = re.match(r"^## (G\d+)（", ln)
        if m:
            g = m.group(1)
            groups[g] = []
        m = re.match(r"^#### 箇所 \d+: (.*)$", ln)
        if m and lines[i + 2] == FENCE + "text":
            j = i + 3
            while lines[j] != FENCE:
                j += 1
            groups[g].append((m.group(1), "\n".join(lines[i + 3:j])))
            i = j
        m = re.match(r"^### (Q\d+)（(.+)）$", ln)
        if m:
            questions[m.group(1)] = (m.group(2), lines[i + 2][len("指摘: "):], g)
        i += 1
    return groups, questions


def cmd_verify(date):
    entries = load_entries()
    plan = assign_questions(entries)
    pj, pm, _ = paths(date)
    rec = {r["key"]: r for r in json.loads(pj.read_text(encoding="utf-8"))["items"]}
    groups, questions = parse_sheet(pm.read_text(encoding="utf-8"))
    errs = []
    by = {e["key"]: e for e in entries}
    for e in entries:
        if [tuple(b) for b in groups.get(e["excerpt_group"], [])] != list(excerpt_fingerprint(e["context"])):
            errs.append(f"excerpt mismatch: {e['key']} in {e['excerpt_group']}")
        r, p = rec[e["key"]], plan[e["key"]]
        if any(r[f] != p[f] for f in ("question", "role", "copied_from", "judge_input_sha256")):
            errs.append(f"record mismatch: {e['key']}")
        if p["role"] == "copy" and p["judge_input_sha256"] != plan[p["copied_from"]]["judge_input_sha256"]:
            errs.append(f"copy with different judge input: {e['key']}")
        if p["role"] == "judge":
            q = questions.get(p["question"])
            if q is None or q[0] != e["key"] or q[1] != normalize(e["claim"]) or q[2] != e["excerpt_group"]:
                errs.append(f"question mismatch: {p['question']} {e['key']}")
    n_judge = sum(1 for p in plan.values() if p["role"] == "judge")
    if len(questions) != n_judge:
        errs.append(f"sheet has {len(questions)} questions, expected {n_judge}")
    if len(groups) != len({e["excerpt_group"] for e in entries}):
        errs.append("group count mismatch")
    for m in errs:
        print("NG", m)
    print(json.dumps({"items": len(by), "questions": len(questions), "groups": len(groups), "errors": len(errs)}))
    return 1 if errs else 0


def cmd_apply(date, answers_path):
    plan = assign_questions(load_entries())
    answers = json.loads(Path(answers_path).read_text(encoding="utf-8"))
    try:
        out = expand_answers(plan, answers)
    except AnswerError as ex:
        print("NG", ex)
        return 1
    dst = OUT_DIR / f"answers_expanded_{date}.json"
    dst.write_text(json.dumps({"source": answers_path.replace("\\", "/"), "answers": out}, ensure_ascii=False, indent=1)
                   + "\n", encoding="utf-8")
    print(json.dumps({"answers": len(out), "copied": sum(1 for a in out if a["copied_from"]), "out": str(dst)}))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "verify", "apply"])
    ap.add_argument("--date", default="20261209")
    ap.add_argument("--answers")
    a = ap.parse_args()
    if a.cmd == "build":
        cmd_build(a.date)
        return 0
    if a.cmd == "verify":
        return cmd_verify(a.date)
    if not a.answers:
        ap.error("apply needs --answers")
    return cmd_apply(a.date, a.answers)


if __name__ == "__main__":
    sys.exit(main())

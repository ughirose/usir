"""Answers re-judge status (2026-12-09): which stored answer is valid for the CURRENT judge input.

After the build_items LF fix (117dd7b) the excerpts in measure/ and measure_E/ items.json changed, but answers/*.json
and results.json still hold verdicts given on the OLD excerpts. This script never judges and never edits answers/,
answers_A/ or results.json (they stay as the record of the earlier measurement). It only decides, per item and
MECHANICALLY, whether some stored answer was given on exactly the current judge input:

  judge input = what JUDGE_PROMPT.md shows the judge: claim + context (CRLF->LF), hashed with
                rejudge_dedup.judge_input_sha. The judged input of a stored answer is the batch item the judge read
                at the commit that last changed that answers directory.

Sources are tried in order (first valid wins): answers_rejudge/ (human re-judge, via rejudge_dedup apply)
-> answers_A/ (measure only) -> answers/. No valid source -> "pending" (a human must answer; the question number
in rejudge_inherit/dedup_20261209.json is recorded).

usage:
  python scripts/viewer/answers_rejudge.py status [--date 20261209]
      -> scripts/viewer/answers_rejudge/status_<date>.json, status_<date>.md,
         scripts/viewer/<set>/results_current.json  (same tally as aggregate.py over valid answers only)
  python scripts/viewer/answers_rejudge.py apply --expanded <rejudge_inherit/answers_expanded_<d>.json> [--date ...]
      -> scripts/viewer/<set>/answers_rejudge/rejudge_<date>.json, then the same outputs as status
"""
import argparse
import json
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rejudge_dedup import judge_input_sha  # noqa: E402
from rejudge_inherit import OUT_DIR as DEDUP_DIR, ROOT  # noqa: E402

V = ROOT / "scripts" / "viewer"
OUT = V / "answers_rejudge"
DEDUP_PLAN = DEDUP_DIR / "dedup_20261209.json"
SETS = {
    "measure": [("answers_rejudge", None), ("answers_A", "batches_A"), ("answers", "batches")],
    "measure_E": [("answers_rejudge", None), ("answers", "batches")],
}


class ApplyError(ValueError):
    pass


def resolve(current, sources):
    """current: {id: sha}; sources: [(name, {id: (answer, judged_sha)})] in priority order."""
    out = {}
    for i, h in current.items():
        stale, hit = [], None
        for name, ans in sources:
            if i not in ans:
                continue
            a, judged = ans[i]
            if judged != h:
                stale.append(name)  # recorded even when a higher-priority source is used, for traceability
            elif hit is None:
                hit = (name, a)
        if hit:
            out[i] = {"status": "valid", "source": hit[0], "answer": hit[1], "stale_sources": stale}
        else:
            out[i] = {"status": "pending", "source": None, "answer": None, "stale_sources": stale}
    return out


def _tally(sel, ans):
    n = len(sel)
    r = sum(ans[i["id"]]["verdict"] == "real" for i in sel)
    u = sum(ans[i["id"]]["verdict"] == "unclear" for i in sel)
    return {"n": n, "real": r, "unclear": u, "not_real": n - r - u, "strict": (r / n if n else None),
            "lenient": ((r + u) / n if n else None)}


def aggregate(items, ans):
    """Same formula and shape as scripts/viewer/aggregate.py (which is left untouched)."""
    done = [i for i in items if i["id"] in ans]
    out = {"missing": sorted({i["id"] for i in items} - set(ans)), "overall": {}, "by_work_S1": {}, "by_rule_S1": {}}
    for st in ("S1", "S2", "S3", "C"):
        out["overall"][st] = _tally([i for i in done if i["stratum"] == st], ans)
    for w in sorted({i["work"] for i in done}):
        out["by_work_S1"][w] = _tally([i for i in done if i["stratum"] == "S1" and i["work"] == w], ans)
    by = defaultdict(list)
    for i in done:
        if i["stratum"] == "S1":
            by[i["rule"]].append(i)
    out["by_rule_S1"] = {k: _tally(v, ans) for k, v in sorted(by.items())}
    return out


def split_rejudge(expanded, pending_keys):
    keys = [a["key"] for a in expanded]
    extra = sorted(set(keys) - set(pending_keys))
    if extra:
        raise ApplyError(f"answers for items that are not pending: {', '.join(extra)}")
    missing = sorted(set(pending_keys) - set(keys))
    if missing:
        raise ApplyError(f"missing answers for pending items: {', '.join(missing)}")
    if len(keys) != len(set(keys)):
        raise ApplyError("duplicate keys in expanded answers")
    out = {s: [] for s in SETS}
    for a in expanded:
        s = a["key"].split(":", 1)[0]
        out[s].append({k: a[k] for k in ("id", "verdict", "confidence", "reason", "evidence", "question", "copied_from")})
    return out


# ---------------- I/O ----------------

def _git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=True).stdout.decode("utf-8")


class ShallowHistory(RuntimeError):
    pass


def _answers_ref(path):
    """Commit that last changed an answers folder. Needs full history: in a shallow clone (CI checkout depth 1)
    git log answers the shallow tip, whose batches are the current ones, so stale answers would look valid."""
    if _git("rev-parse", "--is-shallow-repository").strip() == "true":
        raise ShallowHistory("shallow git history: the commit of the old answers cannot be found "
                             "(run git fetch --unshallow, or check out with fetch-depth: 0)")
    return _git("log", "-1", "--format=%h", "--", path).strip()


def _rel(p):
    return p.relative_to(ROOT).as_posix()


def load_sources(name):
    d = V / name
    items = json.loads((d / "items.json").read_text(encoding="utf-8"))["items"]
    current = {i["id"]: judge_input_sha(i) for i in items}
    sources, provenance = [], {}
    for ans_dir, batch_dir in SETS[name]:
        ad = d / ans_dir
        ans = {}
        if batch_dir is None:  # human re-judge: given on the current excerpt (rejudge_dedup sheet, verified at apply)
            for f in sorted(ad.glob("*.json")) if ad.is_dir() else []:
                for a in json.loads(f.read_text(encoding="utf-8"))["answers"]:
                    ans[a["id"]] = (a, a.get("judged_input_sha256"))
            provenance[ans_dir] = {"judged_input": "judged_input_sha256 recorded per answer (rejudge_dedup plan)"}
        else:
            ref = _answers_ref(_rel(ad))
            seen = {}
            for f in _git("ls-tree", "--name-only", ref, _rel(d / batch_dir) + "/").split():
                for it in json.loads(_git("show", f"{ref}:{f}"))["items"]:
                    seen[it["id"]] = judge_input_sha(it)
            for f in _git("ls-tree", "--name-only", ref, _rel(ad) + "/").split():
                for a in json.loads(_git("show", f"{ref}:{f}"))["answers"]:
                    ans[a["id"]] = (a, seen.get(a["id"]))
            provenance[ans_dir] = {"judged_input": f"{_rel(d / batch_dir)} at {ref}", "commit": ref}
        sources.append((ans_dir, ans))
    return items, current, sources, provenance


def build_status(date):
    plan = {r["key"]: r for r in json.loads(DEDUP_PLAN.read_text(encoding="utf-8"))["items"]}
    rows, summary = [], {"date": date, "sets": {}}
    for name in SETS:
        items, current, sources, prov = load_sources(name)
        res = resolve(current, sources)
        valid = {i: r["answer"] for i, r in res.items() if r["status"] == "valid"}
        agg = aggregate(items, valid)
        counts = defaultdict(int)
        for i in items:
            r = res[i["id"]]
            key = f"{name}:{i['id']}"
            p = plan.get(key)
            if r["status"] == "pending" and (p is None or p["judge_input_sha256"] != current[i["id"]]):
                raise SystemExit(f"pending item without a matching rejudge question: {key}")
            counts[r["source"] or "pending"] += 1
            rows.append({"key": key, "set": name, "id": i["id"], "stratum": i["stratum"], "rule": i["rule"],
                         "status": r["status"], "source": r["source"], "stale_sources": r["stale_sources"],
                         "current_input_sha256": current[i["id"]],
                         "question": p["question"] if (p and r["status"] == "pending") else None,
                         "verdict": r["answer"]["verdict"] if r["answer"] else None})
        res_file = V / name / "results_current.json"
        res_file.write_text(json.dumps({"generated_by": "scripts/viewer/answers_rejudge.py", "date": date,
                                        "basis": "only answers whose judged claim+excerpt equals the current items.json",
                                        "pending": agg["missing"], "sources": prov, **agg},
                                       ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        summary["sets"][name] = {"items": len(items), "by_source": dict(counts), "pending": len(agg["missing"]),
                                 "overall": agg["overall"]}
    OUT.mkdir(exist_ok=True)
    (OUT / f"status_{date}.json").write_text(json.dumps({"summary": summary, "items": rows}, ensure_ascii=False,
                                                        indent=1) + "\n", encoding="utf-8")
    (OUT / f"status_{date}.md").write_text(render_md(summary, rows, date) + "\n", encoding="utf-8")
    print(json.dumps(summary["sets"], ensure_ascii=False))
    return summary


def render_md(summary, rows, date):
    L = [f"# 判定結果の有効性（現行の抜粋に対する判定か）{date}", "",
         "- 生成: `scripts/viewer/answers_rejudge.py`（機械的な照合のみ。AI は判定していない）",
         "- 有効: 保存済みの回答のうち、判定時に見た指摘文＋抜粋が現行 items.json と同一（判定入力の SHA-256 一致）のもの。",
         "- 保留: 有効な回答が無い。人の判定が要る（問い番号は `rejudge_inherit/dedup_sheet_20261209.md`）。",
         "- 既存の answers/・answers_A/・results.json は変更していない（旧測定の記録）。現行の集計は各セットの `results_current.json`。", ""]
    for name, s in summary["sets"].items():
        L += [f"## {name}（{s['items']} 件）", "",
              "| 採用元 | 件数 |", "| --- | ---: |"]
        L += [f"| {k} | {v} |" for k, v in sorted(s["by_source"].items())]
        L += ["", "| 層 | n（有効） | real | unclear | not_real |", "| --- | ---: | ---: | ---: | ---: |"]
        L += [f"| {st} | {t['n']} | {t['real']} | {t['unclear']} | {t['not_real']} |" for st, t in s["overall"].items()]
        L.append("")
    L += ["## 項目別", "", "| 項目 | 層 | 規則 | 状態 | 採用元 | 不一致で外した元 | 問い |", "| --- | --- | --- | --- | --- | --- | --- |"]
    L += [f"| {r['key']} | {r['stratum']} | {r['rule']} | {r['status']} | {r['source'] or '-'} | "
          f"{', '.join(r['stale_sources']) or '-'} | {r['question'] or '-'} |" for r in rows]
    return "\n".join(L)


def apply(expanded_path, date):
    exp = json.loads(Path(expanded_path).read_text(encoding="utf-8"))["answers"]
    plan = {r["key"]: r for r in json.loads(DEDUP_PLAN.read_text(encoding="utf-8"))["items"]}
    pend = set()
    for name in SETS:
        _items, current, sources, _p = load_sources(name)
        for i, r in resolve(current, sources).items():
            if r["status"] == "pending":
                pend.add(f"{name}:{i}")
    split = split_rejudge(exp, pend)
    for name, lst in split.items():
        for a in lst:
            a["judged_input_sha256"] = plan[f"{name}:{a['id']}"]["judge_input_sha256"]
        if not lst:
            continue
        d = V / name / "answers_rejudge"
        d.mkdir(exist_ok=True)
        (d / f"rejudge_{date}.json").write_text(json.dumps(
            {"batch": f"rejudge_{date}", "source": Path(expanded_path).as_posix(), "answers": lst},
            ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return build_status(date)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["status", "apply"])
    ap.add_argument("--date", default="20261209")
    ap.add_argument("--expanded")
    a = ap.parse_args()
    if a.cmd == "status":
        build_status(a.date)
        return 0
    if not a.expanded:
        ap.error("apply needs --expanded")
    try:
        apply(a.expanded, a.date)
    except ApplyError as ex:
        print("NG", ex)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

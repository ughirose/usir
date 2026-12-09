"""Positive-control re-judge status (2026-12-09): which stored positive-control answer is valid for the CURRENT batch.

measure/batches_pos/batch_P0.json is rebuilt by the unchanged build_positive_controls.py from the current items.json
(after the build_items LF fix 117dd7b). measure/answers_pos/ holds the verdicts given at 318a6d4 on the OLD batch.
This script never judges and never edits answers_pos/. Per control it decides MECHANICALLY whether a stored answer
was given on exactly the current judge input (rejudge_dedup.judge_input_sha, same rule as answers_rejudge.py).

Sources in order (first valid wins): measure/answers_pos_rejudge/ (human, judged_input_sha256 recorded at apply)
-> measure/answers_pos/ (judged input = batches_pos at the commit that last changed answers_pos).
Pending controls get a blind sheet: neutral title, neutral ids X01.. (the mapping to P.. is only in the status json),
no rule name, no mention of the inserted sentence.

usage:
  python scripts/viewer/pos_controls_rejudge.py status [--date 20261209]
      -> scripts/viewer/answers_rejudge/pos_status_<date>.json, .md
         and, if any control is pending: extra_sheet_<date>.md, extra_answers_template_<date>.json
  python scripts/viewer/pos_controls_rejudge.py apply --answers <filled template> [--date ...]
      -> scripts/viewer/measure/answers_pos_rejudge/rejudge_<date>.json, then the same outputs as status
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from answers_rejudge import OUT, V, _git, _rel, resolve  # noqa: E402
from rejudge_dedup import FENCE, VERDICTS, judge_input_sha  # noqa: E402
from rejudge_inherit import excerpt_fingerprint, normalize  # noqa: E402

M = V / "measure"
BATCH = M / "batches_pos" / "batch_P0.json"
SOURCES = [("answers_pos_rejudge", None), ("answers_pos", "batches_pos")]


class ApplyError(ValueError):
    pass


def blind_ids(pending):
    """Pending control ids in batch order -> neutral sheet ids X01.."""
    return {p: f"X{n:02d}" for n, p in enumerate(pending, start=1)}


def check_answers(answers, xmap):
    """answers: [5-key, id = X..]; xmap: {P..: X..}. Returns {P..: answer}."""
    back = {x: p for p, x in xmap.items()}
    got = {}
    for a in answers:
        x = a.get("id")
        if x not in back:
            raise ApplyError(f"unknown id: {x!r}")
        if x in got:
            raise ApplyError(f"duplicate answer: {x}")
        if a.get("verdict") not in VERDICTS:
            raise ApplyError(f"verdict must be one of {VERDICTS}: {x} -> {a.get('verdict')!r}")
        if a.get("confidence") not in (1, 2, 3) or isinstance(a.get("confidence"), bool):
            raise ApplyError(f"confidence must be 1..3: {x} -> {a.get('confidence')!r}")
        got[x] = a
    missing = sorted(set(back) - set(got))
    if missing:
        raise ApplyError(f"missing answers: {', '.join(missing)}")
    return {back[x]: {**a, "id": back[x], "sheet_id": x} for x, a in got.items()}


def load():
    items = json.loads(BATCH.read_text(encoding="utf-8"))["items"]
    current = {i["id"]: judge_input_sha(i) for i in items}
    sources, provenance = [], {}
    for ans_dir, batch_dir in SOURCES:
        ad = M / ans_dir
        ans = {}
        if batch_dir is None:
            for f in sorted(ad.glob("*.json")) if ad.is_dir() else []:
                for a in json.loads(f.read_text(encoding="utf-8"))["answers"]:
                    ans[a["id"]] = (a, a.get("judged_input_sha256"))
            provenance[ans_dir] = {"judged_input": "judged_input_sha256 recorded per answer at apply"}
        else:
            ref = _git("log", "-1", "--format=%h", "--", _rel(ad)).strip()
            seen = {}
            for f in _git("ls-tree", "--name-only", ref, _rel(M / batch_dir) + "/").split():
                for it in json.loads(_git("show", f"{ref}:{f}"))["items"]:
                    seen[it["id"]] = judge_input_sha(it)
            for f in _git("ls-tree", "--name-only", ref, _rel(ad) + "/").split():
                for a in json.loads(_git("show", f"{ref}:{f}"))["answers"]:
                    ans[a["id"]] = (a, seen.get(a["id"]))
            provenance[ans_dir] = {"judged_input": f"{_rel(M / batch_dir)} at {ref}", "commit": ref}
        sources.append((ans_dir, ans))
    return items, current, sources, provenance


def render_sheet(items, xmap, date):
    L = [f"# 追加判定シート {date}", "",
         "- 生成: `scripts/viewer/pos_controls_rejudge.py`（機械的に抽出したのみ。AI は判定していない）",
         "- 判定基準: `scripts/viewer/measure/JUDGE_PROMPT.md`（指摘文と抜粋だけを見て判定する）。",
         "- 回答は `extra_answers_template_" + date + ".json` に記入し、`pos_controls_rejudge.py apply --answers <file>` で検証・反映する。", ""]
    for it in items:
        if it["id"] not in xmap:
            continue
        x = xmap[it["id"]]
        L += [f"## {x}", ""]
        for bi, (label, text) in enumerate(excerpt_fingerprint(it["context"])):
            L += [f"#### 箇所 {bi}: {label}", "", FENCE + "text", text, FENCE, ""]
        L += [f"指摘: {normalize(it['claim'])}", "", "```json",
              json.dumps({"id": x, "verdict": "", "confidence": None, "reason": "", "evidence": ""}, ensure_ascii=False),
              "```", ""]
    return "\n".join(L)


def render_md(summary, rows, date):
    L = [f"# 陽性対照の判定の有効性 {date}", "",
         "- 生成: `scripts/viewer/pos_controls_rejudge.py`（機械的な照合のみ。AI は判定していない）",
         "- 現行の対照: `measure/batches_pos/batch_P0.json`（`build_positive_controls.py` を変更せず、現行 items.json から再生成）。",
         "- 有効: 判定時に見た指摘文＋抜粋が現行の対照と同一（判定入力の SHA-256 一致）。保留: 人の判定が要る（シート上の番号 X..）。",
         "- `answers_pos/` は変更していない（旧判定の記録）。", "",
         f"- 有効 {summary['valid']} 件（real {summary['real']}、unclear {summary['unclear']}、not_real {summary['not_real']}）、"
         f"保留 {summary['pending']} 件。", "",
         "| 対照 | 元項目 | 状態 | 採用元 | 判定 | 不一致で外した元 | シート番号 |", "| --- | --- | --- | --- | --- | --- | --- |"]
    L += [f"| {r['id']} | {r['from']} | {r['status']} | {r['source'] or '-'} | {r['verdict'] or '-'} | "
          f"{', '.join(r['stale_sources']) or '-'} | {r['sheet_id'] or '-'} |" for r in rows]
    return "\n".join(L) + "\n"


def build_status(date):
    items, current, sources, provenance = load()
    res = resolve(current, sources)
    key = {k["id"]: k for k in json.loads((M / "pos_key.json").read_text(encoding="utf-8"))}
    pending = [i["id"] for i in items if res[i["id"]]["status"] == "pending"]
    xmap = blind_ids(pending)
    rows = []
    for i in items:
        r = res[i["id"]]
        rows.append({"id": i["id"], "from": key[i["id"]]["from"], "rule": key[i["id"]]["rule"],
                     "judge_input_sha256": current[i["id"]], "status": r["status"], "source": r["source"],
                     "verdict": r["answer"]["verdict"] if r["answer"] else None,
                     "stale_sources": r["stale_sources"], "sheet_id": xmap.get(i["id"])})
    valid = [r for r in rows if r["status"] == "valid"]
    summary = {"controls": len(rows), "valid": len(valid), "pending": len(pending),
               **{v: sum(r["verdict"] == v for r in valid) for v in VERDICTS}}
    OUT.mkdir(exist_ok=True)
    (OUT / f"pos_status_{date}.json").write_text(json.dumps(
        {"generated_by": "scripts/viewer/pos_controls_rejudge.py", "date": date,
         "basis": "only answers whose judged claim+excerpt equals the current batches_pos/batch_P0.json",
         "sources": provenance, "summary": summary, "sheet_ids": xmap, "controls": rows},
        ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (OUT / f"pos_status_{date}.md").write_text(render_md(summary, rows, date), encoding="utf-8")
    sheet, tmpl = OUT / f"extra_sheet_{date}.md", OUT / f"extra_answers_template_{date}.json"
    if xmap:
        sheet.write_text(render_sheet(items, xmap, date), encoding="utf-8")
        tmpl.write_text(json.dumps({"answers": [{"id": x, "verdict": "", "confidence": None, "reason": "", "evidence": ""}
                                                for x in xmap.values()]}, ensure_ascii=False, indent=1) + "\n",
                        encoding="utf-8")
    print(f"controls {summary['controls']} valid {summary['valid']} pending {summary['pending']} "
          f"real {summary['real']} unclear {summary['unclear']} not_real {summary['not_real']}")
    return summary


def apply(answers_path, date):
    st = json.loads((OUT / f"pos_status_{date}.json").read_text(encoding="utf-8"))
    xmap = st["sheet_ids"]
    if not xmap:
        raise ApplyError("no pending controls")
    _items, current, _s, _p = load()
    pend = {i for i, r in resolve(current, _s).items() if r["status"] == "pending"}
    if pend != set(xmap):
        raise ApplyError("status file is out of date: run status first")
    got = check_answers(json.loads(Path(answers_path).read_text(encoding="utf-8"))["answers"], xmap)
    out = [{**got[p], "judged_input_sha256": current[p]} for p in xmap]
    d = M / "answers_pos_rejudge"
    d.mkdir(exist_ok=True)
    f = d / f"rejudge_{date}.json"
    if f.exists():
        raise ApplyError(f"already exists: {_rel(f)}")
    f.write_text(json.dumps({"batch": f"rejudge_{date}", "source": Path(answers_path).as_posix(), "answers": out},
                            ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return build_status(date)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["status", "apply"])
    ap.add_argument("--date", default="20261209")
    ap.add_argument("--answers")
    a = ap.parse_args()
    if a.cmd == "status":
        build_status(a.date)
        return 0
    if not a.answers:
        ap.error("apply needs --answers")
    try:
        apply(a.answers, a.date)
    except ApplyError as ex:
        print("NG", ex)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

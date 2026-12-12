"""Precision / recall of the scene annotation candidates against the author's confirmed annotations (roadmap v3
stage D). Read only. Procedure and limits: docs/viewer/annotation_measure_v1.md.

  python scripts/viewer/measure_annotations.py <work>... --data-root <root> [--module <annotation_suggest.py>] [--out <json>]

人物一覧: candidates made without a ledger vs the confirmed characters (name / alias).
登場: candidates made with the confirmed characters vs `present`, as (scene, character id).
移動: the shown candidates (max 6 per scene) vs `moves`; same kind and one place contains the other, one to one.
A scene counts for 登場 / 移動 only when its sceneAnnotations entry has that key.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import annotation_suggest  # noqa: E402
import build_viewer  # noqa: E402
from viewer_cli import resolve_ledger  # noqa: E402

METRICS = [("people", "人物一覧"), ("presence", "登場"), ("moves", "移動")]


def load_module(path):
    spec = importlib.util.spec_from_file_location("annotation_suggest_measured", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def match(gold: list, cands: list, ok, prefer) -> list[tuple[int, int]]:
    """Largest one-to-one matching of (gold index, candidate index); `prefer` pairs are tried first."""
    adj = [sorted((j for j, c in enumerate(cands) if ok(g, c)), key=lambda j: not prefer(g, cands[j])) for g in gold]
    owner: dict[int, int] = {}

    def place(i, seen):
        for j in adj[i]:
            if j not in seen:
                seen.add(j)
                if j not in owner or place(owner[j], seen):
                    owner[j] = i
                    return True
        return False

    for i in range(len(gold)):
        place(i, set())
    return [(i, j) for j, i in owner.items()]


def count(tp=0, cands=0, gold=0) -> dict:
    return {"tp": tp, "candidates": cands, "gold": gold}


def add(a: dict, b: dict) -> None:
    for k in a:
        a[k] += b[k]


def terms(p: dict) -> set:
    return {p["name"], *(p.get("aliases") or [])}


def measure_work(work: str, data_root, mod) -> dict:
    path = resolve_ledger(work, data_root, None)
    if not path.exists():
        raise FileNotFoundError(f"台帳ファイルが見つかりません: {path}")
    chars = build_viewer.load_author_ledger(path)["characters"]
    ann, names = build_viewer.load_scene_annotations(path)
    text, scenes = annotation_suggest.load_work(work, data_root)

    found = [p for p in mod.suggest(text, scenes)["people"] if not p["confirmed"]]
    same = lambda g, c: bool(terms(g) & terms(c))  # noqa: E731
    res = {"people": count(len(match(chars, found, same, same)), len(found), len(chars)),
           "presence": count(), "moves": count(), "subject": {"tp": 0, "gold": 0},
           "scenes": {"total": len(scenes), "presence": 0, "moves": 0}}

    sugg = mod.suggest(text, scenes, chars, names)
    ids = {c["id"] for c in chars}
    for i in range(len(scenes)):
        a = ann.get(i + 1) or {}
        if "present" in a:
            gold = set(a["present"] or []) & ids
            cand = {x["key"] for x in sugg["presence"][i] if not x.get("quoteOnly")} & ids
            res["scenes"]["presence"] += 1
            add(res["presence"], count(len(gold & cand), len(cand), len(gold)))
        if "moves" in a:
            gold, cand = a["moves"] or [], sugg["moves"][i]
            pairs = match(gold, cand,
                          lambda g, c: g["kind"] == c["kind"] and (g["place"] in c["place"] or c["place"] in g["place"]),
                          lambda g, c: g.get("subject") == c.get("subject"))
            res["scenes"]["moves"] += 1
            add(res["moves"], count(len(pairs), len(cand), len(gold)))
            for g, c in pairs:
                if gold[g].get("subject"):
                    res["subject"]["gold"] += 1
                    res["subject"]["tp"] += gold[g]["subject"] == cand[c].get("subject")
    if (path.parent / "annotations.json").exists():
        machine = json.loads((path.parent / "annotations.json").read_text(encoding="utf-8"))
        if machine:
            res["warning"] = "annotations.json がある作品は画面に候補が出ないので、確定が候補に基づかない"
    return res


def ratio(num: int, den: int) -> str:
    return f"{num / den:.3f} ({num}/{den})" if den else "未算出"


def report_lines(label: str, r: dict) -> list[str]:
    out = [f"## {label}（確定場面: 登場 {r['scenes']['presence']}、移動 {r['scenes']['moves']} / 全 {r['scenes']['total']}）"]
    for key, name in METRICS:
        c = r[key]
        out.append(f"  {name}: 適合率 {ratio(c['tp'], c['candidates'])}  再現率 {ratio(c['tp'], c['gold'])}")
    out.append(f"  移動の主語の一致（一致した移動のうち正解に主語があるもの）: {ratio(r['subject']['tp'], r['subject']['gold'])}")
    if r.get("warning"):
        out.append(f"  注意: {r['warning']}")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="measure annotation candidates against confirmed annotations (read only)")
    ap.add_argument("works", nargs="+")
    ap.add_argument("--data-root", default=None)
    ap.add_argument("--module", default=None, help="another annotation_suggest.py to measure with the same answers")
    ap.add_argument("--out", default=None, help="also write the counts as JSON")
    a = ap.parse_args(argv)
    mod = load_module(a.module) if a.module else annotation_suggest
    total = {"people": count(), "presence": count(), "moves": count(), "subject": {"tp": 0, "gold": 0},
             "scenes": {"total": 0, "presence": 0, "moves": 0}}
    works = {}
    for w in a.works:
        try:
            works[w] = measure_work(w, a.data_root, mod)
        except (OSError, ValueError) as e:
            print(f"{w}: {e}", file=sys.stderr)
            return 2
        for k in total:
            add(total[k], works[w][k])
    annotated = sum(1 for r in works.values() if r["scenes"]["presence"] or r["scenes"]["moves"])
    lines = [f"版: {mod.VERSION}　確定場面のある作品: {annotated} / {len(works)}"]
    for w, r in works.items():
        lines += report_lines(w, r)
    if len(works) > 1:
        lines += report_lines("合計", total)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print("\n".join(lines))
    if a.out:
        body = {"version": mod.VERSION, "works": works, "total": total}
        Path(a.out).write_text(json.dumps(body, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Misses and false exclusions of move rejections, hash-pinned at append time against scene-numbered (v10, DEV-158).

The definitions and the pass lines are in measure_ledger_v10/criteria.json and were committed before the first run.

  python scripts/viewer/excerpt_pin_eval.py [--out measure_ledger_v10/results.json] [--jobs N]
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import subprocess
import sys
import types
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import annotation_suggest as asug  # noqa: E402
import negative_ledger as nl  # noqa: E402

RUN = HERE / "measure_ledger_v10"
PAIRS = ROOT / "data" / "usir_v5_eval" / "real_revision_pairs_v1_1.jsonl"
BEFORE_PINS = "8690a0b"  # v8: the last version in which no move record had a hash
NEUTRAL = "静かな日であった。\n"
SYNTHETIC = ("none", "insert_scene", "split_scenes", "merge_scenes", "edit_elsewhere")


def _span(a: int, b: int) -> dict[str, Any]:
    return {"span": {"start": a, "end": b}}


def rows_of(text: str, scenes: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Candidates per scene with `abs`, the position in the text."""
    res = asug.suggest(text, scenes)
    return [[{**r, "abs": sc["span"]["start"] + r["offset"]} for r in a + b]
            for sc, a, b in zip(scenes, res["moves"], res["movesExtra"])]


def synthetic(name: str, text: str, scenes: list[dict[str, Any]]):
    """(text, scenes, position -> new position)."""
    spans = [(s["span"]["start"], s["span"]["end"]) for s in scenes]
    if name == "none":
        return text, scenes, lambda p: p
    if name == "insert_scene":
        return text, [_span(0, 0), *scenes], lambda p: p
    if name == "merge_scenes":
        return text, [_span(spans[i][0], spans[min(i + 1, len(spans) - 1)][1]) for i in range(0, len(spans), 2)], lambda p: p
    if name == "split_scenes":
        out = []
        for a, b in spans:
            breaks = [a + m.end() for m in re.finditer("\n", text[a:b]) if a < a + m.end() < b]
            mid = min(breaks, key=lambda x: abs(x - (a + b) // 2)) if breaks else None
            out += [_span(a, mid), _span(mid, b)] if mid else [_span(a, b)]
        return text, out, lambda p: p
    parts, out, starts, pos, last = [], [], [], 0, 0
    for a, b in spans:  # edit_elsewhere
        parts += [text[last:a], NEUTRAL, text[a:b]]
        pos += a - last
        out.append(_span(pos, pos + len(NEUTRAL) + b - a))
        pos += len(NEUTRAL) + b - a
        starts.append(a)
        last = b
    return "".join(parts), out, lambda p: p + len(NEUTRAL) * sum(s <= p for s in starts)


def revision(before: list[str], after: list[str]):
    """Scenes joined by a line break on both sides; a position maps only inside an unchanged stretch."""
    def join(parts):
        scenes, pos = [], 0
        for p in parts:
            scenes.append(_span(pos, pos + len(p)))
            pos += len(p) + 1
        return "\n".join(parts), scenes

    (bt, bs), (at, as_) = join(before), join(after)
    blocks = []
    for b, a, x, y in zip(bs, as_, before, after):
        for m in difflib.SequenceMatcher(None, x, y, autojunk=False).get_matching_blocks():
            if m.size:
                blocks.append((b["span"]["start"] + m.a, a["span"]["start"] + m.b, m.size))
    return (bt, bs), (at, as_, lambda p: next((y + p - x for x, y, n in blocks if x <= p < x + n), None))


def _rules(mod, match: dict[str, Any]):
    base = {"kind": None, "scene": None, "subject": None, "excerpt_sha256": None}
    return mod.ExclusionRules(excluded_moves=[{**base, **match, "entry_id": "x", "reason_code": "other", "reason": "x"}])


def score(rejected: dict[str, Any], match: dict[str, Any], new_rows, where) -> Counter:
    dropped = {(d["move"]["abs"], d["move"]["kind"], d["move"]["place"])
               for d in _rules(nl, match).filter_moves(new_rows)[1]}
    target = (where(rejected["abs"]), rejected["kind"], rejected["place"])
    c: Counter = Counter()
    for r in (r for row in new_rows for r in row):
        k = (r["abs"], r["kind"], r["place"])
        if k == target:
            c["still_proposed"] += 1
            c["miss"] += k not in dropped
        elif k in dropped:
            same = nl.move_excerpt_sha256(r) == nl.move_excerpt_sha256(rejected)
            c["false_exclusion_same" if same else "false_exclusion_other"] += 1
    return c


def _old_module():
    src = subprocess.run(["git", "-C", str(ROOT), "show", f"{BEFORE_PINS}:scripts/viewer/negative_ledger.py"],
                         capture_output=True, check=True).stdout.decode("utf-8")
    mod = types.ModuleType("negative_ledger_before")
    mod.__file__ = str(HERE / "negative_ledger.py")
    sys.modules[mod.__name__] = mod
    exec(compile(src, "negative_ledger_before", "exec"), mod.__dict__)
    return mod


def measure(job: tuple) -> dict[str, Any]:
    name, base, changed = job[0], job[1], {}
    if job[2] is None:
        text, scenes = base
        for c in SYNTHETIC:
            t, s, where = synthetic(c, text, scenes)
            changed[c] = (rows_of(t, s), where)
        now = changed["none"][0]
    else:
        (bt, bs), (at, as_, where) = revision(base, job[2])
        now = rows_of(bt, bs)
        changed["real_revision"] = (rows_of(at, as_), where)
    old = _old_module()
    out: dict[str, Any] = {"doc": name, "scenes": len(now), "candidates": 0, "unpinned": [], "behaviour_changed": 0,
                           "counts": defaultdict(Counter), "cases": []}
    for i, row in enumerate(now, 1):
        for r in row:
            out["candidates"] += 1
            legacy = {"place": r["place"], "kind": r["kind"], "scene": i}
            pin, why = nl.resolve_move_pin(legacy, now)
            if not pin:
                out["unpinned"].append({"scene": i, "place": r["place"], "kind": r["kind"], "why": why})
            group = "pinned" if pin else "unpinned"
            for c, (new, where) in changed.items():
                for kind, m in ((group, {**legacy, "excerpt_sha256": pin} if pin else legacy), ("legacy", legacy)):
                    s = score(r, m, new, where)
                    out["counts"][f"{kind}/{c}"].update({"records": 1, **s})
                    if s["false_exclusion_same"] and kind == "pinned" and c in ("none", "real_revision"):
                        out["cases"].append({"change": c, "scene": i, "place": r["place"], "excerpt": r["excerpt"]})
                drop = [[(d["scene"], d["move"]["abs"]) for d in _rules(m, legacy).filter_moves(new)[1]] for m in (nl, old)]
                out["behaviour_changed"] += drop[0] != drop[1]
    out["counts"] = {k: dict(v) for k, v in out["counts"].items()}
    return out


def jobs() -> list[tuple]:
    res = []
    for root in (HERE / "data", HERE / "data_E"):
        res += [(d.name, asug.load_work(d.name, root), None) for d in sorted(root.iterdir()) if (d / "text.txt").is_file()]
    groups: dict[str, list] = defaultdict(list)
    for line in PAIRS.read_text(encoding="utf-8").split("\n"):
        if line.strip():
            p = json.loads(line)
            groups[p["work_group_id"]].append((p["text_before"], p["text_after"]))
    return res + [(g, [b for b, _ in v], [a for _, a in v]) for g, v in sorted(groups.items())]


def verdict(total: dict[str, Counter], pinned: int, candidates: int, behaviour: int, pass_: dict[str, Any]) -> dict[str, bool]:
    line, rev = pass_["pinned_none_insert_split_merge_edit"], pass_["pinned_real_revision"]
    return {
        "pin_rate": pinned / candidates >= pass_["pin_rate_min"],
        **{c: total[f"pinned/{c}"]["miss"] <= line["miss_max"]
           and total[f"pinned/{c}"]["false_exclusion_other"] <= line["false_exclusion_other_max"] for c in SYNTHETIC},
        "real_revision": total["pinned/real_revision"]["false_exclusion_other"] <= rev["false_exclusion_other_max"],
        "unpinned_unchanged": behaviour <= pass_["unpinned_records_changed_behaviour_max"],
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=RUN / "results.json")
    ap.add_argument("--jobs", type=int, default=8)
    a = ap.parse_args(argv)
    with ProcessPoolExecutor(a.jobs) as ex:
        docs = list(ex.map(measure, jobs()))
    total: dict[str, Counter] = defaultdict(Counter)
    for d in docs:
        for k, v in d["counts"].items():
            total[k].update(v)
    cand = sum(d["candidates"] for d in docs)
    unpinned = sum(len(d["unpinned"]) for d in docs)
    behaviour = sum(d["behaviour_changed"] for d in docs)
    crit = json.loads((RUN / "criteria.json").read_text(encoding="utf-8"))["pass"]
    ok = verdict(total, cand - unpinned, cand, behaviour, crit)
    keys = ("records", "still_proposed", "miss", "false_exclusion_other", "false_exclusion_same")
    res = {"candidates": cand, "pinned": cand - unpinned, "pin_rate": round((cand - unpinned) / cand, 4),
           "unpinned_records_changed_behaviour": behaviour, "pass": ok, "all_pass": all(ok.values()),
           "total": {k: {x: total[k][x] for x in keys} for k in sorted(total)},
           "docs": [{k: d[k] for k in ("doc", "scenes", "candidates", "unpinned", "cases")} for d in docs]}
    a.out.write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in res.items() if k != "docs"}, ensure_ascii=False, indent=1))
    return 0 if res["all_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

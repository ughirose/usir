"""Real-data replay and verification for the State Transition Ledger v2 (DEV-117).

The texts, characters, scene annotations, rejection reasons and revision pairs are real repository data.
The order of the author operations is a fixed replay script: no production state_ledger.jsonl exists yet.

  - Phase A: ledger edits of 9 works through viewer_cli.apply_and_save(), checked against an independent YAML diff.
  - Phase B: 439 real revision pairs stored as writing_log records, checked against the source texts.
  - Phase C: causal traces, latest_states vs the final YAML, and supersede, checked against independent computations.
  - Phase D: append-only prefix, tamper detection and timing at the real record count.
  - Phase E: synthetic boundary inputs (reported separately from the real-data phases).

Usage:
  python scripts/viewer/state_ledger_v2_eval.py [--out-ledger PATH] [--out-json PATH]
"""
from __future__ import annotations

import argparse
import contextlib
import difflib
import functools
import hashlib
import json
import os
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import negative_ledger as nl  # noqa: E402
import state_ledger as sl  # noqa: E402
import viewer_cli  # noqa: E402

DATA_DIR = HERE / "data"
SAMPLE_LEDGER = ROOT / "docs" / "viewer" / "sample_nihyakutoka_ledger.yaml"
NEG_LEDGER = ROOT / "docs" / "viewer" / "real_negative_ledger.jsonl"
REV_PAIRS_PATH = ROOT / "data" / "usir_v5_eval" / "real_revision_pairs_v1_1.jsonl"
DEFAULT_LEDGER_OUT = ROOT / "docs" / "viewer" / "real_state_ledger.jsonl"
SAMPLE_WORK = "000148_000751"
FIXED_TS = "2026-12-25T00:00:00Z"
PLACE_MAX = 40


@contextlib.contextmanager
def fixed_clock():
    """Pin record timestamps so that a re-run writes the same bytes."""
    orig_sl, orig_nl = sl._now, nl.append_entry
    sl._now = lambda: FIXED_TS
    nl.append_entry = functools.partial(orig_nl, recorded_at=FIXED_TS)
    try:
        yield
    finally:
        sl._now, nl.append_entry = orig_sl, orig_nl


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ------------------------------------------------------------------ independent oracle (does not use state_ledger)

def index_yaml(doc: dict[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
    out: dict[tuple[str, str], dict[str, Any]] = {}
    for c in doc.get("characters") or []:
        out[("character", c["id"])] = {k: v for k, v in c.items() if k != "foreshadowings"}
        for f in c.get("foreshadowings") or []:
            out[("foreshadowing", f["id"])] = f
    for e in doc.get("entries") or []:
        out[("entry", e["id"])] = e
    for a in doc.get("sceneAnnotations") or []:
        out[("scene_annotation", f"scene:{a['scene']}")] = a
    return out


def expected_action(tt: str, before: dict | None, after: dict | None) -> str:
    if after is None:
        return "delete"
    if tt == "scene_annotation":
        return "annotate" if before is None else "revise"
    new = after.get("status", "confirmed")
    old = None if before is None else before.get("status", "confirmed")
    if old != new:
        return {"confirmed": "confirm", "rejected": "reject"}.get(new, "create" if before is None else "update")
    if tt == "foreshadowing" and before.get("state", "open") != after.get("state", "open"):
        return {"resolved": "resolve", "shelved": "shelve", "open": "reopen"}[after.get("state", "open")]
    return "revise"


def op_targets(ops: list[dict]) -> set[tuple[str, str]]:
    out = set()
    for op in ops:
        oid = op.get("id") or (op.get("fields") or {}).get("id")
        if op["kind"] == "scene":
            out.add(("scene_annotation", f"scene:{oid}"))
        else:
            out.add((op["kind"], str(oid)))
    return out


# ------------------------------------------------------------------ Phase A

def initial_doc(work: str) -> dict[str, Any]:
    """Author ledger before review: every extracted character is a candidate (work 000148 starts from the sample)."""
    doc = (yaml.safe_load(SAMPLE_LEDGER.read_text(encoding="utf-8")) if work == SAMPLE_WORK
           else {"characters": [], "entries": []})
    known = {c["id"] for c in doc["characters"]}
    for c in _read_json(DATA_DIR / work / "characters.json"):
        if c["id"] not in known:
            names = [a for a in c["aliases"] if a != c["id"]] or [c["id"]]
            doc["characters"].append({"id": c["id"], "name": names[0], "status": "candidate"})
    return doc


def _scene_fields(ann: dict, ids: set[str], explicit_only: bool) -> dict[str, Any]:
    keep = lambda x: not explicit_only or x.get("evidence") == "explicit"  # noqa: E731
    present = [s["character_id"] for s in ann["character_states"] if s["character_id"] in ids and keep(s)]
    moves = []
    for f in ann["fact_updates"]:
        place = str(f.get("object") or "").strip()
        if f["predicate"] == "MOVED_TO" and f.get("subject") in ids and place and len(place) <= PLACE_MAX and keep(f):
            moves.append({"subject": f["subject"], "kind": "to", "place": place})
    return {"present": list(dict.fromkeys(present)), "moves": moves}


def replay_requests(work: str, doc: dict[str, Any]) -> list[tuple[str, list[dict]]]:
    chars = _read_json(DATA_DIR / work / "characters.json")
    anns = _read_json(DATA_DIR / work / "annotations.json")
    ids = {c["id"] for c in chars}
    status = {c["id"]: c.get("status") for c in doc["characters"]}
    up = lambda kind, oid, **f: {"op": "upsert", "kind": kind, "id": oid, "fields": f}  # noqa: E731
    reqs: list[tuple[str, list[dict]]] = []
    confirm = [up("character", c["id"], status="confirmed") for c in chars if status[c["id"]] != "confirmed"]
    if confirm:
        reqs.append(("抽出人物の確定", confirm))
    aliases = [up("character", c["id"], aliases=[a for a in c["aliases"] if a != c["id"]]) for c in chars]
    reqs.append(("別名の登録", aliases))
    full = {a["contract"]["scene_index"] + 1: _scene_fields(a, ids, False) for a in anns}
    strict = {a["contract"]["scene_index"] + 1: _scene_fields(a, ids, True) for a in anns}
    reqs.append(("場面注釈の確定", [up("scene", n, **f) for n, f in full.items()]))
    narrowed = [up("scene", n, **strict[n]) for n in full if strict[n] != full[n]]
    if narrowed:
        reqs.append(("本文に明示のある登場・移動だけに絞る", narrowed))
    reqs.append(("最終場面の注釈を取り消す", [{"op": "delete", "kind": "scene", "id": max(full)}]))
    if work == SAMPLE_WORK:
        neg = next(json.loads(ln) for ln in NEG_LEDGER.read_text(encoding="utf-8").split("\n")
                   if '"target_type":"person"' in ln.replace(": ", ":"))
        reqs.append(("総称の棄却", [
            {"op": "upsert", "kind": "character", "rejectionReason": neg["reason"], "reasonCode": neg["reason_code"],
             "id": "char-candidate-dummy", "fields": {"name": neg["match"]["term"], "status": "rejected"}}]))
        fs = lambda host, oid, **f: {**up("foreshadowing", oid, **f), "host": host}  # noqa: E731
        reqs.append(("伏線の状態変更", [
            fs("gejo", "fs-gejo-oyama", state="resolved", resolvedScene=40),
            fs("keisan", "fs-keisan-tofuya", state="shelved"),
            fs("rokusan", "fs-rokusan-nail", state="open", resolvedScene=None),
            fs("keisan", "fs-candidate-noise", status="rejected")]))
        reqs.append(("設定項目の改稿", [
            up("entry", "item-tamago", foreshadowing={"state": "resolved", "resolvedScene": 16}),
            up("entry", "motif-kajiya", summary="山里の鍛冶屋の響き。"),
            {"op": "delete", "kind": "entry", "id": "item-watch"},
            {"op": "upsert", "kind": "entry", "fields": {"id": "motif-tofuya", "name": "豆腐屋", "category": "motif"}}]))
    victim = "rokusan" if work == SAMPLE_WORK else chars[-1]["id"]
    reqs.append(("人物の削除", [{"op": "delete", "kind": "character", "id": victim}]))
    return reqs


def phase_a(ledger: Path, tmp: Path) -> dict[str, Any]:
    tot: Counter[str] = Counter()
    exp_by, miss_direct, miss_cascade = Counter(), Counter(), Counter()
    wrong: list[str] = []
    finals: dict[str, dict] = {}
    opaque = 0
    works = sorted(p.name for p in DATA_DIR.iterdir() if (p / "characters.json").exists())
    for work in works:
        wd = tmp / work
        wd.mkdir()
        path = wd / "characters.yaml"
        path.write_text(yaml.safe_dump(initial_doc(work), allow_unicode=True, sort_keys=False), encoding="utf-8")
        srv = viewer_cli.make_server(work, path, port=0, state_ledger_path=ledger)
        try:
            cause: list[str] = []
            for reason, ops in replay_requests(work, yaml.safe_load(path.read_text(encoding="utf-8"))):
                before = index_yaml(yaml.safe_load(path.read_text(encoding="utf-8")))
                n0 = len(sl.load_entries(ledger, verify=False))
                code, out = viewer_cli.apply_and_save(srv, ops, reason=reason, caused_by=cause)
                if code != 200:
                    raise RuntimeError(f"{work}/{reason}: {out['errors'][:3]}")
                after = index_yaml(yaml.safe_load(path.read_text(encoding="utf-8")))
                got = sl.load_entries(ledger, verify=False)[n0:]
                exp = {k: expected_action(k[0], before.get(k), after.get(k))
                       for k in sorted(set(before) | set(after)) if before.get(k) != after.get(k)}
                direct = op_targets(ops)
                seen = {(e["target_type"], e["target_id"]): e for e in got}
                tot.update(requests=1, ops=len(ops), recorded=len(got), extra=len(set(seen) - set(exp)),
                           duplicate=len(got) - len(seen))
                for k, act in exp.items():
                    exp_by[f"{k[0]}/{act}"] += 1
                    kind = "direct" if k in direct else "cascade"
                    tot[f"expected_{kind}"] += 1
                    if k not in seen:
                        (miss_direct if kind == "direct" else miss_cascade)[f"{k[0]}/{act}"] += 1
                    elif seen[k]["action"] != act:
                        wrong.append(f"{work} {k} {act}->{seen[k]['action']}")
                    else:
                        tot[f"correct_{kind}"] += 1
                opaque += sum(1 for e in got if any(isinstance(v, dict) and "before" in v and v["before"] == v.get("after")
                                                    for v in (e.get("changes") or {}).values()))
                neg_ids = out.get("negativeEntries") or []
                linked = [i for e in got for i in e["cause"].get("negative_entry_ids", [])]
                tot.update(negative_added=len(neg_ids), negative_linked=len(set(neg_ids) & set(linked)))
                if got:
                    cause = [got[0]["id"]]
            finals[work] = yaml.safe_load(path.read_text(encoding="utf-8"))
        finally:
            srv.server_close()
    return {"works": len(works), **tot, "expected_by_type": dict(sorted(exp_by.items())), "missing_direct": dict(miss_direct),
            "missing_cascade": dict(miss_cascade), "wrong_action": wrong, "opaque_change_records": opaque, "_finals": finals}


# ------------------------------------------------------------------ Phase B

def load_pairs() -> list[dict[str, Any]]:
    return [json.loads(ln) for ln in REV_PAIRS_PATH.read_text(encoding="utf-8").split("\n") if ln.strip()]


def phase_b(ledger: Path) -> dict[str, Any]:
    pairs = load_pairs()
    last: dict[str, str] = {}
    times: list[float] = []
    n0 = len(sl.load_entries(ledger, verify=False))
    for r in pairs:
        b, a = r["text_before"], r["text_after"]
        codes = [c for c in difflib.SequenceMatcher(None, b, a).get_opcodes() if c[0] != "equal"]
        t0 = time.perf_counter()
        e = sl.append_entry(
            ledger, work=r["work_group_id"], kind="writing_log", action="revise", target_type="manuscript",
            target_id=r["pair_id"], target_label=r["work_description"], reason=r["variant_relationship"], trigger="revision",
            caused_by=[last[r["work_group_id"]]] if r["work_group_id"] in last else None,
            writing={"before_sha256": _sha(b), "after_sha256": _sha(a), "before_chars": len(b), "after_chars": len(a),
                     "diff_summary": f"差分 {len(codes)} か所（削除 {sum(c[2] - c[1] for c in codes)} 字・追加 {sum(c[4] - c[3] for c in codes)} 字）"},
            source="manual")
        times.append(time.perf_counter() - t0)
        last[r["work_group_id"]] = e["id"]
    raw = ledger.read_text(encoding="utf-8")
    got = sl.load_entries(ledger, verify=False)[n0:]
    ok = sum(1 for r, e in zip(pairs, got)
             if e["target_id"] == r["pair_id"] and e["writing"]["before_sha256"] == _sha(r["text_before"])
             and e["writing"]["after_sha256"] == _sha(r["text_after"])
             and (e["writing"]["before_chars"], e["writing"]["after_chars"]) == (r["len_before"], r["len_after"])
             and e["writing"]["char_delta"] == r["len_after"] - r["len_before"])
    leaked = sum(1 for r in pairs if r["text_before"][:40] in raw or r["text_after"][:40] in raw)
    return {"pairs": len(pairs), "recorded": len(got), "fields_match": ok, "raw_text_leaks": leaked,
            "source_chars": sum(r["len_before"] + r["len_after"] for r in pairs),
            "append_ms_first50": round(1000 * sum(times[:50]) / 50, 2), "append_ms_last50": round(1000 * sum(times[-50:]) / 50, 2),
            "append_total_s": round(sum(times), 2)}


# ------------------------------------------------------------------ Phase C

def _closure(start: str, edges: dict[str, list[str]]) -> set[str]:
    out: set[str] = set()
    stack = list(edges.get(start, []))
    while stack:
        x = stack.pop()
        if x not in out:
            out.add(x)
            stack.extend(edges.get(x, []))
    return out


def phase_c(ledger: Path, finals: dict[str, dict], tmp: Path) -> dict[str, Any]:
    entries = sl.load_entries(ledger)
    parents = {e["id"]: list(e["cause"]["caused_by"]) for e in entries}
    children: dict[str, list[str]] = {}
    for k, ps in parents.items():
        for p in ps:
            children.setdefault(p, []).append(k)
    work_of = {e["id"]: e["work"] for e in entries}
    full_ok = truncated = cross = 0
    for e in entries:
        want = (_closure(e["id"], parents), _closure(e["id"], children))
        for depth in (len(entries), None):
            t = sl.trace_causality(entries, e["id"], **({"max_depth": depth} if depth else {}))
            got = ({x["id"] for x in t["ancestors"]}, {x["id"] for x in t["descendants"]})
            if depth:
                full_ok += got == want
                cross += sum(1 for s in got for i in s if work_of[i] != e["work"])
            else:
                truncated += got != want
    match = total = 0
    stale: Counter[str] = Counter()
    for work, doc in finals.items():
        live = index_yaml(doc)
        for key, st in sl.summarize_ledger(entries, work=work)["latest_states"].items():
            tt, tid = key.split(":", 1)
            obj = live.get((tt, tid))
            if obj is None:
                good = st["state"] == "deleted"
            elif tt == "scene_annotation":
                good = st["state"] == "annotated"
            else:
                good = st["state"] in (obj.get("status", "confirmed"), obj.get("state"))
            total += 1
            match += good
            if not good:
                stale[f"{tt}:{'gone' if obj is None else 'differs'}"] += 1
    works = {e["work"] for e in entries}
    per_work = sum(sl.summarize_ledger(entries, work=w)["tracked_targets"] for w in works)

    p = tmp / "supersede.jsonl"
    p.write_bytes(ledger.read_bytes())
    by_target: dict[tuple, list[dict]] = {}
    for e in entries:
        if e["kind"] == "transition":
            by_target.setdefault((e["work"], e["target_type"], e["target_id"]), []).append(e)
    cases = [v for v in by_target.values() if len(v) >= 2][:20]
    for v in cases:
        sl.append_entry(p, work=v[-1]["work"], kind="supersede", action="supersede", target_type=v[-1]["target_type"],
                        target_id=v[-1]["target_id"], reason="検証用の撤回", supersedes_id=v[-1]["id"])
    after = sl.load_entries(p)
    restored = sum(1 for v in cases if sl.summarize_ledger(after, work=v[-1]["work"])["latest_states"]
                   [f"{v[-1]['target_type']}:{v[-1]['target_id']}"]["entry_id"] == v[-2]["id"])
    return {"entries": len(entries), "trace_full_match": full_ok, "trace_default_depth_truncated": truncated,
            "trace_cross_work": cross, "latest_state_match": match, "latest_state_total": total,
            "latest_state_mismatch": dict(stale), "targets_per_work_sum": per_work,
            "targets_without_work_filter": sl.summarize_ledger(entries)["tracked_targets"],
            "supersede_cases": len(cases), "supersede_restored": restored}


# ------------------------------------------------------------------ Phase D

def phase_d(ledger: Path, prefix: bytes, tmp: Path) -> dict[str, Any]:
    raw = ledger.read_bytes()
    lines = raw.decode("utf-8").split("\n")[:-1]
    p = tmp / "tamper.jsonl"

    def detected(new: list[str], tail: str = "\n") -> bool:
        p.write_bytes(("\n".join(new) + tail).encode("utf-8"))
        sl.head_path(p).write_bytes(sl.head_path(ledger).read_bytes())
        return not sl.verify_ledger(p)["ok"]

    idx = list(range(0, len(lines) - 1, 25))
    edit = sum(detected([*lines[:i], lines[i].replace('"work":"', '"work":"x', 1), *lines[i + 1:]]) for i in idx)
    drop = sum(detected(lines[:i] + lines[i + 1:]) for i in idx)
    swap = sum(detected([*lines[:i], lines[i + 1], lines[i], *lines[i + 2:]]) for i in idx)
    t0 = time.perf_counter()
    for _ in range(5):
        v = sl.verify_ledger(ledger)
    return {"ok": v["ok"], "count": v["count"], "bytes": len(raw), "last_sha256": v["last_sha256"],
            "prefix_unchanged": raw.startswith(prefix), "verify_ms": round((time.perf_counter() - t0) * 200, 2),
            "tamper_trials": len(idx), "edit_detected": edit, "drop_detected": drop, "swap_detected": swap,
            "half_line_tail_detected": detected([*lines[:-1], lines[-1][:80]], ""),
            "whole_tail_removed_detected": detected(lines[:-10])}


# ------------------------------------------------------------------ Phase E (synthetic)

def phase_e(tmp: Path) -> dict[str, Any]:
    out: dict[str, Any] = {}
    p = tmp / "nel.jsonl"
    kw = {"work": "w", "kind": "writing_log", "action": "note", "target_type": "work", "target_id": "w"}
    sl.append_entry(p, reason="前\u0085後", **kw)
    out["nel_verify_ok"] = sl.verify_ledger(p)["ok"]
    try:
        sl.append_entry(p, reason="次の記録", **kw)
        out["nel_next_append_ok"] = True
    except sl.StateLedgerIntegrityError:
        out["nel_next_append_ok"] = False

    work = "001801_001786"
    cases = {
        "long_label": ({"name": "長" * 121}, ""),
        "long_reason": ({"summary": "改"}, "理" * 401),
    }
    for name, (fields, reason) in cases.items():
        d = tmp / f"e_{name}"
        d.mkdir()
        path = d / "characters.yaml"
        path.write_text("characters:\n" + "".join(f"  - id: c{i}\n    name: 人物{i}\n    status: candidate\n" for i in (1, 2, 3))
                        + "entries: []\n", encoding="utf-8")
        srv = viewer_cli.make_server(work, path, port=0)
        try:
            code, res = viewer_cli.apply_and_save(srv, [
                {"op": "upsert", "kind": "character", "id": f"c{i}", "fields": {"status": "confirmed", **(fields if i == 2 else {})}}
                for i in (1, 2, 3)], reason=reason)
        finally:
            srv.server_close()
        out[name] = {"http": code, "saved": sum(c["status"] == "confirmed" for c in yaml.safe_load(path.read_text(encoding="utf-8"))["characters"]),
                     "recorded": len(sl.load_entries(d / "state_ledger.jsonl")), "reported_ids": len(res.get("stateEntries") or []),
                     "cautions": len(res["cautions"])}

    d = tmp / "e_corrupt"
    d.mkdir()
    path = d / "characters.yaml"
    path.write_text("characters:\n  - id: c1\n    name: 人物1\n    status: candidate\nentries: []\n", encoding="utf-8")
    (d / "state_ledger.jsonl").write_text("{broken\n", encoding="utf-8")
    srv = viewer_cli.make_server(work, path, port=0)
    try:
        code, res = viewer_cli.apply_and_save(srv, [{"op": "upsert", "kind": "character", "id": "c1", "fields": {"status": "confirmed"}}])
    finally:
        srv.server_close()
    out["corrupt_ledger"] = {"http": code, "errors": len(res["errors"]),
                             "edit_rolled_back": "candidate" in path.read_text(encoding="utf-8")}
    return out


# ------------------------------------------------------------------ Phase F (synthetic, 5000 records)

def phase_f(tmp: Path, n: int = 5000) -> dict[str, Any]:
    p = tmp / "large.jsonl"
    kw = {"work": "w", "kind": "writing_log", "action": "note", "target_type": "work", "target_id": "w", "reason": "規模の計測"}
    first = sl.append_entry(p, **kw)
    lines, prev = [sl._canonical_json(first)], first["entry_sha256"]
    for i in range(2, n + 1):
        e = {**first, "seq": i, "id": f"stl-{i:06d}", "prev_sha256": prev}
        prev = e["entry_sha256"] = sl._compute_entry_sha(e)
        lines.append(sl._canonical_json(e))
    p.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    t0 = time.perf_counter()
    ok = sl.verify_ledger(p)["ok"]
    t1 = time.perf_counter()
    for _ in range(10):
        sl.append_entry(p, **kw)
    t2 = time.perf_counter()
    return {"records": n, "ok": ok, "verify_ms": round((t1 - t0) * 1000, 1), "append_ms": round((t2 - t1) * 100, 1)}


def run_all(ledger_out: Path) -> dict[str, Any]:
    ledger_out = Path(ledger_out)
    with tempfile.TemporaryDirectory() as td, fixed_clock():
        tmp = Path(td)
        work_ledger = tmp / "state_ledger.jsonl"
        a = phase_a(work_ledger, tmp)
        finals = a.pop("_finals")
        prefix = work_ledger.read_bytes()
        b = phase_b(work_ledger)
        res = {"phase_a": a, "phase_b": b, "phase_c": phase_c(work_ledger, finals, tmp),
               "phase_d": phase_d(work_ledger, prefix, tmp), "phase_e": phase_e(tmp),
               "phase_f": phase_f(tmp)}
        ledger_out.parent.mkdir(parents=True, exist_ok=True)
        ledger_out.write_bytes(work_ledger.read_bytes())
        sl.head_path(ledger_out).write_bytes(sl.head_path(work_ledger).read_bytes())
    return res


def main(argv: list[str] | None = None) -> int:
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-ledger", type=Path, default=DEFAULT_LEDGER_OUT)
    ap.add_argument("--out-json", type=Path)
    a = ap.parse_args(argv)
    os.environ.pop(sl.ANCHOR_DIR_ENV, None)  # the ledgers written here are temporary
    text = json.dumps(run_all(a.out_ledger), ensure_ascii=False, indent=1)
    if a.out_json:
        a.out_json.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Replace legacy rejections (no content hash) with hash-pinned records, append-only. Dry run by default.

A record is pinned only when the stored verdict is not_real and the excerpt the judge read equals the current one.
Otherwise it is only retracted, so the item is judged again.
A move record that names a scene is pinned to the excerpt of its candidate (v9) when exactly one candidate matches it
now; otherwise it is left as it is and counted under `moves`. Move records without a scene are not targets.

  python scripts/viewer/repin_ledger.py <ledger.jsonl> [--apply] [--data-root DIR]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import annotation_suggest  # noqa: E402
import answers_rejudge  # noqa: E402
import build_items  # noqa: E402
import negative_ledger as nl  # noqa: E402

SET = "measure"
REASON_PINNED = "連番だけで照合する旧形式の記録を、指摘文と抜粋のハッシュ付きの記録に置き換える（v6）。"
REASON_MOVE = "場面番号で照合する旧形式の移動の棄却を、抜粋のハッシュ付きの記録に置き換える（v9）。"
REASON_UNBACKED = "判定時の抜粋による裏づけがないため撤回し、再判定の対象に戻す（v6）。"


def legacy_records(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    retracted = {e.get("supersedes_id") for e in entries if e["kind"] == "supersede"}
    return [e for e in entries
            if e["kind"] == "rejection" and e["target_type"] == "diagnostic"
            and e["id"] not in retracted and not (e.get("match") or {}).get("input_sha256")]


def _key(work: str, m: dict[str, Any]) -> tuple[str, str, str]:
    return work, m.get("rule"), m.get("ref")


def plan(entries: list[dict[str, Any]], data_root=None) -> list[dict[str, Any]]:
    """One row per legacy record: {"entry", "pin" (None = retract only), "why"}."""
    legacy = legacy_records(entries)
    if not legacy:
        return []
    judged_items, current_sha, sources, _ = answers_rejudge.load_sources(SET)
    verdicts = answers_rejudge.resolve(current_sha, sources)
    measured = {i["id"]: i for i in judged_items}
    built, _presence, _pool = build_items.build(None, build_items.N_PRESENCE_SAMPLE, build_items.N_CONTROL,
                                                data_root=data_root)
    now = {_key(i["work"], i): i for i in built if i["stratum"] != "C"}
    rows = []
    for e in legacy:
        item_id = str(e.get("evidence") or "").split("/")[0]
        old, cur = measured.get(item_id), now.get(_key(e["work"], e["match"]))
        status = verdicts.get(item_id)
        pin, why = None, None
        if old is None or _key(old["work"], old) != _key(e["work"], e["match"]):
            why = "判定項目が対応しない"
        elif cur is None:
            why = "現行の項目がない"
        elif status["status"] != "valid":
            why = "現行の抜粋に対する回答がない"
        elif status["answer"]["verdict"] != "not_real":
            why = f"回答が {status['answer']['verdict']}"
        elif nl.diagnostic_input_sha256(cur) != nl.diagnostic_input_sha256(old):
            why = "現行の抜粋が判定時と異なる"
        else:
            pin = nl.diagnostic_input_sha256(cur)
        rows.append({"entry": e, "pin": pin, "why": why, "source": status and status["source"]})
    return rows


def apply(ledger: Path, rows: list[dict[str, Any]]) -> dict[str, int]:
    pinned = {(e["work"], e["match"].get("rule"), e["match"].get("ref"), e["match"]["input_sha256"])
              for e in nl.load_entries(ledger) if (e.get("match") or {}).get("input_sha256")}
    added = retracted = 0
    for r in rows:
        e, m = r["entry"], r["entry"]["match"]
        # Add first, retract second: a run cut in between is finished by the next run.
        if r["pin"] and (e["work"], m["rule"], m["ref"], r["pin"]) not in pinned:
            suffix = f" (旧 {e['id']})"
            nl.append_entry(
                ledger, kind="rejection", target_type="diagnostic", reason_code=e["reason_code"], reason=e["reason"],
                match={"rule": m["rule"], "ref": m["ref"], "input_sha256": r["pin"]}, work=e["work"],
                source=e["source"], evidence=str(e.get("evidence") or "")[:nl.EVIDENCE_MAX - len(suffix)] + suffix)
            added += 1
        nl.append_entry(ledger, kind="supersede", work=e["work"], supersedes_id=e["id"], source="cli",
                        reason=REASON_PINNED if r["pin"] else REASON_UNBACKED,
                        evidence=str(e.get("evidence") or "").split("/")[0])
        retracted += 1
    return {"added": added, "retracted": retracted}


def _move_candidates(work: str, data_root=None) -> list[list[dict[str, Any]]]:
    res = annotation_suggest.suggest(*annotation_suggest.load_work(work, data_root))
    return [a + b for a, b in zip(res["moves"], res["movesExtra"])]


def plan_moves(entries: list[dict[str, Any]], data_root=None) -> list[dict[str, Any]]:
    """One row per active move record that depends on a scene number: {"entry", "pin" (None = leave), "why"}."""
    retracted = {e.get("supersedes_id") for e in entries if e["kind"] == "supersede"}
    cands: dict[str, list[list[dict[str, Any]]]] = {}
    rows = []
    for e in entries:
        m = e.get("match") or {}
        if (e["kind"] != "rejection" or e["target_type"] != "move" or e["id"] in retracted
                or m.get("scene") is None or m.get("excerpt_sha256")):
            continue
        work, pin, why = e.get("work"), None, None
        try:
            if work not in cands:
                cands[work] = _move_candidates(work, data_root)
        except (OSError, TypeError) as err:  # no bundled text for this work
            rows.append({"entry": e, "pin": None, "why": f"本文を読めない（{type(err).__name__}）"})
            continue
        scene = cands[work][m["scene"] - 1] if m["scene"] <= len(cands[work]) else []
        hits = [c for c in scene if c["place"] == m["place"] and m.get("kind") in (None, c["kind"])
                and m.get("subject") in (None, c["subject"])]
        if len(hits) == 1:
            pin = nl.move_excerpt_sha256(hits[0])
        else:
            why = f"現行の候補が {len(hits)} 件"
        rows.append({"entry": e, "pin": pin, "why": why})
    return rows


def apply_moves(ledger: Path, rows: list[dict[str, Any]]) -> dict[str, int]:
    def key(work, m):
        return work, m["place"], m.get("kind"), m.get("subject"), m["excerpt_sha256"]

    entries = nl.load_entries(ledger)
    retracted = {e.get("supersedes_id") for e in entries if e["kind"] == "supersede"}
    pinned = {key(e["work"], e["match"]) for e in entries
              if e["id"] not in retracted and (e.get("match") or {}).get("excerpt_sha256")}
    added = done = 0
    for r in rows:
        if not r["pin"]:
            continue
        e = r["entry"]
        match = {**e["match"], "excerpt_sha256": r["pin"]}
        evidence = str(e.get("evidence") or "")
        # Add first, retract second: a run cut in between is finished by the next run.
        if key(e["work"], match) not in pinned:
            suffix = f" (旧 {e['id']})"
            nl.append_entry(ledger, kind="rejection", target_type="move", reason_code=e["reason_code"],
                            reason=e["reason"], match=match, work=e["work"], scope=e["scope"], source=e["source"],
                            evidence=evidence[:nl.EVIDENCE_MAX - len(suffix)] + suffix)
            pinned.add(key(e["work"], match))
            added += 1
        nl.append_entry(ledger, kind="supersede", work=e["work"], supersedes_id=e["id"], source="cli",
                        reason=REASON_MOVE, evidence=evidence)
        done += 1
    return {"moves_added": added, "moves_retracted": done}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("ledger", type=Path)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--data-root", default=None)
    a = ap.parse_args(argv)
    ver = nl.verify_ledger(a.ledger)
    if not ver["ok"]:
        print(json.dumps(ver["errors"][:5], ensure_ascii=False), file=sys.stderr)
        return 1
    entries = nl.load_entries(a.ledger)
    rows, moves = plan(entries, a.data_root), plan_moves(entries, a.data_root)
    why: dict[str, int] = {}
    for r in rows:
        k = r["why"] or f"pin:{r['source']}"
        why[k] = why.get(k, 0) + 1
    out: dict[str, Any] = {"legacy": len(rows), "breakdown": why, "moves": len(moves),
                           "moves_left": [f"{r['entry']['id']}: {r['why']}" for r in moves if not r["pin"]]}
    if a.apply:
        out.update(apply(a.ledger, rows))
        out.update(apply_moves(a.ledger, moves))
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

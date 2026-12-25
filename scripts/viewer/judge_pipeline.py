"""One pass of the judging loop with the negative ledger in it (nishiki diagnose and the judge itself are not run here).

  prepare: verify the ledger -> build every judgement item -> drop what the ledger already rejected -> blind batches
  (judge): answer <run>/batches/*.json as described in measure/JUDGE_PROMPT.md, one answers file per batch
  record : check the answers -> append each `not_real` verdict to the ledger -> the next `prepare` leaves it out

Exclusion is per work (a `scope: work` record never reaches another work) and never touches the control items (C).
A record written here carries `match.input_sha256`; when the claim or the excerpt changes, the item is judged again.
Such a record matches by rule + hash whatever the `ref`, so it holds when the findings are renumbered (v7). For the
same reason `record` skips a `not_real` whose identical input was answered `real` in the run (`conflicts`).
Records without it (written before v4) match by rule + ref only and are counted as `excluded_unpinned`.

`--positives` (v8) checks that the judge can find a problem at all. The key file names already rejected items:
  {"pass_min": N, "recheck": [id, ..], "positives": [{"id", "context": index, "find": text, "replace": text}, ..]}
A positive is shown under its own id with one contradiction written into the excerpt; a recheck item is shown as it is.
`record` then writes nothing unless at least `pass_min` positives were answered `real` (`unclear` is a miss). A recheck
item answered `real` has its rejections retracted, so the next `prepare` returns it to the judge.

usage:
  python scripts/viewer/judge_pipeline.py prepare --ledger <jsonl> --out <run dir> [--data-root DIR] [--work ID]
                                                  [--n-presence N] [--n-control N] [--positives <key.json>]
  python scripts/viewer/judge_pipeline.py record  --ledger <jsonl> --run <run dir> --answers <dir>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import build_items  # noqa: E402
import negative_ledger as nl  # noqa: E402
from state_ledger import _clip  # noqa: E402

VERDICTS = ("real", "not_real", "unclear")


class PipelineError(ValueError):
    """The run cannot continue; nothing has been written."""


def _verified(ledger: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if not ledger.is_file():
        raise PipelineError(f"負の知識台帳が見つかりません: {ledger}")
    ver = nl.verify_ledger(ledger)
    if not ver["ok"]:
        raise PipelineError(f"台帳の整合性エラー: {'; '.join(ver['errors'][:3])}")
    return nl.load_entries(ledger), ver


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def _load_key(path: Path) -> dict[str, Any]:
    """Read and check the positive-control key (the parts that do not need the items)."""
    key = json.loads(path.read_text(encoding="utf-8"))
    pos, recheck = key.get("positives"), key.get("recheck", [])
    if (not isinstance(pos, list) or not pos or not isinstance(recheck, list)
            or not all(isinstance(p, dict) and isinstance(p.get("id"), str) for p in pos)
            or not all(isinstance(i, str) for i in recheck)):
        raise PipelineError("陽性対照の鍵の形式が不正です")
    ids = [p["id"] for p in pos] + recheck
    if len(set(ids)) != len(ids):
        raise PipelineError("陽性対照の鍵で ID が重複しています")
    n = key.get("pass_min")
    if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= len(pos):
        raise PipelineError(f"pass_min は 1〜{len(pos)} で指定してください: {n!r}")
    return {**key, "recheck": recheck}


def flagged_bracket_is_paired(text: str) -> bool | None:
    """Whether the 「 or 」 marked by 【】 has its partner in the excerpt (None: no marked bracket)."""
    m = re.search(r"【([「」])】", text)
    if not m:
        return None
    stack: list[int] = []
    for k in re.finditer(r"[「」]", text):
        if k.group() == "「":
            stack.append(k.start())
            continue
        opener = stack.pop() if stack else None
        if k.start() == m.start(1):
            return opener is not None
        if opener == m.start(1):
            return True
    return False


def _with_contradiction(it: dict[str, Any], p: dict[str, Any]) -> dict[str, Any]:
    ctx = [dict(c) for c in it["context"]]
    k, find, new = p.get("context"), p.get("find"), p.get("replace")
    if (not isinstance(k, int) or not 0 <= k < len(ctx) or not find or not isinstance(new, str) or new == find
            or ctx[k]["text"].count(find) != 1):
        raise PipelineError(f"{it['id']}: 陽性対照の差し替え箇所が1か所に決まりません")
    before = ctx[k]["text"]
    ctx[k]["text"] = before.replace(find, new)
    # v10: I012 of the v8 key removed the partner of another bracket, so its claim stayed wrong.
    if (it["rule"] == "quote_bracket" and flagged_bracket_is_paired(before)
            and flagged_bracket_is_paired(ctx[k]["text"])):
        raise PipelineError(f"{it['id']}: 差し替え後も、指摘された括弧の相手が残っています")
    return {**it, "context": ctx, "role": "positive"}


def prepare(ledger, out, *, data_root=None, work: str | None = None,
            n_presence: int = build_items.N_PRESENCE_SAMPLE, n_control: int = build_items.N_CONTROL,
            positives=None) -> dict[str, Any]:
    ledger, out = Path(ledger), Path(out)
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise PipelineError(f"出力先が空ではありません: {out}")
    key = _load_key(Path(positives)) if positives else None
    pos = {p["id"]: p for p in key["positives"]} if key else {}
    recheck = set(key["recheck"]) if key else set()
    entries, ver = _verified(ledger)
    # Built without exclusions, so the ids stay those of the full set; the ledger is applied per work below.
    items, _presence, _pool = build_items.build({work} if work else None, n_presence, n_control, data_root=data_root)
    if not items:
        raise PipelineError("判定項目が 0 件です（--work と --data-root を確認してください）")
    rules = {w: nl.compile_exclusions(entries, work=w) for w in {i["work"] for i in items}}
    pinned = {e["id"] for e in entries if (e.get("match") or {}).get("input_sha256")}
    kept, excluded, changed = [], [], []
    for it in items:
        if it["stratum"] == "C":
            kept.append(it)
            continue
        ok, dropped = rules[it["work"]].filter_judgment_items([it])
        if dropped and it["id"] in pos:
            kept.append(_with_contradiction(it, pos[it["id"]]))
            continue
        if dropped and it["id"] in recheck:
            kept.append({**it, "role": "recheck"})
            continue
        if dropped:
            d = dropped[0]
            excluded.append({**{k: it[k] for k in ("id", "work", "stratum", "rule", "ref")},
                             "excluded_by": d["excluded_by"], "pinned": d["excluded_by"] in pinned,
                             "reason_code": d["reason_code"], "reason": d["reason"]})
            continue
        kept += ok
        if any(r["rule"] == it["rule"] and r["ref"] == it["ref"] and r["input_sha256"]
               for r in rules[it["work"]].excluded_diagnostics):
            changed.append(it["id"])
    bad = sorted((set(pos) | recheck) - {i["id"] for i in kept if "role" in i})
    if bad:
        raise PipelineError(f"陽性対照の鍵に、棄却済みでない項目があります: {', '.join(bad[:5])}")
    order = list(kept)
    random.Random(build_items.SEED + 1).shuffle(order)
    files = {"items.json": {"items": kept}, "excluded.json": {"excluded": excluded}}
    n_batches = -(-len(order) // build_items.BATCH)
    if key:
        files["positives.json"] = key
    for n in range(0, len(order), build_items.BATCH):
        files[f"batches/batch_{n // build_items.BATCH:02d}.json"] = {
            "items": [{k: it[k] for k in ("id", "claim", "context")} for it in order[n:n + build_items.BATCH]]}
    for name, obj in files.items():
        _write(out / name, obj)
    manifest = {
        "ledger_count": ver["count"], "ledger_head_sha256": ver["head_sha256"],
        "total": len(items), "excluded": len(excluded), "excluded_unpinned": sum(not e["pinned"] for e in excluded),
        "kept": len(kept), "changed_input_rejudge": changed, "batches": n_batches,
        **({"positives": len(pos), "recheck": len(recheck), "pass_min": key["pass_min"]} if key else {}),
        "files": {name: _sha(out / name) for name in files},
    }
    _write(out / "manifest.json", manifest)
    return manifest


def _load_answers(path: Path, ids: set[str]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    errors: list[str] = []
    for p in sorted(path.glob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        rows = d.get("answers") if isinstance(d, dict) else d
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise PipelineError(f"{p.name}: answers の形式が不正です")
        for r in rows:
            i = r.get("id")
            if i in out:
                errors.append(f"{i}: 回答が重複しています")
            if r.get("verdict") not in VERDICTS:
                errors.append(f"{i}: verdict が不正です（{r.get('verdict')!r}）")
            if not isinstance(r.get("reason"), str) or not r["reason"].strip():
                errors.append(f"{i}: reason がありません")
            out[i] = r
    errors += [f"{i}: 回答がありません" for i in sorted(ids - set(out))]
    errors += [f"{i}: この実行にない ID です" for i in sorted(map(str, set(out) - ids))]
    if errors:
        raise PipelineError("; ".join(errors[:5]) + (f" ほか {len(errors) - 5} 件" if len(errors) > 5 else ""))
    return out


def _retract(ledger: Path, it: dict[str, Any], answer: dict[str, Any]) -> int:
    """Supersede every record that still excludes this item; identical inputs come back with it."""
    n = 0
    while True:
        dropped = nl.compile_exclusions(nl.load_entries(ledger), work=it["work"]).filter_judgment_items([it])[1]
        if not dropped:
            return n
        nl.append_entry(ledger, kind="supersede", supersedes_id=dropped[0]["excluded_by"], source="judge_feedback",
                        reason=_clip(f"再判定で real: {answer['reason']}", nl.REASON_MAX),
                        evidence=_clip(f"{it['id']}/{it['stratum']}: {answer.get('evidence') or ''}", nl.EVIDENCE_MAX))
        n += 1


def record(run, answers, ledger) -> dict[str, Any]:
    run, ledger = Path(run), Path(ledger)
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    for name, sha in manifest["files"].items():
        if not (run / name).is_file() or _sha(run / name) != sha:
            raise PipelineError(f"{name} が prepare の後に変わっています")
    entries, _ver = _verified(ledger)
    # Append-only: the ledger may have grown since prepare, but its earlier part must be the one used there.
    n = manifest["ledger_count"]
    if len(entries) < n or (entries[n - 1]["entry_sha256"] if n else nl.GENESIS_SHA) != manifest["ledger_head_sha256"]:
        raise PipelineError("prepare で使った台帳と一致しません")
    items = json.loads((run / "items.json").read_text(encoding="utf-8"))["items"]
    ans = _load_answers(Path(answers), {i["id"] for i in items})
    by_role = {r: [i for i in items if i.get("role") == r] for r in ("positive", "recheck")}
    found = sum(ans[i["id"]]["verdict"] == "real" for i in by_role["positive"])
    if by_role["positive"] and found < manifest["pass_min"]:
        raise PipelineError(f"陽性対照の検出が基準に届きません: {found}/{len(by_role['positive'])}"
                            f"（基準 {manifest['pass_min']}）。台帳には何も書いていません")
    overturned = [i for i in by_role["recheck"] if ans[i["id"]]["verdict"] == "real"]
    retracted = sum(_retract(ledger, i, ans[i["id"]]) for i in overturned)
    # Already recorded since prepare (retracted or not): recording twice must not undo a retraction.
    seen = {(e.get("work"), m.get("rule"), m.get("ref"), m.get("input_sha256"))
            for e in entries[n:] for m in [e.get("match") or {}]}
    # Exclusion is by content: a rejection would also drop the identical input that was answered `real`.
    real = {(it["work"], it["rule"], nl.diagnostic_input_sha256(it)) for it in items if ans[it["id"]]["verdict"] == "real"}
    ids, already, conflicts = [], 0, 0
    for it in items:
        a = ans[it["id"]]
        if it["stratum"] == "C" or it.get("role") or a["verdict"] != "not_real":
            continue
        pin = nl.diagnostic_input_sha256(it)
        if (it["work"], it["rule"], pin) in real:
            conflicts += 1
            continue
        if (it["work"], it["rule"], it["ref"], pin) in seen:
            already += 1
            continue
        ids.append(nl.append_entry(
            ledger, kind="rejection", target_type="diagnostic", reason_code="false_positive_rule",
            reason=_clip(a["reason"], nl.REASON_MAX), match={"rule": it["rule"], "ref": it["ref"], "input_sha256": pin},
            work=it["work"], source="judge_feedback",
            evidence=_clip(f"{it['id']}/{it['stratum']}: {a.get('evidence') or ''}", nl.EVIDENCE_MAX))["id"])
    return {"answers": len(ans), "appended": len(ids), "already_recorded": already, "conflicts": conflicts, "entry_ids": ids,
            **({"positives": len(by_role["positive"]), "positives_found": found,
                "reconfirmed": sum(ans[i["id"]]["verdict"] == "not_real" for i in by_role["recheck"]),
                "overturned": [i["id"] for i in overturned], "retracted": retracted} if by_role["positive"] else {})}


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="judging loop with the negative ledger")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare", help="write the blind batches without the already rejected items")
    p.add_argument("--ledger", required=True)
    p.add_argument("--out", required=True, help="new or empty run folder")
    p.add_argument("--data-root", default=None)
    p.add_argument("--work", default=None)
    p.add_argument("--n-presence", type=int, default=build_items.N_PRESENCE_SAMPLE)
    p.add_argument("--n-control", type=int, default=build_items.N_CONTROL)
    p.add_argument("--positives", default=None, help="key file of positive controls and recheck items")
    r = sub.add_parser("record", help="append the not_real verdicts of a run to the ledger")
    r.add_argument("--ledger", required=True)
    r.add_argument("--run", required=True)
    r.add_argument("--answers", required=True, help="folder with the answers files")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "prepare":
            res = prepare(a.ledger, a.out, data_root=a.data_root, work=a.work,
                          n_presence=a.n_presence, n_control=a.n_control, positives=a.positives)
            res = {k: v for k, v in res.items() if k != "files"}
        else:
            res = record(a.run, a.answers, a.ledger)
            res = {k: v for k, v in res.items() if k != "entry_ids"}
    except (ValueError, OSError) as e:  # PipelineError, ledger errors, broken JSON
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps({"ok": True, **res}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

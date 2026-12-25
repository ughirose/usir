"""Judge sensitivity check: the 6 stored positive controls mixed into items of the v5 run, same conditions as v5.

Same as v5: JUDGE_PROMPT.md, 6 items per batch, 2 batches per judge. Each batch gets exactly one positive.
Ids are neutral, and v5 items that share text with a positive are left out (they would allow a comparison).

usage:
  python scripts/viewer/judge_check.py build   -> measure_check_v1/key.json, measure_check_v1/batches/
  python scripts/viewer/judge_check.py score   -> prints the tally of measure_check_v1/answers/
"""
import json
import random
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "measure_check_v1"
SEED = 20261225
PASS_MIN = 5  # of 6; fixed before judging. `unclear` counts as not detected
# Batches 2k and 2k+1 go to one judge: the two inserted sentences differ (even / odd control) within each judge.
ORDER = ("P00", "P03", "P02", "P05", "P04", "P01")


def _load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _text(item):
    return "\n".join(c["text"] for c in item["context"]).replace("【", "").replace("】", "").replace("\r\n", "\n")


def shares_text(a, b, width=40):
    ta, tb = _text(a), _text(b)
    return any(ta[i:i + width] in tb for i in range(0, max(1, len(ta) - width), width // 2))


def build():
    positives = {i["id"]: i for i in _load(HERE / "measure" / "batches_pos" / "batch_P0.json")["items"]}
    source = {k["id"]: k for k in _load(HERE / "measure" / "pos_key.json")}
    pool = [i for i in _load(HERE / "measure_ledger_v5" / "items.json")["items"]
            if not any(shares_text(i, p) for p in positives.values())]
    rnd = random.Random(SEED)
    others = rnd.sample(pool, 5 * len(ORDER))
    ids = [f"J{n:02d}" for n in range(6 * len(ORDER))]
    rnd.shuffle(ids)
    key, batches = [], {}
    for b, pid in enumerate(ORDER):
        rows = [("positive", pid, positives[pid])]
        rows += [("control" if o["stratum"] == "C" else "rejected", o["id"], o) for o in others[5 * b:5 * b + 5]]
        rnd.shuffle(rows)
        items = []
        for group, src, it in rows:
            jid = ids.pop()
            items.append({"id": jid, "claim": it["claim"], "context": it["context"]})
            key.append({"id": jid, "batch": f"batch_{b:02d}", "group": group, "source": src,
                        **({"from": source[src]["from"]} if group == "positive" else {})})
        batches[f"batch_{b:02d}"] = {"items": items}
    return {"seed": SEED, "pass_min": PASS_MIN, "pool": len(pool), "items": key}, batches


def score(answers_dir=OUT / "answers"):
    key = _load(OUT / "key.json")
    ans = {}
    for p in sorted(Path(answers_dir).glob("batch_*.json")):
        for a in _load(p)["answers"]:
            if a["id"] in ans or a["verdict"] not in ("real", "not_real", "unclear"):
                raise ValueError(f"{p.name}: {a['id']} の回答が重複または不正です")
            ans[a["id"]] = a
    if set(ans) != {i["id"] for i in key["items"]}:
        raise ValueError("回答に過不足があります")
    tally = {g: dict(Counter(ans[i["id"]]["verdict"] for i in key["items"] if i["group"] == g))
             for g in ("positive", "rejected", "control")}
    return {"tally": tally, "pass": tally["positive"].get("real", 0) >= key["pass_min"],
            "positives": {i["source"]: ans[i["id"]] for i in key["items"] if i["group"] == "positive"}}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:] == ["build"]:
        key, batches = build()
        for name, obj in {"key": key, **{f"batches/{k}": v for k, v in batches.items()}}.items():
            p = OUT / f"{name}.json"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(key["pool"], dict(Counter(i["group"] for i in key["items"])))
    elif sys.argv[1:] == ["score"]:
        print(json.dumps(score(), ensure_ascii=False, indent=1))
    else:
        sys.exit(__doc__)

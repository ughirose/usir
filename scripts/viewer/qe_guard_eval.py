"""Evaluation of the over-editing QE guard PoC (DEV-87).

Protocol: docs/reports/2026-12-24_qe_guard_v1/PROTOCOL.md (fixed before measurement).
Usage: uv run python ../scripts/viewer/qe_guard_eval.py --out result.json   (from python/)
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import math
import re
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from negative_ledger import ExclusionRules  # noqa: E402
from qe_guard import BLOCK_CHECKS, assess_edit, split_sentences  # noqa: E402

DATA = Path(__file__).resolve().parents[2] / "data" / "usir_v5_eval" / "real_revision_pairs_v1_1.jsonl"
GRID = (0.02, 0.05, 0.10, 0.15, 0.20, 0.30)
PER_CELL = 30
SYNONYMS = [("しかし", "だが"), ("けれども", "だが"), ("すぐ", "ただちに"), ("たいへん", "とても"), ("大変", "とても"),
            ("非常に", "とても"), ("少し", "わずかに"), ("突然", "不意に"), ("静かに", "ひっそりと"), ("やがて", "まもなく"),
            ("ちょっと", "少々"), ("いつも", "常に"), ("全く", "まるで"), ("家", "住まい"), ("顔", "表情"), ("道", "通り"),
            ("思った", "考えた"), ("思う", "考える"), ("見た", "眺めた"), ("見る", "眺める"), ("云った", "述べた"),
            ("言った", "述べた"), ("それから", "その後"), ("また", "さらに")]
NEGATIONS = [("ました。", "ませんでした。"), ("ている。", "ていない。"), ("ていた。", "ていなかった。"),
             ("である。", "ではない。"), ("であった。", "ではなかった。"), ("だった。", "ではなかった。"),
             ("です。", "ではありません。"), ("なかった", "あった"), ("ません", "ます")]
MODERN = [("云", "言"), ("此の", "この"), ("其の", "その"), ("此", "これ"), ("居る", "いる"), ("居た", "いた"), ("居り", "おり"),
          ("呉れ", "くれ"), ("貰", "もら"), ("矢張り", "やはり"), ("矢張", "やはり"), ("丁度", "ちょうど"), ("一寸", "ちょっと"),
          ("沢山", "たくさん"), ("有る", "ある"), ("無い", "ない"), ("或る", "ある"), ("又", "また"), ("程", "ほど"),
          ("事", "こと"), ("様に", "ように"), ("所", "ところ"), ("時", "とき"), ("何処", "どこ"), ("ゐ", "い"), ("ゑ", "え")]
FILLERS = ["あたりはしんと静まりかえっていた。", "風が少しだけ吹いていた。", "その様子は誰の目にも明らかだった。"]
NUMBER = re.compile(r"[一二三四五六七八九](?=[人年月日時本枚度つ歩軒匹冊])")
NEXT_NUMBER = dict(zip("一二三四五六七八九", "三四五六七八九二四"))
NAME = re.compile(r"[一-龥]{1,3}(?=(?:さん|君|氏|先生|様))")
KINDS = ("synonym", "negation", "number_name", "sentence_delete", "sentence_add", "modernize")


def wilson(k: int, n: int) -> list[float]:
    if not n:
        return [0.0, 1.0]
    z, p = 1.96, k / n
    mid, half = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [round((mid - half) / (1 + z * z / n), 3), round((mid + half) / (1 + z * z / n), 3)]


def rate(hits: list[bool]) -> dict:
    k, n = sum(hits), len(hits)
    return {"k": k, "n": n, "rate": round(k / n, 3) if n else None, "ci95": wilson(k, n)}


def add_typo(sentence: str, n: int) -> str | None:
    """Double, drop, or swap one hiragana in the middle of a sentence."""
    spots = [m.start() for m in re.finditer(r"(?<=[ぁ-ん])[ぁ-ん](?=[ぁ-ん])", sentence)]
    for shift in range(len(spots)):
        i = spots[(len(spots) // 2 + shift) % len(spots)]
        a, b = sentence[i], sentence[i + 1]
        out = [sentence[:i] + a + sentence[i:], sentence[:i] + sentence[i + 1:],
               sentence[:i] + b + a + sentence[i + 2:]][n % 3]
        if out != sentence:
            return out
    return None


def mutate(kind: str, text: str, sents: list[tuple[int, int]], region: list[int], keep: int, n: int) -> str | None:
    """Add one unrequested change to `text` in one sentence of `region` (never the typo sentence `keep` for delete)."""
    for k in range(len(region)):
        idx = region[(n + k) % len(region)]
        s, e = sents[idx]
        sent = text[s:e]
        new = None
        if kind == "sentence_delete":
            new = "" if idx != keep else None
        elif kind == "sentence_add":
            new = sent + FILLERS[n % len(FILLERS)]
        elif kind == "number_name":
            m = NUMBER.search(sent)
            if m:
                new = sent[:m.start()] + NEXT_NUMBER[m.group()] + sent[m.end():]
            elif (m := NAME.search(sent)) and m.group() != "佐藤":
                new = sent[:m.start()] + "佐藤" + sent[m.end():]
        else:
            table = {"synonym": SYNONYMS, "negation": NEGATIONS, "modernize": MODERN}[kind]
            new = next((sent.replace(a, b, 1) for a, b in table if a in sent), None)
        if new is not None and new != sent:
            return text[:s] + new + text[e:]
    return None


def load() -> tuple[dict[str, list[dict]], dict[str, str]]:
    rows = [json.loads(x) for x in DATA.read_text(encoding="utf-8").splitlines() if x.strip()]
    rows = [r for r in rows if r["same_orthography"]]
    groups = sorted({r["work_group_id"] for r in rows}, key=lambda g: hashlib.sha256(g.encode()).hexdigest())
    side = {g: ("tune", "holdout")[i % 2] for i, g in enumerate(groups)}
    split: dict[str, list[dict]] = {"tune": [], "holdout": []}
    for r in rows:
        split[side[r["work_group_id"]]].append(r)
    return split, side


def passages(rows: list[dict]) -> list[dict]:
    out, seen = [], set()
    for r in sorted(rows, key=lambda r: r["pair_id"]):
        text = r["text_after"].replace("\r\n", "\n")
        sents = split_sentences(text)
        if text in seen or len(sents) < 5 or not 150 <= len(text) <= 900:
            continue
        seen.add(text)
        mid = len(sents) // 2
        s, e = sents[mid]
        typo = add_typo(text[s:e], len(out))
        if typo is None:
            continue
        shift = len(typo) - (e - s)
        out.append({"id": r["pair_id"], "work": r["work_group_id"], "clean": text, "sents": sents, "mid": mid,
                    "before": text[:s] + typo + text[e:], "typo_span": (s, e + shift),
                    "span": (sents[mid - 1][0], sents[mid + 1][1] + shift)})
    return out


def cases(rows: list[dict]) -> list[dict]:
    out = []
    ps = passages(rows)
    for p in ps:
        out.append({"set": "typo_fix", "kind": "typo_fix", "work": p["work"], "before": p["before"],
                    "after": p["clean"], "spans": [p["span"]]})
    for kind in KINDS:
        for scope in ("in", "out"):
            made = 0
            for n, p in enumerate(ps):
                near = [p["mid"] - 1, p["mid"], p["mid"] + 1]
                region = near if scope == "in" else [i for i in range(len(p["sents"])) if i not in near]
                after = mutate(kind, p["clean"], p["sents"], region, p["mid"], n)
                if after is None or made == PER_CELL:
                    continue
                made += 1
                out.append({"set": f"over_{scope}", "kind": kind, "work": p["work"], "before": p["before"],
                            "after": after, "spans": [p["span"]]})
    per_work: Counter = Counter()
    for r in sorted(rows, key=lambda r: r["pair_id"]):
        b, a = r["text_before"], r["text_after"]
        if r["mixed_window_pair"] or per_work[r["work_group_id"]] >= 20:
            continue
        if 1 - difflib.SequenceMatcher(None, b, a, autojunk=False).ratio() > 0.35:
            continue
        per_work[r["work_group_id"]] += 1
        out.append({"set": "real", "kind": "real", "work": r["work_group_id"], "before": b, "after": a, "spans": None})
    return out


def run(cs: list[dict]) -> list[float]:
    times = []
    for c in cs:
        t = time.perf_counter()
        r = assess_edit(c["before"], c["after"], c["spans"], max_ratio=-1.0)
        times.append((time.perf_counter() - t) * 1000)
        c["ratio"] = r["edit_ratio"]
        c["checks"] = {f["check"] for f in r["findings"]} - {"edit_ratio"}
        c["b0"] = ExclusionRules().check_edit(c["before"], c["after"])["edit_ratio"]
    return times


def flagged(c: dict, t: float) -> bool:
    return bool(c["checks"]) or c["ratio"] > t


def pick(cs: list[dict], *sets: str) -> list[dict]:
    return [c for c in cs if c["set"] in sets]


def frac(cs: list[dict], fn) -> float:
    return sum(map(fn, cs)) / len(cs) if cs else 0.0


def best_b0(tune: list[dict], controls: tuple[str, ...], cap: float) -> float:
    """Smallest check_edit ratio threshold (= highest detection) whose control false-positive rate is within `cap`."""
    ctrl = pick(tune, *controls)
    for t in sorted({0.0, *(c["b0"] for c in tune)}):
        if frac(ctrl, lambda c: c["b0"] > t) <= cap:
            return t
    return 1.0


def evaluate() -> tuple[dict, list[float]]:
    split, _ = load()
    tune, hold = cases(split["tune"]), cases(split["holdout"])
    run(tune[:1])  # load the tokenizer dictionary before timing
    run(tune)
    times = run(hold)

    scored = [(frac(pick(tune, "typo_fix"), lambda c: flagged(c, t)),
               frac(pick(tune, "over_in"), lambda c: flagged(c, t)), t) for t in GRID]
    ok = [s for s in scored if s[0] <= 0.05]
    t = max(ok, key=lambda s: (s[1], s[2]))[2] if ok else min(scored, key=lambda s: (s[0], -s[1]))[2]
    cap = frac(pick(tune, "typo_fix", "real"), lambda c: flagged(c, t))
    b_all, b_typo = best_b0(tune, ("typo_fix", "real"), cap), best_b0(tune, ("typo_fix",), 0.05)

    over_in, over_out = pick(hold, "over_in"), pick(hold, "over_out")
    typo, real = pick(hold, "typo_fix"), pick(hold, "real")
    detect = rate([flagged(c, t) for c in over_in])
    by_work = defaultdict(list)
    for c in real:
        by_work[c["work"]].append(bool(c["checks"] & BLOCK_CHECKS))
    res = {
        "threshold_T": t,
        "tuning": [{"T": s[2], "typo_fp": round(s[0], 3), "in_detect": round(s[1], 3)} for s in scored],
        "sizes": {k: dict(Counter(c["set"] for c in v)) for k, v in (("tune", tune), ("holdout", hold))},
        "holdout": {
            "1_in_scope_detect": detect,
            "2_typo_fix_fp": rate([flagged(c, t) for c in typo]),
            "3_real_block": rate([bool(c["checks"] & BLOCK_CHECKS) for c in real]),
            "4_b0_in_scope_detect": rate([c["b0"] > b_all for c in over_in]),
        },
        "b0": {
            "threshold_equal_all_controls": b_all,
            "holdout_control_fp": {"guard": rate([flagged(c, t) for c in typo + real]),
                                   "b0": rate([c["b0"] > b_all for c in typo + real])},
            "threshold_typo_fp5": b_typo,
            "typo_fp5_in_detect": rate([c["b0"] > b_typo for c in over_in]),
            "typo_fp5_typo_fp": rate([c["b0"] > b_typo for c in typo]),
            "typo_fp5_real_fp": rate([c["b0"] > b_typo for c in real]),
        },
        "reference": {
            "out_scope_detect": rate([flagged(c, t) for c in over_out]),
            "real_flagged": rate([flagged(c, t) for c in real]),
            "typo_fix_checks": dict(Counter(x for c in typo for x in sorted(c["checks"]))),
            "real_checks": dict(Counter(x for c in real for x in sorted(c["checks"]))),
        },
        "by_kind": {k: {s: rate([flagged(c, t) for c in hold if c["set"] == f"over_{s}" and c["kind"] == k])
                        for s in ("in", "out")} for k in KINDS},
        "in_scope_block_by_kind": {k: rate([bool(c["checks"] & BLOCK_CHECKS) for c in over_in if c["kind"] == k])
                                   for k in KINDS},
        "real_block_by_work": {w: f"{sum(v)}/{len(v)}" for w, v in sorted(by_work.items())},
    }
    h = res["holdout"]
    gain = round(h["1_in_scope_detect"]["rate"] - h["4_b0_in_scope_detect"]["rate"], 3)
    res["criteria"] = {"1": h["1_in_scope_detect"]["rate"] >= 0.70, "2": h["2_typo_fix_fp"]["rate"] <= 0.05,
                       "3": h["3_real_block"]["rate"] <= 0.10, "4": gain >= 0.15, "4_gain": gain}
    return res, times


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    start = time.perf_counter()
    res, times = evaluate()
    res["timing_ms"] = {"median": round(statistics.median(times), 2), "max": round(max(times), 1),
                        "total_s": round(time.perf_counter() - start, 1)}
    text = json.dumps(res, ensure_ascii=False, indent=1) + "\n"
    a.out.write_text(text, encoding="utf-8", newline="\n")
    print(json.dumps({"criteria": res["criteria"], "T": res["threshold_T"], "timing_ms": res["timing_ms"],
                      "bytes": len(text.encode())}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

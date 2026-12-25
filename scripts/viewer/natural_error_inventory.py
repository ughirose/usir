"""List spots that may hold a naturally occurring error, for a human to judge (v10, DEV-158). It decides nothing.

Sources: the 10 bundled works (current text) and the revision pairs (text_before / text_after of a real revision).
Checks (surface patterns only):
  orphan_particle : を / が before a kanji or katakana, right after a comma, a full stop, an opening bracket or a line
                    head: a word may be missing
  particle_pair   : にと + noun + とを, or をを / にに / のの / がが before a kanji or katakana: missing or doubled word
  double_mark     : 、、 / 。。 / 、。 / 。、
  bracket         : 「 and 」 (or 『』 / （）) do not pair up within the text (revision pairs are cut out of a longer text)
  small_revision  : one or two kana added, removed or replaced between long unchanged stretches, not a spelling variant

  python scripts/viewer/natural_error_inventory.py [--out measure_ledger_v10/natural_error_candidates.json]
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import excerpt_pin_eval as ev  # noqa: E402

CHECKS = {
    "orphan_particle": re.compile(r"(?:(?<=[、。「『（！？])|(?<=\n)|(?<=\n　))[をが](?=[一-龠々ァ-ヶ])"),
    "particle_pair": re.compile(r"[にを]と(?=[一-龠々]{1,3}とを)|(?:をを|にに|(?<!も)のの|がが)(?=[一-龠々ァ-ヶ])"),
    "double_mark": re.compile(r"、、|。。|、。|。、"),
}
KANA = re.compile(r"[ぁ-ん]{0,2}")
# old and new kana spellings, iteration marks and small kana: a change of spelling, not a correction
SPELLING = re.compile(r"[ぢづゐゑをゝゞっつゃやゅゆょよはわひいふうへえほおじずぁぃぅぇぉあ]")
HISTORICAL = {("た", "と"), ("ら", "ろ"), ("さ", "そ"), ("ま", "も"), ("か", "こ"), ("な", "の"), ("が", "ご"), ("ば", "ぼ")}
SAME = 12


def _ctx(t: str, a: int, b: int, n: int = 25) -> str:
    return (t[max(0, a - n):a] + "【" + t[a:b] + "】" + t[b:b + n]).replace("\r", "").replace("\n", "／")


def surface(text: str) -> list[tuple[str, int, str]]:
    out = [(name, m.start(), _ctx(text, m.start(), m.end())) for name, rx in CHECKS.items() for m in rx.finditer(text)]
    for o, c in ("「」", "『』", "（）"):
        stack = []
        for m in re.finditer(f"[{o}{c}]", text):
            if m.group() == o:
                stack.append(m.start())
            elif stack:
                stack.pop()
            else:
                out.append(("bracket", m.start(), _ctx(text, m.start(), m.end())))
        out += [("bracket", p, _ctx(text, p, p + 1)) for p in stack]
    return sorted(out, key=lambda x: x[1])


def small_revisions(before: str, after: str) -> list[tuple[int, str, str]]:
    ops = difflib.SequenceMatcher(None, before, after, autojunk=False).get_opcodes()
    out = []
    for p, (tag, a, b, c, d), n in zip(ops, ops[1:], ops[2:]):
        if tag == "equal" or p[2] - p[1] < SAME or n[2] - n[1] < SAME:
            continue
        x, y = before[a:b], after[c:d]
        if (x, y) in HISTORICAL and after[d:d + 1] == "う":
            continue  # たうもろこし -> とうもろこし
        if KANA.fullmatch(x) and KANA.fullmatch(y) and not SPELLING.search(x + y):
            out.append((a, _ctx(before, a, b), _ctx(after, c, d)))
    return out


def build() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for name, base, after in ev.jobs():
        if after is None:
            rows += [{"source": "work", "doc": name, "check": c, "pos": p, "text": t} for c, p, t in surface(base[0])]
            continue
        for n, (x, y) in enumerate(zip(base, after)):
            fixed = Counter(c for c, _, _ in surface(x))
            fixed.subtract(Counter(c for c, _, _ in surface(y)))
            rows += [{"source": "revision", "doc": name, "pair": n, "check": c, "pos": p, "text": t,
                      "fewer_after_revision": fixed[c] > 0} for c, p, t in surface(x)]
            rows += [{"source": "revision", "doc": name, "pair": n, "check": "small_revision", "pos": p, "text": t,
                      "revised": r} for p, t, r in small_revisions(x, y)]
    return [{"id": f"N{i:03d}", **r} for i, r in enumerate(rows, 1)]


def queue(rows: list[dict[str, Any]]) -> str:
    """The list for the human judge. The last column stays empty."""
    esc = lambda s: s.replace("|", "｜")  # noqa: E731
    out = ["# 人間による判定待ち一覧 v10（自然に起きた誤りの候補）", "",
           "`scripts/viewer/natural_error_inventory.py` が表面の型だけで抜き出した。**判定はしていない。** 【】が該当箇所、／は改行。",
           "判定欄には 誤り / 誤りでない / 決められない のいずれかを書く。", "",
           "## A. 字や語の欠落・重複、括弧の不対応の疑い", "",
           "改稿ペアは長い本文の切り出しなので、括弧の不対応は切り出し位置による場合がある。", "",
           "| ID | 出典 | 型 | 箇所 | 改稿後に減った | 判定 |", "|---|---|---|---|---|---|"]
    out += [f"| {r['id']} | {r['doc']} | {r['check']} | {esc(r['text'])} | "
            f"{'はい' if r.get('fewer_after_revision') else 'いいえ' if r['source'] == 'revision' else '—'} | |"
            for r in rows if r["check"] != "small_revision"]
    out += ["", "## B. 実際の改稿で仮名1〜2字だけが変わった箇所", "",
            "誤りの訂正か、文体の変更か、版による差かは区別していない。どちらの版が正しいかも決めていない。", "",
            "| ID | 出典 | 改稿前 | 改稿後 | 判定 |", "|---|---|---|---|---|"]
    out += [f"| {r['id']} | {r['doc']} | {esc(r['text'])} | {esc(r['revised'])} | |" for r in rows if r["check"] == "small_revision"]
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=ev.RUN / "natural_error_candidates.json")
    ap.add_argument("--queue", type=Path, default=ev.ROOT / "docs" / "viewer" / "human_review_queue_v10.md")
    a = ap.parse_args(argv)
    rows = build()
    counts = Counter(f"{r['source']}/{r['check']}" + ("/fewer_after" if r.get("fewer_after_revision") else "") for r in rows)
    a.out.write_text(json.dumps({"note": "candidates found by surface patterns; no item has been judged",
                                 "counts": dict(sorted(counts.items())), "candidates": rows},
                                ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    a.queue.write_text(queue(rows), encoding="utf-8", newline="\n")
    print(json.dumps(dict(sorted(counts.items())), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

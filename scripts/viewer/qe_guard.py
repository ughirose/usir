"""Over-editing QE guard PoC (過編集QEガード, DEV-87).

Judges a proposed rewrite from before / after text (and the span the author allowed to change)
and returns `pass` / `review` / `block`. Deterministic, local, no model calls. Not wired into the viewer.

  block : G1 change outside the allowed spans, G2 negation / number / proper-noun change
  review: G3 too much change or sentence added / deleted, G4 respelling or sentence-ending change

CLI: python scripts/viewer/qe_guard.py --before FILE --after FILE [--span START:END ...]
"""
from __future__ import annotations

import argparse
import difflib
import functools
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Sequence

DEFAULT_MAX_RATIO = 0.10
PAIR_MIN_RATIO = 0.5  # sentences less similar than this are treated as deleted + added
BLOCK_CHECKS = frozenset({"out_of_scope", "negation", "number", "proper_noun"})
_SENTENCE = re.compile(r"[^。！？\n]*[。！？]+[」』）]*|[^。！？\n]+|\n")
_NEGATIONS = frozenset({"ない", "無い", "ぬ", "ん", "まい"})


@functools.lru_cache(maxsize=1)
def _tokenizer():
    from janome.tokenizer import Tokenizer

    return Tokenizer()


@functools.lru_cache(maxsize=4096)
def _tokens(text: str) -> tuple[tuple[str, str, str, str], ...]:
    """(surface, part of speech, base form, reading)"""
    return tuple(
        (t.surface, t.part_of_speech, t.base_form, t.reading if t.reading != "*" else t.surface)
        for t in _tokenizer().tokenize(text)
    )


def split_sentences(text: str) -> list[tuple[int, int]]:
    """Spans of non-blank sentences."""
    return [m.span() for m in _SENTENCE.finditer(text) if m.group().strip()]


def _negation_count(text: str) -> int:
    return sum(
        base in _NEGATIONS and pos.startswith(("助動詞", "形容詞")) for _, pos, base, _ in _tokens(text)
    )


def _lost(source: str, target: str, pos_prefix: str) -> list[str]:
    """Words of a class whose surface occurs less often in `target` (robust to parse differences)."""
    words = {s for s, pos, _, _ in _tokens(source) if pos.startswith(pos_prefix)}
    return sorted(w for w in words if target.count(w) < source.count(w))


def _ending(text: str) -> str:
    tail: list[str] = []
    for surface, pos, _, _ in reversed(_tokens(text)):
        if pos.startswith("記号") or not surface.strip():
            if tail:
                break
            continue
        if not pos.startswith(("助動詞", "助詞,終助詞")):
            break
        tail.append(surface)
    return "".join(reversed(tail))


def _respellings(a: str, b: str) -> list[str]:
    ta, tb = _tokens(a), _tokens(b)
    out = []
    ops = difflib.SequenceMatcher(None, [t[0] for t in ta], [t[0] for t in tb], autojunk=False).get_opcodes()
    for tag, i1, i2, j1, j2 in ops:
        if tag != "replace":
            continue
        sa, sb = "".join(t[0] for t in ta[i1:i2]), "".join(t[0] for t in tb[j1:j2])
        if "".join(t[3] for t in ta[i1:i2]) == "".join(t[3] for t in tb[j1:j2]):
            out.append(f"{sa}→{sb}")
    return out


def _normalize(before: str, spans: Sequence[tuple[int, int]] | None) -> tuple[str, list[tuple[int, int]]]:
    if spans is None:
        text = before.replace("\r\n", "\n")
        return text, [(0, len(text))]
    fixed = []
    for s, e in spans:
        if not 0 <= s <= e <= len(before):
            raise ValueError(f"allowed span out of range: {s}:{e}")
        fixed.append((s - before.count("\r\n", 0, s), e - before.count("\r\n", 0, e)))
    return before.replace("\r\n", "\n"), fixed


def assess_edit(
    before: str,
    after: str,
    allowed_spans: Sequence[tuple[int, int]] | None = None,
    *,
    max_ratio: float = DEFAULT_MAX_RATIO,
) -> dict[str, Any]:
    """Assess one rewrite. `allowed_spans` are character offsets in `before`; None allows the whole text."""
    before, spans = _normalize(before, allowed_spans)
    after = after.replace("\r\n", "\n")
    findings: list[dict[str, Any]] = []

    def add(check: str, start: int, end: int, detail: str) -> None:
        findings.append({"check": check, "span": [start, end], "detail": detail[:80]})

    if before == after:
        return {"verdict": "pass", "edit_ratio": 0.0, "findings": []}

    changed = 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, before, after, autojunk=False).get_opcodes():
        if tag == "equal" or not (before[i1:i2] + after[j1:j2]).strip():
            continue
        if any(s <= i1 and i2 <= e for s, e in spans):
            changed += (i2 - i1) + (j2 - j1)
        else:
            add("out_of_scope", i1, i2, f"「{before[i1:i2]}」→「{after[j1:j2]}」")

    size = sum(e - s for s, e in spans)
    ratio = round(changed / max(1, 2 * size), 4)
    if ratio > max_ratio:
        add("edit_ratio", spans[0][0] if spans else 0, spans[-1][1] if spans else 0, f"{ratio} > {max_ratio}")

    sb, sa = split_sentences(before), split_sentences(after)
    tb, ta = [before[s:e].strip() for s, e in sb], [after[s:e].strip() for s, e in sa]
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, tb, ta, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        free = list(range(j1, j2))
        for i in range(i1, i2):
            scored = [(difflib.SequenceMatcher(None, tb[i], ta[j], autojunk=False).ratio(), -j) for j in free]
            best = max(scored, default=(0.0, 0))
            if best[0] < PAIR_MIN_RATIO:
                add("sentence_deleted", *sb[i], tb[i])
                continue
            j = -best[1]
            free.remove(j)
            b, a = tb[i], ta[j]
            if _negation_count(b) != _negation_count(a):
                add("negation", *sb[i], f"{b}→{a}")
            for check, pos in (("number", "名詞,数"), ("proper_noun", "名詞,固有名詞")):
                gone, new = _lost(b, a, pos), _lost(a, b, pos)
                if gone or new:
                    add(check, *sb[i], f"消失{gone} 出現{new}")
            for pair in _respellings(b, a):
                add("respelling", *sb[i], pair)
            if _ending(b) != _ending(a):
                add("ending", *sb[i], f"{_ending(b)}→{_ending(a)}")
        for j in free:
            at = sb[i2 - 1][1] if i2 else 0
            add("sentence_added", at, at, ta[j])

    checks = Counter(f["check"] for f in findings)
    verdict = "block" if BLOCK_CHECKS & checks.keys() else "review" if checks else "pass"
    return {"verdict": verdict, "edit_ratio": ratio, "findings": findings}


def _span(value: str) -> tuple[int, int]:
    start, end = value.split(":")
    return int(start), int(end)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Over-editing QE guard (PoC)")
    ap.add_argument("--before", required=True, type=Path)
    ap.add_argument("--after", required=True, type=Path)
    ap.add_argument("--span", action="append", type=_span, help="START:END (character offsets in before)")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    texts = [p.read_bytes().decode("utf-8") for p in (a.before, a.after)]
    result = assess_edit(*texts, a.span)
    print(json.dumps(result, ensure_ascii=False))
    return {"pass": 0, "review": 1, "block": 2}[result["verdict"]]


if __name__ == "__main__":
    raise SystemExit(main())

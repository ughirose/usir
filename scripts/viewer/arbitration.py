"""Display-side arbitration of diagnostic flags (step 3 remainder, 2026-12-06).

Bundles flags that point at the same place for the same cause, so the viewer shows one card per
cause instead of one card per character / per sentence fragment. Display layer only: it never
changes, drops or re-scores a flag; every input flag ends up in exactly one bundle, and the bundle
keeps the original refs so each card can be traced back to its source flags.

Bundling rule (all must hold):
  * same tier (the caller bundles each tier separately; tiers are never merged),
  * same rule and same scene,
  * same cause: the rule's basis is identical once the "subject" keys are removed
    (move/place: character, off_stage: speaker/utterance_index). pov_contamination keeps
    pov/attributed_to, because for that rule they are the cause itself,
  * same place: identical span, or adjacent span (next.start == previous.end).
    Overlapping-but-different spans and spans with a gap of 1+ characters are not bundled.
"""
from __future__ import annotations

import json

SUBJECT_KEYS = {
    "move_destination_mismatch": ("character",),
    "place_conflict": ("character",),
    "off_stage_speaker": ("speaker", "utterance_index"),
}


def cause_key(rule, basis):
    drop = SUBJECT_KEYS.get(rule, ())
    rest = tuple(sorted((k, json.dumps(v, sort_keys=True, ensure_ascii=False)) for k, v in (basis or {}).items() if k not in drop))
    return (rule, rest)


def subject_of(rule, basis):
    """The subject value dropped from the cause key (character / speaker), or None."""
    for k in SUBJECT_KEYS.get(rule, ()):
        if k in (basis or {}) and k != "utterance_index":
            return basis[k]
    return None


def bundle(entries):
    """entries: list of (item, span) where item has "rule" and "scene", span has start/end/basis.

    Returns a list of bundles; each bundle is a list of entries (the first entry is the
    representative: the earliest one in input order). Bundles are ordered by the input position
    of their representative, so the display order of single flags is unchanged.
    """
    groups = {}
    for idx, (it, sp) in enumerate(entries):
        key = (it["scene"], cause_key(it["rule"], sp.get("basis")))
        groups.setdefault(key, []).append((idx, it, sp))
    out = []
    for members in groups.values():
        members.sort(key=lambda m: (m[2]["start"], m[2]["end"], m[0]))
        cur = [members[0]]
        for m in members[1:]:
            last = cur[-1][2]
            same = (m[2]["start"], m[2]["end"]) == (last["start"], last["end"])
            adjacent = m[2]["start"] == last["end"]
            if same or adjacent:
                cur.append(m)
            else:
                out.append(cur)
                cur = [m]
        out.append(cur)
    out = [sorted(b, key=lambda m: m[0]) for b in out]
    out.sort(key=lambda b: b[0][0])
    return [[(it, sp) for _i, it, sp in b] for b in out]


def same_span(b):
    return len({(sp["start"], sp["end"]) for _it, sp in b}) == 1

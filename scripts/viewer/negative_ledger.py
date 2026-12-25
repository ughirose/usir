"""Append-only Negative Knowledge Ledger (負の知識台帳) for USIR.

Accumulates rejection reasons (棄却理由) and over-editing failure cases (過編集の失敗事例)
in an append-only, hash-chained JSONL file (`negative_ledger.jsonl`), and compiles active
entries into exclusion conditions for next-time candidate generation, judgment filtering,
edit-guard validation, and LLM prompt constraints.

Design invariants:
  - Strict append-only: existing lines are never mutated or deleted. To retract a prior
    exclusion, append a `kind: "supersede"` record pointing at `supersedes_id`.
  - Tamper-evident: each line stores monotonic `seq`, `prev_sha256`, and `entry_sha256`.
  - Zero cross-work leakage: `scope: "work"` entries apply only to their own `work` ID;
    only explicitly `scope: "global"` entries apply across works.
  - Exact match by design: a hash-pinned rejection stops applying when its sentence changes, even by one character, and
    the candidate is shown again. No tolerant matching (decided 2026-12-25, docs/viewer/data_conventions.md section 7).
  - Pure stdlib Python (no external dependencies); appending a move rejection also reads the work's text through
    annotation_suggest.

CLI usage:
  python scripts/viewer/negative_ledger.py append <ledger.jsonl> --kind rejection|over_edit|supersede ...
  python scripts/viewer/negative_ledger.py verify <ledger.jsonl>
  python scripts/viewer/negative_ledger.py compile <ledger.jsonl> [--work ID] [--format json|prompt]
  python scripts/viewer/negative_ledger.py check-edit <ledger.jsonl> --before FILE --after FILE [--work ID]
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA = "usir.negative_ledger/1"
GENESIS_SHA = "0" * 64

VALID_KINDS = ("rejection", "over_edit", "supersede")
VALID_SCOPES = ("work", "global")
VALID_TARGET_TYPES = (
    "person",
    "move",
    "diagnostic",
    "rewrite",
    "character",
    "entry",
    "foreshadowing",
)
VALID_SOURCES = ("manual", "viewer_ops", "cli", "judge_feedback")
VALID_REASON_CODES = (
    # Rejection reasons
    "not_a_person",
    "not_a_place",
    "habitual_or_figurative",
    "quote_only",
    "false_positive_rule",
    "duplicate_candidate",
    "intentional_style",
    # Over-editing failure cases
    "voice_destroyed",
    "meaning_altered",
    "archaic_over_normalized",
    "excessive_diff",
    "dialogue_altered",
    # Lifecycle / fallback
    "superseded",
    "other",
)

CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u2028\u2029]")
REASON_MAX = 400
EVIDENCE_MAX = 200
TERM_MAX = 80
DEFAULT_FILENAME = "negative_ledger.jsonl"


class LedgerValidationError(ValueError):
    """Raised when an input entry fails schema or value validation before append."""


class LedgerIntegrityError(ValueError):
    """Raised when an existing JSONL ledger has broken JSON, sequence, or hash chain."""


def default_ledger_path(characters_ledger_path: Path) -> Path:
    """Sibling `negative_ledger.jsonl` next to a work's `characters.yaml`."""
    return Path(characters_ledger_path).resolve().parent / DEFAULT_FILENAME


def _canonical_json(obj: dict[str, Any]) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _compute_entry_sha(entry_without_sha: dict[str, Any]) -> str:
    payload = {k: v for k, v in entry_without_sha.items() if k != "entry_sha256"}
    return hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest()


def diagnostic_input_sha256(item: dict[str, Any]) -> str:
    """Hash of what the judge reads (claim + excerpts), independent of the scene numbering base.

    The measurement numbers scenes from 0 and the viewer from 1, so scene numbers in the claim and labels are masked.
    """
    def norm(val: Any) -> str:
        return str(val or "").replace("\r\n", "\n")

    def mask(val: Any) -> str:
        return re.sub(r"場面\d+", "場面#", norm(val))

    payload = {
        "claim": mask(item.get("claim")),
        "context": [[mask(c.get("label")), norm(c.get("text"))] for c in item.get("context") or []],
    }
    return hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest()


def move_excerpt_sha256(row: dict[str, Any]) -> str:
    """Hash of the sentence a move candidate was taken from (line endings normalized)."""
    return hashlib.sha256(str(row.get("excerpt") or "").replace("\r\n", "\n").encode("utf-8")).hexdigest()


def resolve_move_pin(match: dict[str, Any], scenes: list[list[dict[str, Any]]]) -> tuple[str | None, str | None]:
    """(hash, None) when the candidates a scene-numbered move record names share one excerpt; else (None, why)."""
    n = match["scene"]
    hits = [r for r in (scenes[n - 1] if n <= len(scenes) else [])
            if r.get("place") == match["place"] and match.get("kind") in (None, r.get("kind"))
            and match.get("subject") in (None, r.get("subject"))]
    pins = {move_excerpt_sha256(r) for r in hits}
    if len(pins) == 1:
        return pins.pop(), None
    return None, f"現行の候補が {len(hits)} 件"


def _pin_move(path: Path, match: dict[str, Any], work: str | None, move_scenes, data_root) -> tuple[dict[str, Any], str | None]:
    """Add `excerpt_sha256` to a move match that names a scene. Without a hash the match is returned as it is, with why."""
    if match.get("scene") is None or match.get("excerpt_sha256"):
        return match, None
    if move_scenes is None:
        if not work:
            return match, "作品の指定がない"
        try:
            here = str(Path(__file__).resolve().parent)
            if here not in sys.path:
                sys.path.insert(0, here)
            import annotation_suggest
            move_scenes = annotation_suggest.move_rows(work, data_root, path.with_name("characters.yaml"))
        except (OSError, ValueError, KeyError, ImportError) as e:
            return match, f"本文から候補を取り出せない（{type(e).__name__}）"
    pin, why = resolve_move_pin(match, move_scenes)
    return ({**match, "excerpt_sha256": pin} if pin else match), why


def _clean_sha256(val: Any, label: str) -> str:
    if not isinstance(val, str) or not re.fullmatch(r"[0-9a-f]{64}", val):
        raise LedgerValidationError(f"{label} は 64 桁の 16 進数にしてください（{val!r}）")
    return val


def _clean_text(val: Any, label: str, max_len: int, required: bool = False) -> str:
    if val is None:
        s = ""
    elif isinstance(val, str):
        s = val.strip()
    else:
        raise LedgerValidationError(f"{label} は文字列にしてください（{type(val).__name__}）")
    if required and not s:
        raise LedgerValidationError(f"{label} は必須です")
    if len(s) > max_len:
        raise LedgerValidationError(f"{label} が長すぎます（{len(s)} 字。最大 {max_len} 字）")
    if CTRL_RE.search(s):
        raise LedgerValidationError(f"{label} に制御文字は使えません")
    return s


def _validate_regex(pattern: str, label: str) -> str:
    try:
        re.compile(pattern)
    except re.error as e:
        raise LedgerValidationError(f"{label} の正規表現が不正です: {e}") from None
    return pattern


def _normalize_match(kind: str, target_type: str, raw: Any) -> dict[str, Any]:
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise LedgerValidationError("match はオブジェクト（dict）にしてください")
    out: dict[str, Any] = {}
    if kind == "supersede":
        return out
    if kind == "rejection":
        if target_type in ("person", "character", "entry", "foreshadowing"):
            term = _clean_text(raw.get("term") or raw.get("name"), "match.term", TERM_MAX, required=True)
            out["term"] = term
            aliases_raw = raw.get("aliases") or []
            if not isinstance(aliases_raw, list):
                raise LedgerValidationError("match.aliases は文字列配列にしてください")
            aliases = []
            for a in aliases_raw:
                t = _clean_text(a, "match.aliases[]", TERM_MAX)
                if t and t != term and t not in aliases:
                    aliases.append(t)
            if aliases:
                out["aliases"] = aliases
            if raw.get("id"):
                out["id"] = _clean_text(raw["id"], "match.id", TERM_MAX)
        elif target_type == "move":
            place = _clean_text(raw.get("place"), "match.place", TERM_MAX, required=True)
            out["place"] = place
            if raw.get("kind") is not None and raw.get("kind") != "":
                mk = str(raw["kind"]).strip()
                if mk not in ("to", "from"):
                    raise LedgerValidationError(f"match.kind は to か from です（{mk!r}）")
                out["kind"] = mk
            if raw.get("scene") is not None and raw.get("scene") != "":
                sc = raw["scene"]
                if isinstance(sc, bool) or not isinstance(sc, int) or sc < 1:
                    raise LedgerValidationError(f"match.scene は 1 以上の整数にしてください（{sc!r}）")
                out["scene"] = sc
            if raw.get("subject"):
                out["subject"] = _clean_text(raw["subject"], "match.subject", TERM_MAX)
            if raw.get("excerpt_sha256"):
                out["excerpt_sha256"] = _clean_sha256(raw["excerpt_sha256"], "match.excerpt_sha256")
        elif target_type == "diagnostic":
            rule = _clean_text(raw.get("rule"), "match.rule", TERM_MAX, required=True)
            out["rule"] = rule
            if raw.get("scene") is not None and raw.get("scene") != "":
                sc = raw["scene"]
                if isinstance(sc, bool) or not isinstance(sc, int) or sc < 0:
                    raise LedgerValidationError(f"match.scene は 0 以上の整数にしてください（{sc!r}）")
                out["scene"] = sc
            if raw.get("ref"):
                out["ref"] = _clean_text(raw["ref"], "match.ref", TERM_MAX)
            if raw.get("span_text"):
                out["span_text"] = _clean_text(raw["span_text"], "match.span_text", EVIDENCE_MAX)
            if raw.get("input_sha256"):
                out["input_sha256"] = _clean_sha256(raw["input_sha256"], "match.input_sha256")
        elif target_type == "rewrite":
            pat = _clean_text(raw.get("after_pattern") or raw.get("term"), "match.after_pattern", EVIDENCE_MAX, required=True)
            out["after_pattern"] = _validate_regex(pat, "match.after_pattern")
    elif kind == "over_edit":
        has_cond = False
        if raw.get("before_pattern"):
            out["before_pattern"] = _validate_regex(
                _clean_text(raw["before_pattern"], "match.before_pattern", EVIDENCE_MAX),
                "match.before_pattern",
            )
            has_cond = True
        if raw.get("after_pattern"):
            out["after_pattern"] = _validate_regex(
                _clean_text(raw["after_pattern"], "match.after_pattern", EVIDENCE_MAX),
                "match.after_pattern",
            )
            has_cond = True
        if raw.get("forbidden_replacements") is not None:
            fr = raw["forbidden_replacements"]
            if not isinstance(fr, list):
                raise LedgerValidationError("match.forbidden_replacements は文字列配列にしてください")
            cleaned = []
            for item in fr:
                t = _clean_text(item, "match.forbidden_replacements[]", TERM_MAX)
                if t and t not in cleaned:
                    cleaned.append(t)
            if cleaned:
                out["forbidden_replacements"] = cleaned
                has_cond = True
        if raw.get("max_edit_ratio") is not None and raw.get("max_edit_ratio") != "":
            ratio = raw["max_edit_ratio"]
            if isinstance(ratio, bool) or not isinstance(ratio, (int, float)) or not (0.0 < float(ratio) <= 1.0):
                raise LedgerValidationError(f"match.max_edit_ratio は (0, 1] の数値にしてください（{ratio!r}）")
            out["max_edit_ratio"] = round(float(ratio), 4)
            has_cond = True
        if raw.get("rule"):
            out["rule"] = _clean_text(raw["rule"], "match.rule", TERM_MAX)
        if not has_cond:
            raise LedgerValidationError(
                "over_edit の match には before_pattern / after_pattern / forbidden_replacements / max_edit_ratio のいずれかが必要です"
            )
    return out


def load_entries(path: Path) -> list[dict[str, Any]]:
    """Read all entries from an append-only JSONL ledger. Returns [] if the file does not exist."""
    p = Path(path)
    if not p.exists():
        return []
    entries: list[dict[str, Any]] = []
    text = p.read_text(encoding="utf-8")
    # LF only: str.splitlines() also breaks on U+0085, which is legal inside a JSON string.
    for lineno, raw_line in enumerate(text.split("\n"), 1):
        line = raw_line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as e:
            raise LedgerIntegrityError(f"{p}:{lineno}: JSON パースエラー: {e}") from None
        if not isinstance(obj, dict):
            raise LedgerIntegrityError(f"{p}:{lineno}: JSON オブジェクトではありません")
        entries.append(obj)
    return entries


def verify_ledger(path: Path) -> dict[str, Any]:
    """Verify append-only sequence, schema, and SHA-256 hash chain of a ledger file."""
    p = Path(path)
    if not p.exists():
        return {"ok": True, "count": 0, "active_count": 0, "errors": [], "head_sha256": GENESIS_SHA}
    try:
        entries = load_entries(p)
    except LedgerIntegrityError as e:
        return {"ok": False, "count": 0, "active_count": 0, "errors": [str(e)], "head_sha256": None}
    errors: list[str] = []
    prev_sha = GENESIS_SHA
    seen_ids: set[str] = set()
    superseded: set[str] = set()
    for idx, e in enumerate(entries, 1):
        if e.get("schema") != SCHEMA:
            errors.append(f"line {idx}: schema 不一致（{e.get('schema')!r}）")
        if e.get("seq") != idx:
            errors.append(f"line {idx}: seq 不連続（expected {idx}, got {e.get('seq')!r}）")
        if e.get("prev_sha256") != prev_sha:
            errors.append(f"line {idx}: prev_sha256 不一致（改ざんまたは欠落の疑い）")
        expected_sha = _compute_entry_sha(e)
        if e.get("entry_sha256") != expected_sha:
            errors.append(f"line {idx}: entry_sha256 不一致（内容改ざんの疑い）")
        eid = e.get("id")
        if not isinstance(eid, str) or not eid:
            errors.append(f"line {idx}: id 欠落")
        elif eid in seen_ids:
            errors.append(f"line {idx}: id 重複（{eid}）")
        else:
            seen_ids.add(eid)
        if e.get("kind") == "supersede":
            sid = e.get("supersedes_id")
            if not isinstance(sid, str) or sid not in seen_ids:
                errors.append(f"line {idx}: supersedes_id {sid!r} が先行レコードに存在しません")
            else:
                superseded.add(sid)
        prev_sha = e.get("entry_sha256") if isinstance(e.get("entry_sha256"), str) else expected_sha
    active = sum(
        1 for e in entries
        if e.get("kind") in ("rejection", "over_edit") and e.get("id") not in superseded
    )
    return {
        "ok": not errors,
        "count": len(entries),
        "active_count": active,
        "superseded_count": len(superseded),
        "errors": errors,
        "head_sha256": prev_sha,
    }


def append_entry(
    path: Path,
    *,
    kind: str,
    reason: str,
    target_type: str = "rewrite",
    reason_code: str = "other",
    match: dict[str, Any] | None = None,
    work: str | None = None,
    scope: str = "work",
    source: str = "manual",
    evidence: str | None = None,
    supersedes_id: str | None = None,
    recorded_at: str | None = None,
    move_scenes: list[list[dict[str, Any]]] | None = None,
    data_root: Path | str | None = None,
    warnings: list[str] | None = None,
) -> dict[str, Any]:
    """Validate and append one immutable record to `path` (creates file if missing).

    Never rewrites existing lines; strictly opens in append mode (`"a"`).
    A move rejection that names a scene gets `match.excerpt_sha256` from the candidate it names (v10): from `move_scenes`
    (candidates per scene) or, without it, from the work's text under `data_root`. When no single excerpt fits, the
    record is still written, matches by scene number as before, and `warnings` receives the reason.
    """
    if kind not in VALID_KINDS:
        raise LedgerValidationError(f"kind は {'/'.join(VALID_KINDS)} のいずれかです（{kind!r}）")
    if scope not in VALID_SCOPES:
        raise LedgerValidationError(f"scope は {'/'.join(VALID_SCOPES)} のいずれかです（{scope!r}）")
    if source not in VALID_SOURCES:
        raise LedgerValidationError(f"source は {'/'.join(VALID_SOURCES)} のいずれかです（{source!r}）")
    if reason_code not in VALID_REASON_CODES:
        raise LedgerValidationError(f"reason_code が不正です（{reason_code!r}）")
    clean_reason = _clean_text(reason, "reason", REASON_MAX, required=True)
    clean_evidence = _clean_text(evidence, "evidence", EVIDENCE_MAX) if evidence else ""
    clean_work = _clean_text(work, "work", TERM_MAX) if work else None
    if scope == "work" and not clean_work and kind != "supersede":
        raise LedgerValidationError("scope='work' の場合は work（作品ID）を指定してください")
    if kind != "supersede" and target_type not in VALID_TARGET_TYPES:
        raise LedgerValidationError(f"target_type は {'/'.join(VALID_TARGET_TYPES)} のいずれかです（{target_type!r}）")

    p = Path(path)
    existing = load_entries(p)
    if existing:
        ver = verify_ledger(p)
        if not ver["ok"]:
            raise LedgerIntegrityError(f"既存台帳の整合性エラーのため追記を中止しました: {'; '.join(ver['errors'][:3])}")
        prev_sha = ver["head_sha256"]
        seq = len(existing) + 1
        existing_ids = {e["id"] for e in existing}
    else:
        prev_sha = GENESIS_SHA
        seq = 1
        existing_ids = set()

    if kind == "supersede":
        sid = _clean_text(supersedes_id, "supersedes_id", TERM_MAX, required=True)
        if sid not in existing_ids:
            raise LedgerValidationError(f"supersedes_id {sid!r} は台帳に存在しません")
        norm_match: dict[str, Any] = {}
        eff_target = "rewrite"
        eff_code = "superseded" if reason_code == "other" else reason_code
    else:
        sid = None
        norm_match = _normalize_match(kind, target_type, match)
        if kind == "rejection" and target_type == "move":
            norm_match, why = _pin_move(p, norm_match, clean_work, move_scenes, data_root)
            if why and warnings is not None:
                warnings.append(f"抜粋のハッシュを付けられないため、場面番号で照合します: {why}")
        eff_target = target_type
        eff_code = reason_code

    ts = recorded_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    seed_obj = {
        "seq": seq,
        "kind": kind,
        "scope": scope,
        "work": clean_work,
        "target_type": eff_target,
        "reason_code": eff_code,
        "reason": clean_reason,
        "match": norm_match,
        "supersedes_id": sid,
        "prev_sha256": prev_sha,
    }
    short_hash = hashlib.sha256(_canonical_json(seed_obj).encode("utf-8")).hexdigest()[:8]
    entry: dict[str, Any] = {
        "schema": SCHEMA,
        "seq": seq,
        "id": f"neg-{seq:04d}-{short_hash}",
        "recorded_at": ts,
        "kind": kind,
        "scope": scope,
        "work": clean_work,
        "target_type": eff_target,
        "reason_code": eff_code,
        "reason": clean_reason,
        "match": norm_match,
        "source": source,
        "prev_sha256": prev_sha,
    }
    if clean_evidence:
        entry["evidence"] = clean_evidence
    if sid is not None:
        entry["supersedes_id"] = sid
    entry["entry_sha256"] = _compute_entry_sha(entry)

    p.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n"
    with p.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(line)
        fh.flush()
        os.fsync(fh.fileno())
    return entry


@dataclass
class ExclusionRules:
    """Compiled active exclusion conditions for next-time generation and judgment."""

    work: str | None = None
    active_entry_ids: list[str] = field(default_factory=list)
    excluded_person_terms: set[str] = field(default_factory=set)
    person_rules: dict[str, dict[str, Any]] = field(default_factory=dict)
    excluded_moves: list[dict[str, Any]] = field(default_factory=list)
    excluded_diagnostics: list[dict[str, Any]] = field(default_factory=list)
    over_edit_guards: list[dict[str, Any]] = field(default_factory=list)

    def is_empty(self) -> bool:
        return not self.active_entry_ids

    def match_person(self, name: str, aliases: list[str] | tuple[str, ...] = ()) -> dict[str, Any] | None:
        for term in (name, *aliases):
            if term in self.person_rules:
                return self.person_rules[term]
        return None

    def match_move(
        self,
        place: str,
        kind: str | None = None,
        scene: int | None = None,
        subject: str | None = None,
        excerpt_sha256: str | None = None,
    ) -> dict[str, Any] | None:
        for r in self.excluded_moves:
            if r["place"] != place:
                continue
            if r.get("kind") is not None and r["kind"] != kind:
                continue
            pin = r.get("excerpt_sha256")
            # A pinned record matches by content; `scene` is a running number and moves when the scenes are re-split.
            if pin is not None and pin != excerpt_sha256:
                continue
            if pin is None and r.get("scene") is not None and r["scene"] != scene:
                continue
            if r.get("subject") is not None and r["subject"] != subject:
                continue
            return r
        return None

    def match_diagnostic(
        self,
        rule: str,
        scene: int | None = None,
        ref: str | None = None,
        span_text: str | None = None,
        input_sha256: str | None = None,
    ) -> dict[str, Any] | None:
        for r in self.excluded_diagnostics:
            if r["rule"] != rule:
                continue
            if r.get("scene") is not None and r["scene"] != scene:
                continue
            pin = r.get("input_sha256")
            # A pinned record matches by content; `ref` is a running number and moves when other findings change.
            if pin is None and r.get("ref") is not None and r["ref"] != ref:
                continue
            if r.get("span_text") is not None:
                if not span_text or r["span_text"] not in span_text:
                    continue
            if pin is not None and pin != input_sha256:
                continue  # rejected on another claim / excerpt: judge again
            return r
        return None

    def filter_moves(
        self,
        scene_moves: list[list[dict[str, Any]]],
        scene_base: int = 1,
    ) -> tuple[list[list[dict[str, Any]]], list[dict[str, Any]]]:
        """Filter per-scene move candidate lists. Returns (kept_per_scene, excluded_records)."""
        kept_all: list[list[dict[str, Any]]] = []
        excluded: list[dict[str, Any]] = []
        for idx, rows in enumerate(scene_moves):
            scene_num = idx + scene_base
            kept_rows: list[dict[str, Any]] = []
            for row in rows:
                hit = self.match_move(
                    place=str(row.get("place") or ""),
                    kind=row.get("kind"),
                    scene=scene_num,
                    subject=row.get("subject"),
                    excerpt_sha256=move_excerpt_sha256(row),
                )
                if hit is not None:
                    excluded.append({
                        "scene": scene_num,
                        "move": row,
                        "excluded_by": hit["entry_id"],
                        "reason_code": hit["reason_code"],
                        "reason": hit["reason"],
                    })
                else:
                    kept_rows.append(row)
            kept_all.append(kept_rows)
        return kept_all, excluded

    def filter_judgment_items(
        self,
        items: list[dict[str, Any]],
        scene_base: int = 0,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Filter diagnostic/judgment items (e.g. from build_items.build).

        Returns (kept_items, excluded_items_with_reason).
        """
        kept: list[dict[str, Any]] = []
        excluded: list[dict[str, Any]] = []
        for it in items:
            sc = it.get("scene")
            scene_val = (sc + scene_base) if isinstance(sc, int) else None
            ctx_blob = "\n".join(
                str(c.get("text") or "") for c in (it.get("context") or []) if isinstance(c, dict)
            )
            hit = self.match_diagnostic(
                rule=str(it.get("rule") or ""),
                scene=scene_val,
                ref=it.get("ref"),
                span_text=ctx_blob or str(it.get("claim") or ""),
                input_sha256=diagnostic_input_sha256(it),
            )
            if hit is not None:
                excluded.append({
                    "item": it,
                    "excluded_by": hit["entry_id"],
                    "reason_code": hit["reason_code"],
                    "reason": hit["reason"],
                })
            else:
                kept.append(it)
        return kept, excluded

    def check_edit(
        self,
        before_text: str,
        after_text: str,
        rule: str | None = None,
    ) -> dict[str, Any]:
        """Check a proposed rewrite/edit against compiled over-editing failure guards.

        Detects:
          1. Forbidden replacement strings newly introduced in `after_text` (not already present in `before_text`).
          2. Protected `before_pattern` lost in `after_text` (and if `after_pattern` is also given, replaced by it).
          3. Unconditional `after_pattern` newly introduced in `after_text` when `before_pattern` is absent.
          4. Character-level edit ratio (`1 - SequenceMatcher.ratio()`) exceeding `max_edit_ratio`.
        """
        violations: list[dict[str, Any]] = []
        edit_ratio = 0.0 if before_text == after_text else round(
            1.0 - difflib.SequenceMatcher(None, before_text, after_text).ratio(), 4
        )
        for g in self.over_edit_guards:
            if g.get("rule") and rule and g["rule"] != rule:
                continue
            if g.get("rule") and rule is None:
                continue
            # 1. Forbidden replacements newly introduced
            for phrase in g.get("forbidden_replacements") or []:
                if phrase in after_text and phrase not in before_text:
                    violations.append({
                        "entry_id": g["entry_id"],
                        "reason_code": g["reason_code"],
                        "reason": g["reason"],
                        "check": "forbidden_replacement",
                        "detail": f"禁止置換語「{phrase}」が編集後に新規混入しました",
                    })
            # 2. Protected before_pattern / after_pattern pair
            bp = g.get("before_pattern")
            ap = g.get("after_pattern")
            if bp and ap:
                if re.search(bp, before_text) and not re.search(bp, after_text) and re.search(ap, after_text):
                    violations.append({
                        "entry_id": g["entry_id"],
                        "reason_code": g["reason_code"],
                        "reason": g["reason"],
                        "check": "pattern_replacement",
                        "detail": f"保護表現 /{bp}/ が /{ap}/ に過編集されました",
                    })
            elif bp:
                if re.search(bp, before_text) and not re.search(bp, after_text):
                    violations.append({
                        "entry_id": g["entry_id"],
                        "reason_code": g["reason_code"],
                        "reason": g["reason"],
                        "check": "protected_pattern_lost",
                        "detail": f"保護表現 /{bp}/ が編集により消失しました",
                    })
            elif ap:
                if not re.search(ap, before_text) and re.search(ap, after_text):
                    violations.append({
                        "entry_id": g["entry_id"],
                        "reason_code": g["reason_code"],
                        "reason": g["reason"],
                        "check": "forbidden_after_pattern",
                        "detail": f"禁止パターン /{ap}/ が編集後に新規出現しました",
                    })
            # 3. Excessive edit ratio
            max_r = g.get("max_edit_ratio")
            if max_r is not None and edit_ratio > max_r:
                violations.append({
                    "entry_id": g["entry_id"],
                    "reason_code": g["reason_code"],
                    "reason": g["reason"],
                    "check": "max_edit_ratio",
                    "detail": f"編集率 {edit_ratio:.4f} が上限 {max_r:.4f} を超過しました",
                })
        return {
            "ok": not violations,
            "edit_ratio": edit_ratio,
            "violations": violations,
        }

    def to_prompt_constraints(self, max_items: int = 20) -> str:
        """Render a concise, deterministic exclusion block for next-time generation / judgment prompts."""
        lines: list[str] = []
        if self.excluded_person_terms:
            terms = "、".join(sorted(self.excluded_person_terms)[:max_items])
            lines.append(f"- 人物候補から除外（既棄却）: {terms}")
        for m in self.excluded_moves[:max_items]:
            sc = f"場面{m['scene']} " if m.get("scene") is not None else ""
            kd = f"({m['kind']}) " if m.get("kind") else ""
            lines.append(f"- 移動候補から除外: {sc}{kd}「{m['place']}」（理由: {m['reason']}）")
        for d in self.excluded_diagnostics[:max_items]:
            sc = f"場面{d['scene']} " if d.get("scene") is not None else ""
            lines.append(f"- 判定指摘から除外: {sc}rule={d['rule']}（理由: {d['reason']}）")
        for g in self.over_edit_guards[:max_items]:
            conds = []
            if g.get("forbidden_replacements"):
                conds.append("禁止語=" + "・".join(g["forbidden_replacements"]))
            if g.get("before_pattern"):
                conds.append(f"保護=/{g['before_pattern']}/")
            if g.get("after_pattern"):
                conds.append(f"禁止変換=/{g['after_pattern']}/")
            if g.get("max_edit_ratio") is not None:
                conds.append(f"最大編集率={g['max_edit_ratio']}")
            lines.append(f"- 過編集禁止ガード: {', '.join(conds)}（理由: {g['reason']}）")
        if not lines:
            return ""
        header = "[負の知識台帳・除外条件（厳守）]"
        return "\n".join([header, *lines[:max_items]])

    def to_dict(self) -> dict[str, Any]:
        return {
            "work": self.work,
            "active_count": len(self.active_entry_ids),
            "active_entry_ids": list(self.active_entry_ids),
            "excluded_person_terms": sorted(self.excluded_person_terms),
            "excluded_moves": list(self.excluded_moves),
            "excluded_diagnostics": list(self.excluded_diagnostics),
            "over_edit_guards": list(self.over_edit_guards),
        }


def compile_exclusions(
    entries: list[dict[str, Any]],
    work: str | None = None,
    *,
    include_all_works: bool = False,
) -> ExclusionRules:
    """Compile append-only ledger entries into active ExclusionRules for a target work."""
    superseded_ids = {
        e["supersedes_id"]
        for e in entries
        if e.get("kind") == "supersede" and isinstance(e.get("supersedes_id"), str)
    }
    rules = ExclusionRules(work=work)
    for e in entries:
        kind = e.get("kind")
        eid = e.get("id")
        if kind not in ("rejection", "over_edit") or not isinstance(eid, str) or eid in superseded_ids:
            continue
        scope = e.get("scope", "work")
        if not include_all_works and scope == "work":
            if work is None or e.get("work") != work:
                continue
        rules.active_entry_ids.append(eid)
        m = e.get("match") or {}
        tt = e.get("target_type")
        meta = {
            "entry_id": eid,
            "reason_code": e.get("reason_code", "other"),
            "reason": e.get("reason", ""),
            "scope": scope,
            "work": e.get("work"),
        }
        if kind == "rejection":
            if tt in ("person", "character", "entry", "foreshadowing"):
                term = m.get("term")
                if isinstance(term, str) and term:
                    terms = [term, *[a for a in (m.get("aliases") or []) if isinstance(a, str) and a]]
                    for t in terms:
                        rules.excluded_person_terms.add(t)
                        rules.person_rules[t] = {**meta, "term": term, "target_type": tt}
            elif tt == "move":
                if isinstance(m.get("place"), str) and m["place"]:
                    rules.excluded_moves.append({
                        **meta,
                        "place": m["place"],
                        "kind": m.get("kind"),
                        "scene": m.get("scene"),
                        "subject": m.get("subject"),
                        "excerpt_sha256": m.get("excerpt_sha256"),
                    })
            elif tt == "diagnostic":
                if isinstance(m.get("rule"), str) and m["rule"]:
                    rules.excluded_diagnostics.append({
                        **meta,
                        "rule": m["rule"],
                        "scene": m.get("scene"),
                        "ref": m.get("ref"),
                        "span_text": m.get("span_text"),
                        "input_sha256": m.get("input_sha256"),
                    })
            elif tt == "rewrite":
                if isinstance(m.get("after_pattern"), str) and m["after_pattern"]:
                    rules.over_edit_guards.append({
                        **meta,
                        "after_pattern": m["after_pattern"],
                    })
        elif kind == "over_edit":
            rules.over_edit_guards.append({
                **meta,
                "before_pattern": m.get("before_pattern"),
                "after_pattern": m.get("after_pattern"),
                "forbidden_replacements": list(m.get("forbidden_replacements") or []),
                "max_edit_ratio": m.get("max_edit_ratio"),
                "rule": m.get("rule"),
            })
    return rules


def load_exclusions(
    paths: Path | list[Path],
    work: str | None = None,
    *,
    include_all_works: bool = False,
) -> ExclusionRules:
    """Load one or more JSONL ledgers and compile merged ExclusionRules."""
    path_list = [paths] if isinstance(paths, (Path, str)) else list(paths)
    all_entries: list[dict[str, Any]] = []
    for p in path_list:
        all_entries.extend(load_entries(Path(p)))
    return compile_exclusions(all_entries, work=work, include_all_works=include_all_works)


# ---------------------------------------------------------------- CLI

def _cmd_append(a: argparse.Namespace) -> int:
    match_obj = json.loads(a.match_json) if a.match_json else {}
    warnings: list[str] = []
    entry = append_entry(
        Path(a.ledger),
        kind=a.kind,
        reason=a.reason,
        target_type=a.target_type,
        reason_code=a.reason_code,
        match=match_obj,
        work=a.work,
        scope=a.scope,
        source=a.source,
        evidence=a.evidence,
        supersedes_id=a.supersedes_id,
        data_root=a.data_root,
        warnings=warnings,
    )
    print(json.dumps({"ok": True, "entry": entry, **({"warnings": warnings} if warnings else {})}, ensure_ascii=False))
    return 0


def _cmd_verify(a: argparse.Namespace) -> int:
    res = verify_ledger(Path(a.ledger))
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res["ok"] else 1


def _cmd_compile(a: argparse.Namespace) -> int:
    rules = load_exclusions(Path(a.ledger), work=a.work, include_all_works=a.all_works)
    if a.format == "prompt":
        print(rules.to_prompt_constraints(max_items=a.max_items))
    else:
        print(json.dumps(rules.to_dict(), ensure_ascii=False, indent=2))
    return 0


def _cmd_check_edit(a: argparse.Namespace) -> int:
    rules = load_exclusions(Path(a.ledger), work=a.work, include_all_works=a.all_works)
    before = Path(a.before).read_text(encoding="utf-8")
    after = Path(a.after).read_text(encoding="utf-8")
    res = rules.check_edit(before, after, rule=a.rule)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res["ok"] else 1


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser(description="USIR Negative Knowledge Ledger (append-only JSONL)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_app = sub.add_parser("append", help="append a rejection, over_edit, or supersede record")
    p_app.add_argument("ledger")
    p_app.add_argument("--kind", required=True, choices=VALID_KINDS)
    p_app.add_argument("--target-type", default="rewrite", choices=VALID_TARGET_TYPES)
    p_app.add_argument("--reason-code", default="other", choices=VALID_REASON_CODES)
    p_app.add_argument("--reason", required=True)
    p_app.add_argument("--match-json", default="{}")
    p_app.add_argument("--work", default=None)
    p_app.add_argument("--scope", default="work", choices=VALID_SCOPES)
    p_app.add_argument("--source", default="cli", choices=VALID_SOURCES)
    p_app.add_argument("--evidence", default=None)
    p_app.add_argument("--supersedes-id", default=None)
    p_app.add_argument("--data-root", default=None, help="folder of the works' texts, read to pin a move rejection")

    p_ver = sub.add_parser("verify", help="verify append-only hash chain and schema")
    p_ver.add_argument("ledger")

    p_cmp = sub.add_parser("compile", help="compile active exclusion rules")
    p_cmp.add_argument("ledger")
    p_cmp.add_argument("--work", default=None)
    p_cmp.add_argument("--all-works", action="store_true")
    p_cmp.add_argument("--format", default="json", choices=("json", "prompt"))
    p_cmp.add_argument("--max-items", type=int, default=20)

    p_chk = sub.add_parser("check-edit", help="check before/after text against over-edit guards")
    p_chk.add_argument("ledger")
    p_chk.add_argument("--before", required=True)
    p_chk.add_argument("--after", required=True)
    p_chk.add_argument("--work", default=None)
    p_chk.add_argument("--all-works", action="store_true")
    p_chk.add_argument("--rule", default=None)

    a = ap.parse_args(argv)
    try:
        return {
            "append": _cmd_append,
            "verify": _cmd_verify,
            "compile": _cmd_compile,
            "check-edit": _cmd_check_edit,
        }[a.cmd](a)
    except (LedgerValidationError, LedgerIntegrityError) as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

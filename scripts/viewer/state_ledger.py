"""Append-only State Transition Ledger & Writing Log (状態遷移台帳＋執筆ログ) for USIR.

Records entity state transitions (確定・棄却・改稿・削除・伏線状態遷移・場面注釈)
and writing/revision logs (執筆ログ) in an append-only, hash-chained JSONL file
(`state_ledger.jsonl`), preserving explicit causal links (`cause.caused_by`,
`cause.negative_entry_ids`, `supersedes_id`) without ever mutating past rows.

Design invariants:
  - Strict append-only: existing lines are never modified or deleted. Corrections or
    retractions append a `kind: "supersede"` record pointing at `supersedes_id`.
  - Tamper-evident: each line stores monotonic `seq`, `prev_sha256`, and `entry_sha256`.
  - Referential causality: internal `stl-*` IDs in `cause.caused_by` and `supersedes_id`
    must refer to already-recorded entries (no forward/dangling internal links).
  - Compact provenance: manuscript revisions store SHA-256 hashes, character counts, and
    bounded diff summaries rather than raw text dumps.
  - Pure stdlib Python (no external dependencies).

CLI usage:
  python scripts/viewer/state_ledger.py append <ledger.jsonl> --work ID --kind transition|writing_log|supersede ...
  python scripts/viewer/state_ledger.py verify <ledger.jsonl>
  python scripts/viewer/state_ledger.py trace <ledger.jsonl> --id stl-000001 [--direction both|ancestors|descendants]
  python scripts/viewer/state_ledger.py summary <ledger.jsonl> [--work ID] [--target-id ID] [--limit 50]
  python scripts/viewer/state_ledger.py repair <ledger.jsonl> [--work ID] [--apply [--accept-ledger]]   (without --apply nothing is written)

Setting USIR_STATE_LEDGER_ANCHOR_DIR to a directory elsewhere keeps an anchor there (see `anchor_path`).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA = "usir.state_ledger/1"
GENESIS_SHA = "0" * 64
DEFAULT_FILENAME = "state_ledger.jsonl"

VALID_KINDS = ("transition", "writing_log", "supersede")
VALID_ACTIONS = (
    "confirm",
    "reject",
    "revise",
    "create",
    "update",
    "delete",
    "resolve",
    "shelve",
    "reopen",
    "annotate",
    "note",
    "supersede",
)
VALID_TARGET_TYPES = (
    "character",
    "entry",
    "foreshadowing",
    "scene_annotation",
    "scene",
    "manuscript",
    "work",
)
VALID_TRIGGERS = (
    "author_decision",
    "viewer_ops",
    "negative_feedback",
    "dryrun_impact",
    "revision",
    "cli",
    "manual",
    "cascade",
)
VALID_SOURCES = ("viewer_ops", "api", "cli", "manual")

CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u2028\u2029]")
STL_ID_RE = re.compile(r"^stl-[0-9]{6}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

REASON_MAX = 400
DIFF_SUMMARY_MAX = 400
LABEL_MAX = 120
ID_MAX = 120
STATE_MAX = 64
MAX_CAUSED_BY = 20
MAX_NEG_REFS = 20
MAX_SCENES = 200
MAX_CHANGE_KEYS = 30
MAX_VALUE_PREVIEW = 120
DEFAULT_TRACE_DEPTH = 20
LOCK_TIMEOUT_S = 10.0
ANCHOR_DIR_ENV = "USIR_STATE_LEDGER_ANCHOR_DIR"
MAX_LISTED_LINES = 20


class StateLedgerValidationError(ValueError):
    """Raised when an input entry fails schema or causal validation before append."""


class StateLedgerIntegrityError(ValueError):
    """Raised when an existing JSONL ledger has broken JSON, sequence, hash, or refs."""


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def default_ledger_path(characters_ledger_path: Path) -> Path:
    """Sibling `state_ledger.jsonl` next to a work's `characters.yaml`."""
    return Path(characters_ledger_path).resolve().parent / DEFAULT_FILENAME


def head_path(path: Path) -> Path:
    """File outside the ledger holding its last known count and hash (a hash chain alone cannot show a removed tail)."""
    path = Path(path)
    return path.with_name(f"{path.stem}.head.json")


def _read_head(path: Path) -> tuple[dict[str, Any] | None, str]:
    """Return (head, error). A missing head is not an error: ledgers written before v3 have none."""
    hp = head_path(path)
    try:
        head = json.loads(hp.read_text(encoding="utf-8"))
        if type(head["count"]) is int and head["count"] > 0 and SHA256_RE.match(head["last_sha256"]):
            return head, ""
    except FileNotFoundError:
        return None, ""
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None, f"控え {hp.name} を読めません（台帳が正しいと確認できたら、控えを削除してください）"


def _write_head(path: Path, count: int, last_sha: str) -> None:
    """Replace the head atomically. The record is already on disk, so a failure here must not look like a failed append:
    a head that lags behind the ledger is valid and the next append renews it."""
    hp = head_path(path)
    tmp = hp.with_name(hp.name + ".tmp")
    for _ in range(20):
        try:
            tmp.write_text(_canonical_json({"count": count, "last_sha256": last_sha}) + "\n", encoding="utf-8", newline="\n")
            os.replace(tmp, hp)
            return
        except OSError:  # Windows: a reader has the file open
            time.sleep(0.01)


def anchor_path(path: Path) -> Path | None:
    """Append-only history of (count, hash) kept away from the ledger, or None when it is not set up.

    It shows a ledger and head file that were rewritten together. The name depends on the ledger's full path.
    """
    base = os.environ.get(ANCHOR_DIR_ENV, "").strip()
    if not base:
        return None
    path = Path(path).resolve()
    key = hashlib.sha256(os.path.normcase(str(path)).encode("utf-8")).hexdigest()[:16]
    return Path(base) / f"{path.parent.name}.{path.stem}.{key}.anchor.jsonl"


def _read_anchor(path: Path) -> tuple[bytes, str]:
    """Return (bytes, error). A missing anchor is not an error: it starts with the next record."""
    ap = anchor_path(path)
    if ap is None:
        return b"", ""
    try:
        return ap.read_bytes(), ""
    except (FileNotFoundError, NotADirectoryError):
        return b"", ""
    except OSError as e:
        return b"", f"別の場所の控え {ap} を読めません（{e}）"


def _anchor_points(raw: bytes) -> list[dict[str, Any]] | None:
    """The points in anchor lines, or None when a line is damaged."""
    points = []
    try:
        for line in _jsonl_lines(_decode(raw)):
            x = json.loads(line)
            if type(x["count"]) is not int or x["count"] < 0 or not SHA256_RE.match(x["last_sha256"]):
                return None
            points.append(x)
    except (ValueError, KeyError, TypeError):
        return None
    return points


def _valid_points(points: list[dict[str, Any]]) -> dict[int, str]:
    """count -> hash. A confirmed repair starts over: points before its `reset` no longer apply."""
    start = max((i for i, x in enumerate(points) if x.get("reset") is True), default=0)
    return {x["count"]: x["last_sha256"] for x in points[start:]}


def _add_anchor(path: Path, count: int, last_sha: str, *, reset: bool = False) -> bytes | None:
    """Append one point and return the bytes written, or None on failure. The record is already in the ledger, so an
    anchor that cannot be written only lags behind; the next record brings it up to date."""
    ap = anchor_path(path)
    if ap is None:
        return b""
    point = {"at": _now(), "count": count, "last_sha256": last_sha, **({"reset": True} if reset else {})}
    data = (_canonical_json(point) + "\n").encode("utf-8")
    try:
        ap.parent.mkdir(parents=True, exist_ok=True)
        with open(ap, "a+b", buffering=0) as fh:
            size = fh.seek(0, os.SEEK_END)
            if size:
                fh.seek(size - 1)
                if fh.read(1) != b"\n":
                    data = b"\n" + data
            try:
                if fh.write(data) != len(data):
                    raise OSError("short write")
                os.fsync(fh.fileno())
            except OSError:
                fh.truncate(size)
                raise
        return data
    except OSError:
        return None


@contextmanager
def _ledger_lock(path: Path):
    """Exclusive lock between processes, so that no record is appended between the verification and the write."""
    with open(path.with_name(path.name + ".lock"), "a+b") as fh:
        deadline = time.monotonic() + LOCK_TIMEOUT_S
        while True:
            try:
                fh.seek(0)
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise StateLedgerIntegrityError("他のプロセスが台帳に書き込み中のため追記できませんでした") from None
                time.sleep(0.01)
        try:
            yield
        finally:
            if os.name == "nt":
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(fh, fcntl.LOCK_UN)


def _canonical_json(obj: dict[str, Any]) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _compute_entry_sha(entry: dict[str, Any]) -> str:
    payload = {k: v for k, v in entry.items() if k != "entry_sha256"}
    return hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest()


def _clean_text(val: Any, label: str, max_len: int, required: bool = False) -> str:
    if val is None:
        s = ""
    elif isinstance(val, str):
        s = val.strip()
    else:
        raise StateLedgerValidationError(f"{label} は文字列にしてください（{type(val).__name__}）")
    if required and not s:
        raise StateLedgerValidationError(f"{label} は必須です")
    if len(s) > max_len:
        raise StateLedgerValidationError(f"{label} が長すぎます（{len(s)} 字。最大 {max_len} 字）")
    if CTRL_RE.search(s):
        raise StateLedgerValidationError(f"{label} に制御文字は使えません")
    return s


def _clean_id_list(val: Any, label: str, max_items: int) -> list[str]:
    if val is None:
        return []
    if not isinstance(val, list):
        raise StateLedgerValidationError(f"{label} はリストにしてください")
    out: list[str] = []
    seen: set[str] = set()
    for item in val:
        s = _clean_text(item, label, ID_MAX, required=True)
        if s not in seen:
            seen.add(s)
            out.append(s)
    if len(out) > max_items:
        raise StateLedgerValidationError(f"{label} は最大 {max_items} 件までです")
    return out


def _clean_sha256(val: Any, label: str) -> str | None:
    if val is None or val == "":
        return None
    if not isinstance(val, str) or not SHA256_RE.match(val.strip().lower()):
        raise StateLedgerValidationError(f"{label} は 64 桁の SHA-256 hex にしてください")
    return val.strip().lower()


def _clean_int(val: Any, label: str, *, allow_negative: bool = False) -> int | None:
    if val is None:
        return None
    if not isinstance(val, int) or isinstance(val, bool):
        raise StateLedgerValidationError(f"{label} は整数にしてください")
    if not allow_negative and val < 0:
        raise StateLedgerValidationError(f"{label} は 0 以上にしてください")
    return val


def _clean_writing(writing: dict[str, Any] | None) -> dict[str, Any]:
    if not writing:
        return {}
    if not isinstance(writing, dict):
        raise StateLedgerValidationError("writing はオブジェクトにしてください")
    out: dict[str, Any] = {}
    if "scenes" in writing and writing["scenes"] is not None:
        raw_scenes = writing["scenes"]
        if not isinstance(raw_scenes, list):
            raise StateLedgerValidationError("writing.scenes は整数リストにしてください")
        scenes: list[int] = []
        seen: set[int] = set()
        for s in raw_scenes:
            if not isinstance(s, int) or isinstance(s, bool) or s < 1:
                raise StateLedgerValidationError("writing.scenes は 1 以上の整数にしてください")
            if s not in seen:
                seen.add(s)
                scenes.append(s)
        if len(scenes) > MAX_SCENES:
            raise StateLedgerValidationError(f"writing.scenes は最大 {MAX_SCENES} 件までです")
        if scenes:
            out["scenes"] = sorted(scenes)
    before_sha = _clean_sha256(writing.get("before_sha256"), "writing.before_sha256")
    after_sha = _clean_sha256(writing.get("after_sha256"), "writing.after_sha256")
    if before_sha:
        out["before_sha256"] = before_sha
    if after_sha:
        out["after_sha256"] = after_sha
    before_chars = _clean_int(writing.get("before_chars"), "writing.before_chars")
    after_chars = _clean_int(writing.get("after_chars"), "writing.after_chars")
    if before_chars is not None:
        out["before_chars"] = before_chars
    if after_chars is not None:
        out["after_chars"] = after_chars
    if "char_delta" in writing and writing["char_delta"] is not None:
        out["char_delta"] = _clean_int(writing["char_delta"], "writing.char_delta", allow_negative=True)
    elif before_chars is not None and after_chars is not None:
        out["char_delta"] = after_chars - before_chars
    diff_summary = _clean_text(writing.get("diff_summary"), "writing.diff_summary", DIFF_SUMMARY_MAX)
    if diff_summary:
        out["diff_summary"] = diff_summary
    return out


def _preview_val(val: Any) -> Any:
    if val is None or isinstance(val, (bool, int, float)):
        return val
    if isinstance(val, str):
        s = CTRL_RE.sub(" ", val.strip())
        return s if len(s) <= MAX_VALUE_PREVIEW else s[: MAX_VALUE_PREVIEW - 1] + "…"
    if isinstance(val, (list, dict)):
        return _clip(json.dumps(val, ensure_ascii=False, separators=(",", ":"), default=str), MAX_VALUE_PREVIEW)
    return str(val)[:MAX_VALUE_PREVIEW]


def _preview_pair(before: Any, after: Any) -> dict[str, Any]:
    """Preview both sides; when shortening makes different values look the same, mark each with a short hash."""
    out = {"before": _preview_val(before), "after": _preview_val(after)}
    if before != after and out["before"] == out["after"]:
        for k, v in (("before", before), ("after", after)):
            raw = json.dumps(v, ensure_ascii=False, sort_keys=True, default=str)
            digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:8]
            out[k] = f"{_clip(out[k], MAX_VALUE_PREVIEW - 10)} #{digest}"
    return out


def _clean_changes(changes: dict[str, Any] | None) -> dict[str, Any]:
    if not changes:
        return {}
    if not isinstance(changes, dict):
        raise StateLedgerValidationError("changes はオブジェクトにしてください")
    if len(changes) > MAX_CHANGE_KEYS:
        raise StateLedgerValidationError(f"changes のキー数は最大 {MAX_CHANGE_KEYS} までです")
    out: dict[str, Any] = {}
    for k, v in changes.items():
        ck = _clean_text(k, "changes key", 64, required=True)
        if isinstance(v, dict) and set(v.keys()) == {"before", "after"}:
            out[ck] = _preview_pair(v["before"], v["after"])
        elif isinstance(v, dict) and set(v.keys()) <= {"before", "after"}:
            out[ck] = {sk: _preview_val(sv) for sk, sv in v.items()}
        else:
            out[ck] = _preview_val(v)
    return out


def _clip(val: Any, max_len: int) -> str:
    """Fit free text from the viewer into a record field, so that a long name or reason never drops the record."""
    s = CTRL_RE.sub(" ", str(val)).strip()
    return s if len(s) <= max_len else s[: max_len - 1] + "…"


# ------------------------------------------------------------------ verification & loading

def _jsonl_lines(text: str) -> list[str]:
    """Split on LF only: str.splitlines() also breaks on U+0085 etc., which are legal inside a JSON string."""
    lines = text.split("\n")
    return lines[:-1] if lines[-1] == "" else lines


@dataclass
class _Chain:
    """What the lines read so far add up to."""
    count: int = 0
    last_sha: str = GENESIS_SHA
    ids: set[str] = field(default_factory=set)
    superseded: set[str] = field(default_factory=set)
    # Bytes covered and their running SHA-256; set only for a chain kept in `_VERIFIED`.
    size: int = 0
    digest: Any = None
    # The same for the anchor lines already compared with the ledger.
    anchor_size: int = 0
    anchor_digest: Any = None


# Ledgers this process has verified in full. A later append hashes the same bytes again (fast) and checks only new lines.
_VERIFIED: dict[Path, _Chain] = {}
_VERIFIED_MAX = 8


def _check_line(raw: str, line_no: int, st: _Chain) -> tuple[dict[str, Any] | None, list[str]]:
    """Check one line against the chain before it and advance the chain. Returns (record, errors)."""
    if not raw.strip():
        return None, [f"line {line_no}: empty line is not allowed in append-only JSONL"]
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError as e:
        return None, [f"line {line_no}: invalid JSON ({e})"]
    if not isinstance(obj, dict):
        return None, [f"line {line_no}: JSON line must be an object"]

    errors: list[str] = []
    expected_seq = st.count + 1
    if obj.get("schema") != SCHEMA:
        errors.append(f"line {line_no}: unexpected schema {obj.get('schema')!r}")
    seq = obj.get("seq")
    if not isinstance(seq, int) or isinstance(seq, bool) or seq != expected_seq:
        errors.append(f"line {line_no}: expected seq={expected_seq}, got {seq!r}")
    eid = obj.get("id")
    expected_id = f"stl-{expected_seq:06d}"
    if eid != expected_id:
        errors.append(f"line {line_no}: expected id={expected_id!r}, got {eid!r}")
    if obj.get("prev_sha256") != st.last_sha:
        errors.append(f"line {line_no}: prev_sha256 mismatch")
    actual_sha = _compute_entry_sha(obj)
    if obj.get("entry_sha256") != actual_sha:
        errors.append(f"line {line_no}: entry_sha256 mismatch (tampered or corrupted)")

    kind = obj.get("kind")
    if kind not in VALID_KINDS:
        errors.append(f"line {line_no}: invalid kind {kind!r}")

    cause = obj.get("cause")
    if not isinstance(cause, dict):
        errors.append(f"line {line_no}: cause must be an object")
    else:
        for ref in cause.get("caused_by") or []:
            if isinstance(ref, str) and STL_ID_RE.match(ref) and ref not in st.ids:
                errors.append(f"line {line_no}: cause.caused_by references unknown/future id {ref!r}")

    if kind == "supersede":
        sup = obj.get("supersedes_id")
        if not isinstance(sup, str) or sup not in st.ids:
            errors.append(f"line {line_no}: supersedes_id {sup!r} not found in prior entries")
        else:
            st.superseded.add(sup)

    if isinstance(eid, str):
        st.ids.add(eid)
    st.last_sha = obj.get("entry_sha256") if isinstance(obj.get("entry_sha256"), str) else actual_sha
    st.count += 1
    return obj, errors


def _decode(raw: bytes) -> str:
    return raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")  # same newline handling as Path.read_text()


def _scan(path: Path) -> tuple[dict[str, Any], _Chain, list[dict[str, Any]]]:
    """Read the ledger once and check every line. Returns (status of `verify_ledger`, chain, records)."""
    # The head is read first: a concurrent append can then only make the ledger longer than the head, which is valid.
    head, head_error = _read_head(path)
    anchor_raw, anchor_error = _read_anchor(path)
    restore_hint = f"意図した復元なら控え {head_path(path).name} を削除してください"
    errors: list[str] = [head_error] if head_error else []
    st = _Chain()
    entries: list[dict[str, Any]] = []
    head_sha: str | None = None
    raw = b""
    try:
        raw = path.read_bytes()
        exists = True
    except FileNotFoundError:
        exists = False
    try:
        text = _decode(raw)
    except UnicodeDecodeError as e:
        text = ""
        errors.append(f"台帳が UTF-8 ではありません（{e}）")
    for line_no, line in enumerate(_jsonl_lines(text), 1):
        obj, found = _check_line(line, line_no, st)
        errors += found
        if obj is not None:
            entries.append(obj)
            if head is not None and st.count == head["count"]:
                head_sha = st.last_sha

    if head is not None and not exists:
        errors.append(f"台帳ファイルがありません（控えでは {head['count']} 件。{restore_hint}）")
    elif head is not None and st.count < head["count"]:
        errors.append(f"末尾の記録が失われています（台帳 {st.count} 件、控え {head['count']} 件。{restore_hint}）")
    elif head is not None and head_sha != head["last_sha256"]:
        errors.append(f"{head['count']} 件目のハッシュが控えと一致しません（{restore_hint}）")

    points = _anchor_points(anchor_raw)
    if points is None:
        anchor_error = f"別の場所の控え {anchor_path(path)} が壊れています"
    anchored = _valid_points(points or [])
    anchor_count = max(anchored, default=0)
    accept_hint = "意図した変更なら repair --apply --accept-ledger で現在の台帳を正としてください"
    if anchor_error:
        errors.append(anchor_error)
    elif anchor_count > st.count:
        errors.append(f"別の場所の控えにある記録が台帳にありません（台帳 {st.count} 件、控え {anchor_count} 件。{accept_hint}）")
    differs = [n for n, sha in anchored.items() if n <= st.count and sha != _sha_at(entries, n)]
    if differs:
        errors.append(f"{min(differs)} 件目のハッシュが別の場所の控えと一致しません（{accept_hint}）")

    st.size, st.digest = len(raw), hashlib.sha256(raw)
    st.anchor_size, st.anchor_digest = len(anchor_raw), hashlib.sha256(anchor_raw)
    return {
        "ok": len(errors) == 0,
        "exists": exists,
        "count": st.count,
        "active_count": st.count - len(st.superseded),
        "superseded_count": len(st.superseded),
        "last_seq": st.count,
        "last_sha256": st.last_sha,
        "tail_checked": head is not None,
        **({"anchor_checked": bool(anchored) and not anchor_error, "anchor_count": anchor_count}
           if anchor_path(path) is not None else {}),
        "errors": errors,
    }, st, entries


def _sha_at(entries: list[dict[str, Any]], count: int) -> str | None:
    return entries[count - 1].get("entry_sha256") if count else GENESIS_SHA


def verify_ledger(path: Path) -> dict[str, Any]:
    """Verify append-only JSONL integrity: JSON syntax, seq, hash chain, internal causal refs, and the tail (head file)."""
    return _scan(Path(path))[0]


def _resume(path: Path) -> _Chain | None:
    """Chain of a ledger whose already verified bytes are unchanged, after checking the lines added since. None when
    anything differs: the caller then checks the whole ledger, which also yields the error messages."""
    st = _VERIFIED.pop(path.resolve(), None)
    if st is None:
        return None
    head, head_error = _read_head(path)
    anchor_raw, anchor_error = _read_anchor(path)
    anchor_digest = hashlib.sha256(anchor_raw[:st.anchor_size])
    if anchor_error or len(anchor_raw) < st.anchor_size or anchor_digest.digest() != st.anchor_digest.digest():
        return None
    points = _anchor_points(anchor_raw[st.anchor_size:])
    if points is None or any(x.get("reset") for x in points):
        return None
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    digest = hashlib.sha256(raw[:st.size])
    if head_error or len(raw) < st.size or digest.digest() != st.digest.digest():
        return None
    checked_head = head is None
    shas = {st.count: st.last_sha}
    try:
        added = _jsonl_lines(_decode(raw[st.size:]))
    except UnicodeDecodeError:
        return None
    if head is not None and st.count == head["count"]:
        checked_head = st.last_sha == head["last_sha256"]
    for line in added:
        if _check_line(line, st.count + 1, st)[1]:
            return None
        shas[st.count] = st.last_sha
        if head is not None and st.count == head["count"]:
            checked_head = st.last_sha == head["last_sha256"]
    if not checked_head:  # the head lags behind, is ahead, or differs
        return None
    if any(shas.get(x["count"]) != x["last_sha256"] for x in points):
        return None
    digest.update(raw[st.size:])
    st.size, st.digest = len(raw), digest
    anchor_digest.update(anchor_raw[st.anchor_size:])
    st.anchor_size, st.anchor_digest = len(anchor_raw), anchor_digest
    return st


def _verified_chain(path: Path) -> _Chain:
    """The chain to append to; raises when the ledger is broken. Call with the lock held."""
    st = _resume(path)
    if st is None:
        status, st, _ = _scan(path)
        if not status["ok"]:
            raise StateLedgerIntegrityError("既存台帳の整合性エラーのため追記できません: " + "; ".join(status["errors"][:3]))
    return st


def load_entries(path: Path, *, verify: bool = True) -> list[dict[str, Any]]:
    """Load all entries from an append-only state_ledger.jsonl."""
    path = Path(path)
    if verify:
        status, _, entries = _scan(path)
        if not status["ok"]:
            raise StateLedgerIntegrityError("; ".join(status["errors"][:5]))
        return entries
    if not path.exists():
        return []
    return [json.loads(raw) for raw in _jsonl_lines(path.read_text(encoding="utf-8")) if raw.strip()]


# ------------------------------------------------------------------ append

def append_entry(path: Path, **fields: Any) -> dict[str, Any]:
    """Validate and strictly append one causal record to `state_ledger.jsonl` (fields: see `_build_entry`)."""
    return _append_batch(path, [fields])[0]


def _append_batch(path: Path, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Append all records or none, with one verification and one write.

    An int in a record's `caused_by` is the position of an earlier record of the same batch.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with _ledger_lock(path):
        return _append_locked(path, records)


def _append_locked(path: Path, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    st = _verified_chain(path)
    entries: list[dict[str, Any]] = []
    for fields in records:
        caused = fields.get("caused_by")
        if isinstance(caused, list) and entries:
            fields = {**fields, "caused_by": [entries[c]["id"] if type(c) is int else c for c in caused]}
        entry = _build_entry(st, **fields)
        entries.append(entry)
        st.ids.add(entry["id"])
        st.count, st.last_sha = entry["seq"], entry["entry_sha256"]
        if entry["kind"] == "supersede":
            st.superseded.add(entry["supersedes_id"])

    data = "".join(_canonical_json(e) + "\n" for e in entries).encode("utf-8")
    with open(path, "a+b", buffering=0) as fh:
        if st.size:
            fh.seek(st.size - 1)
            if fh.read(1) not in (b"\n", b"\r"):  # the last record is whole but its line end is missing
                data = b"\n" + data
        try:
            if fh.write(data) != len(data):
                raise OSError("書き込みが途中で終わりました")
            os.fsync(fh.fileno())
        except OSError as e:  # e.g. disk full: leave no half-written line behind
            fh.truncate(st.size)
            raise StateLedgerIntegrityError(f"台帳に書き込めませんでした（{e}）") from e
    _write_head(path, st.count, st.last_sha)
    anchored = _add_anchor(path, st.count, st.last_sha) or b""
    st.anchor_size += len(anchored)
    st.anchor_digest.update(anchored)
    st.size += len(data)
    st.digest.update(data)
    while len(_VERIFIED) >= _VERIFIED_MAX:
        _VERIFIED.pop(next(iter(_VERIFIED)))
    _VERIFIED[path.resolve()] = st
    return entries


def _build_entry(
    st: _Chain,
    *,
    work: str,
    kind: str,
    action: str,
    target_type: str,
    target_id: str,
    target_label: str = "",
    from_state: str | None = None,
    to_state: str | None = None,
    reason: str = "",
    trigger: str = "author_decision",
    caused_by: list[str] | None = None,
    negative_entry_ids: list[str] | None = None,
    writing: dict[str, Any] | None = None,
    changes: dict[str, Any] | None = None,
    source: str = "manual",
    supersedes_id: str | None = None,
    ts: str | None = None,
) -> dict[str, Any]:
    w = _clean_text(work, "work", ID_MAX, required=True)
    if kind not in VALID_KINDS:
        raise StateLedgerValidationError(f"kind は {VALID_KINDS} のいずれかにしてください（{kind!r}）")
    if action not in VALID_ACTIONS:
        raise StateLedgerValidationError(f"action は {VALID_ACTIONS} のいずれかにしてください（{action!r}）")
    if target_type not in VALID_TARGET_TYPES:
        raise StateLedgerValidationError(f"target_type は {VALID_TARGET_TYPES} のいずれかにしてください（{target_type!r}）")
    tid = _clean_text(target_id, "target_id", ID_MAX, required=True)
    tlabel = _clean_text(target_label, "target_label", LABEL_MAX)
    fstate = _clean_text(from_state, "from_state", STATE_MAX) if from_state is not None else ""
    tstate = _clean_text(to_state, "to_state", STATE_MAX) if to_state is not None else ""
    if trigger not in VALID_TRIGGERS:
        raise StateLedgerValidationError(f"trigger は {VALID_TRIGGERS} のいずれかにしてください（{trigger!r}）")
    if source not in VALID_SOURCES:
        raise StateLedgerValidationError(f"source は {VALID_SOURCES} のいずれかにしてください（{source!r}）")

    reason_required = kind in ("writing_log", "supersede")
    clean_reason = _clean_text(reason, "reason", REASON_MAX, required=reason_required)
    clean_caused = _clean_id_list(caused_by, "caused_by", MAX_CAUSED_BY)
    clean_neg_refs = _clean_id_list(negative_entry_ids, "negative_entry_ids", MAX_NEG_REFS)
    clean_writing = _clean_writing(writing)
    clean_changes = _clean_changes(changes)

    if kind == "transition" and not fstate and not tstate:
        raise StateLedgerValidationError("transition には from_state または to_state が必要です")

    for ref in clean_caused:
        if STL_ID_RE.match(ref) and ref not in st.ids:
            raise StateLedgerValidationError(f"caused_by に存在しない台帳 ID が指定されました: {ref}")

    sup_id: str | None = None
    if kind == "supersede":
        sup_id = _clean_text(supersedes_id, "supersedes_id", ID_MAX, required=True)
        if sup_id not in st.ids:
            raise StateLedgerValidationError(f"supersedes_id が既存台帳に存在しません: {sup_id}")
        if sup_id not in clean_caused:
            clean_caused = [sup_id, *clean_caused]
    elif supersedes_id:
        raise StateLedgerValidationError("supersedes_id は kind='supersede' のときだけ指定できます")

    seq = st.count + 1
    eid = f"stl-{seq:06d}"
    timestamp = _clean_text(ts, "ts", 64) if ts else _now()

    cause_obj: dict[str, Any] = {
        "caused_by": clean_caused,
        "reason": clean_reason,
        "trigger": trigger,
    }
    if clean_neg_refs:
        cause_obj["negative_entry_ids"] = clean_neg_refs

    entry: dict[str, Any] = {
        "schema": SCHEMA,
        "seq": seq,
        "id": eid,
        "ts": timestamp,
        "work": w,
        "kind": kind,
        "action": action,
        "target_type": target_type,
        "target_id": tid,
        "target_label": tlabel,
        "from_state": fstate or None,
        "to_state": tstate or None,
        "cause": cause_obj,
        "source": source,
        "prev_sha256": st.last_sha,
    }
    if clean_writing:
        entry["writing"] = clean_writing
    if clean_changes:
        entry["changes"] = clean_changes
    if sup_id is not None:
        entry["supersedes_id"] = sup_id

    entry["entry_sha256"] = _compute_entry_sha(entry)

    return entry


# ------------------------------------------------------------------ repair

def repair_ledger(path: Path, *, work: str | None = None, apply: bool = False, accept_ledger: bool = False) -> dict[str, Any]:
    """Report how a broken ledger can be brought back to its longest valid beginning; do it only with `apply`.

    When records are missing or the head file or the anchor contradicts what would be kept, the ledger may have been
    tampered with: `accept_ledger` is then needed too.

    The broken ledger and its head file are kept under another name, and the repair itself is recorded.
    """
    path = Path(path)
    if not apply:
        return _repair_plan(path)[0]
    path.parent.mkdir(parents=True, exist_ok=True)
    with _ledger_lock(path):
        plan, good, last_work, last_sha = _repair_plan(path)
        if plan["ok"]:
            return plan
        if plan["needs_accept_ledger"] and not accept_ledger:
            raise StateLedgerValidationError(
                "台帳が控えと合わないため、改ざんの可能性があります。内容を確認し、残る記録を正とする場合は "
                "--accept-ledger を付けてください: " + "; ".join(plan["errors"][:3]))
        w = work or last_work
        if not w:
            raise StateLedgerValidationError("残せる記録がないため作品が分かりません。--work を指定してください")
        w = _clean_text(w, "work", ID_MAX, required=True)  # before anything is written
        hp, ap = head_path(path), anchor_path(path)
        damaged_anchor = ap is not None and _anchor_points(_read_anchor(path)[0]) is None
        stamp, n = re.sub(r"[-:]", "", _now()), 1
        while True:
            name = f"{path.stem}.broken-{stamp}" + (f"-{n}" if n > 1 else "")
            files = [(path, path.suffix), (hp, ".head.json"), *([(ap, ".anchor.jsonl")] if damaged_anchor else [])]
            backups = {src: path.with_name(name + ext) for src, ext in files if src.exists()}
            if not any(b.exists() for b in backups.values()):
                break
            n += 1
        for src, dst in backups.items():
            shutil.copy2(src, dst)
            if dst.read_bytes() != src.read_bytes():
                raise StateLedgerIntegrityError(f"退避したファイルが元と一致しません: {dst.name}")
        # The anchor first: if it cannot be written, the ledger is left as it was.
        if damaged_anchor:
            ap.unlink()
        if _add_anchor(path, plan["keep_records"], last_sha, reset=True) is None:
            raise StateLedgerIntegrityError(f"別の場所の控え {ap} に書けないため、修復を中止しました")
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_bytes(good)
        os.replace(tmp, path)  # until the head is removed the ledger still counts as broken, so a crash here is not hidden
        hp.unlink(missing_ok=True)
        lost = f"{plan['dropped_lines']} 行を除外"
        if plan["missing_records"]:
            lost += f"、控えにあり台帳にない記録 {plan['missing_records']} 件"
        note = _append_locked(path, [dict(
            work=w, kind="writing_log", action="note", target_type="work", target_id=w, trigger="manual", source="cli",
            reason=_clip(f"台帳の修復: 先頭 {plan['keep_records']} 件を保持、{lost}。退避先 "
                         + "、".join(b.name for b in backups.values()), REASON_MAX))])[0]
    return {**plan, "applied": True, "backups": [str(b) for b in backups.values()], "note_id": note["id"]}


def _is_whole(line: bytes) -> bool:
    """Whether a line taken by itself is an unchanged record (its place in the chain is not checked)."""
    try:
        obj = json.loads(line)
        return isinstance(obj, dict) and obj.get("schema") == SCHEMA and obj.get("entry_sha256") == _compute_entry_sha(obj)
    except ValueError:
        return False


def _repair_plan(path: Path) -> tuple[dict[str, Any], bytes, str, str]:
    """(report, bytes of the longest valid beginning, work and hash of its last record)."""
    status = _scan(path)[0]
    raw = path.read_bytes() if status["exists"] else b""
    lines = raw.splitlines(keepends=True) if raw else []
    st, size, work, kept = _Chain(), 0, "", 0
    shas = [GENESIS_SHA]
    for line in lines:
        try:
            obj, errors = _check_line(_decode(line).rstrip("\n"), kept + 1, st)
        except UnicodeDecodeError:
            break
        if errors or obj is None:
            break
        size += len(line)
        kept += 1
        shas.append(st.last_sha)
        work = str(obj.get("work") or "")
    head, unreadable = _read_head(path)
    anchor_raw, anchor_error = _read_anchor(path)
    points = _anchor_points(anchor_raw)
    known = _valid_points(points or [])
    missing = max(0, max([head["count"] if head else 0, *known]) - len(lines))
    checks = [*known.items(), *([(head["count"], head["last_sha256"])] if head else [])]
    contradicted = bool(unreadable or anchor_error) or points is None or any(n <= kept and shas[n] != sha for n, sha in checks)
    intact = [i for i, line in enumerate(lines[kept:], kept + 1) if _is_whole(line)]
    return {
        "ok": status["ok"],
        "applied": False,
        "errors": status["errors"][:5],
        "keep_records": kept,
        "dropped_lines": len(lines) - kept,
        "missing_records": missing,
        "needs_accept_ledger": not status["ok"] and (kept == len(lines) or missing > 0 or contradicted),
        "intact_dropped": len(intact),
        "intact_dropped_lines": intact[:MAX_LISTED_LINES],
    }, raw[:size], work, shas[-1]


# ------------------------------------------------------------------ causality & queries

def active_entries(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return entries excluding those superseded (and excluding supersede tombstones themselves)."""
    superseded = {e["supersedes_id"] for e in entries if e.get("kind") == "supersede" and e.get("supersedes_id")}
    return [e for e in entries if e.get("kind") != "supersede" and e.get("id") not in superseded]


def trace_causality(
    entries: list[dict[str, Any]],
    entry_id: str,
    *,
    direction: str = "both",
    max_depth: int = DEFAULT_TRACE_DEPTH,
) -> dict[str, Any]:
    """Trace causal ancestors and/or descendants of `entry_id` across the append-only DAG.

    `truncated` is True when records beyond `max_depth` were left out.
    """
    if direction not in ("both", "ancestors", "descendants"):
        raise StateLedgerValidationError(f"direction は both/ancestors/descendants のいずれかです（{direction!r}）")
    by_id = {e["id"]: e for e in entries if isinstance(e.get("id"), str)}
    if entry_id not in by_id:
        raise StateLedgerValidationError(f"台帳 ID が見つかりません: {entry_id}")

    parents_of: dict[str, list[str]] = {}
    children_of: dict[str, list[str]] = {}
    external_refs: dict[str, list[str]] = {}

    for e in entries:
        eid = e["id"]
        refs = list((e.get("cause") or {}).get("caused_by") or [])
        sup = e.get("supersedes_id")
        if sup and sup not in refs:
            refs.append(sup)
        internal = [r for r in refs if r in by_id]
        external = [r for r in refs if r not in by_id]
        neg_refs = list((e.get("cause") or {}).get("negative_entry_ids") or [])
        for nr in neg_refs:
            if nr not in external:
                external.append(nr)
        parents_of[eid] = internal
        if external:
            external_refs[eid] = external
        for p in internal:
            children_of.setdefault(p, []).append(eid)

    ancestors: list[dict[str, Any]] = []
    descendants: list[dict[str, Any]] = []
    edges: list[dict[str, str]] = []
    edge_set: set[tuple[str, str]] = set()
    truncated = False

    def _add_edge(src: str, dst: str) -> None:
        if (src, dst) not in edge_set:
            edge_set.add((src, dst))
            edges.append({"from": src, "to": dst})

    if direction in ("both", "ancestors"):
        visited = {entry_id}
        queue: list[tuple[str, int]] = [(entry_id, 0)]
        while queue:
            cur, depth = queue.pop(0)
            if depth >= max_depth:
                truncated = truncated or any(p not in visited for p in parents_of.get(cur, []))
                continue
            for p in parents_of.get(cur, []):
                _add_edge(p, cur)
                if p not in visited:
                    visited.add(p)
                    ancestors.append(by_id[p])
                    queue.append((p, depth + 1))

    if direction in ("both", "descendants"):
        visited = {entry_id}
        queue = [(entry_id, 0)]
        while queue:
            cur, depth = queue.pop(0)
            if depth >= max_depth:
                truncated = truncated or any(ch not in visited for ch in children_of.get(cur, []))
                continue
            for ch in children_of.get(cur, []):
                _add_edge(cur, ch)
                if ch not in visited:
                    visited.add(ch)
                    descendants.append(by_id[ch])
                    queue.append((ch, depth + 1))

    ancestors.sort(key=lambda x: x["seq"])
    descendants.sort(key=lambda x: x["seq"])
    involved_ids = {entry_id} | {x["id"] for x in ancestors} | {x["id"] for x in descendants}
    scoped_external = {k: v for k, v in external_refs.items() if k in involved_ids}

    return {
        "root": by_id[entry_id],
        "ancestors": ancestors,
        "descendants": descendants,
        "edges": edges,
        "external_refs": scoped_external,
        "truncated": truncated,
        "max_depth": max_depth,
    }


def reconstruct_timeline(
    entries: list[dict[str, Any]],
    *,
    work: str | None = None,
    target_id: str | None = None,
    target_type: str | None = None,
    kind: str | None = None,
    action: str | None = None,
    include_superseded: bool = False,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    """Filter append-only records into an ordered timeline (optionally tail-limited)."""
    superseded = {e["supersedes_id"] for e in entries if e.get("kind") == "supersede" and e.get("supersedes_id")}
    out: list[dict[str, Any]] = []
    for e in entries:
        if not include_superseded and (e.get("kind") == "supersede" or e.get("id") in superseded):
            continue
        if work is not None and e.get("work") != work:
            continue
        if target_id is not None and e.get("target_id") != target_id:
            continue
        if target_type is not None and e.get("target_type") != target_type:
            continue
        if kind is not None and e.get("kind") != kind:
            continue
        if action is not None and e.get("action") != action:
            continue
        out.append(e)
    if limit is not None and limit > 0 and len(out) > limit:
        out = out[-limit:]
    return out


def summarize_ledger(entries: list[dict[str, Any]], *, work: str | None = None) -> dict[str, Any]:
    """Produce a compact summary of transitions, writing logs, causal links, and latest entity states.

    `latest_states` keys are `type:id`, or `work/type:id` when `work` is not given and the ledger holds several works.
    """
    scoped = [e for e in entries if work is None or e.get("work") == work]
    several_works = len({e.get("work") for e in scoped}) > 1
    superseded = {e["supersedes_id"] for e in scoped if e.get("kind") == "supersede" and e.get("supersedes_id")}
    by_kind: dict[str, int] = {}
    by_action: dict[str, int] = {}
    latest_states: dict[str, dict[str, Any]] = {}
    causal_links = 0
    negative_links = 0

    for e in scoped:
        k = str(e.get("kind") or "")
        a = str(e.get("action") or "")
        by_kind[k] = by_kind.get(k, 0) + 1
        by_action[a] = by_action.get(a, 0) + 1
        cause = e.get("cause") or {}
        causal_links += len(cause.get("caused_by") or [])
        negative_links += len(cause.get("negative_entry_ids") or [])
        if k == "transition" and e.get("id") not in superseded:
            key = f"{e.get('target_type')}:{e.get('target_id')}"
            if several_works:
                key = f"{e.get('work')}/{key}"
            latest_states[key] = {
                "state": e.get("to_state"),
                "action": a,
                "entry_id": e.get("id"),
                "ts": e.get("ts"),
                "label": e.get("target_label") or "",
            }

    return {
        "total": len(scoped),
        "active": sum(1 for e in scoped if e.get("kind") != "supersede" and e.get("id") not in superseded),
        "superseded": len(superseded),
        "by_kind": by_kind,
        "by_action": by_action,
        "causal_links": causal_links,
        "negative_links": negative_links,
        "tracked_targets": len(latest_states),
        "latest_states": latest_states,
    }


def summarize_path(path: Path, *, work: str | None = None) -> dict[str, Any]:
    """Load, verify, and summarize `state_ledger.jsonl` if present."""
    entries = load_entries(path, verify=True)
    return summarize_ledger(entries, work=work)


# ------------------------------------------------------------------ viewer_ops bridge

def _index_doc(doc_data: dict[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
    idx: dict[tuple[str, str], dict[str, Any]] = {}
    for c in doc_data.get("characters") or []:
        if isinstance(c, dict) and c.get("id") is not None:
            cid = str(c["id"])
            idx[("character", cid)] = c
            for f in c.get("foreshadowings") or []:
                if isinstance(f, dict) and f.get("id") is not None:
                    idx[("foreshadowing", str(f["id"]))] = f
    for e in doc_data.get("entries") or []:
        if isinstance(e, dict) and e.get("id") is not None:
            idx[("entry", str(e["id"]))] = e
    for a in doc_data.get("sceneAnnotations") or []:
        if isinstance(a, dict) and isinstance(a.get("scene"), int):
            idx[("scene_annotation", f"scene:{a['scene']}")] = a
    return idx


def _diff_fields(before: dict[str, Any] | None, after: dict[str, Any] | None) -> dict[str, Any]:
    if before is None and after is None:
        return {}
    if before is None:
        return {k: {"before": None, "after": _preview_val(v)} for k, v in (after or {}).items()
                if k not in ("foreshadowings",) and v is not None}
    if after is None:
        return {"deleted": {"before": _preview_val(before.get("name") or before.get("label") or before.get("id") or before), "after": None}}
    diff: dict[str, Any] = {}
    keys = set(before.keys()) | set(after.keys())
    for k in sorted(keys):
        if k == "foreshadowings":
            continue
        bv, av = before.get(k), after.get(k)
        if bv != av:
            diff[k] = _preview_pair(bv, av)
            if len(diff) >= MAX_CHANGE_KEYS:
                break
    return diff


def _classify_status_action(before_obj: dict[str, Any] | None, after_obj: dict[str, Any] | None,
                            target_type: str) -> tuple[str, str, str]:
    """Return (action, from_state, to_state) for an entity transition."""
    if after_obj is None:
        prev = str((before_obj or {}).get("status") or ("annotated" if target_type == "scene_annotation" else "present"))
        return "delete", prev, "deleted"
    if target_type == "scene_annotation":
        if before_obj is None:
            return "annotate", "unreviewed", "annotated"
        return "revise", "annotated", "annotated"

    prev_status = None if before_obj is None else str(before_obj.get("status") or "confirmed")
    next_status = str(after_obj.get("status") or "confirmed")

    # Foreshadowing lifecycle state (open/resolved/shelved) takes precedence when status did not change
    if target_type == "foreshadowing" and before_obj is not None and prev_status == next_status:
        prev_fs = str(before_obj.get("state") or "open")
        next_fs = str(after_obj.get("state") or "open")
        if prev_fs != next_fs:
            act = {"resolved": "resolve", "shelved": "shelve", "open": "reopen"}.get(next_fs, "update")
            return act, prev_fs, next_fs

    if before_obj is None:
        if next_status == "confirmed":
            return "confirm", "none", "confirmed"
        if next_status == "rejected":
            return "reject", "none", "rejected"
        return "create", "none", next_status

    if prev_status != next_status:
        if next_status == "confirmed":
            return "confirm", prev_status, "confirmed"
        if next_status == "rejected":
            return "reject", prev_status, "rejected"
        return "update", prev_status, next_status

    return "revise", prev_status, next_status


def _without_nested(obj: dict[str, Any] | None) -> dict[str, Any] | None:
    """A character without its foreshadowings, which are compared as targets of their own."""
    return None if obj is None else {k: v for k, v in obj.items() if k != "foreshadowings"}


def _mentions(val: Any, target_id: str) -> bool:
    if isinstance(val, dict):
        return any(str(k) == target_id or _mentions(v, target_id) for k, v in val.items())
    if isinstance(val, list):
        return any(_mentions(v, target_id) for v in val)
    return val == target_id


def record_ops_transitions(
    path: Path,
    *,
    work: str,
    before_doc: dict[str, Any],
    after_doc: dict[str, Any],
    ops: list[dict[str, Any]] | None,
    negative_by_target: dict[str, list[str]] | None = None,
    caused_by: list[str] | None = None,
    reason: str = "",
) -> list[dict[str, Any]]:
    """Diff before/after ledger docs for applied viewer ops and append causal transition entries.

    Changes that no op names (e.g. the annotations a deleted character was in) follow with trigger `cascade`,
    caused by the delete whose target they mention, or by every delete of the same save when none is mentioned.
    One save is recorded as a whole or not at all.
    """
    if not ops:
        return []
    before_idx = _index_doc(before_doc)
    after_idx = _index_doc(after_doc)
    neg_map = negative_by_target or {}
    base_caused = list(caused_by or [])
    pending: list[dict[str, Any]] = []
    seen_targets: set[tuple[str, str]] = set()

    for op in ops:
        if not isinstance(op, dict):
            continue
        kind_raw = op.get("kind")
        if kind_raw == "scene":  # ledger_edit._op_scene: the 1-based scene number is in `id`
            try:
                key = ("scene_annotation", f"scene:{int(op.get('id'))}")
            except (TypeError, ValueError):
                continue
        elif kind_raw in ("character", "entry", "foreshadowing"):
            oid = op.get("id")
            if not oid:
                continue
            key = (str(kind_raw), str(oid))
        else:
            continue

        if key in seen_targets:
            continue
        seen_targets.add(key)

        before_obj = before_idx.get(key)
        after_obj = after_idx.get(key)
        if before_obj == after_obj:
            continue

        tt, tid = key
        action, from_state, to_state = _classify_status_action(before_obj, after_obj, tt)
        diff = _diff_fields(before_obj, after_obj)
        label_src = after_obj or before_obj or {}
        label = _clip(label_src.get("name") or label_src.get("label") or tid, LABEL_MAX)

        op_reason = (
            op.get("reason")
            or op.get("rejectionReason")
            or ((op.get("fields") or {}).get("rejectionReason") if isinstance(op.get("fields"), dict) else None)
            or reason
            or ""
        )
        op_caused = list(base_caused)
        raw_op_caused = op.get("causedBy") or op.get("caused_by")
        if isinstance(raw_op_caused, list):
            for c in raw_op_caused:
                if isinstance(c, str) and c.strip() and c.strip() not in op_caused:
                    op_caused.append(c.strip())

        neg_refs = list(neg_map.get(tid) or [])
        pending.append(dict(
            work=work,
            kind="transition",
            action=action,
            target_type=tt,
            target_id=tid,
            target_label=label,
            from_state=from_state,
            to_state=to_state,
            reason=_clip(op_reason, REASON_MAX),
            trigger="viewer_ops",
            caused_by=op_caused,
            negative_entry_ids=neg_refs,
            changes=diff,
            source="viewer_ops",
        ))

    # Also capture newly created items whose IDs were auto-assigned or supplied in fields.id
    for key in sorted(set(after_idx.keys()) - set(before_idx.keys())):
        if key in seen_targets:
            continue
        seen_targets.add(key)
        tt, tid = key
        after_obj = after_idx[key]
        action, from_state, to_state = _classify_status_action(None, after_obj, tt)
        diff = _diff_fields(None, after_obj)
        label = _clip(after_obj.get("name") or after_obj.get("label") or tid, LABEL_MAX)
        pending.append(dict(
            work=work,
            kind="transition",
            action=action,
            target_type=tt,
            target_id=tid,
            target_label=label,
            from_state=from_state,
            to_state=to_state,
            reason=_clip(reason, REASON_MAX),
            trigger="viewer_ops",
            caused_by=list(base_caused),
            negative_entry_ids=list(neg_map.get(tid) or []),
            changes=diff,
            source="viewer_ops",
        ))

    direct = list(enumerate(pending))
    deletes = [(i, r) for i, r in direct if r["action"] == "delete"] or direct
    host_of = {str(f["id"]): str(c.get("id")) for c in before_doc.get("characters") or [] if isinstance(c, dict)
               for f in c.get("foreshadowings") or [] if isinstance(f, dict) and f.get("id") is not None}
    for key in sorted(set(before_idx) - seen_targets):
        tt, tid = key
        before_obj, after_obj = _without_nested(before_idx[key]), _without_nested(after_idx.get(key))
        if before_obj == after_obj:
            continue
        action, from_state, to_state = _classify_status_action(before_obj, after_obj, tt)
        causes = [(i, r) for i, r in deletes if _mentions(before_obj, r["target_id"])
                  or (tt == "foreshadowing" and r["target_type"] == "character" and host_of.get(tid) == r["target_id"])] or deletes
        names = "、".join(r["target_label"] or r["target_id"] for _, r in causes)
        label_src = after_obj or before_obj or {}
        pending.append(dict(
            work=work,
            kind="transition",
            action=action,
            target_type=tt,
            target_id=tid,
            target_label=_clip(label_src.get("name") or label_src.get("label") or tid, LABEL_MAX),
            from_state=from_state,
            to_state=to_state,
            reason=_clip(f"連動変更（{names}）", REASON_MAX),
            trigger="cascade",
            caused_by=[i for i, _ in causes][:MAX_CAUSED_BY] or list(base_caused),
            changes=_diff_fields(before_obj, after_obj),
            source="viewer_ops",
        ))
    return _append_batch(path, pending) if pending else []


# ------------------------------------------------------------------ CLI

def _sha256_file(p: Path) -> tuple[str, int]:
    text = p.read_text(encoding="utf-8")
    return hashlib.sha256(text.encode("utf-8")).hexdigest(), len(text)


def _cmd_append(a: argparse.Namespace) -> int:
    writing: dict[str, Any] = {}
    if a.scenes:
        writing["scenes"] = [int(x.strip()) for x in a.scenes.split(",") if x.strip()]
    if a.before_file:
        sha, nchars = _sha256_file(Path(a.before_file))
        writing["before_sha256"] = sha
        writing["before_chars"] = nchars
    if a.after_file:
        sha, nchars = _sha256_file(Path(a.after_file))
        writing["after_sha256"] = sha
        writing["after_chars"] = nchars
    if a.diff_summary:
        writing["diff_summary"] = a.diff_summary
    entry = append_entry(
        Path(a.ledger),
        work=a.work,
        kind=a.kind,
        action=a.action,
        target_type=a.target_type,
        target_id=a.target_id,
        target_label=a.target_label or "",
        from_state=a.from_state,
        to_state=a.to_state,
        reason=a.reason or "",
        trigger=a.trigger,
        caused_by=a.caused_by or [],
        negative_entry_ids=a.negative_ref or [],
        writing=writing or None,
        source="cli",
        supersedes_id=a.supersedes_id,
    )
    print(json.dumps(entry, ensure_ascii=False))
    return 0


def _cmd_verify(a: argparse.Namespace) -> int:
    res = verify_ledger(Path(a.ledger))
    print(json.dumps(res, ensure_ascii=False))
    return 0 if res["ok"] else 1


def _cmd_repair(a: argparse.Namespace) -> int:
    res = repair_ledger(Path(a.ledger), work=a.work, apply=a.apply, accept_ledger=a.accept_ledger)
    print(json.dumps(res, ensure_ascii=False))
    return 0 if res["ok"] or res["applied"] else 1


def _cmd_trace(a: argparse.Namespace) -> int:
    entries = load_entries(Path(a.ledger), verify=True)
    res = trace_causality(entries, a.id, direction=a.direction, max_depth=a.max_depth)
    print(json.dumps(res, ensure_ascii=False))
    return 0


def _cmd_summary(a: argparse.Namespace) -> int:
    entries = load_entries(Path(a.ledger), verify=True)
    summ = summarize_ledger(entries, work=a.work)
    recent = reconstruct_timeline(
        entries,
        work=a.work,
        target_id=a.target_id,
        kind=a.kind,
        limit=a.limit,
    )
    print(json.dumps({"summary": summ, "recent": recent}, ensure_ascii=False))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="USIR append-only state transition ledger & writing log")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_app = sub.add_parser("append", help="append a transition, writing_log, or supersede entry")
    p_app.add_argument("ledger")
    p_app.add_argument("--work", required=True)
    p_app.add_argument("--kind", choices=VALID_KINDS, required=True)
    p_app.add_argument("--action", choices=VALID_ACTIONS, required=True)
    p_app.add_argument("--target-type", choices=VALID_TARGET_TYPES, required=True)
    p_app.add_argument("--target-id", required=True)
    p_app.add_argument("--target-label", default="")
    p_app.add_argument("--from-state", default=None)
    p_app.add_argument("--to-state", default=None)
    p_app.add_argument("--reason", default="")
    p_app.add_argument("--trigger", choices=VALID_TRIGGERS, default="cli")
    p_app.add_argument("--caused-by", action="append", default=[])
    p_app.add_argument("--negative-ref", action="append", default=[])
    p_app.add_argument("--scenes", default=None, help="comma-separated 1-based scene numbers")
    p_app.add_argument("--before-file", default=None)
    p_app.add_argument("--after-file", default=None)
    p_app.add_argument("--diff-summary", default=None)
    p_app.add_argument("--supersedes-id", default=None)

    p_ver = sub.add_parser("verify", help="verify append-only hash chain and causal refs")
    p_ver.add_argument("ledger")

    p_tr = sub.add_parser("trace", help="trace causal DAG for an entry id")
    p_tr.add_argument("ledger")
    p_tr.add_argument("--id", required=True)
    p_tr.add_argument("--direction", choices=("both", "ancestors", "descendants"), default="both")
    p_tr.add_argument("--max-depth", type=int, default=DEFAULT_TRACE_DEPTH)

    p_sum = sub.add_parser("summary", help="summarize ledger and show recent timeline")
    p_sum.add_argument("ledger")
    p_sum.add_argument("--work", default=None)
    p_sum.add_argument("--target-id", default=None)
    p_sum.add_argument("--kind", choices=VALID_KINDS, default=None)
    p_sum.add_argument("--limit", type=int, default=20)

    p_rep = sub.add_parser("repair", help="show how to bring a broken ledger back to its longest valid beginning")
    p_rep.add_argument("ledger")
    p_rep.add_argument("--work", default=None, help="work id for the repair record (default: the last valid record's)")
    p_rep.add_argument("--apply", action="store_true", help="do it, keeping the broken files under another name")
    p_rep.add_argument("--accept-ledger", action="store_true",
                       help="with --apply: take the remaining records as right although the head file or the anchor disagrees")

    args = ap.parse_args(argv)
    try:
        return {
            "append": _cmd_append,
            "verify": _cmd_verify,
            "trace": _cmd_trace,
            "summary": _cmd_summary,
            "repair": _cmd_repair,
        }[args.cmd](args)
    except (StateLedgerValidationError, StateLedgerIntegrityError, OSError) as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    # Piped/redirected stdio defaults to cp932 on Japanese Windows; emit UTF-8.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())

"""Write-back for the author ledger (characters.yaml parasitic format) used by the viewer edit UI.

The browser sends edit operations (upsert / delete for a character, a setting entry, a character-attached
foreshadowing thread, or an author-confirmed scene annotation in `sceneAnnotations`). They are applied to the whole YAML document, so fields the UI does not edit
(dependsOn / stateIntervals / scenePremises / unknown keys) and candidate / rejected items stay as they are.

Comments: PyYAML drops comments, so only the leading comment block of the file is kept verbatim.
`count_body_comments()` reports full-line comments after that block, which a save would drop.

usage (library): doc = load_ledger_doc(path); res = apply_ops(doc, ops, n_scenes); save_ledger_doc(path, doc)
"""
from __future__ import annotations

import copy
import os
import re
import shutil
from pathlib import Path

import yaml

VALID_STATES = ("open", "resolved", "shelved")
VALID_CATEGORIES = ("location", "motif", "item", "term", "event", "other")
VALID_STATUS = ("confirmed", "candidate", "rejected")
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")

CHAR_FIELDS = ("name", "role", "summary", "aliases", "pronouns", "status")
PRONOUN_MAX = 6  # pronouns: words that refer to the character as a subject in narration (自分・私・彼 …)
ENTRY_FIELDS = ("name", "category", "summary", "aliases", "status", "relatedCharacterIds", "foreshadowing")
FS_FIELDS = ("label", "keywords", "state", "plantedScene", "resolvedScene", "note", "status")
ENTRY_FS_FIELDS = ("state", "plantedScene", "resolvedScene", "keywords", "note")
# Author-confirmed scene annotations (1-based scene): `present` = confirmed character ids, `moves` = [{subject, kind, place}].
# A missing key means "not reviewed yet" (the viewer still shows machine candidates for it); an empty list is a decision.
MOVE_KINDS = ("to", "from")
PLACE_MAX = 40
MAX_MOVES = 30
CTRL_RE = re.compile(r"[\x00-\x1f\x7f\u2028\u2029]")


class LedgerDoc:
    def __init__(self, data: dict, header: str):
        self.data = data
        self.header = header


def split_header(text: str) -> tuple[str, str]:
    lines = text.splitlines(keepends=True)
    i = 0
    while i < len(lines) and (lines[i].lstrip().startswith("#") or not lines[i].strip()):
        i += 1
    return "".join(lines[:i]), "".join(lines[i:])


def count_body_comments(text: str) -> int:
    _h, body = split_header(text)
    return sum(1 for ln in body.splitlines() if ln.lstrip().startswith("#"))


def load_ledger_doc(path: Path) -> LedgerDoc:
    text = Path(path).read_text(encoding="utf-8")
    header, _body = split_header(text)
    data = yaml.safe_load(text)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid ledger YAML mapping: {path}")
    data.setdefault("characters", [])
    data.setdefault("entries", [])
    if "sceneAnnotations" in data and data["sceneAnnotations"] is None:
        data["sceneAnnotations"] = []
    if data["characters"] is None:
        data["characters"] = []
    if data["entries"] is None:
        data["entries"] = []
    return LedgerDoc(data, header)


class _Dumper(yaml.SafeDumper):
    """Indent sequences under mappings (`  - id:`), matching the hand-written ledger style."""

    def increase_indent(self, flow=False, indentless=False):
        return super().increase_indent(flow, False)


def _repr_list(dumper, data):
    # Lists of scene numbers stay inline (`scenes: [16, 17]`) as in the hand-written ledger.
    flow = bool(data) and all(isinstance(x, int) and not isinstance(x, bool) for x in data)
    return dumper.represent_sequence("tag:yaml.org,2002:seq", data, flow_style=flow)


_Dumper.add_representer(list, _repr_list)


def _prefer_double_quotes(dumper_cls):
    orig = dumper_cls.choose_scalar_style

    def choose(self):
        style = orig(self)
        return '"' if style == "'" else style

    dumper_cls.choose_scalar_style = choose


_prefer_double_quotes(_Dumper)


def _blank_lines(body: str) -> str:
    """Blank line before block-valued top-level keys and between top-level list items (hand-written layout)."""
    out = []
    prev = ""
    for ln in body.splitlines():
        top_key = re.match(r"^[A-Za-z_][\w-]*:\s*$", ln) and prev.startswith(" ")
        top_item = ln.startswith("  - ") and not re.match(r"^[A-Za-z_][\w-]*:\s*$", prev)
        if out and (top_key or top_item) and out[-1] != "":
            out.append("")
        out.append(ln)
        prev = ln
    return "\n".join(out) + "\n"


def dump_ledger_doc(doc: LedgerDoc) -> str:
    body = yaml.dump(doc.data, Dumper=_Dumper, sort_keys=False, allow_unicode=True,
                     default_flow_style=False, width=4096)
    body = _blank_lines(body)
    header = doc.header
    if header and not header.endswith("\n"):
        header += "\n"
    return header + body


def save_ledger_doc(path: Path, doc: LedgerDoc) -> Path:
    """Write atomically. The previous file is copied to `<name>.bak` first. Returns the backup path."""
    path = Path(path)
    text = dump_ledger_doc(doc)
    # Refuse to write anything that does not parse back to the same data.
    if yaml.safe_load(text) != doc.data:
        raise ValueError("serialized ledger does not round-trip")
    bak = path.with_name(path.name + ".bak")
    if path.exists():
        shutil.copy2(path, bak)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)
    return bak


# ---------------------------------------------------------------- edit view

def ledger_to_edit_json(doc: LedgerDoc) -> dict:
    """Subset of the ledger the edit UI shows (all statuses, so candidates can be confirmed or removed)."""
    d = doc.data
    chars = []
    for c in d.get("characters") or []:
        if not isinstance(c, dict):
            continue
        fss = []
        for f in c.get("foreshadowings") or []:
            if isinstance(f, dict):
                fss.append({k: f.get(k) for k in ("id", *FS_FIELDS)})
        row = {k: c.get(k) for k in ("id", *CHAR_FIELDS)}
        row["foreshadowings"] = fss
        chars.append(row)
    entries = []
    for e in d.get("entries") or []:
        if not isinstance(e, dict):
            continue
        row = {k: e.get(k) for k in ("id", *ENTRY_FIELDS)}
        row["hasForeshadowingKey"] = "foreshadowing" in e
        entries.append(row)
    scenes = []
    for a in d.get("sceneAnnotations") or []:
        if isinstance(a, dict) and isinstance(a.get("scene"), int):
            row = {"scene": a["scene"]}
            for k in ("present", "moves"):
                if k in a:
                    row[k] = a[k] if isinstance(a[k], list) else []
            scenes.append(row)
    return {"characters": chars, "entries": entries, "sceneAnnotations": scenes}


# ---------------------------------------------------------------- operations

def _all_ids(d: dict) -> set[str]:
    ids = set()
    for c in d.get("characters") or []:
        if isinstance(c, dict):
            ids.add(str(c.get("id")))
            for f in c.get("foreshadowings") or []:
                if isinstance(f, dict):
                    ids.add(str(f.get("id")))
    for e in d.get("entries") or []:
        if isinstance(e, dict):
            ids.add(str(e.get("id")))
    return ids


def _depends_refs(d: dict) -> dict[str, list[str]]:
    """targetId -> ids of items whose dependsOn points at it."""
    refs: dict[str, list[str]] = {}

    def scan(owner_id, obj):
        for dep in (obj.get("dependsOn") or []) if isinstance(obj, dict) else []:
            if isinstance(dep, dict) and dep.get("targetId"):
                refs.setdefault(str(dep["targetId"]), []).append(str(owner_id))

    for c in d.get("characters") or []:
        if isinstance(c, dict):
            scan(c.get("id"), c)
            for f in c.get("foreshadowings") or []:
                if isinstance(f, dict):
                    scan(f.get("id"), f)
    for e in d.get("entries") or []:
        if isinstance(e, dict):
            scan(e.get("id"), e)
            if isinstance(e.get("foreshadowing"), dict):
                scan(e.get("id"), e["foreshadowing"])
    return refs


def _is_confirmed(obj: dict, absent_is_confirmed: bool) -> bool:
    """Same gate as dryrun_impact.load_dryrun_ledger (characters/entries need 'confirmed'; foreshadowings default to it)."""
    s = obj.get("status")
    return s == "confirmed" or (s is None and absent_is_confirmed)


def _demotion_notice(d: dict, ids: list, new_status, warns: list) -> None:
    """Fact notice when an item leaves 'confirmed' while dependsOn entries point at it (the Dry-Run drops them)."""
    refs = _depends_refs(d)
    for g in ids:
        if refs.get(str(g)):
            warns.append(f"{g} を確定以外（{new_status}）にしました。影響試算（確定のみを読む）では {g} と、"
                         f"これを指す dependsOn が除外されます（参照元: {', '.join(refs[str(g)])}）")


def _scene_ints(premise: dict) -> tuple[list[int], tuple | None]:
    scenes = [s for s in (premise.get("scenes") or []) if isinstance(s, int)]
    fr, to = premise.get("fromScene"), premise.get("toScene")
    return scenes, ((fr, to) if isinstance(fr, int) else None)


def _resolved_notice(owner_id, meta: dict, before, after, warns: list) -> None:
    """Fact notice when resolvedScene is set before the item's own stateIntervals / scenePremises end (no auto change)."""
    if not isinstance(after, int) or after == before:
        return
    later = []
    for iv in meta.get("stateIntervals") or []:
        if not isinstance(iv, dict):
            continue
        to = iv.get("toScene")
        if to is None or (isinstance(to, int) and to > after):
            later.append(f"状態区間「{iv.get('state')}」（場面{iv.get('fromScene')}〜{to if to is not None else '末尾'}）")
    for p in meta.get("scenePremises") or []:
        if not isinstance(p, dict):
            continue
        scenes, rng = _scene_ints(p)
        parts = [f"場面{s}" for s in sorted(set(scenes)) if s > after]
        if rng and (rng[1] is None or (isinstance(rng[1], int) and rng[1] > after)):
            parts.append(f"場面{max(rng[0], after + 1)}〜{rng[1] if rng[1] is not None else '末尾'}")
        if parts:
            later.append(f"場面前提「{p.get('label')}」（{', '.join(parts)}）")
    if later:
        warns.append(f"{owner_id} の回収場面を {after} にしました。同じ項目の次の登録は場面{after}より後を含みます"
                     f"（自動では変更していません）: " + "、".join(later))


def _find(lst, item_id):
    for i, x in enumerate(lst or []):
        if isinstance(x, dict) and str(x.get("id")) == item_id:
            return i
    return -1


def _terms(val, errs=None, label="") -> list[str]:
    """Split a term list. Values other than str / list / tuple are an error when `errs` is given, else treated as empty."""
    if val is None:
        return []
    if isinstance(val, str):
        val = re.split(r"[,、，\n]", val)
    elif not isinstance(val, (list, tuple)):
        if errs is not None:
            errs.append(f"{label} は文字列か配列にしてください（{val!r}）")
        return []
    out = []
    for t in val:
        if isinstance(t, str) and t.strip() and t.strip() not in out:
            out.append(t.strip())
    return out


_SCENE_MAX = 10**9


def _fields_of(op, errs, where):
    """op['fields'] as a dict ({} when absent / empty). Returns None (and records an error) for other types."""
    fields = op.get("fields") or {}
    if not isinstance(fields, dict):
        errs.append(f"{where}: fields はオブジェクトにしてください")
        return None
    return fields


def _scene(val, n_scenes, label, errs):
    if val is None or val == "":
        return None
    if isinstance(val, bool):
        errs.append(f"{label} は整数で入力してください（{val!r}）")
        return None
    try:
        n = int(val)
    except (TypeError, ValueError, OverflowError):
        errs.append(f"{label} は整数で入力してください（{val!r}）")
        return None
    if isinstance(val, float) and val != n:
        errs.append(f"{label} は整数で入力してください（{val!r}）")
        return None
    if n < 1 or (n_scenes and n > n_scenes):
        errs.append(f"{label} は 1〜{n_scenes} の範囲で入力してください（{n}）")
        return None
    if n > _SCENE_MAX:
        errs.append(f"{label} は {_SCENE_MAX} 以下の整数で入力してください")
        return None
    return n


def _set_or_drop(target: dict, key: str, value):
    """Empty values remove optional keys instead of writing empty strings / lists."""
    if value is None or value == "" or value == []:
        target.pop(key, None)
    else:
        target[key] = value


def _apply_text_fields(target, fields, keys, errs, where, required=()):
    for k in keys:
        if k not in fields:
            continue
        v = fields[k]
        v = "" if v is None else str(v).strip()
        if k in required and not v:
            errs.append(f"{where}: {k} は必須です")
            continue
        _set_or_drop(target, k, v)


def _apply_status(target, fields, errs, where, default_absent_ok=False):
    if "status" not in fields:
        return
    v = fields["status"]
    if (v is None or v == "") and default_absent_ok:
        target.pop("status", None)
        return
    if v not in VALID_STATUS:
        errs.append(f"{where}: status は {'/'.join(VALID_STATUS)} のいずれかです（{v!r}）")
        return
    target["status"] = v


def _apply_fs_core(target, fields, n_scenes, errs, where):
    if "keywords" in fields:
        _set_or_drop(target, "keywords", _terms(fields["keywords"], errs, f"{where}: keywords"))
    if "state" in fields:
        if fields["state"] not in VALID_STATES:
            errs.append(f"{where}: state は {'/'.join(VALID_STATES)} のいずれかです（{fields['state']!r}）")
        else:
            target["state"] = fields["state"]
    for k, lab in (("plantedScene", "仕込み場面"), ("resolvedScene", "回収場面")):
        if k in fields:
            n = _scene(fields[k], n_scenes, f"{where}: {lab}", errs)
            if n is None and fields[k] not in (None, ""):
                continue
            _set_or_drop(target, k, n)
    if "note" in fields:
        _set_or_drop(target, "note", "" if fields["note"] is None else str(fields["note"]).strip())
    p, r = target.get("plantedScene"), target.get("resolvedScene")
    if isinstance(p, int) and isinstance(r, int) and r < p:
        errs.append(f"{where}: 回収場面（{r}）が仕込み場面（{p}）より前です")
    if target.get("state") == "resolved" and not isinstance(r, int):
        errs.append(f"{where}: 回収済みにする場合は回収場面を入力してください")


def _new_id(fields, ids, errs, where):
    nid = str(fields.get("id") or "").strip()
    if not nid:
        errs.append(f"{where}: id は必須です")
    elif not ID_RE.match(nid):
        errs.append(f"{where}: id は半角英数字・-・_ で入力してください（{nid!r}）")
    elif nid in ids:
        errs.append(f"{where}: id {nid!r} は既に使われています")
    return nid


def _auto_id(ids):
    """p01, p02 … : the first one no character / foreshadowing / entry uses (same form as the editor's anNewId)."""
    k = 1
    while f"p{k:02d}" in ids:
        k += 1
    return f"p{k:02d}"


def _op_character(d, op, n_scenes, errs, warns):
    chars = d["characters"]
    if op["op"] == "delete":
        i = _find(chars, op.get("id", ""))
        if i < 0:
            errs.append(f"人物 {op.get('id')!r} が見つかりません")
            return
        c = chars[i]
        refs = _depends_refs(d)
        gone = [c.get("id")] + [f.get("id") for f in c.get("foreshadowings") or [] if isinstance(f, dict)]
        for g in gone:
            if refs.get(str(g)):
                warns.append(f"{g} は dependsOn から参照されています（参照元: {', '.join(refs[str(g)])}）")
        del chars[i]
        n = _drop_scene_refs(d, str(c.get("id")))
        if n:
            warns.append(f"{c.get('id')} を場面注釈 {n} 場面から外しました（登場人物・移動の人物）")
        touched = _drop_entry_refs(d, str(c.get("id")))
        if touched:
            warns.append(f"{c.get('id')} を設定項目 {len(touched)} 件の relatedCharacterIds から外しました（{', '.join(touched)}）")
        return
    fields = _fields_of(op, errs, f"人物 {op['id']}" if op.get("id") else "新しい人物")
    if fields is None:
        return
    if op.get("id"):
        i = _find(chars, op["id"])
        if i < 0:
            errs.append(f"人物 {op['id']!r} が見つかりません")
            return
        target, where = chars[i], f"人物 {op['id']}"
    else:
        where = "新しい人物"
        ids = _all_ids(d)
        auto = not str(fields.get("id") or "").strip()
        nid = _auto_id(ids) if auto else _new_id(fields, ids, errs, where)
        target = {"id": nid, "name": "", "status": "confirmed"}
    was_confirmed = bool(op.get("id")) and _is_confirmed(target, False)
    _apply_text_fields(target, fields, ("name", "role", "summary"), errs, where, required=("name",))
    if "aliases" in fields:
        _set_or_drop(target, "aliases", _terms(fields["aliases"], errs, f"{where}: aliases"))
    if "pronouns" in fields:
        prs = _terms(fields["pronouns"], errs, f"{where}: pronouns")
        for w in prs:
            if len(w) > PRONOUN_MAX or CTRL_RE.search(w):
                errs.append(f"{where}: 地の文で指す語は制御文字なしの {PRONOUN_MAX} 字以内にしてください（{w!r}）")
        for c in chars:
            if c is not target and isinstance(c, dict):
                both = set(prs) & set(_terms(c.get("pronouns")))
                if both:
                    errs.append(f"{where}: 地の文で指す語 {'・'.join(sorted(both))} は人物 {c.get('id')}（{c.get('name')}）にも登録されています")
        _set_or_drop(target, "pronouns", prs)
    _apply_status(target, fields, errs, where)
    if was_confirmed and not _is_confirmed(target, False):
        # a non-confirmed character also takes its foreshadowings out of the Dry-Run
        ids = [target.get("id")] + [f.get("id") for f in target.get("foreshadowings") or [] if isinstance(f, dict)]
        _demotion_notice(d, ids, target.get("status"), warns)
        n = len(_scene_refs(d, str(target.get("id"))))
        if n:
            warns.append(f"{target.get('id')} を確定以外にしました。場面注釈 {n} 場面の登録は残しますが、閲覧タブには確定の人物だけを出します")
    if not op.get("id") and not errs:
        chars.append(target)
        if auto:
            warns.append(f"id は {nid} にしました（自動）")


def _op_entry(d, op, n_scenes, errs, warns):
    entries = d["entries"]
    if op["op"] == "delete":
        i = _find(entries, op.get("id", ""))
        if i < 0:
            errs.append(f"設定項目 {op.get('id')!r} が見つかりません")
            return
        refs = _depends_refs(d).get(str(op["id"]))
        if refs:
            warns.append(f"{op['id']} は dependsOn から参照されています（参照元: {', '.join(refs)}）")
        del entries[i]
        return
    fields = _fields_of(op, errs, f"設定項目 {op['id']}" if op.get("id") else "新しい設定項目")
    if fields is None:
        return
    if op.get("id"):
        i = _find(entries, op["id"])
        if i < 0:
            errs.append(f"設定項目 {op['id']!r} が見つかりません")
            return
        target, where = entries[i], f"設定項目 {op['id']}"
    else:
        where = "新しい設定項目"
        nid = _new_id(fields, _all_ids(d), errs, where)
        target = {"id": nid, "name": "", "category": "other", "status": "confirmed"}
    was_confirmed = bool(op.get("id")) and _is_confirmed(target, False)
    _apply_text_fields(target, fields, ("name", "summary"), errs, where, required=("name",))
    if "category" in fields:
        if fields["category"] not in VALID_CATEGORIES:
            errs.append(f"{where}: category は {'/'.join(VALID_CATEGORIES)} のいずれかです（{fields['category']!r}）")
        else:
            target["category"] = fields["category"]
    for k in ("aliases", "relatedCharacterIds"):
        if k in fields:
            _set_or_drop(target, k, _terms(fields[k], errs, f"{where}: {k}"))
    if "relatedCharacterIds" in fields:
        known = {str(c.get("id")) for c in d["characters"] if isinstance(c, dict)}
        for rid in target.get("relatedCharacterIds") or []:
            if rid not in known:
                errs.append(f"{where}: relatedCharacterIds の {rid!r} は台帳の人物にありません")
    _apply_status(target, fields, errs, where)
    if was_confirmed and not _is_confirmed(target, False):
        _demotion_notice(d, [target.get("id")], target.get("status"), warns)
    if "foreshadowing" in fields:
        fs = fields["foreshadowing"]
        if fs is None:
            target.pop("foreshadowing", None)
        elif fs is True or fs is False:
            target["foreshadowing"] = fs
        elif isinstance(fs, dict):
            cur = target.get("foreshadowing")
            base = copy.deepcopy(cur) if isinstance(cur, dict) else {"state": "open"}
            r_before = cur.get("resolvedScene") if isinstance(cur, dict) else None
            _apply_fs_core(base, {k: v for k, v in fs.items() if k in ENTRY_FS_FIELDS}, n_scenes, errs, f"{where} の伏線")
            target["foreshadowing"] = base
            # Dry-Run metadata of an entry sits on the entry itself, not inside `foreshadowing`
            _resolved_notice(target.get("id"), target, r_before, base.get("resolvedScene"), warns)
        else:
            errs.append(f"{where}: foreshadowing の値が不正です（{fs!r}）")
    if not op.get("id") and not errs:
        entries.append(target)


def _op_foreshadowing(d, op, n_scenes, errs, warns):
    host_id = str(op.get("host") or "")
    hi = _find(d["characters"], host_id)
    if hi < 0:
        errs.append(f"伏線の紐づけ先の人物 {host_id!r} が見つかりません")
        return
    host = d["characters"][hi]
    if not isinstance(host.get("foreshadowings"), list):
        host["foreshadowings"] = []
    lst = host["foreshadowings"]
    if op["op"] == "delete":
        i = _find(lst, op.get("id", ""))
        if i < 0:
            errs.append(f"伏線 {op.get('id')!r} が人物 {host_id} にありません")
            return
        refs = _depends_refs(d).get(str(op["id"]))
        if refs:
            warns.append(f"{op['id']} は dependsOn から参照されています（参照元: {', '.join(refs)}）")
        del lst[i]
        if not lst:
            host.pop("foreshadowings", None)
        return
    fields = _fields_of(op, errs, f"伏線 {op['id']}" if op.get("id") else "新しい伏線")
    if fields is None:
        return
    if op.get("id"):
        i = _find(lst, op["id"])
        if i < 0:
            errs.append(f"伏線 {op['id']!r} が人物 {host_id} にありません")
            return
        target, where = lst[i], f"伏線 {op['id']}"
    else:
        where = "新しい伏線"
        nid = _new_id(fields, _all_ids(d), errs, where)
        target = {"id": nid, "label": "", "state": "open"}
    was_confirmed = bool(op.get("id")) and _is_confirmed(target, True)
    r_before = target.get("resolvedScene")
    _apply_text_fields(target, fields, ("label",), errs, where, required=("label",))
    _apply_fs_core(target, fields, n_scenes, errs, where)
    _resolved_notice(target.get("id"), target, r_before, target.get("resolvedScene"), warns)
    # Foreshadowings default to confirmed when status is absent; "confirmed" from the UI keeps it absent if it was absent.
    if "status" in fields:
        if fields["status"] in (None, "", "confirmed") and "status" not in target:
            pass
        else:
            _apply_status(target, fields, errs, where, default_absent_ok=True)
    if was_confirmed and not _is_confirmed(target, True):
        _demotion_notice(d, [target.get("id")], target.get("status"), warns)
    if not op.get("id") and not errs:
        lst.append(target)


def _scene_refs(d: dict, cid: str) -> list[int]:
    out = []
    for a in d.get("sceneAnnotations") or []:
        if not isinstance(a, dict):
            continue
        if cid in (a.get("present") or []) or any(isinstance(m, dict) and m.get("subject") == cid for m in a.get("moves") or []):
            out.append(a.get("scene"))
    return out


def _drop_scene_refs(d: dict, cid: str) -> int:
    n = 0
    for a in d.get("sceneAnnotations") or []:
        if not isinstance(a, dict):
            continue
        hit = False
        if isinstance(a.get("present"), list) and cid in a["present"]:
            a["present"] = [x for x in a["present"] if x != cid]
            hit = True
        for m in a.get("moves") or []:
            if isinstance(m, dict) and m.get("subject") == cid:
                m.pop("subject", None)
                hit = True
        n += hit
    return n


def _drop_entry_refs(d: dict, cid: str) -> list[str]:
    """Remove cid from entries[*].relatedCharacterIds (drop the key when it becomes empty). Returns touched entry ids."""
    touched = []
    for e in d.get("entries") or []:
        if not isinstance(e, dict) or not isinstance(e.get("relatedCharacterIds"), list):
            continue
        if cid not in e["relatedCharacterIds"]:
            continue
        rest = [x for x in e["relatedCharacterIds"] if x != cid]
        if rest:
            e["relatedCharacterIds"] = rest
        else:
            del e["relatedCharacterIds"]
        touched.append(str(e.get("id")))
    return touched


def _confirmed_char_ids(d: dict) -> set[str]:
    return {str(c.get("id")) for c in d.get("characters") or [] if isinstance(c, dict) and c.get("status") == "confirmed"}


def _op_scene(d, op, n_scenes, errs, warns):
    """Author-confirmed scene annotation (1-based scene). upsert replaces only the keys given (present / moves)."""
    where = f"場面注釈（場面 {op.get('id')}）"
    n = _scene(op.get("id"), n_scenes, f"{where}: 場面番号", errs)
    if n is None:
        if op.get("id") in (None, ""):
            errs.append(f"{where}: 場面番号は必須です")
        return
    where = f"場面注釈（場面{n}）"
    lst = d.get("sceneAnnotations")
    if not isinstance(lst, list):
        lst = d["sceneAnnotations"] = []
    idx = next((i for i, a in enumerate(lst) if isinstance(a, dict) and a.get("scene") == n), -1)
    if op["op"] == "delete":
        if idx < 0:
            errs.append(f"{where}: 確定した注釈がありません")
            return
        del lst[idx]
        if not lst:
            d.pop("sceneAnnotations", None)
        return
    fields = _fields_of(op, errs, where)
    if fields is None:
        return
    if not ({"present", "moves"} & set(fields)):
        errs.append(f"{where}: present（登場人物）か moves（移動）を指定してください")
        return
    ok_ids = _confirmed_char_ids(d)
    target = dict(lst[idx]) if idx >= 0 else {"scene": n}
    before = len(errs)
    if "present" in fields:
        v = fields["present"]
        if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
            errs.append(f"{where}: present は人物 id の配列にしてください")
        else:
            ids = list(dict.fromkeys(x.strip() for x in v if x.strip()))
            bad = [x for x in ids if x not in ok_ids]
            if bad:
                errs.append(f"{where}: 確定（confirmed）の人物ではありません: {', '.join(bad)}")
            target["present"] = ids
    if "moves" in fields:
        v = fields["moves"]
        if not isinstance(v, list) or len(v) > MAX_MOVES:
            errs.append(f"{where}: moves は {MAX_MOVES} 件までの配列にしてください")
        else:
            out = []
            for k, m in enumerate(v, 1):
                lab = f"{where} 移動{k}"
                if not isinstance(m, dict):
                    errs.append(f"{lab}: 形式が不正です")
                    continue
                kind = m.get("kind") or "to"
                place = "" if m.get("place") is None else str(m.get("place")).strip()
                subj = "" if m.get("subject") is None else str(m.get("subject")).strip()
                if kind not in MOVE_KINDS:
                    errs.append(f"{lab}: kind は to（行き先）か from（出た場所）です（{kind!r}）")
                if not place:
                    errs.append(f"{lab}: 場所を入力してください")
                elif len(place) > PLACE_MAX or CTRL_RE.search(place):
                    errs.append(f"{lab}: 場所は改行・制御文字なしの {PLACE_MAX} 字以内にしてください")
                if subj and subj not in ok_ids:
                    errs.append(f"{lab}: 人物 {subj!r} は確定（confirmed）の人物ではありません")
                row = {"subject": subj} if subj else {}
                row.update({"kind": kind, "place": place})
                out.append(row)
            target["moves"] = out
    if len(errs) > before:
        return
    if idx >= 0:
        lst[idx] = target
    else:
        lst.append(target)
        lst.sort(key=lambda a: a.get("scene", 0) if isinstance(a, dict) else 0)


_HANDLERS = {"character": _op_character, "entry": _op_entry, "foreshadowing": _op_foreshadowing, "scene": _op_scene}


def apply_ops(doc: LedgerDoc, ops: list, n_scenes: int | None = None) -> dict:
    """Apply all ops to a copy; commit to `doc` only if every op is valid. Returns {ok, errors, warnings}."""
    work = copy.deepcopy(doc.data)
    errs: list[str] = []
    warns: list[str] = []
    if not isinstance(ops, list) or not ops:
        return {"ok": False, "errors": ["操作がありません"], "warnings": []}
    for op in ops:
        if not isinstance(op, dict) or op.get("op") not in ("upsert", "delete") or op.get("kind") not in _HANDLERS:
            errs.append(f"不正な操作です: {op!r}")
            continue
        before = len(errs)
        _HANDLERS[op["kind"]](work, op, n_scenes, errs, warns)
        if len(errs) > before:
            continue
    if errs:
        return {"ok": False, "errors": errs, "warnings": warns}
    doc.data = work
    return {"ok": True, "errors": [], "warnings": warns}

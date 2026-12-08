"""Dry-Run Stage 1 impact simulation CLI (THM-002 / DEC-133).

Read-only tool: loads author-confirmed (`status: confirmed`) items from `characters.yaml`
plus `stateIntervals` / `dependsOn` / `scenePremises` metadata, traces reverse dependencies
and active scene ranges from a hypothetical change `(item_id, from_scene..to_scene)`,
and outputs impacted scene numbers, reasons, and text excerpts without any judgmental labels.

usage:
  python scripts/viewer/dryrun_impact.py --ledger <characters.yaml> --work <work_id> --item <id> --from-scene <N>
  python scripts/viewer/dryrun_impact.py --ledger <characters.yaml> --scenes-dir <dir> --item <id> --from-scene <N>
"""
import argparse
import json
import re
import secrets
import sys
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from text_align import align_text_to_scene_spans  # noqa: E402

DEFAULT_DATA_ROOT = HERE / "data"

VALID_RELATIONS = {"premise", "causal", "containment", "related"}
VALID_STATES = {"open", "resolved", "shelved"}
VALID_CATEGORIES = {"item", "location", "term", "event", "motif", "other"}

RELATION_LABEL = {
    "premise": "前提",
    "causal": "因果",
    "containment": "包含",
    "related": "関連",
}

KIND_LABEL = {
    "character": "人物",
    "foreshadowing": "伏線",
    "item": "道具・小道具",
    "location": "場所",
    "term": "用語・設定",
    "event": "出来事",
    "motif": "モチーフ",
    "other": "設定",
}


def _normalize_terms(raw_list: Any) -> list[str]:
    uniq: list[str] = []
    for item in raw_list or []:
        if not isinstance(item, str):
            continue
        t = item.strip()
        if t and t not in uniq:
            uniq.append(t)
    uniq.sort(key=len, reverse=True)
    return uniq


def _normalize_scene_num(val: Any) -> int | None:
    if isinstance(val, int) and not isinstance(val, bool) and val >= 1:
        return val
    return None


def _normalize_scene_list(raw: Any) -> list[int]:
    if not isinstance(raw, list):
        return []
    seen: set[int] = set()
    for item in raw:
        s = _normalize_scene_num(item)
        if s is not None:
            seen.add(s)
    return sorted(seen)


def _display_ref(item_id: str, names: dict[str, str]) -> str:
    """`「名称」（id）` for messages shown to the author; the id alone when the ledger has no name for it."""
    name = names.get(item_id)
    return f"「{name}」（{item_id}）" if name else f"（{item_id}）"


def _collect_names(doc: dict[str, Any]) -> dict[str, str]:
    """id -> name/label over every ledger record, including unconfirmed ones (for messages only)."""
    names: dict[str, str] = {}
    chars = [c for c in doc.get("characters") or [] if isinstance(c, dict)]
    fores = [f for c in chars for f in c.get("foreshadowings") or [] if isinstance(f, dict)]
    entries = [e for e in doc.get("entries") or [] if isinstance(e, dict)]
    for record in [*chars, *fores, *entries]:
        rid = str(record.get("id") or "").strip()
        name = str(record.get("name") or record.get("label") or "").strip()
        if rid and name:
            names.setdefault(rid, name)
    return names


def _normalize_state_intervals(raw: Any, owner: str, warnings: list[str]) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    intervals: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        state = str(item.get("state") or "").strip()
        from_scene = _normalize_scene_num(item.get("fromScene"))
        if not state or from_scene is None:
            warnings.append(f"{owner}: 状態区間（stateInterval）に state か有効な fromScene が無いため除外しました")
            continue
        raw_to = item.get("toScene")
        to_scene = _normalize_scene_num(raw_to)
        if raw_to is not None and to_scene is None:
            warnings.append(f"{owner}: 状態区間「{state}」の toScene が不正なため除外しました")
            continue
        if to_scene is not None and to_scene < from_scene:
            warnings.append(
                f"{owner}: 状態区間「{state}」の toScene（{to_scene}）が fromScene（{from_scene}）より前のため除外しました"
            )
            continue
        intervals.append({
            "state": state,
            "fromScene": from_scene,
            "toScene": to_scene,
            "note": str(item.get("note") or "").strip(),
        })
    intervals.sort(key=lambda iv: (iv["fromScene"], iv["toScene"] if iv["toScene"] is not None else float("inf")))
    return intervals


def _normalize_dependencies(raw: Any, owner: str, warnings: list[str], names: dict[str, str]) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    deps: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        target_id = str(item.get("targetId") or "").strip()
        if not target_id:
            warnings.append(f"{owner}: dependsOn に targetId が無いため除外しました")
            continue
        target = _display_ref(target_id, names)
        raw_rel = item.get("relation")
        if raw_rel is None or str(raw_rel).strip() == "":
            relation = "premise"
        elif isinstance(raw_rel, str) and raw_rel in VALID_RELATIONS:
            relation = raw_rel
        else:
            warnings.append(
                f"{owner}: dependsOn（参照先{target}）の関係「{raw_rel}」は未定義のため「前提」として扱いました"
            )
            relation = "premise"

        raw_from = item.get("fromScene")
        from_scene = _normalize_scene_num(raw_from)
        if raw_from is not None and from_scene is None:
            warnings.append(f"{owner}: dependsOn（参照先{target}）の fromScene が不正なため除外しました")
            continue
        raw_to = item.get("toScene")
        to_scene = _normalize_scene_num(raw_to)
        if raw_to is not None and to_scene is None:
            warnings.append(f"{owner}: dependsOn（参照先{target}）の toScene が不正なため除外しました")
            continue
        if from_scene is not None and to_scene is not None and to_scene < from_scene:
            warnings.append(
                f"{owner}: dependsOn（参照先{target}）の toScene（{to_scene}）が fromScene（{from_scene}）より前のため除外しました"
            )
            continue

        req_state = str(item.get("requiredState") or "").strip() or None
        deps.append({
            "targetId": target_id,
            "relation": relation,
            "requiredState": req_state,
            "fromScene": from_scene,
            "toScene": to_scene,
            "scenes": _normalize_scene_list(item.get("scenes")),
            "note": str(item.get("note") or "").strip(),
        })
    return deps


def _normalize_scene_premises(raw: Any, owner: str, warnings: list[str]) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    premises: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        label = str(item.get("label") or "").strip()
        if not label:
            warnings.append(f"{owner}: 場面前提（scenePremise）に label が無いため除外しました")
            continue
        scenes = _normalize_scene_list(item.get("scenes"))
        raw_from = item.get("fromScene")
        from_scene = _normalize_scene_num(raw_from)
        if raw_from is not None and from_scene is None:
            warnings.append(f"{owner}: 場面前提「{label}」の fromScene が不正なため除外しました")
            continue
        raw_to = item.get("toScene")
        to_scene = _normalize_scene_num(raw_to)
        if raw_to is not None and to_scene is None:
            warnings.append(f"{owner}: 場面前提「{label}」の toScene が不正なため除外しました")
            continue
        if from_scene is not None and to_scene is not None and to_scene < from_scene:
            warnings.append(
                f"{owner}: 場面前提「{label}」の toScene（{to_scene}）が fromScene（{from_scene}）より前のため除外しました"
            )
            continue
        if not scenes and from_scene is None:
            warnings.append(f"{owner}: 場面前提「{label}」に scenes も fromScene も無いため除外しました")
            continue
        req_state = str(item.get("requiredState") or "").strip() or None
        premises.append({
            "label": label,
            "scenes": scenes,
            "fromScene": from_scene,
            "toScene": to_scene,
            "requiredState": req_state,
            "note": str(item.get("note") or "").strip(),
        })
    return premises


def load_dryrun_ledger(path: Path) -> dict[str, Any]:
    """Load author-confirmed items and Dry-Run metadata from `characters.yaml`.

    Enforces the confirmed-only gate: any `candidate`, `rejected`, or unconfirmed item,
    as well as any dependency referencing a non-confirmed/unknown/self ID, is excluded.
    """
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise ValueError(f"Invalid ledger YAML mapping: {path}")

    nodes: dict[str, dict[str, Any]] = {}
    warnings: list[str] = []
    names = _collect_names(doc)

    for c in doc.get("characters") or []:
        if not isinstance(c, dict) or c.get("status") != "confirmed":
            continue
        cid = str(c.get("id") or "").strip()
        name = str(c.get("name") or "").strip()
        if not cid or not name:
            warnings.append("確定の人物に id か name が無いため除外しました")
            continue
        if cid in nodes:
            warnings.append(f"人物{_display_ref(cid, names)}: id が重複しているため後の記述を除外しました")
            continue
        aliases = [a for a in _normalize_terms(c.get("aliases")) if a != name]
        nodes[cid] = {
            "id": cid,
            "kind": "character",
            "category": "character",
            "label": name,
            "hostId": cid,
            "hostName": name,
            "keywords": _normalize_terms([name, *aliases]),
            "summary": str(c.get("summary") or "").strip(),
            "stateIntervals": _normalize_state_intervals(c.get("stateIntervals"), _display_ref(cid, names), warnings),
            "dependsOn": _normalize_dependencies(c.get("dependsOn"), _display_ref(cid, names), warnings, names),
            "scenePremises": _normalize_scene_premises(c.get("scenePremises"), _display_ref(cid, names), warnings),
        }

        for f in c.get("foreshadowings") or []:
            if not isinstance(f, dict):
                continue
            if f.get("status", "confirmed") != "confirmed":
                continue
            fid = str(f.get("id") or "").strip()
            label = str(f.get("label") or "").strip()
            if not fid or not label:
                warnings.append(f"人物{_display_ref(cid, names)}: 伏線に id か label が無いため除外しました")
                continue
            if fid in nodes:
                warnings.append(f"伏線{_display_ref(fid, names)}: id が重複しているため後の記述を除外しました")
                continue
            kws = _normalize_terms(f.get("keywords")) or [label]
            nodes[fid] = {
                "id": fid,
                "kind": "foreshadowing",
                "category": "foreshadowing",
                "label": label,
                "hostId": cid,
                "hostName": name,
                "keywords": kws,
                "summary": str(f.get("note") or "").strip(),
                "stateIntervals": _normalize_state_intervals(f.get("stateIntervals"), _display_ref(fid, names), warnings),
                "dependsOn": _normalize_dependencies(f.get("dependsOn"), _display_ref(fid, names), warnings, names),
                "scenePremises": _normalize_scene_premises(f.get("scenePremises"), _display_ref(fid, names), warnings),
            }

    for e in doc.get("entries") or []:
        if not isinstance(e, dict) or e.get("status") != "confirmed":
            continue
        eid = str(e.get("id") or "").strip()
        name = str(e.get("name") or "").strip()
        if not eid or not name:
            warnings.append("確定の設定項目に id か name が無いため除外しました")
            continue
        if eid in nodes:
            warnings.append(f"設定項目{_display_ref(eid, names)}: id が重複しているため後の記述を除外しました")
            continue
        category = e.get("category") if e.get("category") in VALID_CATEGORIES else "other"
        aliases = [a for a in _normalize_terms(e.get("aliases")) if a != name]
        fs_raw = e.get("foreshadowing")
        explicit_kws = _normalize_terms(fs_raw.get("keywords")) if isinstance(fs_raw, dict) else []
        kws = _normalize_terms([*explicit_kws, name, *aliases]) or [name]
        nodes[eid] = {
            "id": eid,
            "kind": "entry",
            "category": category,
            "label": name,
            "hostId": eid,
            "hostName": name,
            "keywords": kws,
            "summary": str(e.get("summary") or "").strip(),
            "stateIntervals": _normalize_state_intervals(e.get("stateIntervals"), _display_ref(eid, names), warnings),
            "dependsOn": _normalize_dependencies(e.get("dependsOn"), _display_ref(eid, names), warnings, names),
            "scenePremises": _normalize_scene_premises(e.get("scenePremises"), _display_ref(eid, names), warnings),
        }

    confirmed_ids = set(nodes.keys())
    for nid, node in nodes.items():
        kept_deps: list[dict[str, Any]] = []
        for dep in node["dependsOn"]:
            tid = dep["targetId"]
            if tid == nid:
                warnings.append(f"{_display_ref(nid, names)}: dependsOn が自分自身を参照しているため除外しました")
                continue
            if tid not in confirmed_ids:
                warnings.append(f"{_display_ref(nid, names)}: dependsOn の参照先{_display_ref(tid, names)}が未確定か台帳に無いため除外しました")
                continue
            kept_deps.append(dep)
        node["dependsOn"] = kept_deps

    return {"nodes": nodes, "warnings": warnings, "workTitle": str(doc.get("workTitle") or "").strip()}


def load_work_scenes(work: str, data_root: Path | None = None) -> tuple[str, list[dict[str, Any]]]:
    root = data_root if data_root is not None else DEFAULT_DATA_ROOT
    d = root / work
    if not d.is_dir():
        raise FileNotFoundError(f"Work directory not found: {d}")
    raw_text = (d / "text.txt").read_bytes().decode("utf-8")
    diag = json.loads((d / "diagnose.json").read_text(encoding="utf-8"))
    scenes = diag.get("scenes") or []
    text = align_text_to_scene_spans(raw_text, scenes)
    return text, scenes


def load_scenes_from_dir(scenes_dir: Path) -> tuple[str, list[dict[str, Any]]]:
    if not scenes_dir.is_dir():
        raise FileNotFoundError(f"Scenes directory not found: {scenes_dir}")
    files = sorted(p for p in scenes_dir.iterdir() if p.is_file() and p.suffix.lower() == ".txt")
    if not files:
        raise ValueError(f"No .txt scene files found in: {scenes_dir}")
    parts: list[str] = []
    scenes: list[dict[str, Any]] = []
    cursor = 0
    for idx, f in enumerate(files, 1):
        body = f.read_bytes().decode("utf-8")
        start = cursor
        end = start + len(body)
        parts.append(body)
        scenes.append({"scene": idx, "file": f.name, "span": {"start": start, "end": end}})
        cursor = end + 1  # separator newline
        parts.append("\n")
    return "".join(parts), scenes


def _resolve_scene_set(
    explicit_scenes: list[int] | None,
    from_scene: int | None,
    to_scene: int | None,
    total_scenes: int,
    *,
    default_all: bool,
) -> set[int]:
    result: set[int] = set()
    has_constraint = False
    if explicit_scenes:
        has_constraint = True
        for s in explicit_scenes:
            if 1 <= s <= total_scenes:
                result.add(s)
    if from_scene is not None:
        has_constraint = True
        start = max(1, from_scene)
        end = min(total_scenes, to_scene if to_scene is not None else total_scenes)
        if start <= end:
            result.update(range(start, end + 1))
    if not has_constraint and default_all:
        return set(range(1, total_scenes + 1))
    return result


def _extract_keyword_matches(
    scenes: list[dict[str, Any]],
    text: str,
    keywords: list[str],
    context_chars: int = 55,
    max_per_scene: int = 2,
) -> dict[int, dict[str, Any]]:
    kws = _normalize_terms(keywords)
    if not kws:
        return {}
    pat = re.compile("|".join(re.escape(k) for k in kws))
    by_scene: dict[int, dict[str, Any]] = {}
    for i, sc in enumerate(scenes, 1):
        body = text[sc["span"]["start"]:sc["span"]["end"]].replace("\r\n", "\n").replace("\r", "\n")
        matches = list(pat.finditer(body))
        if not matches:
            continue
        cap = matches if max_per_scene <= 0 else matches[:max_per_scene]
        snippets = []
        for m in cap:
            s, e = m.start(), m.end()
            a, z = max(0, s - context_chars), min(len(body), e + context_chars)
            before = ("…" if a > 0 else "") + body[a:s].replace("\n", " ")
            matched = body[s:e].replace("\n", " ")
            after = body[e:z].replace("\n", " ") + ("…" if z < len(body) else "")
            snippets.append({"before": before, "matched": matched, "after": after})
        by_scene[i] = {
            "match_count": len(matches),
            "snippets": snippets,
            "omitted": max(0, len(matches) - len(snippets)),
        }
    return by_scene


def _build_scene_lead_excerpt(body: str, max_chars: int = 140) -> str:
    flat = " ".join(body.replace("\r\n", "\n").replace("\r", "\n").split())
    if len(flat) <= max_chars:
        return flat
    return flat[:max_chars] + "…"


def simulate_dryrun(
    ledger: dict[str, Any],
    scenes: list[dict[str, Any]],
    text: str,
    target_id: str,
    from_scene: int,
    to_scene: int | None = None,
    change_note: str = "",
    max_hops: int = 3,
    max_snippets: int = 2,
    context_chars: int = 55,
) -> dict[str, Any]:
    """Run a non-judgmental what-if impact simulation on confirmed ledger metadata."""
    nodes = ledger["nodes"]
    if target_id not in nodes:
        raise KeyError(f"確定項目（{target_id}）が台帳にありません")
    total_scenes = len(scenes)
    if total_scenes < 1:
        raise ValueError("場面がありません")
    if from_scene < 1 or from_scene > total_scenes:
        raise ValueError(f"開始場面（{from_scene}）は 1〜{total_scenes} にしてください")
    eff_to = total_scenes if to_scene is None else to_scene
    if eff_to < from_scene or eff_to > total_scenes:
        raise ValueError(f"終了場面（{eff_to}）は {from_scene}〜{total_scenes} にしてください")

    # Build reverse dependency index: targetId -> [(dependent_id, dep_edge)]
    dependents: dict[str, list[tuple[str, dict[str, Any]]]] = defaultdict(list)
    for nid, node in nodes.items():
        for dep in node["dependsOn"]:
            dependents[dep["targetId"]].append((nid, dep))

    # BFS with scene-set gating and cycle-safe tracking
    initial_scenes = set(range(from_scene, eff_to + 1))
    visited_scenes: dict[str, set[int]] = defaultdict(set)
    visited_scenes[target_id] = set(initial_scenes)

    node_order: list[str] = [target_id]
    min_hop: dict[str, int] = {target_id: 0}
    routes_by_node: dict[str, list[dict[str, Any]]] = defaultdict(list)

    queue: deque[tuple[str, int, set[int], list[str]]] = deque([
        (target_id, 0, set(initial_scenes), [target_id]),
    ])

    while queue:
        u, hop, active_u, path = queue.popleft()
        if hop >= max_hops:
            continue
        for v, dep in dependents.get(u, []):
            edge_scenes = _resolve_scene_set(
                dep.get("scenes"),
                dep.get("fromScene"),
                dep.get("toScene"),
                total_scenes,
                default_all=True,
            )
            next_active = active_u & edge_scenes
            if not next_active:
                continue
            gained = next_active - visited_scenes[v]
            if v != target_id:
                routes_by_node[v].append({
                    "hop": hop + 1,
                    "path": [*path, v],
                    "relation": dep["relation"],
                    "requiredState": dep.get("requiredState"),
                    "note": dep.get("note", ""),
                    "scenes": sorted(next_active),
                })
            if gained:
                if v not in min_hop:
                    node_order.append(v)
                    min_hop[v] = hop + 1
                visited_scenes[v] |= gained
                queue.append((v, hop + 1, gained, [*path, v]))

    pre_change_scenes: set[int] = set()
    scene_reasons: dict[int, list[dict[str, Any]]] = defaultdict(list)
    scene_snippets: dict[int, list[dict[str, Any]]] = defaultdict(list)
    seen_snip_keys: dict[int, set[tuple[str, str, str]]] = defaultdict(set)
    scene_match_counts: dict[int, int] = defaultdict(int)
    scene_omitted_counts: dict[int, int] = defaultdict(int)

    for nid in node_order:
        node = nodes[nid]
        active_set = visited_scenes[nid]
        hop = min_hop[nid]
        primary_path = [target_id] if nid == target_id else routes_by_node[nid][0]["path"]

        kw_hits = _extract_keyword_matches(
            scenes,
            text,
            node["keywords"],
            context_chars=context_chars,
            max_per_scene=max_snippets,
        )
        for sno, hit in sorted(kw_hits.items()):
            if sno in active_set:
                scene_reasons[sno].append({
                    "type": "direct_keyword" if hop == 0 else "dependency_keyword",
                    "nodeId": nid,
                    "nodeLabel": node["label"],
                    "hop": hop,
                    "path": primary_path,
                    "matchCount": hit["match_count"],
                })
                scene_match_counts[sno] += hit["match_count"]
                scene_omitted_counts[sno] += hit["omitted"]
                for snip in hit["snippets"]:
                    key = (snip["before"], snip["matched"], snip["after"])
                    if key not in seen_snip_keys[sno]:
                        seen_snip_keys[sno].add(key)
                        scene_snippets[sno].append({
                            "kind": "keyword",
                            "nodeId": nid,
                            "nodeLabel": node["label"],
                            **snip,
                        })
            elif nid == target_id and sno < from_scene:
                pre_change_scenes.add(sno)

        for premise in node["scenePremises"]:
            p_scenes = _resolve_scene_set(
                premise.get("scenes"),
                premise.get("fromScene"),
                premise.get("toScene"),
                total_scenes,
                default_all=False,
            )
            for sno in sorted(p_scenes & active_set):
                scene_reasons[sno].append({
                    "type": "scene_premise" if hop == 0 else "dependency_premise",
                    "nodeId": nid,
                    "nodeLabel": node["label"],
                    "hop": hop,
                    "path": primary_path,
                    "premiseLabel": premise["label"],
                    "requiredState": premise.get("requiredState"),
                    "note": premise.get("note", ""),
                })
            if nid == target_id:
                for sno in sorted(p_scenes):
                    if sno < from_scene:
                        pre_change_scenes.add(sno)

    impacted_scenes: list[dict[str, Any]] = []
    for sno in sorted(scene_reasons.keys()):
        sc = scenes[sno - 1]
        body = text[sc["span"]["start"]:sc["span"]["end"]]
        snippets = list(scene_snippets[sno])
        excerpt_kind = "keyword"
        if not snippets:
            excerpt_kind = "scene_lead"
            snippets = [{
                "kind": "scene_lead",
                "text": _build_scene_lead_excerpt(body),
            }]
        impacted_scenes.append({
            "scene": sno,
            "reasons": scene_reasons[sno],
            "excerptKind": excerpt_kind,
            "excerpts": snippets,
            "keywordMatchCount": scene_match_counts[sno],
            "keywordOmittedCount": scene_omitted_counts[sno],
        })

    target_node = nodes[target_id]
    overlapping_intervals = [
        iv for iv in target_node["stateIntervals"]
        if iv["fromScene"] <= eff_to and (iv["toScene"] is None or iv["toScene"] >= from_scene)
    ]

    reached_dependents = []
    for nid in node_order[1:]:
        node = nodes[nid]
        first_route = routes_by_node[nid][0]
        reached_dependents.append({
            "id": nid,
            "label": node["label"],
            "kind": node["kind"],
            "category": node["category"],
            "hop": min_hop[nid],
            "relation": first_route["relation"],
            "path": first_route["path"],
            "requiredState": first_route["requiredState"],
            "note": first_route["note"],
            "activeScenes": sorted(visited_scenes[nid]),
        })

    return {
        "target": {
            "id": target_id,
            "label": target_node["label"],
            "kind": target_node["kind"],
            "category": target_node["category"],
            "keywords": target_node["keywords"],
        },
        "window": {
            "fromScene": from_scene,
            "toScene": eff_to,
            "totalScenes": total_scenes,
        },
        "changeNote": change_note.strip(),
        "maxHops": max_hops,
        "overlappingIntervals": overlapping_intervals,
        "reachedDependents": reached_dependents,
        "preChangeScenes": sorted(pre_change_scenes),
        "impactedSceneCount": len(impacted_scenes),
        "impactedScenes": impacted_scenes,
        "warnings": list(ledger.get("warnings") or []),
    }


def format_dryrun_text(result: dict[str, Any]) -> str:
    """Format simulation result as a neutral Markdown list with excerpts."""
    t = result["target"]
    w = result["window"]
    lines: list[str] = [
        f"# Dry-Run 影響範囲一覧: {t['label']} (`{t['id']}`)",
        "",
        f"- **対象種別**: {KIND_LABEL.get(t['category'], t['category'])}",
        f"- **仮変更の適用区間**: 場面{w['fromScene']}〜場面{w['toScene']}（全 {w['totalScenes']} 場面）",
    ]
    if result["changeNote"]:
        lines.append(f"- **仮変更メモ**: {result['changeNote']}")
    lines.append(f"- **影響候補場面数**: {result['impactedSceneCount']} 場面")
    if result["preChangeScenes"]:
        pre_txt = ", ".join(f"場面{s}" for s in result["preChangeScenes"])
        lines.append(f"- **変更時点より前の参考言及**: {pre_txt}（変更区間外）")

    load_notes = result.get("warnings") or []
    if load_notes:
        # Items / dependsOn entries left out by the confirmed-only gate are not part of this list; say so explicitly.
        lines.extend(["", f"## 台帳読み込み時に除外した記述（{len(load_notes)} 件）",
                      "以下は試算に含めていません（参照切れ・非確定参照の dependsOn など）。"])
        lines.extend(f"- {n}" for n in load_notes)

    if result["overlappingIntervals"]:
        lines.extend(["", "## 変更区間と重なる登録済み状態区間"])
        for iv in result["overlappingIntervals"]:
            to_txt = f"場面{iv['toScene']}" if iv["toScene"] is not None else "末尾"
            note_txt = f" — {iv['note']}" if iv["note"] else ""
            lines.append(f"- `{iv['state']}`（場面{iv['fromScene']}〜{to_txt}）{note_txt}")

    if result["reachedDependents"]:
        lines.extend(["", "## 依存関係で波及した設定項目"])
        for dep in result["reachedDependents"]:
            rel_txt = RELATION_LABEL.get(dep["relation"], dep["relation"])
            path_txt = " -> ".join(dep["path"])
            req_txt = f" / 前提状態: `{dep['requiredState']}`" if dep["requiredState"] else ""
            note_txt = f" — {dep['note']}" if dep["note"] else ""
            lines.append(
                f"- **{dep['label']}** (`{dep['id']}`, hop={dep['hop']}, 関係={rel_txt}{req_txt}, 経路=`{path_txt}`){note_txt}"
            )

    lines.extend(["", "## 影響を受ける場面の一覧と抜粋"])
    if not result["impactedScenes"]:
        lines.append("該当する影響候補場面はありません。")
        return "\n".join(lines) + "\n"

    for sc in result["impactedScenes"]:
        reason_labels: list[str] = []
        for r in sc["reasons"]:
            if r["type"] == "direct_keyword":
                reason_labels.append(f"直接一致（`{r['nodeId']}`: {r['matchCount']}回）")
            elif r["type"] == "dependency_keyword":
                path_txt = " -> ".join(r["path"])
                reason_labels.append(f"依存語一致（`{path_txt}`: {r['matchCount']}回）")
            elif r["type"] == "scene_premise":
                reason_labels.append(f"場面前提（`{r['nodeId']}`: {r['premiseLabel']}）")
            else:
                path_txt = " -> ".join(r["path"])
                reason_labels.append(f"依存前提（`{path_txt}`: {r['premiseLabel']}）")
        lines.append(f"### 場面{sc['scene']} — {' / '.join(reason_labels)}")
        for ex in sc["excerpts"]:
            if ex["kind"] == "keyword":
                lines.append(
                    f"- [{ex['nodeLabel']}] {ex['before']}【{ex['matched']}】{ex['after']}"
                )
            else:
                lines.append(f"- [場面冒頭抜粋（語句一致なし・前提波及）] {ex['text']}")
        if sc["keywordOmittedCount"] > 0:
            lines.append(f"- （この場面の他 {sc['keywordOmittedCount']} 箇所の語句一致は省略）")

    return "\n".join(lines) + "\n"


def format_items_list(ledger: dict[str, Any]) -> str:
    lines = ["Confirmed ledger items:"]
    for nid, node in ledger["nodes"].items():
        cat = KIND_LABEL.get(node["category"], node["category"])
        lines.append(
            f"  {nid:22s} [{cat}] {node['label']} "
            f"(intervals={len(node['stateIntervals'])}, deps={len(node['dependsOn'])}, premises={len(node['scenePremises'])})"
        )
    return "\n".join(lines) + "\n"


def generate_trial_id(now: datetime | None = None) -> str:
    """Generate a sortable, collision-resistant execution ID for a dry-run trial."""
    dt = now if now is not None else datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return f"{dt.strftime('%Y%m%dT%H%M%SZ')}-{secrets.token_hex(3)}"


def build_trial_log_record(
    result: dict[str, Any],
    *,
    ledger: str,
    work: str | None = None,
    scenes_dir: str | None = None,
    trial_id: str | None = None,
    executed_at: str | None = None,
) -> dict[str, Any]:
    """Build one neutral JSONL execution log entry from a simulation result."""
    now = datetime.now(timezone.utc)
    return {
        "schemaVersion": "1.0",
        "trialId": trial_id or generate_trial_id(now),
        "executedAt": executed_at or now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "ledger": ledger,
        "work": work,
        "scenesDir": scenes_dir,
        "targetItemId": result["target"]["id"],
        "targetItemLabel": result["target"]["label"],
        "fromScene": result["window"]["fromScene"],
        "toScene": result["window"]["toScene"],
        "totalScenes": result["window"]["totalScenes"],
        "changeNote": result["changeNote"],
        "impactedSceneCount": result["impactedSceneCount"],
        "impactedScenes": [sc["scene"] for sc in result["impactedScenes"]],
    }


def append_trial_log(log_path: Path, record: dict[str, Any]) -> None:
    """Append one JSONL record to `log_path` without modifying prior lines."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        description="Dry-Run impact simulator for author-confirmed characters.yaml (Stage 1)."
    )
    ap.add_argument("--ledger", required=True, help="Path to characters.yaml ledger")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--work", help="Work ID under --data-root (e.g. 000148_000751)")
    src.add_argument("--scenes-dir", help="Directory containing 1-scene=1-file *.txt files")
    ap.add_argument("--data-root", default=str(DEFAULT_DATA_ROOT), help="Viewer data directory")
    ap.add_argument("--item", help="Target confirmed item ID to hypothetically change")
    ap.add_argument("--from-scene", type=int, help="1-based scene number where the hypothetical change starts")
    ap.add_argument("--to-scene", type=int, default=None, help="1-based ending scene number (defaults to last scene)")
    ap.add_argument("--change", default="", help="Optional description of the hypothetical change")
    ap.add_argument("--max-hops", type=int, default=3, help="Maximum reverse-dependency traversal depth (default: 3)")
    ap.add_argument("--max-snippets", type=int, default=2, help="Max keyword snippets per scene (0 = unlimited)")
    ap.add_argument("--context-chars", type=int, default=55, help="Context characters around matched keyword")
    ap.add_argument("--format", choices=("text", "json"), default="text", help="Output format")
    ap.add_argument("-o", "--output", default=None, help="Write output to file instead of stdout")
    ap.add_argument("--log", default=None, help="Append one JSONL execution record to PATH")
    ap.add_argument("--list-items", action="store_true", help="List confirmed item IDs and exit")
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    ledger_path = Path(args.ledger)
    if not ledger_path.is_file():
        print(f"Error: ledger file not found: {ledger_path}", file=sys.stderr)
        return 2

    try:
        ledger = load_dryrun_ledger(ledger_path)
    except Exception as exc:
        print(f"Error loading ledger: {exc}", file=sys.stderr)
        return 2

    if args.list_items:
        out_txt = format_items_list(ledger)
        if args.output:
            Path(args.output).write_text(out_txt, encoding="utf-8")
        else:
            print(out_txt, end="")
        return 0

    if not args.item or args.from_scene is None:
        print("Error: --item and --from-scene are required unless --list-items is specified.", file=sys.stderr)
        return 2

    try:
        if args.work:
            text, scenes = load_work_scenes(args.work, Path(args.data_root))
        else:
            text, scenes = load_scenes_from_dir(Path(args.scenes_dir))
    except Exception as exc:
        print(f"Error loading scenes: {exc}", file=sys.stderr)
        return 2

    if args.item not in ledger["nodes"]:
        avail = ", ".join(ledger["nodes"].keys())
        print(f"Error: confirmed item '{args.item}' not found. Available: {avail}", file=sys.stderr)
        return 2

    try:
        result = simulate_dryrun(
            ledger=ledger,
            scenes=scenes,
            text=text,
            target_id=args.item,
            from_scene=args.from_scene,
            to_scene=args.to_scene,
            change_note=args.change,
            max_hops=args.max_hops,
            max_snippets=args.max_snippets,
            context_chars=args.context_chars,
        )
    except Exception as exc:
        print(f"Error running simulation: {exc}", file=sys.stderr)
        return 2

    if args.format == "json":
        out_txt = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    else:
        out_txt = format_dryrun_text(result)

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(out_txt, encoding="utf-8")
    else:
        print(out_txt, end="")

    if args.log:
        try:
            record = build_trial_log_record(
                result,
                ledger=str(ledger_path),
                work=args.work,
                scenes_dir=args.scenes_dir,
            )
            append_trial_log(Path(args.log), record)
        except Exception as exc:
            print(f"Error writing execution log: {exc}", file=sys.stderr)
            return 2

    return 0


if __name__ == "__main__":
    # Piped/redirected stdio defaults to cp932 on Japanese Windows; emit UTF-8.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())

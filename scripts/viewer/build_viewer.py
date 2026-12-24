"""Viewer production version: one self-contained HTML page per work (no external files, no network).

Tabs: 物語構造 (scene list + scene text) / 設定台帳 (author-confirmed ledger + parasitic foreshadowing threads & inventory + machine annotations) / 自動診断の指摘.
Step 3 staged unfreeze (2026-11-28): quote_bracket flags that stay unmatched after re-joining adjacent scenes are shown by default as 確定;
move_destination_mismatch / place_conflict / off_stage_speaker / pov_contamination are 候補 and awase_* are 観察 (both behind the switch).
Step 4 extension (2026-12-01): Sasae parasitic foreshadowing threads (chronological excerpts) and quiet stale-item inventory list from author-confirmed `characters.yaml` (no auto-warnings, no unconfirmed candidates).
Display only: reads nishiki diagnose JSON, merged annotations, and author-confirmed ledger as they are; no judging logic here.

usage: python build_viewer.py <work_id> <out.html> [--data-root DIR] [--ledger PATH] [--stale-scenes N] [--show-pov-candidates]
"""
import html
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import arbitration  # noqa: E402
import build_items  # noqa: E402
from text_align import align_text_to_scene_spans  # noqa: E402

E = html.escape
TITLES = {
    "000148_000751": "夏目漱石『二百十日』", "000129_000689": "森鴎外『山椒大夫』（抜粋）", "000035_000301": "太宰治『人間失格』（抜粋）",
    "000050_003586": "泉鏡花『草迷宮』（抜粋）", "000081_000456": "宮沢賢治『銀河鉄道の夜』（抜粋）", "001383_056643": "谷崎潤一郎『少年』（抜粋）",
    "001798_056779": "梅崎春生『ボロ家の春秋』（抜粋）", "001801_001786": "山川方夫『他人の夏』（抜粋）", "001875_059897": "壺井栄『雑居家族』（抜粋）",
    "000119_001738": "中島敦『弟子』",
}
RULE_LABEL = {
    "move_destination_mismatch": "場所のつながり（移動先）", "place_conflict": "場所のつながり（同時刻）", "pov_contamination": "視点の混ざり",
    "quote_bracket": "かぎ括弧", "off_stage_speaker": "話者の居場所", "awase_detachment": "語りの温度差", "awase_irony": "語りの温度差",
}
SETTING_CATEGORY_LABEL = {
    "item": "道具・小道具", "location": "場所", "term": "用語・設定", "event": "出来事", "motif": "モチーフ", "other": "その他",
}
STATE_LABEL = {"open": "未回収", "resolved": "回収済み", "shelved": "保留"}
VALID_STATES = {"open", "resolved", "shelved"}
VALID_CATEGORIES = set(SETTING_CATEGORY_LABEL.keys())


# Japanese wording for nishiki's bracket diagnostic codes that build_items leaves in its claim text (display only).
QUOTE_KIND_LABEL = {
    "unclosed_recovered": "閉じ括弧が無いまま、行頭で次の「が始まっている形",
    "mismatched_closer": "開き括弧と閉じ括弧の種類が合わない形",
}


def read_title(d: Path) -> str:
    """Title stored by `viewer_cli.py import --title` (<work>/title.txt, first line); "" when absent or blank. Display only."""
    p = d / "title.txt"
    if not p.is_file():
        return ""
    lines = p.read_text(encoding="utf-8").removeprefix("﻿").splitlines()
    return lines[0].strip() if lines else ""


def marker_wording(s: str) -> str:
    """build_items marks the flagged range with 【】 and its claim/label texts refer to 【】. The page shows that range with
    a highlight (<mark>) instead, so the page wording refers to the highlight (display only; items keep 【】)."""
    return s.replace("（【】が", "（印を付けた部分が").replace("【】の", "印を付けた")


def para(t):
    norm = t.replace("\r\n", "\n").replace("\r", "\n")
    return "".join(f"<p>{E(x)}</p>" for x in norm.split("\n") if x.strip())


def para_marked(pre: str, mid: str, post: str) -> str:
    """Render (pre, mid, post) into <p> paragraphs, highlighting only `mid` with <mark> inside each <p>."""
    pre_n = pre.replace("\r\n", "\n").replace("\r", "\n")
    mid_n = mid.replace("\r\n", "\n").replace("\r", "\n")
    post_n = post.replace("\r\n", "\n").replace("\r", "\n")
    full = pre_n + mid_n + post_n
    m_start = len(pre_n)
    m_end = m_start + len(mid_n)
    out = []
    pos = 0
    for line in full.split("\n"):
        line_end = pos + len(line)
        if line.strip():
            ov_s = max(pos, m_start)
            ov_e = min(line_end, m_end)
            if ov_s < ov_e:
                a = ov_s - pos
                b = ov_e - pos
                out.append(f"<p>{E(line[:a])}<mark>{E(line[a:b])}</mark>{E(line[b:])}</p>")
            else:
                out.append(f"<p>{E(line)}</p>")
        pos = line_end + 1
    return "".join(out)


def _marked_window(rule: str, basis: dict | None) -> tuple[int, int] | None:
    """(before, after) context window matching build_items.marked(), or None for rules that do not use marked()."""
    if rule == "pov_contamination":
        return (300, 300)
    if rule == "off_stage_speaker":
        return (500, 300)
    if rule == "quote_bracket":
        kind = (basis or {}).get("kind", "")
        if kind == "unclosed_at_eof":
            return (200, 1200)
        if kind == "stray_closer":
            return (1200, 200)
        return (600, 600)
    return None


def _safe_dom_id(raw: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", str(raw))


def _normalize_terms(raw_list) -> list[str]:
    uniq = []
    for item in raw_list or []:
        if not isinstance(item, str):
            continue
        t = item.strip()
        if t and t not in uniq:
            uniq.append(t)
    uniq.sort(key=len, reverse=True)
    return uniq


def _normalize_scene_num(val) -> int | None:
    if isinstance(val, int) and not isinstance(val, bool) and val >= 1:
        return val
    return None


def load_author_ledger(path: Path) -> dict:
    """Load author-confirmed (`status == 'confirmed'`) characters, setting entries, and parasitic foreshadowings.

    Any `candidate`, `rejected`, or unconfirmed items are strictly ignored so auto-extracted candidates never appear.
    """
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise ValueError(f"Invalid ledger YAML mapping: {path}")

    characters = []
    entries = []
    foreshadowings = []
    seen_chars = set()
    seen_entries = set()
    seen_fs = set()

    for c in doc.get("characters") or []:
        if not isinstance(c, dict) or c.get("status") != "confirmed":
            continue
        cid = str(c.get("id", "")).strip()
        name = str(c.get("name", "")).strip()
        if not cid or not name or cid in seen_chars:
            continue
        seen_chars.add(cid)
        aliases = [a for a in _normalize_terms(c.get("aliases")) if a != name]
        characters.append({
            "id": cid,
            "name": name,
            "aliases": aliases,
            "summary": str(c.get("summary") or "").strip(),
            "role": str(c.get("role") or "").strip(),
        })
        pronouns = _normalize_terms(c.get("pronouns"))
        if pronouns:  # words that refer to the character as a subject in narration (scene annotation candidates only)
            characters[-1]["pronouns"] = pronouns

        for f in c.get("foreshadowings") or []:
            if not isinstance(f, dict):
                continue
            f_status = f.get("status", "confirmed")
            if f_status != "confirmed":
                continue
            fid = str(f.get("id", "")).strip()
            label = str(f.get("label", "")).strip()
            if not fid or not label or fid in seen_fs:
                continue
            seen_fs.add(fid)
            kws = _normalize_terms(f.get("keywords")) or [label]
            state = f.get("state") if f.get("state") in VALID_STATES else "open"
            foreshadowings.append({
                "id": fid,
                "label": label,
                "sourceKind": "character",
                "hostId": cid,
                "hostName": name,
                "hostCategory": "character",
                "keywords": kws,
                "state": state,
                "note": str(f.get("note") or "").strip(),
                "plantedScene": _normalize_scene_num(f.get("plantedScene")),
                "resolvedScene": _normalize_scene_num(f.get("resolvedScene")),
            })

    for e in doc.get("entries") or []:
        if not isinstance(e, dict) or e.get("status") != "confirmed":
            continue
        eid = str(e.get("id", "")).strip()
        name = str(e.get("name", "")).strip()
        if not eid or not name or eid in seen_entries:
            continue
        seen_entries.add(eid)
        category = e.get("category") if e.get("category") in VALID_CATEGORIES else "other"
        aliases = [a for a in _normalize_terms(e.get("aliases")) if a != name]
        fs_raw = e.get("foreshadowing")
        is_fs = fs_raw is True or isinstance(fs_raw, dict)
        entries.append({
            "id": eid,
            "name": name,
            "category": category,
            "aliases": aliases,
            "summary": str(e.get("summary") or "").strip(),
            "relatedCharacterIds": [str(r) for r in (e.get("relatedCharacterIds") or []) if isinstance(r, str) and r.strip()],
            "isForeshadowing": is_fs,
        })
        if not is_fs or eid in seen_fs:
            continue
        seen_fs.add(eid)
        cfg = fs_raw if isinstance(fs_raw, dict) else {}
        explicit_kws = _normalize_terms(cfg.get("keywords"))
        kws = explicit_kws if explicit_kws else _normalize_terms([name, *aliases])
        state = cfg.get("state") if cfg.get("state") in VALID_STATES else "open"
        foreshadowings.append({
            "id": eid,
            "label": name,
            "sourceKind": "entry",
            "hostId": eid,
            "hostName": name,
            "hostCategory": category,
            "keywords": kws or [name],
            "state": state,
            "note": str(cfg.get("note") or "").strip(),
            "plantedScene": _normalize_scene_num(cfg.get("plantedScene")),
            "resolvedScene": _normalize_scene_num(cfg.get("resolvedScene")),
        })

    return {"characters": characters, "entries": entries, "foreshadowings": foreshadowings}


def load_scene_annotations(path: Path) -> tuple[dict, set]:
    """Author-confirmed scene annotations of the ledger ({1-based scene: entry}) and every character name / alias in the
    ledger whatever its status (machine candidates with these names are not proposed again)."""
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        return {}, set()
    out = {}
    for a in doc.get("sceneAnnotations") or []:
        if isinstance(a, dict) and isinstance(a.get("scene"), int) and not isinstance(a["scene"], bool):
            out[a["scene"]] = a
    names = set()
    for c in doc.get("characters") or []:
        if isinstance(c, dict):
            names.update(t for t in [c.get("name"), *(c.get("aliases") or [])] if isinstance(t, str) and t.strip())
    return out, names


MOVE_KIND_LABEL = {"to": "へ", "from": "を出る"}


def extract_scene_excerpts(scenes: list, text: str, keywords: list[str], context_chars: int = 55, max_per_scene: int = 2) -> list[dict]:
    """Return chronological (1-based scene order) context snippets where any keyword matches."""
    kws = _normalize_terms(keywords)
    if not kws:
        return []
    pat = re.compile("|".join(re.escape(k) for k in kws))
    results = []
    for i, sc in enumerate(scenes):
        body = text[sc["span"]["start"]:sc["span"]["end"]].replace("\r\n", "\n").replace("\r", "\n")
        matches = list(pat.finditer(body))
        if not matches:
            continue
        snippets = []
        windows = []
        for m in matches[:max_per_scene]:
            s, e = m.start(), m.end()
            a, z = max(0, s - context_chars), min(len(body), e + context_chars)
            before = ("…" if a > 0 else "") + body[a:s].replace("\n", " ")
            matched = body[s:e].replace("\n", " ")
            after = body[e:z].replace("\n", " ") + ("…" if z < len(body) else "")
            snippets.append((before, matched, after))
            windows.append([a, z])
        display, shown = _merge_snippet_windows(body, windows, matches)
        results.append({
            "scene": i + 1,
            "match_count": len(matches),
            "snippets": snippets,
            "omitted": max(0, len(matches) - len(snippets)),
            # Display only: overlapping windows are merged into one excerpt, and every match inside it is highlighted.
            "display": display,
            "display_omitted": max(0, len(matches) - shown),
        })
    return results


def _merge_snippet_windows(body: str, windows: list, matches: list) -> tuple[list, int]:
    """Merge overlapping/touching excerpt windows; return ([[(text, is_kw), ...], ...], number of matches shown)."""
    merged = []
    for a, z in sorted(windows):
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], z)
        else:
            merged.append([a, z])
    display, shown = [], 0
    for a, z in merged:
        segs, cur = [], a
        if a > 0:
            segs.append(("…", False))
        for m in matches:
            if m.start() < a or m.end() > z:
                continue
            shown += 1
            if m.start() > cur:
                segs.append((body[cur:m.start()].replace("\n", " "), False))
            segs.append((body[m.start():m.end()].replace("\n", " "), True))
            cur = m.end()
        if z > cur:
            segs.append((body[cur:z].replace("\n", " "), False))
        if z < len(body):
            segs.append(("…", False))
        display.append(segs)
    return display, shown


def build_inventory_list(foreshadowings: list[dict], total_scenes: int, stale_scenes: int = 5) -> list[dict]:
    """Return quiet inventory items for `open` foreshadowings not touched for >= stale_scenes (or never mentioned)."""
    items = []
    for idx, fs in enumerate(foreshadowings):
        if fs.get("state") != "open":
            continue
        excerpts = fs.get("excerpts") or []
        if excerpts:
            last_scene = excerpts[-1]["scene"]
        elif fs.get("plantedScene"):
            last_scene = fs["plantedScene"]
        else:
            last_scene = None
        gap = None if last_scene is None else max(0, total_scenes - last_scene)
        if last_scene is None or stale_scenes <= 0 or (gap is not None and gap >= stale_scenes):
            items.append({
                "id": fs["id"],
                "label": fs["label"],
                "hostLabel": _host_label(fs),
                "last_scene": last_scene,
                "gap": gap,
                "note": fs.get("note", ""),
                "_order": idx,
            })
    items.sort(key=lambda it: (0 if it["last_scene"] is None else 1, -(it["gap"] if it["gap"] is not None else 0), it["_order"]))
    for it in items:
        it.pop("_order", None)
    return items


def _host_label(fs: dict) -> str:
    if fs.get("sourceKind") == "character":
        return f"人物：{fs['hostName']}"
    cat = SETTING_CATEGORY_LABEL.get(fs.get("hostCategory", "other"), "設定")
    return f"{cat}：{fs['hostName']}"


def _render_snippets_html(excerpts: list[dict], planted_scene: int | None = None, resolved_scene: int | None = None) -> str:
    if not excerpts:
        return '<p class="note">対象本文の中に登録語の一致はまだ見つかっていません。</p>'
    rows = []
    for ex in excerpts:
        sno = ex["scene"]
        badges = []
        if planted_scene == sno:
            badges.append('<span class="role-tag">張り</span>')
        if resolved_scene == sno:
            badges.append('<span class="role-tag">回収</span>')
        if ex.get("display"):
            snip_html = "".join(
                '<div class="snip">' + "".join(f'<mark class="kw">{E(t)}</mark>' if kw else E(t) for t, kw in segs) + "</div>"
                for segs in ex["display"]
            )
            omitted = ex.get("display_omitted", ex["omitted"])
        else:
            snip_html = "".join(
                f'<div class="snip">{E(b)}<mark class="kw">{E(m)}</mark>{E(a)}</div>'
                for b, m, a in ex["snippets"]
            )
            omitted = ex["omitted"]
        more = f'<div class="ev">（この場面の他 {omitted} 箇所は省略）</div>' if omitted else ""
        rows.append(
            f'<li><div class="th-head"><button type="button" class="scene-link" onclick="jumpScene({sno})">場面{sno}</button>'
            f'{"".join(badges)}<span class="meta">一致 {ex["match_count"]} 回</span></div>{snip_html}{more}</li>'
        )
    return f'<ol class="thread">{"".join(rows)}</ol>'


OPEN = {"「": "S", "『": "D"}
CLOSE = {"」": "S", "』": "D"}


def pair_brackets(text):
    """Plain stack pairing over the whole work text (no line-start recovery, unlike diagnose). Returns (opener->closer, closer->opener).
    A closer matches the innermost open bracket of its kind; brackets opened above it are implicitly closed by it (as in diagnose)."""
    stack, o2c, c2o = [], {}, {}
    for i, ch in enumerate(text):
        if ch in OPEN:
            stack.append((OPEN[ch], i))
        elif ch in CLOSE:
            k = CLOSE[ch]
            idx = next((j for j in range(len(stack) - 1, -1, -1) if stack[j][0] == k), None)
            if idx is None:
                continue
            while len(stack) > idx:
                _, o = stack.pop()
                o2c[o] = i
                c2o[i] = o
    return o2c, c2o


def _line_start(text, pos):
    i = pos
    while i > 0:
        c = text[i - 1]
        if c == "\n":
            return True
        if not c.isspace():
            return False
        i -= 1
    return False


def find_multipara_quote_positions(text, min_chain_paras=3):
    """Display-layer only (D2). Opener positions of 「 that diagnose reports as unclosed_* but that belong to a multi-paragraph quotation chain
    (every paragraph starts with 「, only the last closes) of >= min_chain_paras paragraphs. Same push-down rule as zero_anaphora.rs segment():
    with the stack == [「] a line-start 「 recovers the open one. A step is valid only if the recovered 「 is at line start, its line does not end
    with 」, and no unmatched ）/) lies between it and the next 「 (typo guards). Chains broken by a closed line are not joined."""
    stack, steps = [], []  # steps: (recovered_open, next_open)
    for i, ch in enumerate(text):
        if stack:
            if ch in OPEN:
                if ch == "「" and len(stack) == 1 and stack[0][0] == "S" and _line_start(text, i):
                    o = stack[0][1]
                    nl = text.rfind("\n", 0, i)
                    if nl > o:
                        steps.append((o, i))
                        stack = [("S", i)]
                        continue
                stack.append((OPEN[ch], i))
            elif ch in CLOSE:
                k = CLOSE[ch]
                idx = next((j for j in range(len(stack) - 1, -1, -1) if stack[j][0] == k), None)
                if idx is not None:
                    del stack[idx:]
        elif ch in OPEN:
            stack.append((OPEN[ch], i))

    def valid(o, nxt):
        if o > 0 and not _line_start(text, o):
            return False
        eol = text.find("\n", o)
        if text[o : eol if eol >= 0 else len(text)].rstrip().endswith("」"):
            return False
        depth = 0
        for c in text[o:nxt]:
            if c in "（(":
                depth += 1
            elif c in "）)":
                if depth == 0:
                    return False
                depth -= 1
        return True

    out, run = set(), []
    for t in range(len(steps) + 1):
        ok = t < len(steps) and valid(*steps[t])
        if run and not (ok and steps[t][0] == run[-1][1]):
            if len(run) >= min_chain_paras - 1:
                out.update(r[0] for r in run)
            run = []
        if ok:
            run.append(steps[t])
    return out


def scene_of(scenes, pos):
    for i, sc in enumerate(scenes):
        if sc["span"]["start"] <= pos < sc["span"]["end"] + 1:
            return i
    return None


def rejoin_closed(text, scenes, o2c, c2o, span):
    """True when the quote_bracket span is only an artefact of the scene cut: its partner bracket lies in the NEXT (unclosed) / PREVIOUS (stray closer)
    scene when the whole scene sequence is paired. Otherwise False (kept as a finding)."""
    pos, kind = span["start"], span["basis"]["kind"]
    ch = text[pos] if pos < len(text) else ""
    if kind.startswith("unclosed") and ch in OPEN and pos in o2c:
        a, b = scene_of(scenes, pos), scene_of(scenes, o2c[pos])
    elif kind == "stray_closer" and ch in CLOSE and pos in c2o:
        a, b = scene_of(scenes, c2o[pos]), scene_of(scenes, pos)
    else:
        return False
    return a is not None and b is not None and b - a == 1


def long_quote_across_scenes(text, scenes, o2c, c2o, span):
    """Display-layer only (B2-5). True when the quote_bracket span pairs with a bracket 2-5 scenes away over the whole text and no bracket
    of the same kind lies between them: one long quotation cut by scene boundaries. The caller demotes it to candidate (ref kept)."""
    pos, kind = span["start"], span["basis"].get("kind", "")
    ch = text[pos] if pos < len(text) else ""
    if kind.startswith("unclosed") and ch in OPEN and pos in o2c:
        o, c, k = pos, o2c[pos], OPEN[ch]
    elif kind == "stray_closer" and ch in CLOSE and pos in c2o:
        o, c, k = c2o[pos], pos, CLOSE[ch]
    else:
        return False
    a, b = scene_of(scenes, o), scene_of(scenes, c)
    if a is None or b is None or not 2 <= b - a <= 5:
        return False
    return not any(OPEN.get(x) == k or CLOSE.get(x) == k for x in text[o + 1:c])


STATS = {}


def build(work: str, data_root=None, ledger_path=None, stale_scenes: int = 5, editable: bool = False,
          show_pov_candidates: bool = False, negative_ledger_path=None, state_ledger_path=None) -> str:
    """editable=True adds the 「編集」 tab (viewer_editor) for `viewer_cli.py serve`; the default output is unchanged.

    pov_contamination is dormant by default (D3, display only): its flags are not shown, and their count and refs are kept in
    STATS[work]["pov_suppressed"] / ["pov_suppressed_refs"]. show_pov_candidates=True lists them as candidates again.
    """
    data_dir = Path(data_root) if data_root is not None else HERE / "data"
    d = data_dir / work
    # Align raw UTF-8 line endings with diagnose.json scene spans (handles both LF and CRLF mismatches).
    raw_text = (d / "text.txt").read_bytes().decode("utf-8")
    diag = json.loads((d / "diagnose.json").read_text(encoding="utf-8"))
    ann = json.loads((d / "annotations.json").read_text(encoding="utf-8"))
    chars = json.loads((d / "characters.json").read_text(encoding="utf-8"))
    nm = build_items.names(chars)
    # Display only: a character with no registered name is shown by a placeholder; the id stays as auxiliary text (title).
    # build_items.names() and its claim texts (used by the measurement items) are unchanged.
    unnamed = [c["id"] for c in chars if nm[c["id"]] == c["id"]]
    shown_nm = dict(nm)
    for k, cid in enumerate(unnamed, 1):
        shown_nm[cid] = f"名称未登録の人物{k if len(unnamed) > 1 else ''}"

    def person(cid):
        label = E(str(shown_nm.get(cid, cid)))
        return f'<span title="id: {E(cid)}">{label}</span>' if cid in unnamed else label

    def fact_object(obj):
        """`[category] <character id>: text` (STATE_CHANGED) shows the character's name in place of the id."""
        m = re.match(r"(\[\w+\] )(\w+)(: .*)", obj, re.DOTALL)
        if m and m.group(2) in shown_nm:
            return E(m.group(1)) + person(m.group(2)) + E(m.group(3))
        m = re.match(r"(\[\w+\] )relation_to_(\w+)(: .*)", obj, re.DOTALL)
        if m and m.group(2) in shown_nm:
            return E(m.group(1)) + person(m.group(2)) + "との関係" + E(m.group(3))
        return person(obj)

    def claim_text(claim):
        for code, label in QUOTE_KIND_LABEL.items():
            claim = claim.replace(f"不整合（{code}）", f"不整合（{label}）")
        for cid in unnamed:
            claim = re.sub(rf"(?<![A-Za-z0-9_]){re.escape(cid)}(?![A-Za-z0-9_])", shown_nm[cid], claim)
        return marker_wording(claim)
    scenes = diag["scenes"]
    text = align_text_to_scene_spans(raw_text, scenes)
    title = read_title(d) or TITLES.get(work, work)

    resolved_ledger = Path(ledger_path) if ledger_path is not None else ((d / "characters.yaml") if (d / "characters.yaml").exists() else None)
    author_ledger = load_author_ledger(resolved_ledger) if resolved_ledger is not None else None

    neg_exclusions = None
    neg_path = Path(negative_ledger_path) if negative_ledger_path is not None else (
        (resolved_ledger.parent / "negative_ledger.jsonl") if resolved_ledger is not None else (d / "negative_ledger.jsonl")
    )
    if neg_path.exists():
        import negative_ledger as _nl
        neg_exclusions = _nl.load_exclusions(neg_path, work=work)
        if neg_exclusions.is_empty():
            neg_exclusions = None

    state_stats = None
    st_path = Path(state_ledger_path) if state_ledger_path is not None else (
        (resolved_ledger.parent / "state_ledger.jsonl") if resolved_ledger is not None else (d / "state_ledger.jsonl")
    )
    if st_path.exists():
        import state_ledger as _sl
        try:
            st_sum = _sl.summarize_path(st_path, work=work)
        except _sl.StateLedgerIntegrityError as e:  # a broken log must not block the page or the saving of settings
            st_sum = {"total": 0}
            state_stats = {"error": str(e)}
        if st_sum["total"] > 0:
            state_stats = {k: st_sum[k] for k in (
                "total", "active", "superseded", "by_kind", "by_action",
                "causal_links", "negative_links", "tracked_targets",
            )}

    # --- 物語構造
    # Per scene: the author-confirmed annotation of the ledger (sceneAnnotations) wins per part (present / moves); else the
    # merged machine annotation (annotations.json); else machine-extracted candidates (annotation_suggest), shown as such.
    scene_ann, ledger_names = load_scene_annotations(resolved_ledger) if resolved_ledger is not None else ({}, set())
    conf_names = {c["id"]: c["name"] for c in author_ledger["characters"]} if author_ledger is not None else {}

    def has_machine(i):
        return i < len(ann) and bool(ann[i])

    def reviewed(i, part):
        return part in scene_ann.get(i + 1, {})

    sugg = ann_stats = None
    if editable or any(not has_machine(i) and not (reviewed(i, "present") and reviewed(i, "moves")) for i in range(len(scenes))):
        import annotation_suggest
        sugg = annotation_suggest.suggest(
            text, scenes, author_ledger["characters"] if author_ledger is not None else [], ledger_names,
            negative_exclusions=neg_exclusions,
        )
        ann_stats = {
            "people": sum(1 for p in sugg["people"] if not p["confirmed"]),
            "scenes_with_presence": sum(1 for r in sugg["presence"] if r),
            "moves": sum(len(r) for r in sugg["moves"])}
    sugg_name = {p["key"]: p["name"] for p in sugg["people"]} if sugg else {}

    def conf_person(cid):
        return E(conf_names[cid]) if cid in conf_names else f'<span title="確定以外の人物">{E(cid)}（未確定）</span>'

    def move_text(m, name_of):
        who = name_of(m["subject"]) if m.get("subject") else "人物未定"
        return f'{who}→{E(m["place"])}' if m.get("kind", "to") == "to" else f'{who}：{E(m["place"])}を出る'

    rows = []
    for i, sc in enumerate(scenes):
        a = ann[i] if i < len(ann) else {}
        m = a.get("scene_meta", {})
        auth = scene_ann.get(i + 1, {})
        present = "、".join(person(c) for c in m.get("present_character_ids", []))
        moves = [f"{person(f['subject'])}→{E(str(f['object']))}" for f in a.get("fact_updates", []) if f.get("predicate") == "MOVED_TO"]
        ng = m.get("nagare", {})
        ev = " ".join(x["code"] for x in ng.get("event_top3", [])[:2])
        md = " ".join(x["code"] for x in ng.get("mood_top3", [])[:2])
        body = text[sc["span"]["start"]:sc["span"]["end"]]
        head = body.replace("\r\n", "\n").replace("\r", "\n").strip().replace("\n", " ")[:46]
        extra = ""
        meta = present or "登場人物の登録なし"
        move_line = f'<div>移動の登録：{"、".join(moves) if moves else "なし"}</div>'
        if "present" in auth:
            names = "、".join(conf_person(c) for c in auth.get("present") or [] if isinstance(c, str))
            meta = names or "登場人物なし"
            extra += f'<div>登場人物（作者確定）：{names or "なし"}</div>'
        if "moves" in auth:
            mv = [move_text(x, conf_person) for x in auth.get("moves") or [] if isinstance(x, dict) and x.get("place")]
            move_line = f'<div>移動（作者確定）：{"、".join(mv) if mv else "なし"}</div>'
        if sugg is not None and not has_machine(i):
            cand = []
            if "present" not in auth and sugg["presence"][i]:
                ppl = [x["key"] for x in sugg["presence"][i]]
                shown = [E(sugg_name[k]) + ("" if not k.startswith("cand:") else "＊") for k in ppl[:8]]
                cand.append("言及された人物 " + "・".join(shown) + (f" ほか{len(ppl) - 8}人" if len(ppl) > 8 else ""))
            if "moves" not in auth and sugg["moves"][i]:
                rest = len(sugg["movesExtra"][i])
                cand.append("移動 " + "、".join(move_text(x, lambda k: E(sugg_name.get(k, k))) for x in sugg["moves"][i])
                            + (f" ほか{rest}件" if rest else ""))
            if cand:
                extra += (f'<div><span class="tag">候補</span> 機械抽出（未確認）：{"／".join(cand)}'
                          + ("（＊は台帳に未登録の人物候補）" if "＊" in "".join(cand) else "") + '</div>')
        rows.append(
            f'<details class="scene" id="scene-{i + 1}"><summary><span class="no">場面{i + 1}</span><span class="head">{E(head)}…</span>'
            f'<span class="meta">{meta}</span></summary>'
            f'<div class="sceneinfo">{extra}{move_line}'
            f'<div>出来事コード：{E(ev) or "-"}　気分コード：{E(md) or "-"}</div></div><div class="body">{para(body)}</div></details>'
        )
    structure = f'<p class="note">全{len(scenes)}場面。場面名をクリックすると本文を開きます。</p>' + "".join(rows)

    # --- 設定台帳（作家登録台帳＋伏線スレッド＋棚卸しリスト、および機械注釈の分離表示）
    per = defaultdict(list)
    for i, a in enumerate(ann):
        for f in a.get("fact_updates", []):
            per[f["subject"]].append((i, f))
    machine_items = []
    for c in chars:
        cid = c["id"]
        facts = per.get(cid, [])
        li = "".join(f"<li><span class=\"no\">場面{i + 1}</span>{E(f['predicate'])}：{fact_object(str(f.get('object', '')))}<span class=\"ev\">{E(f.get('evidence', ''))}</span></li>" for i, f in facts)
        alias = "・".join(x for x in c["aliases"][1:]) or ("なし" if cid in unnamed else cid)
        machine_items.append(f'<details class="char"><summary><b>{person(cid)}</b><span class="meta">呼称：{E(alias)}／登録 {len(facts)} 件</span></summary><ul>{li or "<li>登録なし</li>"}</ul></details>')
    machine_body = '<p class="note">注釈として登録された事実だけを並べています（作者が登録した設定ではなく、機械が本文から読み取った記録です）。</p>' + "".join(machine_items)

    fs_stats = None
    if author_ledger is not None:
        fs_list = author_ledger["foreshadowings"]
        for fs in fs_list:
            fs["excerpts"] = extract_scene_excerpts(scenes, text, fs["keywords"])
        inventory = build_inventory_list(fs_list, len(scenes), stale_scenes=stale_scenes)

        cnt_open = sum(1 for f in fs_list if f["state"] == "open")
        cnt_res = sum(1 for f in fs_list if f["state"] == "resolved")
        cnt_shv = sum(1 for f in fs_list if f["state"] == "shelved")
        fs_stats = {"total": len(fs_list), "open": cnt_open, "resolved": cnt_res, "shelved": cnt_shv, "inventory": len(inventory)}

        summary_bar = (
            f'<p class="note">作家本人が確定登録（<code>status: confirmed</code>）した設定台帳の内容です。自動抽出の候補は載せていません。</p>'
            f'<div class="summary-bar"><span>確定人物 <b>{len(author_ledger["characters"])}</b> 件</span>'
            f'<span>確定設定項目 <b>{len(author_ledger["entries"])}</b> 件</span>'
            f'<span>伏線 <b>{len(fs_list)}</b> 件（未回収 {cnt_open}／回収済み {cnt_res}／保留 {cnt_shv}）</span></div>'
        )

        # 棚卸しリスト（静かな一覧のみ。自動警告・強調色・アイコンは使わない）
        if inventory:
            inv_rows = []
            for it in inventory:
                dom_id = f"fs-{_safe_dom_id(it['id'])}"
                last_txt = f"場面{it['last_scene']}" if it["last_scene"] is not None else "本文未出現"
                gap_txt = f"{it['gap']} 場面経過" if it["gap"] is not None else "—"
                inv_rows.append(
                    f'<tr><td><a href="#{dom_id}" class="inv-link" onclick="openFs(\'{dom_id}\');return false;">{E(it["label"])}</a></td>'
                    f'<td>{E(it["hostLabel"])}</td><td>{E(last_txt)}</td><td>{E(gap_txt)}</td>'
                    f'<td>{E(it["note"]) or "—"}</td></tr>'
                )
            inv_table = (
                f'<table class="inv-table"><thead><tr><th>項目</th><th>紐づけ先</th><th>最終言及</th><th>経過</th><th>メモ</th></tr></thead>'
                f'<tbody>{"".join(inv_rows)}</tbody></table>'
            )
        else:
            inv_table = '<p class="note">該当する項目はありません。</p>'

        inventory_html = (
            f'<div class="ledger-block" id="inventory-block"><h2>しばらく触れられていない伏線項目（棚卸しリスト）</h2>'
            f'<p class="note">状態が「未回収」として登録されている項目のうち、最終言及から {stale_scenes} 場面以上経過しているもの（および本文未出現のもの）を静かに並べています。意図的な余韻や保留も含まれるため、警告は出しません。</p>'
            f'{inv_table}</div>'
        )

        # 伏線スレッド（時系列抜粋）
        thread_cards = []
        for fs in fs_list:
            dom_id = f"fs-{_safe_dom_id(fs['id'])}"
            excerpts = fs["excerpts"]
            st = fs["state"]
            if excerpts:
                first_s, last_s = excerpts[0]["scene"], excerpts[-1]["scene"]
                span_txt = f"言及 {len(excerpts)} 場面（場面{first_s}〜{last_s}）" if first_s != last_s else f"言及 1 場面（場面{first_s}）"
            else:
                span_txt = "本文未出現"
            meta_bits = []
            if fs["note"]:
                meta_bits.append(f'<div><b>メモ：</b>{E(fs["note"])}</div>')
            meta_bits.append(f'<div><b>登録語：</b>{E("、".join(fs["keywords"]))}</div>')
            scene_notes = []
            if fs["plantedScene"] is not None:
                scene_notes.append(f"張り登録：場面{fs['plantedScene']}")
            if fs["resolvedScene"] is not None:
                scene_notes.append(f"回収登録：場面{fs['resolvedScene']}")
            if scene_notes:
                meta_bits.append(f'<div>{"　／　".join(scene_notes)}</div>')

            thread_body = _render_snippets_html(excerpts, fs["plantedScene"], fs["resolvedScene"])
            thread_cards.append(
                f'<details class="fs-thread" id="{dom_id}" data-state="{E(st)}">'
                f'<summary><span class="state-pill state-{E(st)}">{E(STATE_LABEL[st])}</span>'
                f'<b>{E(fs["label"])}</b><span class="host-tag">{E(_host_label(fs))}</span>'
                f'<span class="meta">{E(span_txt)}</span></summary>'
                f'<div class="sceneinfo">{"".join(meta_bits)}</div>{thread_body}</details>'
            )
        filter_bar = (
            f'<div id="fs-filter" class="filter-bar">'
            f'<button type="button" class="on" data-state="all" onclick="filterFs(\'all\',this)">すべて ({len(fs_list)})</button>'
            f'<button type="button" data-state="open" onclick="filterFs(\'open\',this)">未回収 ({cnt_open})</button>'
            f'<button type="button" data-state="resolved" onclick="filterFs(\'resolved\',this)">回収済み ({cnt_res})</button>'
            f'<button type="button" data-state="shelved" onclick="filterFs(\'shelved\',this)">保留 ({cnt_shv})</button>'
            f'</div>'
        )
        threads_html = (
            f'<div class="ledger-block" id="foreshadowing-block"><h2>伏線スレッド（時系列抜粋）</h2>'
            f'<p class="note">台帳に寄生登録された伏線ごとに、本文中の関連箇所を場面順に並べています。</p>'
            f'{filter_bar}'
            f'{"".join(thread_cards) if thread_cards else "<p class=note>確定登録された伏線項目はありません。</p>"}</div>'
        )

        # 確定設定項目一覧（DEC-050 H8 合流：人物＋非人物設定の時系列抜粋）
        lore_cards = []
        for ch in author_ledger["characters"]:
            terms = [ch["name"], *ch["aliases"]]
            excerpts = extract_scene_excerpts(scenes, text, terms, context_chars=45, max_per_scene=1)
            alias_txt = "・".join(ch["aliases"]) or "なし"
            desc = f'<div class="sceneinfo">{E(ch["summary"])}</div>' if ch["summary"] else ""
            lore_cards.append(
                f'<details class="char"><summary><span class="host-tag">人物</span><b>{E(ch["name"])}</b>'
                f'<span class="meta">別名：{E(alias_txt)}／登場 {len(excerpts)} 場面</span></summary>'
                f'{desc}{_render_snippets_html(excerpts)}</details>'
            )
        for en in author_ledger["entries"]:
            terms = [en["name"], *en["aliases"]]
            excerpts = extract_scene_excerpts(scenes, text, terms, context_chars=45, max_per_scene=1)
            cat_txt = SETTING_CATEGORY_LABEL.get(en["category"], "その他")
            alias_txt = "・".join(en["aliases"]) or "なし"
            desc = f'<div class="sceneinfo">{E(en["summary"])}</div>' if en["summary"] else ""
            lore_cards.append(
                f'<details class="char"><summary><span class="host-tag">{E(cat_txt)}</span><b>{E(en["name"])}</b>'
                f'<span class="meta">別名：{E(alias_txt)}／登場 {len(excerpts)} 場面</span></summary>'
                f'{desc}{_render_snippets_html(excerpts)}</details>'
            )
        lore_html = (
            f'<div class="ledger-block" id="confirmed-lore-block"><h2>作家登録の設定項目（人物・事物・用語）</h2>'
            f'<p class="note">項目を開くと、登録された名称・別名による本文中の登場履歴を場面順に表示します。</p>'
            f'{"".join(lore_cards) if lore_cards else "<p class=note>確定登録された項目はありません。</p>"}</div>'
        )

        machine_ref_html = (
            f'<details class="machine-ref"><summary><b>機械が本文から読み取った注釈記録（参考・作家登録とは別枠）</b>'
            f'<span class="meta">登場人物 {len(chars)} 件</span></summary>{machine_body}</details>'
        )
        ledger_html = summary_bar + inventory_html + threads_html + lore_html + machine_ref_html
    else:
        ledger_html = machine_body

    # --- 診断の指摘（既定で非表示）。表示の区分けのみ（判定ロジック・items.json は変更しない）
    skipped = []
    neg_excluded_diag = []
    items, _pt, _cp = build_items.build(
        work_filter={work}, scene_base=1, skipped=skipped, data_root=data_dir,
        negative_exclusions=neg_exclusions, excluded_items=neg_excluded_diag,
    )
    unsupported = [s for s in skipped if s["work"] == work]  # rules with no viewer wording (e.g. sycophancy): counted, not shown
    flags = [it for it in items if it["work"] == work and it["stratum"] == "S1"]
    spans = {f"{l['id']}#{k}": s for l in diag["lenses"] for k, s in enumerate(l["spans"])}

    def ctx_html(contexts, item=None):
        win = None
        sp = None
        if item is not None:
            sp = spans.get(item["ref"])
            if sp is not None:
                win = _marked_window(item["rule"], sp.get("basis"))
        parts = []
        for c in contexts:
            quote = None
            if win is not None:
                before, after = win
                s, e = sp["start"], sp["end"]
                a, z = max(0, s - before), min(len(text), e + after)
                pre, mid, post = text[a:s], text[s:e], text[e:z]
                if pre + "【" + mid + "】" + post == c["text"]:
                    quote = para_marked(pre, mid, post)
            if quote is None:
                quote = para(c["text"])
            parts.append(f'<div class="ctxl">{E(marker_wording(c["label"]))}</div><div class="quote">{quote}</div>')
        return "".join(parts)

    def card(n, it, tag, extra=""):
        refs = " ".join(m["ref"] for m in it.get("_members", [it]))
        return f'<article class="flag" data-refs="{E(refs)}"><div class="fh"><span class="no">#{n}</span><span class="tag">{E(tag)}</span><span class="meta">場面{it["scene"] + 1}</span></div><p class="claim">{E(claim_text(it["claim"]))}</p>{extra}{arb_html(it)}{ctx_html(it["context"], it)}</article>'

    def who(it):
        s = arbitration.subject_of(it["rule"], spans[it["ref"]].get("basis"))
        return shown_nm.get(s, s) if s is not None else None

    def arb_html(it):
        """Arbitration note + the original flags of a bundled card (display only; every ref is kept)."""
        ms = it.get("_members")
        if not ms or len(ms) == 1:
            return ""
        names = [w for w in (who(m) for m in ms) if w is not None]
        where = "同じ範囲" if arbitration.same_span([(m, spans[m["ref"]]) for m in ms]) else "同じ場面の隣り合う範囲"
        tail = f"（対象：{'、'.join(names)}）" if names else ""
        note = f'<p class="note">{where}に同じ原因の指摘が {len(ms)} 件あったため、1 件にまとめました{E(tail)}。元の指摘は下の一覧から確認できます。</p>'
        rows, seen_ctx = [], set()
        for m in ms:
            sp = spans[m["ref"]]
            w = who(m)
            new_ctx = [c for c in m["context"] if c["text"] not in seen_ctx]
            seen_ctx.update(c["text"] for c in m["context"])
            rows.append(f'<li style="margin:8px 0"><span class="meta" title="指摘の参照: {E(m["ref"])}">位置 {sp["start"]}–{sp["end"]}{E(" ／ " + w) if w else ""}</span><p class="claim">{E(claim_text(m["claim"]))}</p>{ctx_html(new_ctx, m) if m is not ms[0] else ""}</li>')
        return note + f'<details class="members"><summary>元の指摘 {len(ms)} 件</summary><ol style="padding-left:1.4em;margin:6px 0">{"".join(rows)}</ol></details>'

    # Step 3 sorting (unchanged): 確定 = quote_bracket not closed by re-joining adjacent scenes; 候補 = move/place/off_stage/pov; 観察 = awase_*.
    o2c, c2o = pair_brackets(text)
    mp_positions = find_multipara_quote_positions(text)
    long_refs = set()

    def tier_of(it):
        r = it["rule"]
        if r.startswith("awase_"):
            return "observation"
        if r == "quote_bracket":
            sp = spans[it["ref"]]
            if rejoin_closed(text, scenes, o2c, c2o, sp):
                return "rejoined"
            # D2: multi-paragraph quotation chain (k>=3, typo guards) -> candidate, not deleted (ref kept)
            if sp["basis"].get("kind", "").startswith("unclosed") and sp["start"] in mp_positions:
                return "candidate"
            # B2-5: long quotation cut by 2-5 scene boundaries -> candidate, not deleted (ref kept)
            if long_quote_across_scenes(text, scenes, o2c, c2o, sp):
                long_refs.add(it["ref"])
                return "candidate"
            return "confirmed"
        # D3: pov_contamination is dormant until the diagnose logic is fixed and re-measured (display only, ref kept)
        if r == "pov_contamination" and not show_pov_candidates:
            return "pov_suppressed"
        return "candidate"  # move_destination_mismatch, place_conflict, off_stage_speaker, (opt-in) pov_contamination

    by_tier = {"confirmed": [], "candidate": [], "observation": [], "rejoined": [], "pov_suppressed": []}
    for it in flags:
        by_tier[tier_of(it)].append(it)
    rejoined = by_tier["rejoined"]
    pov_suppressed = by_tier["pov_suppressed"]

    # Arbitration (display only): bundle the same cause at the same place within each tier. See arbitration.py.
    arb_bundles = []

    def arbitrate(tier):
        out = []
        for b in arbitration.bundle([(it, spans[it["ref"]]) for it in by_tier[tier]]):
            members = [it for it, _sp in b]
            out.append(dict(members[0], _members=members))
            arb_bundles.append({"tier": tier, "rule": members[0]["rule"], "scene": members[0]["scene"], "refs": [m["ref"] for m in members]})
        return out

    confirmed, cands, observ = arbitrate("confirmed"), arbitrate("candidate"), arbitrate("observation")
    cards = [card(f"確定{n}", it, "かぎ括弧", '<p class="note">前後の場面を再結合して確認しました（隣り合う場面にまたがる対応は見つからず、括弧は閉じていません）。</p>') for n, it in enumerate(confirmed, 1)]
    GROUPS = [
        ("quote_bracket", "かぎ括弧（複数段落引用の候補）", "複数段落にわたる引用（段落頭のみ「を付ける形式）の可能性があります。確定指摘としては扱いません。"),
        ("quote_bracket_long", "かぎ括弧（複数場面にまたがる長台詞の候補）", "場面の区切りで分かれた長い台詞・語りの可能性があります（対応する括弧が 2〜5 場面先にあり、間に同じ種類の括弧がありません）。確定指摘としては扱いません。"),
        ("move_destination_mismatch", "場所のつながり（移動先）の候補", "場所の記録は機械が本文から読み取った注釈に由来し、移動の読み違いを含みます。確定指摘としては扱いません。"),
        ("place_conflict", "場所のつながり（同時刻）の候補", "場所の記録は機械が本文から読み取った注釈に由来し、時間表現や場所名の読み違いを含みます。確定指摘としては扱いません。"),
        ("off_stage_speaker", "話者の居場所の候補", "話者や登場の読み取りは機械の推定です。確定指摘としては扱いません。"),
        ("pov_contamination", "視点の混ざり（候補）", "一人称の語りや語り手の推測を、別の人物の内面と読んだ可能性が高い種類です。参考情報として畳んでいます。"),
    ]

    def group_of(it):
        return "quote_bracket_long" if it["ref"] in long_refs else it["rule"]

    cand_parts, n_cand = [], 0
    for rule, label, note in GROUPS:
        grp = [it for it in cands if group_of(it) == rule]
        if not grp:
            continue
        n_cand += len(grp)
        cs = []
        for n, it in enumerate(grp, 1):
            extra = ""
            if rule in ("move_destination_mismatch", "place_conflict"):
                extra = '<p class="note">場所の記録は、機械が本文から読み取った注釈に由来します（本文に根拠の文が無い場合があります）。</p>'
            cs.append(card(f"候補{n}", it, label, extra))
        cand_parts.append(f'<details class="grp"><summary><b>{E(label)} {len(grp)}件</b><span class="meta">確定指摘としては扱いません</span></summary><p class="note">{E(note)}</p>{"".join(cs)}</details>')
    obs = [card(f"観察{n}", it, "語りの温度差の観察") for n, it in enumerate(observ, 1)]
    obs_part = ""
    if obs:
        obs_part = f'<details class="grp"><summary><b>語りの温度差の観察 {len(obs)}件</b><span class="meta">違和感の指摘ではありません</span></summary><p class="note">出来事の感情と語り口の温度に差がある場面の観察です。意図的な文体であることが多く、直すべき点とは限りません。</p>{"".join(obs)}</details>'
    n_flags = len(confirmed)
    n_hidden = n_cand + len(obs)
    rj = f"前後の場面を再結合すると括弧が閉じていたため、表示していない指摘が {len(rejoined)} 件あります。" if rejoined else ""
    confirmed_html = f'<p class="note">かぎ括弧の対応の不整合のうち、前後の場面を再結合しても閉じないものだけを確定として表示しています。（確定 {n_flags}件）{E(rj)}</p>' + ("".join(cards) if cards else '<p class="note">確定した指摘はありません。</p>')
    cand_html = "".join(cand_parts) + obs_part
    raw = {t: len(by_tier[t]) for t in ("confirmed", "candidate", "observation")}
    shown = {"confirmed": n_flags, "candidate": n_cand, "observation": len(obs)}
    # まず見る指摘: tier priority (確定 → 候補 → 観察) and the arbitration effect, shown at the top of the tab.
    order = "、".join(f"{lbl} {len([i for i in cands if group_of(i) == r])}件" for r, lbl, _n in GROUPS if any(group_of(i) == r for i in cands))
    first = f"確定 {n_flags} 件です。まず確定の指摘を見てください。" if n_flags else "確定した指摘はありません（まず見るべき指摘は 0 件です）。"
    merged = sum(raw.values()) - sum(shown.values())
    arb_line = f"同じ箇所・同じ原因の重複をまとめた結果、元の指摘 {sum(raw.values())} 件を {sum(shown.values())} 件にしています（まとめた数 {merged} 件）。" if merged else f"同じ箇所・同じ原因の重複はありませんでした（元の指摘 {sum(raw.values())} 件）。"
    low = [s for s in (f"候補 {n_cand} 件（{order}）" if n_cand else "", f"観察 {len(obs)} 件" if obs else "") if s]
    rest = f"{'と'.join(low)}は、確かさが低いため既定では畳んでいます。" if low else "候補・観察はありません。"
    pov_line = f"<br>{E(f'視点の混ざり候補 {len(pov_suppressed)} 件は誤検出が多いため、既定では非表示にしています（--show-pov-candidates を付けると表示します）。')}" if pov_suppressed else ""
    by_rule = "、".join(f"{r} {n}件" for r, n in sorted(Counter(s["rule"] for s in unsupported).items()))
    unsupported_line = f"<br>{E(f'このビューアの表示対象外の指摘が {len(unsupported)} 件あります（{by_rule}）。内容は表示していません。')}" if unsupported else ""
    summary_html = f'<div class="muted" id="arb-summary"><b>まず見る指摘</b><br>{E(first)}<br>{E(rest)}<br>{E(arb_line)}{pov_line}{unsupported_line}</div>'
    STATS[work] = {
        "confirmed": n_flags,
        "rejoin_hidden": len(rejoined),
        "pov_suppressed": len(pov_suppressed),
        "pov_suppressed_refs": [it["ref"] for it in pov_suppressed],
        "candidates": {r: len([i for i in cands if i["rule"] == r]) for r, _l, _n in GROUPS if r != "quote_bracket_long"},
        "candidate_cards": n_cand,
        "unsupported": len(unsupported),
        "unsupported_refs": [s["ref"] for s in unsupported],
        "observation": len(obs),
        "arbitration": {"raw": raw, "shown": shown, "bundles": arb_bundles},
    }
    if fs_stats is not None:
        STATS[work]["foreshadowing"] = fs_stats
    if ann_stats is not None:
        STATS[work]["annotation_candidates"] = ann_stats
    if scene_ann:
        STATS[work]["scene_annotations"] = len(scene_ann)
    if neg_excluded_diag:
        STATS[work]["negative_excluded_diagnostics"] = len(neg_excluded_diag)
    if state_stats is not None:
        STATS[work]["state_ledger"] = state_stats

    css = """
:root{color-scheme:light;--bg:#f6f4ef;--fg:#2b2620;--muted:#6c6358;--card:#fffdf8;--line:#dfd8cb;--line2:#e6dfd1;--row:#ece5d8;--quote:#fcfaf4;
--tag:#f1ede4;--tag-fg:#5c5346;--role:#ebe5d8;--strong:#524a40;--ctl-bg:#fff;--ctl-line:#8c8273;--on-bg:#2b2620;--on-fg:#fff;--fon-bg:#524a40;--fon-fg:#fff;
--mark:#ffe58f;--mark-fg:#2b2620;--kw:#f2e4b5;--accent:#c9a61a;--box:#fbf9f3;--dash:#c8bfb0;--uline:#b8ae9e;
--open-bg:#e8edf2;--open-fg:#334155;--res-bg:#e6efe8;--res-fg:#2f5233;--shv-bg:#efeae1;--shv-fg:#6c6358}
@media screen and (prefers-color-scheme:dark){:root{color-scheme:dark;--bg:#1c1a17;--fg:#e8e2d6;--muted:#a89f92;--card:#25221e;--line:#3a352e;--line2:#36312a;--row:#36312a;--quote:#211f1b;
--tag:#332e27;--tag-fg:#cfc6b6;--role:#3a342c;--strong:#d4ccbf;--ctl-bg:#2a2621;--ctl-line:#8a8072;--on-bg:#e8e2d6;--on-fg:#1c1a17;--fon-bg:#cfc6b6;--fon-fg:#1c1a17;
--mark:#d9b54a;--mark-fg:#1c1a17;--kw:#5a4c20;--accent:#b8961a;--box:#211f1b;--dash:#5a5249;--uline:#7d7466;
--open-bg:#26313d;--open-fg:#b9c8da;--res-bg:#253528;--res-fg:#b5d1b9;--shv-bg:#332e27;--shv-fg:#b8ae9e}}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.8 "Hiragino Kaku Gothic ProN","Yu Gothic UI",Meiryo,sans-serif}
.wrap{max-width:900px;margin:0 auto;padding:20px 16px 64px}h1{font:600 1.35rem "Yu Mincho",serif;margin:0 0 4px}
h2{font:600 1.05rem "Yu Mincho",serif;margin:20px 0 6px;border-bottom:1px solid var(--line);padding-bottom:4px}
.sub{color:var(--muted);font-size:.88rem;margin:0 0 14px}
nav{position:sticky;top:0;z-index:5;background:var(--bg);display:flex;gap:6px;margin:6px 0 10px;padding:8px 0;flex-wrap:wrap;border-bottom:1px solid var(--line)}
nav button{border:1px solid var(--ctl-line);background:var(--ctl-bg);color:var(--fg);padding:6px 16px;border-radius:999px;cursor:pointer;font:inherit;font-size:.9rem}
nav button.on{background:var(--on-bg);color:var(--on-fg);border-color:var(--on-bg)}.sw{font-size:.85rem;color:var(--muted);display:flex;align-items:center;gap:6px;margin:4px 0 10px;cursor:pointer}
details,.ledger-block{scroll-margin-top:calc(var(--navh,58px) + 8px)}
section{display:none}section.on{display:block}.note{color:var(--muted);font-size:.85rem}
details{background:var(--card);border:1px solid var(--line);border-radius:8px;margin:8px 0;padding:8px 14px}summary{cursor:pointer;display:flex;gap:10px;align-items:baseline;flex-wrap:wrap}
.no{font-weight:700;color:var(--muted);font-size:.85rem}.head{font-family:"Yu Mincho",serif}.meta{color:var(--muted);font-size:.8rem;margin-left:auto}.sceneinfo{font-size:.82rem;color:var(--muted);margin:8px 0}
.body p,.quote p{margin:0 0 6px;font-family:"Yu Mincho",serif}.ev{margin-left:8px;color:var(--muted);font-size:.75rem}ul{margin:8px 0;padding-left:18px}
.flag{background:var(--card);border:1px solid var(--line);border-left:5px solid var(--accent);border-radius:8px;padding:12px 16px;margin:12px 0}.fh{display:flex;gap:10px;align-items:center}
.tag{background:var(--tag);border-radius:6px;padding:1px 9px;font-size:.8rem}.claim{margin:8px 0;font-size:.92rem}.ctxl{font-size:.78rem;color:var(--muted);margin-top:8px}
.quote{background:var(--quote);border:1px solid var(--line2);border-radius:6px;padding:8px 12px;font-size:.92rem}mark{background:var(--mark);color:var(--mark-fg)}
.muted{border:1px dashed var(--dash);border-radius:8px;padding:14px;color:var(--muted);font-size:.9rem;background:var(--box)}footer{margin-top:28px;color:var(--muted);font-size:.78rem}
.summary-bar{display:flex;gap:16px;flex-wrap:wrap;background:var(--card);border:1px solid var(--line);border-radius:8px;padding:8px 14px;font-size:.88rem;margin:8px 0 14px}
.ledger-block{margin:16px 0 22px}
.inv-table{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--line);border-radius:8px;overflow:hidden;font-size:.86rem}
.inv-table th,.inv-table td{border-bottom:1px solid var(--row);padding:8px 10px;text-align:left;vertical-align:top}
.inv-table th{background:var(--tag);color:var(--strong);font-weight:600}
.inv-link{color:var(--fg);font-weight:600;text-decoration:underline;text-decoration-color:var(--uline)}
.filter-bar{display:flex;gap:6px;flex-wrap:wrap;margin:8px 0 10px}
.filter-bar button{border:1px solid var(--ctl-line);background:var(--ctl-bg);padding:4px 12px;border-radius:999px;cursor:pointer;font:inherit;font-size:.82rem;color:var(--strong)}
.filter-bar button.on{background:var(--fon-bg);color:var(--fon-fg);border-color:var(--fon-bg)}
.state-pill{border-radius:6px;padding:1px 8px;font-size:.76rem;font-weight:600}
.state-open{background:var(--open-bg);color:var(--open-fg)}
.state-resolved{background:var(--res-bg);color:var(--res-fg)}
.state-shelved{background:var(--shv-bg);color:var(--shv-fg)}
.host-tag{background:var(--tag);color:var(--tag-fg);border-radius:6px;padding:1px 8px;font-size:.76rem}
.role-tag{background:var(--role);color:var(--strong);border-radius:4px;padding:0 6px;font-size:.74rem;margin-left:6px}
.thread{margin:8px 0;padding-left:20px}.thread li{margin:8px 0;padding:6px 10px;background:var(--quote);border:1px solid var(--line2);border-radius:6px}
.th-head{display:flex;align-items:center;gap:6px;margin-bottom:4px}
.scene-link{border:1px solid var(--ctl-line);background:var(--ctl-bg);color:var(--fg);border-radius:5px;padding:1px 8px;cursor:pointer;font:inherit;font-size:.8rem;font-weight:600}
.snip{font-family:"Yu Mincho",serif;font-size:.92rem;margin:3px 0}
mark.kw{background:var(--kw);color:var(--fg);padding:0 2px;border-radius:2px}
.machine-ref{margin-top:24px;border-style:dashed}
@media (max-width:600px){.inv-table thead{display:none}.inv-table,.inv-table tbody,.inv-table tr,.inv-table td{display:block}.inv-table tr{border-bottom:1px solid var(--line);padding:6px 0}.inv-table td{border:0;padding:2px 12px}
.inv-table td:nth-child(2)::before{content:"紐づけ先："}.inv-table td:nth-child(3)::before{content:"最終言及："}.inv-table td:nth-child(4)::before{content:"経過："}.inv-table td:nth-child(5)::before{content:"メモ："}
.filter-bar{gap:4px}.filter-bar button{padding:4px 9px}nav button{padding:6px 13px}}
@media print{nav,.sw,.filter-bar{display:none}section{display:block!important}body{background:#fff}.flag,details{break-inside:avoid}}
"""
    js = """
function navh(){var n=document.querySelector('nav');if(n)document.documentElement.style.setProperty('--navh',n.offsetHeight+'px');}
navh();window.addEventListener('resize',navh);
function tab(id,b){var cur=document.querySelector('section.on');var changed=!cur||cur.id!==id;document.querySelectorAll('section').forEach(s=>s.classList.toggle('on',s.id===id));document.querySelectorAll('nav button').forEach(x=>x.classList.toggle('on',x===b));
if(changed){var s=document.querySelector('.sub');var y=s?s.offsetTop+s.offsetHeight:0;if(window.scrollY>y)window.scrollTo(0,y);}}
var _o=[];window.addEventListener('beforeprint',function(){_o=[];document.querySelectorAll('details').forEach(function(d){_o.push(d.open);d.open=true;});});window.addEventListener('afterprint',function(){document.querySelectorAll('details').forEach(function(d,i){d.open=_o[i];});});
function sw(c){document.getElementById('flagsbox').style.display=c.checked?'block':'none';document.getElementById('flagsmuted').style.display=c.checked?'none':'block';}
function filterFs(state,btn){document.querySelectorAll('#fs-filter button').forEach(b=>b.classList.toggle('on',b===btn));document.querySelectorAll('#foreshadowing-block details.fs-thread').forEach(d=>{d.style.display=(state==='all'||d.dataset.state===state)?'block':'none';});}
function openFs(id){var b=document.querySelector('nav button[data-tab="s2"]');if(b)tab('s2',b);var allBtn=document.querySelector('#fs-filter button[data-state="all"]');if(allBtn)filterFs('all',allBtn);var el=document.getElementById(id);if(el){el.open=true;el.scrollIntoView({behavior:'smooth',block:'start'});}}
function jumpScene(n){var b=document.querySelector('nav button[data-tab="s1"]');if(b)tab('s1',b);var el=document.getElementById('scene-'+n);if(el){el.open=true;el.scrollIntoView({behavior:'smooth',block:'start'});}}
"""
    footer_src = "nishiki diagnose の出力・場面注釈・作家登録の設定台帳" if author_ledger is not None else "nishiki diagnose の出力と場面注釈"
    page = f"""<!DOCTYPE html><html lang="ja"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>読み返しビューア — {E(title)}</title><style>{css}</style></head><body><div class="wrap">
<h1>{E(title)}</h1><p class="sub">対象：公開テキスト（青空文庫）／全{len(scenes)}場面／診断 {E(diag['schema'])}</p>
<nav><button class="on" data-tab="s1" onclick="tab('s1',this)">物語構造</button><button data-tab="s2" onclick="tab('s2',this)">設定台帳</button><button data-tab="s3" onclick="tab('s3',this)">自動診断の指摘</button></nav>
<section id="s1" class="on">{structure}</section>
<section id="s2">{ledger_html}</section>
<section id="s3"><label class="sw"><input type="checkbox" onchange="sw(this)"> 候補・観察も表示する（既定は非表示）</label>{summary_html}{confirmed_html}<div id="flagsmuted" class="muted">候補・観察（{n_hidden}件）は非表示にしています。このタブ先頭の「候補・観察も表示する」をオンにすると表示できます。</div><div id="flagsbox" style="display:none">{cand_html}</div></section>
<footer>1枚で完結するHTMLです（外部ファイル・通信なし）。生成元：{E(footer_src)}。</footer></div><script>{js}</script></body></html>"""
    if editable:
        if resolved_ledger is None:
            raise ValueError("editable build needs a ledger file (--ledger or <work>/characters.yaml)")
        import ledger_edit
        import viewer_editor
        doc = ledger_edit.load_ledger_doc(resolved_ledger)
        n_comments = ledger_edit.count_body_comments(resolved_ledger.read_text(encoding="utf-8"))
        payload = ledger_edit.ledger_to_edit_json(doc)
        payload.update({
            "nScenes": len(scenes),
            "stateLabel": STATE_LABEL,
            "categoryLabel": SETTING_CATEGORY_LABEL,
            "commentNote": (f"台帳ファイルの先頭以外に {n_comments} 行のコメントがあります。保存するとそれらのコメントは失われます（先頭のコメントは残ります）。" if n_comments else ""),
        })
        import annotation_suggest
        payload["annot"] = annotation_suggest.edit_payload(text, scenes, sugg, [has_machine(i) for i in range(len(scenes))])
        page = viewer_editor.inject_editor(page, payload, resolved_ledger.name)
        import viewer_dryrun  # read-only 「影響試算」 tab, served pages only
        page = viewer_dryrun.inject_dryrun(page, viewer_dryrun.build_payload(resolved_ledger, len(scenes)))
    return page


if __name__ == "__main__":
    argv = sys.argv[1:]
    out = Path(argv[1])
    root = argv[argv.index("--data-root") + 1] if "--data-root" in argv else None
    ledger = argv[argv.index("--ledger") + 1] if "--ledger" in argv else None
    stale = int(argv[argv.index("--stale-scenes") + 1]) if "--stale-scenes" in argv else 5
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build(argv[0], root, ledger_path=ledger, stale_scenes=stale,
                         show_pov_candidates="--show-pov-candidates" in argv), encoding="utf-8")
    print(json.dumps(STATS[argv[0]], ensure_ascii=False))
    print("wrote", out, out.stat().st_size, "bytes")

"""Read-only structural list CLI for author-confirmed characters.yaml ledgers.

Loads `status: confirmed` items via `dryrun_impact.load_dryrun_ledger` and outputs
three mechanical, non-judgmental lists without modifying the ledger or generating
diagnostic labels:
  1. Unconnected items (neither source nor target of `dependsOn`)
  2. Items not appearing in scene premises (no own `scenePremises` and not targeted by `dependsOn`)
  3. Items with an open final state interval (`stateIntervals[-1]["toScene"] is None`)

When `--work` or `--scenes-dir` is given, also outputs a fourth list:
  4. Scenes with zero `scenePremises` entries across all confirmed ledger items

usage:
  python scripts/viewer/ledger_structure.py --ledger <characters.yaml>
  python scripts/viewer/ledger_structure.py --ledger <characters.yaml> --work <work_id>
  python scripts/viewer/ledger_structure.py --ledger <characters.yaml> --format json
"""
import argparse
import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from dryrun_impact import (  # noqa: E402
    DEFAULT_DATA_ROOT,
    KIND_LABEL,
    _build_scene_lead_excerpt,
    _resolve_scene_set,
    load_dryrun_ledger,
    load_scenes_from_dir,
    load_work_scenes,
)


def _item_summary(node: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": node["id"],
        "name": node["label"],
        "kind": node["kind"],
        "category": node["category"],
        "kindLabel": KIND_LABEL.get(node["category"], node["category"]),
    }


def analyze_ledger_structure(
    ledger: dict[str, Any],
    *,
    scenes: list[dict[str, Any]] | None = None,
    text: str | None = None,
) -> dict[str, Any]:
    """Compute the three neutral structural lists (and optional scene-side 4th list)."""
    nodes = ledger["nodes"]
    outgoing_ids = {nid for nid, node in nodes.items() if node["dependsOn"]}
    incoming_ids = {dep["targetId"] for node in nodes.values() for dep in node["dependsOn"]}

    unconnected_items: list[dict[str, Any]] = []
    not_in_scene_premises: list[dict[str, Any]] = []
    open_state_intervals: list[dict[str, Any]] = []

    for nid, node in nodes.items():
        if nid not in outgoing_ids and nid not in incoming_ids:
            unconnected_items.append(_item_summary(node))
        if not node["scenePremises"] and nid not in incoming_ids:
            not_in_scene_premises.append(_item_summary(node))
        intervals = node["stateIntervals"]
        if intervals and intervals[-1]["toScene"] is None:
            last = intervals[-1]
            open_state_intervals.append({
                **_item_summary(node),
                "state": last["state"],
                "fromScene": last["fromScene"],
            })

    lists_dict: dict[str, Any] = {
        "unconnectedItems": {
            "count": len(unconnected_items),
            "items": unconnected_items,
        },
        "itemsNotInScenePremises": {
            "count": len(not_in_scene_premises),
            "items": not_in_scene_premises,
        },
        "openStateIntervalItems": {
            "count": len(open_state_intervals),
            "items": open_state_intervals,
        },
    }

    result: dict[str, Any] = {
        "workTitle": str(ledger.get("workTitle") or "").strip(),
        "confirmedItemCount": len(nodes),
        "lists": lists_dict,
    }

    if scenes is not None:
        total_scenes = len(scenes)
        covered_scenes: set[int] = set()
        for node in nodes.values():
            for premise in node["scenePremises"]:
                covered_scenes |= _resolve_scene_set(
                    premise.get("scenes"),
                    premise.get("fromScene"),
                    premise.get("toScene"),
                    total_scenes,
                    default_all=False,
                )
        zero_premise_nums = sorted(set(range(1, total_scenes + 1)) - covered_scenes)
        zero_premise_items: list[dict[str, Any]] = []
        for sno in zero_premise_nums:
            sc = scenes[sno - 1]
            lead = ""
            if text is not None:
                body = text[sc["span"]["start"]:sc["span"]["end"]]
                lead = _build_scene_lead_excerpt(body)
            entry: dict[str, Any] = {"scene": sno, "leadExcerpt": lead}
            if sc.get("file"):
                entry["file"] = sc["file"]
            zero_premise_items.append(entry)

        result["totalScenes"] = total_scenes
        lists_dict["scenesWithoutPremises"] = {
            "count": len(zero_premise_nums),
            "totalScenes": total_scenes,
            "coveredSceneCount": len(covered_scenes),
            "scenes": zero_premise_nums,
            "items": zero_premise_items,
        }

    return result


def load_and_analyze_ledger(
    path: Path,
    *,
    work: str | None = None,
    scenes_dir: Path | None = None,
    data_root: Path | None = None,
) -> dict[str, Any]:
    """Load a characters.yaml ledger and return its structural lists."""
    if work and scenes_dir is not None:
        raise ValueError("work and scenes_dir are mutually exclusive")
    ledger = load_dryrun_ledger(path)
    if work:
        text, scenes = load_work_scenes(work, data_root)
        return analyze_ledger_structure(ledger, scenes=scenes, text=text)
    if scenes_dir is not None:
        text, scenes = load_scenes_from_dir(scenes_dir)
        return analyze_ledger_structure(ledger, scenes=scenes, text=text)
    return analyze_ledger_structure(ledger)


def format_structure_text(result: dict[str, Any]) -> str:
    """Format the structural lists as neutral Markdown/text."""
    title = result["workTitle"]
    heading = f"# 台帳の構造一覧: {title}" if title else "# 台帳の構造一覧"
    lists = result["lists"]
    l1 = lists["unconnectedItems"]
    l2 = lists["itemsNotInScenePremises"]
    l3 = lists["openStateIntervalItems"]
    l4 = lists.get("scenesWithoutPremises")

    lines: list[str] = [
        heading,
        "",
        f"- **確定登録項目数**: {result['confirmedItemCount']} 件",
        f"- **つながりのない項目**: {l1['count']} 件",
        f"- **場面前提に現れない項目**: {l2['count']} 件",
        f"- **状態区間が開いたままの項目**: {l3['count']} 件",
    ]
    if l4 is not None:
        lines.append(f"- **対象作品の全場面数**: {l4['totalScenes']} 場面")
        lines.append(f"- **前提登録が 0 件の場面**: {l4['count']} 場面")

    lines.extend([
        "",
        f"## 1. つながりのない項目の一覧（{l1['count']}件）",
    ])
    if not l1["items"]:
        lines.append("該当項目はありません。")
    else:
        for item in l1["items"]:
            lines.append(f"- **{item['name']}** (`{item['id']}`, 種別: {item['kindLabel']})")

    lines.extend(["", f"## 2. 場面前提に現れない項目の一覧（{l2['count']}件）"])
    if not l2["items"]:
        lines.append("該当項目はありません。")
    else:
        for item in l2["items"]:
            lines.append(f"- **{item['name']}** (`{item['id']}`, 種別: {item['kindLabel']})")

    lines.extend(["", f"## 3. 状態区間が開いたままの項目の一覧（{l3['count']}件）"])
    if not l3["items"]:
        lines.append("該当項目はありません。")
    else:
        for item in l3["items"]:
            lines.append(
                f"- **{item['name']}** (`{item['id']}`, 種別: {item['kindLabel']})"
                f" — 状態: `{item['state']}` / 開始場面: 場面{item['fromScene']}"
            )

    if l4 is not None:
        lines.extend([
            "",
            f"## 4. 前提登録が 0 件の場面の一覧（{l4['count']}場面 / 全{l4['totalScenes']}場面）",
        ])
        if not l4["items"]:
            lines.append("該当場面はありません。")
        else:
            for sc in l4["items"]:
                if sc.get("leadExcerpt"):
                    lines.append(f"- **場面{sc['scene']}** — {sc['leadExcerpt']}")
                else:
                    lines.append(f"- **場面{sc['scene']}**")

    return "\n".join(lines) + "\n"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        description="Read-only structural lists for author-confirmed characters.yaml ledgers."
    )
    ap.add_argument("--ledger", required=True, help="Path to characters.yaml ledger")
    src = ap.add_mutually_exclusive_group(required=False)
    src.add_argument("--work", default=None, help="Work ID under --data-root (e.g. 000148_000751)")
    src.add_argument("--scenes-dir", default=None, help="Directory containing 1-scene=1-file *.txt files")
    ap.add_argument("--data-root", default=str(DEFAULT_DATA_ROOT), help="Viewer data directory")
    ap.add_argument(
        "--format",
        choices=("text", "markdown", "json"),
        default="text",
        help="Output format (default: text)",
    )
    ap.add_argument("-o", "--output", default=None, help="Write output to file instead of stdout")
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    ledger_path = Path(args.ledger)
    if not ledger_path.is_file():
        print(f"ledger file not found: {ledger_path}", file=sys.stderr)
        return 2

    try:
        result = load_and_analyze_ledger(
            ledger_path,
            work=args.work,
            scenes_dir=Path(args.scenes_dir) if args.scenes_dir else None,
            data_root=Path(args.data_root),
        )
    except Exception as exc:
        print(f"failed to analyze ledger: {exc}", file=sys.stderr)
        return 2

    if args.format == "json":
        out_txt = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    else:
        out_txt = format_structure_text(result)

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(out_txt, encoding="utf-8")
    else:
        print(out_txt, end="")
    return 0


if __name__ == "__main__":
    # Piped/redirected stdio defaults to cp932 on Japanese Windows; emit UTF-8.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())

"""Append-only adoption and open-ticket CLI for Dry-Run trial logs.

Records author decisions (`adopted` / `rejected`), reasons, and optional
follow-up ledger work (`--ledger-ticket`) to an append-only JSONL file,
lists open ledger items (`--list-open`), and marks them closed (`--close`)
by appending a `close` event without altering prior lines or any ledger YAML.

usage:
  python scripts/viewer/dryrun_adopt.py --record <path.jsonl> --trial-id <id> --decision adopted|rejected --reason "..." [--ledger-ticket "..."]
  python scripts/viewer/dryrun_adopt.py --record <path.jsonl> --list-open
  python scripts/viewer/dryrun_adopt.py --record <path.jsonl> --close <trial-id>
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

VALID_DECISIONS = ("adopted", "rejected")
DECISION_LABEL = {
    "adopted": "採用",
    "rejected": "却下",
}
VALID_EVENTS = ("decision", "close")


def _utc_iso_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_adoption_events(record_path: Path) -> list[dict[str, Any]]:
    """Read all events from an append-only JSONL record file."""
    if not record_path.exists():
        return []
    events: list[dict[str, Any]] = []
    raw_lines = record_path.read_text(encoding="utf-8").splitlines()
    for lineno, line in enumerate(raw_lines, 1):
        stripped = line.strip()
        if not stripped:
            continue
        try:
            obj = json.loads(stripped)
        except json.JSONDecodeError as exc:
            raise ValueError(f"line {lineno}: invalid JSON ({exc.msg})") from exc
        if not isinstance(obj, dict):
            raise ValueError(f"line {lineno}: JSON record must be an object")
        ev_type = obj.get("event")
        if ev_type not in VALID_EVENTS:
            raise ValueError(f"line {lineno}: unknown event '{ev_type}'")
        tid = str(obj.get("trialId") or "").strip()
        if not tid:
            raise ValueError(f"line {lineno}: missing trialId")
        if ev_type == "decision" and obj.get("decision") not in VALID_DECISIONS:
            raise ValueError(f"line {lineno}: invalid decision '{obj.get('decision')}'")
        events.append(obj)
    return events


def append_event(record_path: Path, event: dict[str, Any]) -> None:
    """Append one JSONL event line without modifying existing lines."""
    record_path.parent.mkdir(parents=True, exist_ok=True)
    with record_path.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(event, ensure_ascii=False) + "\n")


def record_decision(
    record_path: Path,
    *,
    trial_id: str,
    decision: str,
    reason: str,
    ledger_ticket: str = "",
    recorded_at: str | None = None,
) -> dict[str, Any]:
    """Validate and append one `decision` event to `record_path`."""
    tid = trial_id.strip()
    if not tid:
        raise ValueError("trial_id must not be empty")
    if decision not in VALID_DECISIONS:
        raise ValueError(f"decision must be one of {VALID_DECISIONS}")
    why = reason.strip()
    if not why:
        raise ValueError("reason must not be empty")
    ticket = ledger_ticket.strip()

    ev = {
        "schemaVersion": "1.0",
        "event": "decision",
        "recordedAt": recorded_at or _utc_iso_now(),
        "trialId": tid,
        "decision": decision,
        "reason": why,
        "ledgerTicket": ticket,
    }
    append_event(record_path, ev)
    return ev


def _fold_state(events: list[dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], dict[str, bool], dict[str, int]]:
    latest_by_trial: dict[str, dict[str, Any]] = {}
    closed_state: dict[str, bool] = {}
    counts = {
        "decisionCount": 0,
        "adoptedCount": 0,
        "rejectedCount": 0,
        "closeEventCount": 0,
    }

    for ev in events:
        tid = str(ev["trialId"]).strip()
        ev_type = ev["event"]
        if ev_type == "decision":
            counts["decisionCount"] += 1
            if ev["decision"] == "adopted":
                counts["adoptedCount"] += 1
            else:
                counts["rejectedCount"] += 1
            latest_by_trial[tid] = ev
            closed_state[tid] = False
        elif ev_type == "close":
            counts["closeEventCount"] += 1
            if tid in latest_by_trial:
                closed_state[tid] = True

    return latest_by_trial, closed_state, counts


def summarize_records(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Fold append-only events into counts and currently open ledger tickets."""
    latest_by_trial, closed_state, counts = _fold_state(events)
    open_tickets: list[dict[str, Any]] = []
    for tid, ev in latest_by_trial.items():
        ticket = str(ev.get("ledgerTicket") or "").strip()
        if not ticket or closed_state.get(tid, False):
            continue
        open_tickets.append({
            "trialId": tid,
            "decision": ev["decision"],
            "recordedAt": str(ev.get("recordedAt") or ""),
            "reason": str(ev.get("reason") or ""),
            "ledgerTicket": ticket,
        })

    return {
        "summary": {
            **counts,
            "openTicketCount": len(open_tickets),
        },
        "openTickets": open_tickets,
    }


def list_open_tickets(record_path: Path) -> dict[str, Any]:
    """Load `record_path` and return summary + open tickets."""
    return summarize_records(load_adoption_events(record_path))


def close_ticket(
    record_path: Path,
    *,
    trial_id: str,
    close_note: str = "",
    recorded_at: str | None = None,
) -> dict[str, Any]:
    """Append a `close` event for an open `trial_id`, idempotently."""
    tid = trial_id.strip()
    if not tid:
        raise ValueError("trial_id must not be empty")

    events = load_adoption_events(record_path)
    latest_by_trial, closed_state, _ = _fold_state(events)
    if tid not in latest_by_trial:
        raise KeyError(f"trialId '{tid}' not found in {record_path}")
    ticket = str(latest_by_trial[tid].get("ledgerTicket") or "").strip()
    if not ticket:
        raise ValueError(f"trialId '{tid}' has no ledgerTicket to close")
    if closed_state.get(tid, False):
        return {
            "status": "already_closed",
            "trialId": tid,
            "event": None,
        }

    ev = {
        "schemaVersion": "1.0",
        "event": "close",
        "recordedAt": recorded_at or _utc_iso_now(),
        "trialId": tid,
        "closeNote": close_note.strip(),
    }
    append_event(record_path, ev)
    return {
        "status": "closed",
        "trialId": tid,
        "event": ev,
    }


def format_open_list_text(result: dict[str, Any], record_path: Path | None = None) -> str:
    """Format open ledger tickets as neutral Markdown/text."""
    s = result["summary"]
    items = result["openTickets"]
    lines: list[str] = ["# 台帳反映の未決一覧", ""]
    if record_path is not None:
        lines.append(f"- **記録ファイル**: `{record_path}`")
    lines.extend([
        (
            f"- **決定記録件数**: {s['decisionCount']} 件"
            f"（採用: {s['adoptedCount']} 件 / 却下: {s['rejectedCount']} 件 / 完了印: {s['closeEventCount']} 件）"
        ),
        f"- **未決の台帳作業**: {s['openTicketCount']} 件",
        "",
        f"## 未決一覧（{s['openTicketCount']}件）",
    ])
    if not items:
        lines.append("未決の項目はありません。")
        return "\n".join(lines) + "\n"

    for item in items:
        dec_label = DECISION_LABEL.get(item["decision"], item["decision"])
        lines.append(f"- **`{item['trialId']}`**（決定: {dec_label} / 記録時刻: {item['recordedAt']}）")
        lines.append(f"  - 台帳で直すこと: {item['ledgerTicket']}")
        lines.append(f"  - 理由: {item['reason']}")
    return "\n".join(lines) + "\n"


def format_decision_text(event: dict[str, Any]) -> str:
    """Format a newly recorded decision event as neutral text."""
    dec_label = DECISION_LABEL.get(event["decision"], event["decision"])
    lines = [
        f"# 試算記録を追記しました: `{event['trialId']}`",
        "",
        f"- **決定**: {dec_label} (`{event['decision']}`)",
        f"- **記録時刻**: {event['recordedAt']}",
        f"- **理由**: {event['reason']}",
    ]
    if event["ledgerTicket"]:
        lines.append(f"- **台帳で直すこと**: {event['ledgerTicket']}")
    return "\n".join(lines) + "\n"


def format_close_text(result: dict[str, Any]) -> str:
    """Format a close-ticket action result as neutral text."""
    if result["status"] == "already_closed":
        return f"完了印はすでに記録済みです: `{result['trialId']}`\n"
    ev = result["event"]
    lines = [
        f"# 完了印を追記しました: `{result['trialId']}`",
        "",
        f"- **記録時刻**: {ev['recordedAt']}",
    ]
    if ev["closeNote"]:
        lines.append(f"- **完了メモ**: {ev['closeNote']}")
    return "\n".join(lines) + "\n"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        description="Append-only adoption and open-ticket CLI for Dry-Run trials."
    )
    ap.add_argument("--record", required=True, help="Path to append-only adoption JSONL file")
    ap.add_argument("--trial-id", default=None, help="Execution ID from dryrun_impact.py --log")
    ap.add_argument("--decision", choices=VALID_DECISIONS, default=None, help="adopted or rejected")
    ap.add_argument("--reason", default=None, help="Reason for adopting or rejecting the trial")
    ap.add_argument("--ledger-ticket", default="", help="Optional follow-up task to fix in ledger")
    ap.add_argument("--list-open", action="store_true", help="List open ledger tickets and exit")
    ap.add_argument("--close", default=None, metavar="TRIAL_ID", help="Mark a trial ticket closed")
    ap.add_argument("--close-note", default="", help="Optional note recorded with --close")
    ap.add_argument("--format", choices=("text", "json"), default="text", help="Output format")
    ap.add_argument("-o", "--output", default=None, help="Write output to file instead of stdout")
    return ap.parse_args(argv)


def _write_output(text: str, out_arg: str | None) -> None:
    if out_arg:
        out_path = Path(out_arg)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text, encoding="utf-8")
    else:
        print(text, end="")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    record_path = Path(args.record)

    is_record = any([
        args.trial_id is not None,
        args.decision is not None,
        args.reason is not None,
        args.ledger_ticket != "",
    ])
    is_list = bool(args.list_open)
    is_close = args.close is not None

    if not is_close and args.close_note != "":
        print("Error: --close-note requires --close.", file=sys.stderr)
        return 2

    mode_count = int(is_record) + int(is_list) + int(is_close)
    if mode_count != 1:
        print(
            "Error: specify exactly one mode: record (--trial-id/--decision/--reason), --list-open, or --close.",
            file=sys.stderr,
        )
        return 2

    try:
        if is_list:
            res = list_open_tickets(record_path)
            out_txt = (
                json.dumps(res, ensure_ascii=False, indent=2) + "\n"
                if args.format == "json"
                else format_open_list_text(res, record_path=record_path)
            )
        elif is_close:
            res = close_ticket(record_path, trial_id=args.close, close_note=args.close_note)
            out_txt = (
                json.dumps(res, ensure_ascii=False, indent=2) + "\n"
                if args.format == "json"
                else format_close_text(res)
            )
        else:
            if not args.trial_id or not args.decision or args.reason is None:
                print(
                    "Error: --trial-id, --decision, and --reason are all required when recording.",
                    file=sys.stderr,
                )
                return 2
            ev = record_decision(
                record_path,
                trial_id=args.trial_id,
                decision=args.decision,
                reason=args.reason,
                ledger_ticket=args.ledger_ticket,
            )
            out_txt = (
                json.dumps(ev, ensure_ascii=False, indent=2) + "\n"
                if args.format == "json"
                else format_decision_text(ev)
            )
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    _write_output(out_txt, args.output)
    return 0


if __name__ == "__main__":
    # Piped/redirected stdio defaults to cp932 on Japanese Windows; emit UTF-8.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())

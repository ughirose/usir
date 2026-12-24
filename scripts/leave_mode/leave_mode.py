#!/usr/bin/env python3
"""育休モード (Leave Mode) 週3〜5時間上限・仕掛かり(WIP)制限エンジン & CLI.

Human-Bounded AI DevOps (DEV-101):
- 週次人間時間予算: ソフト上限 3時間 (180分) で警告、ハード上限 5時間 (300分) で自動ブロック
- 仕掛かり(WIP)制限: active 最大1件 / waiting 最大2件 / 総WIP 最大3件
- Append-only JSONL 台帳によるイベント永続化と週跨ぎ按分集計
- 突発中断時の放置セッション自動クランプ (既定90分)
- 緊急解除 (--force-reason) の監査証跡記録
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone, tzinfo
from pathlib import Path
from typing import Any

try:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
except ImportError:  # pragma: no cover
    ZoneInfo = None  # type: ignore[assignment]
    ZoneInfoNotFoundError = Exception  # type: ignore[assignment,misc]


SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG_PATH = SCRIPT_DIR / "config.json"
DEFAULT_LEDGER_PATH = Path(".leave_mode") / "ledger.jsonl"

VALID_MODES = ("leave", "normal")
VALID_WIP_STATUSES = ("active", "waiting", "done", "cancelled")
OPEN_WIP_STATUSES = ("active", "waiting")
VALID_ACTIONS = ("status", "start_session", "add_wip", "activate_wip")


@dataclass(frozen=True)
class BudgetPolicy:
    soft_limit_minutes: float
    hard_limit_minutes: float
    max_session_minutes: float
    stale_session_timeout_minutes: float


@dataclass(frozen=True)
class WipPolicy:
    max_active_tasks: int
    max_waiting_tasks: int
    max_total_open_wip: int


@dataclass(frozen=True)
class ModePolicy:
    mode: str
    label: str
    budget: BudgetPolicy
    wip: WipPolicy


@dataclass
class WipTask:
    task_id: str
    title: str
    status: str
    created_at: str
    updated_at: str
    source: str = "manual"
    history: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class ActiveSession:
    session_id: str
    task_id: str
    started_at: str
    note: str = ""


@dataclass
class TimeInterval:
    task_id: str
    started_at: datetime
    ended_at: datetime
    duration_minutes: float
    source: str
    clamped: bool = False


@dataclass
class LedgerState:
    mode: str
    policy: ModePolicy
    timezone_name: str
    tasks: dict[str, WipTask]
    active_session: ActiveSession | None
    intervals: list[TimeInterval]
    override_times: list[datetime]
    clamped_count: int
    corrupted_lines: int
    event_count: int


def resolve_tz(tz_name: str) -> tzinfo:
    """Resolve IANA timezone name with safe fallback for Windows without tzdata."""
    normalized = (tz_name or "Asia/Tokyo").strip()
    if normalized.upper() in ("UTC", "Z"):
        return timezone.utc
    if ZoneInfo is not None:
        try:
            return ZoneInfo(normalized)
        except ZoneInfoNotFoundError:
            pass
    if normalized in ("Asia/Tokyo", "JST", "+09:00"):
        return timezone(timedelta(hours=9), name="Asia/Tokyo")
    if len(normalized) == 6 and normalized[0] in ("+", "-") and normalized[3] == ":":
        sign = 1 if normalized[0] == "+" else -1
        hours = int(normalized[1:3])
        minutes = int(normalized[4:6])
        return timezone(timedelta(hours=sign * hours, minutes=sign * minutes))
    raise ValueError(f"Unsupported timezone: {tz_name}")


def parse_iso_datetime(value: str | None, tz: tzinfo) -> datetime:
    """Parse ISO-8601 timestamp string or return current time in target tz."""
    if value is None:
        return datetime.now(tz)
    text = value.strip()
    if not text:
        raise ValueError("Empty timestamp string")
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=tz)
    return dt.astimezone(tz)


def validate_finite_number(value: float, name: str, *, allow_zero: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite")
    if allow_zero:
        if value < 0:
            raise ValueError(f"{name} must be >= 0")
    else:
        if value <= 0:
            raise ValueError(f"{name} must be > 0")
    return float(value)


def validate_positive_int(value: int, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{name} must be an integer >= 1")
    return value


def iso_week_bounds(dt: datetime) -> tuple[str, datetime, datetime]:
    """Return (YYYY-Www, week_start_monday_00:00, week_end_next_monday_00:00)."""
    iso_year, iso_week, iso_weekday = dt.isocalendar()
    monday = (dt - timedelta(days=iso_weekday - 1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    next_monday = monday + timedelta(days=7)
    return f"{iso_year:04d}-W{iso_week:02d}", monday, next_monday


def parse_iso_week_spec(week_spec: str, tz: tzinfo) -> tuple[str, datetime, datetime]:
    """Parse 'YYYY-Www' into (week_id, week_start, week_end)."""
    text = week_spec.strip().upper()
    parts = text.split("-W")
    if len(parts) != 2:
        raise ValueError(f"Invalid ISO week format (expected YYYY-Www): {week_spec}")
    year = int(parts[0])
    week = int(parts[1])
    monday = datetime.fromisocalendar(year, week, 1).replace(tzinfo=tz)
    next_monday = monday + timedelta(days=7)
    return f"{year:04d}-W{week:02d}", monday, next_monday


def overlap_minutes(
    start: datetime, end: datetime, window_start: datetime, window_end: datetime
) -> float:
    """Compute overlap duration in minutes between [start, end) and [window_start, window_end)."""
    eff_start = max(start, window_start)
    eff_end = min(end, window_end)
    if eff_end <= eff_start:
        return 0.0
    return (eff_end - eff_start).total_seconds() / 60.0


def load_config(config_path: Path = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    with config_path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if "profiles" not in data or "leave" not in data["profiles"]:
        raise ValueError("Invalid config: missing 'profiles.leave'")
    return data


def build_policy(
    config: dict[str, Any],
    mode: str,
    overrides: dict[str, Any] | None = None,
) -> ModePolicy:
    if mode not in VALID_MODES:
        raise ValueError(f"Invalid mode: {mode} (expected one of {VALID_MODES})")
    raw = config["profiles"][mode]
    b = dict(raw["weekly_budget"])
    w = dict(raw["wip_limits"])
    if overrides:
        for key in (
            "soft_limit_minutes",
            "hard_limit_minutes",
            "max_session_minutes",
            "stale_session_timeout_minutes",
        ):
            if key in overrides and overrides[key] is not None:
                b[key] = overrides[key]
        for key in ("max_active_tasks", "max_waiting_tasks", "max_total_open_wip"):
            if key in overrides and overrides[key] is not None:
                w[key] = overrides[key]

    soft = validate_finite_number(b["soft_limit_minutes"], "soft_limit_minutes")
    hard = validate_finite_number(b["hard_limit_minutes"], "hard_limit_minutes")
    max_sess = validate_finite_number(b["max_session_minutes"], "max_session_minutes")
    stale = validate_finite_number(
        b["stale_session_timeout_minutes"], "stale_session_timeout_minutes"
    )
    if soft > hard:
        raise ValueError(
            f"soft_limit_minutes ({soft}) must be <= hard_limit_minutes ({hard})"
        )
    if stale < max_sess:
        raise ValueError(
            f"stale_session_timeout_minutes ({stale}) must be >= max_session_minutes ({max_sess})"
        )

    if mode == "leave":
        bounds = config.get("leave_mode_bounds", {})
        min_hard = float(bounds.get("min_hard_limit_minutes", 180))
        max_hard = float(bounds.get("max_hard_limit_minutes", 300))
        if hard < min_hard or hard > max_hard:
            raise ValueError(
                f"leave mode hard_limit_minutes ({hard}) must be within [{min_hard}, {max_hard}]"
            )

    max_active = validate_positive_int(int(w["max_active_tasks"]), "max_active_tasks")
    max_waiting = validate_positive_int(int(w["max_waiting_tasks"]), "max_waiting_tasks")
    max_total = validate_positive_int(int(w["max_total_open_wip"]), "max_total_open_wip")
    if max_total < max_active:
        raise ValueError("max_total_open_wip must be >= max_active_tasks")

    return ModePolicy(
        mode=mode,
        label=str(raw.get("label", mode)),
        budget=BudgetPolicy(
            soft_limit_minutes=soft,
            hard_limit_minutes=hard,
            max_session_minutes=max_sess,
            stale_session_timeout_minutes=stale,
        ),
        wip=WipPolicy(
            max_active_tasks=max_active,
            max_waiting_tasks=max_waiting,
            max_total_open_wip=max_total,
        ),
    )


def append_event(ledger_path: Path, event: dict[str, Any]) -> None:
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(event, ensure_ascii=False, separators=(",", ":"))
    with ledger_path.open("ab+") as fh:
        # 前回の書き込みが途中で切れていたら改行を補い、次の記録がつながって失われるのを防ぐ
        if fh.seek(0, 2) > 0:
            fh.seek(-1, 2)
            if fh.read(1) != b"\n":
                line = "\n" + line
        fh.write((line + "\n").encode("utf-8"))


def replay_ledger(
    ledger_path: Path,
    config: dict[str, Any],
) -> LedgerState:
    tz_name = str(config.get("timezone", "Asia/Tokyo"))
    tz = resolve_tz(tz_name)
    mode = str(config.get("default_mode", "leave"))
    policy = build_policy(config, mode)
    tasks: dict[str, WipTask] = {}
    active_session: ActiveSession | None = None
    intervals: list[TimeInterval] = []
    # 1回の操作が複数イベントを残すため (時刻, 理由) で1回にまとめる
    overrides_seen: dict[tuple[datetime, str], None] = {}
    clamped_count = 0
    corrupted_lines = 0
    event_count = 0

    if not ledger_path.exists():
        return LedgerState(
            mode=mode,
            policy=policy,
            timezone_name=tz_name,
            tasks=tasks,
            active_session=active_session,
            intervals=intervals,
            override_times=[],
            clamped_count=clamped_count,
            corrupted_lines=corrupted_lines,
            event_count=event_count,
        )

    with ledger_path.open("rb") as fh:
        for raw_line in fh:
            if not raw_line.strip():
                continue
            # 壊れた行 (不正な UTF-8 / JSON、必須キー欠落、不正な値) は1行だけ飛ばして数える
            try:
                ev = json.loads(raw_line.decode("utf-8"))
                if not isinstance(ev, dict):
                    raise ValueError("ledger event must be an object")
                ev_type = ev["type"]
                override_key = None
                if ev.get("override_used"):
                    override_key = (
                        parse_iso_datetime(str(ev["ts"]), tz),
                        str(ev.get("override_reason") or ""),
                    )

                if ev_type == "mode_changed":
                    new_mode = str(ev.get("mode", mode))
                    overrides = ev.get("overrides") or {}
                    policy = build_policy(config, new_mode, overrides)
                    mode = new_mode

                elif ev_type == "wip_added":
                    tid = str(ev["task_id"])
                    status = str(ev.get("status", "active"))
                    if status not in VALID_WIP_STATUSES:
                        status = "active"
                    ts = str(ev.get("ts", ""))
                    tasks[tid] = WipTask(
                        task_id=tid,
                        title=str(ev.get("title", tid)),
                        status=status,
                        created_at=ts,
                        updated_at=ts,
                        source=str(ev.get("source", "manual")),
                        history=[{"ts": ts, "status": status, "event": "wip_added"}],
                    )

                elif ev_type == "wip_transitioned":
                    tid = str(ev["task_id"])
                    new_status = str(ev["status"])
                    ts = str(ev.get("ts", ""))
                    if tid in tasks and new_status in VALID_WIP_STATUSES:
                        tasks[tid].status = new_status
                        tasks[tid].updated_at = ts
                        tasks[tid].history.append(
                            {"ts": ts, "status": new_status, "event": "wip_transitioned"}
                        )

                elif ev_type == "session_started":
                    parse_iso_datetime(str(ev["started_at"]), tz)  # 不正な時刻はここで破損行にする
                    active_session = ActiveSession(
                        session_id=str(ev["session_id"]),
                        task_id=str(ev["task_id"]),
                        started_at=str(ev["started_at"]),
                        note=str(ev.get("note", "")),
                    )

                elif ev_type == "session_stopped":
                    sess_id = str(ev.get("session_id", ""))
                    started_dt = parse_iso_datetime(str(ev["started_at"]), tz)
                    dur = float(ev.get("duration_minutes", 0.0))
                    clamped = bool(ev.get("clamped", False))
                    eff_end = started_dt + timedelta(minutes=max(0.0, dur))
                    intervals.append(
                        TimeInterval(
                            task_id=str(ev.get("task_id", "")),
                            started_at=started_dt,
                            ended_at=eff_end,
                            duration_minutes=max(0.0, dur),
                            source="session",
                            clamped=clamped,
                        )
                    )
                    if clamped:
                        clamped_count += 1
                    if active_session and active_session.session_id == sess_id:
                        active_session = None

                elif ev_type == "time_logged":
                    at_dt = parse_iso_datetime(str(ev["logged_at"]), tz)
                    dur = float(ev.get("duration_minutes", 0.0))
                    start_dt = at_dt - timedelta(minutes=max(0.0, dur))
                    intervals.append(
                        TimeInterval(
                            task_id=str(ev.get("task_id", "")),
                            started_at=start_dt,
                            ended_at=at_dt,
                            duration_minutes=max(0.0, dur),
                            source="manual_log",
                            clamped=False,
                        )
                    )

                event_count += 1
                if override_key is not None:
                    overrides_seen[override_key] = None
            except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
                corrupted_lines += 1

    return LedgerState(
        mode=mode,
        policy=policy,
        timezone_name=tz_name,
        tasks=tasks,
        active_session=active_session,
        intervals=intervals,
        override_times=[ts for ts, _ in overrides_seen],
        clamped_count=clamped_count,
        corrupted_lines=corrupted_lines,
        event_count=event_count,
    )


def compute_week_usage(
    state: LedgerState,
    now: datetime,
    week_spec: str | None = None,
) -> dict[str, Any]:
    tz = resolve_tz(state.timezone_name)
    now_local = now.astimezone(tz)
    if week_spec:
        week_id, w_start, w_end = parse_iso_week_spec(week_spec, tz)
    else:
        week_id, w_start, w_end = iso_week_bounds(now_local)

    committed = 0.0
    by_task: dict[str, float] = {}
    week_clamped = 0
    week_overrides = sum(w_start <= ts < w_end for ts in state.override_times)

    for iv in state.intervals:
        mins = overlap_minutes(iv.started_at, iv.ended_at, w_start, w_end)
        if mins > 0.0:
            committed += mins
            by_task[iv.task_id] = round(by_task.get(iv.task_id, 0.0) + mins, 2)
        # 週をまたぐ打ち切りは開始した週だけで数える
        if iv.clamped and w_start <= iv.started_at < w_end:
            week_clamped += 1

    in_flight = 0.0
    in_flight_stale = False
    if state.active_session is not None:
        s_start = parse_iso_datetime(state.active_session.started_at, tz)
        if now_local > s_start:
            raw_elapsed = (now_local - s_start).total_seconds() / 60.0
            cap = state.policy.budget.stale_session_timeout_minutes
            if raw_elapsed > cap:
                in_flight_stale = True
                eff_elapsed = cap
            else:
                eff_elapsed = raw_elapsed
            eff_end = s_start + timedelta(minutes=eff_elapsed)
            in_flight = overlap_minutes(s_start, eff_end, w_start, w_end)
            if in_flight > 0.0:
                tid = state.active_session.task_id
                by_task[tid] = round(by_task.get(tid, 0.0) + in_flight, 2)

    total = round(committed + in_flight, 2)
    committed = round(committed, 2)
    in_flight = round(in_flight, 2)

    soft = state.policy.budget.soft_limit_minutes
    hard = state.policy.budget.hard_limit_minutes

    return {
        "week_id": week_id,
        "week_start": w_start.isoformat(),
        "week_end": w_end.isoformat(),
        "committed_minutes": committed,
        "in_flight_minutes": in_flight,
        "in_flight_stale": in_flight_stale,
        "total_minutes": total,
        "total_hours": round(total / 60.0, 2),
        "soft_limit_minutes": soft,
        "hard_limit_minutes": hard,
        "remaining_to_soft_minutes": round(max(0.0, soft - total), 2),
        "remaining_to_hard_minutes": round(max(0.0, hard - total), 2),
        "soft_exceeded": total >= soft,
        "hard_exceeded": total >= hard,
        "clamped_sessions": week_clamped,
        "overrides": week_overrides,
        "by_task_minutes": by_task,
    }


def compute_wip_summary(state: LedgerState) -> dict[str, Any]:
    active = [t for t in state.tasks.values() if t.status == "active"]
    waiting = [t for t in state.tasks.values() if t.status == "waiting"]
    done = [t for t in state.tasks.values() if t.status == "done"]
    cancelled = [t for t in state.tasks.values() if t.status == "cancelled"]
    total_open = len(active) + len(waiting)
    wip = state.policy.wip

    return {
        "active_count": len(active),
        "waiting_count": len(waiting),
        "total_open_count": total_open,
        "done_count": len(done),
        "cancelled_count": len(cancelled),
        "max_active_tasks": wip.max_active_tasks,
        "max_waiting_tasks": wip.max_waiting_tasks,
        "max_total_open_wip": wip.max_total_open_wip,
        "active_tasks": [
            {"task_id": t.task_id, "title": t.title, "updated_at": t.updated_at}
            for t in active
        ],
        "waiting_tasks": [
            {"task_id": t.task_id, "title": t.title, "updated_at": t.updated_at}
            for t in waiting
        ],
        "active_limit_reached": len(active) >= wip.max_active_tasks,
        "waiting_limit_reached": len(waiting) >= wip.max_waiting_tasks,
        "total_limit_reached": total_open >= wip.max_total_open_wip,
    }


def evaluate_gate(
    state: LedgerState,
    now: datetime,
    *,
    action: str = "status",
    estimated_minutes: float = 0.0,
    task_id: str | None = None,
    target_wip_status: str = "active",
    force_reason: str | None = None,
) -> dict[str, Any]:
    if action not in VALID_ACTIONS:
        raise ValueError(f"Invalid action: {action}")
    est = validate_finite_number(estimated_minutes, "estimated_minutes", allow_zero=True)

    usage = compute_week_usage(state, now)
    wip = compute_wip_summary(state)
    reasons_block: list[str] = []
    reasons_warn: list[str] = []

    projected_minutes = round(usage["total_minutes"] + est, 2)
    soft = state.policy.budget.soft_limit_minutes
    hard = state.policy.budget.hard_limit_minutes

    # 1. Time budget evaluation
    if usage["hard_exceeded"]:
        reasons_block.append(
            f"WEEKLY_HARD_LIMIT_EXCEEDED: {usage['total_minutes']:.1f}m / {hard:.1f}m (5h ceiling)"
        )
    elif est > 0 and projected_minutes > hard:
        reasons_block.append(
            f"PROJECTED_HARD_LIMIT_EXCEEDED: current {usage['total_minutes']:.1f}m + est {est:.1f}m = {projected_minutes:.1f}m > {hard:.1f}m"
        )
    elif (
        action == "start_session"
        and est == 0
        and usage["total_minutes"] + state.policy.budget.stale_session_timeout_minutes > hard
    ):
        # 予定時間なしは、1回に計上されうる最大 (打ち切り上限) まで延びるものとして判定する
        reasons_block.append(
            f"ESTIMATE_REQUIRED: {usage['remaining_to_hard_minutes']:.1f}m left this week; "
            f"specify --estimated-minutes (no estimate is treated as "
            f"{state.policy.budget.stale_session_timeout_minutes:.0f}m)"
        )
    elif usage["soft_exceeded"] or (est > 0 and projected_minutes >= soft):
        reasons_warn.append(
            f"WEEKLY_SOFT_LIMIT_REACHED: projected {projected_minutes:.1f}m >= {soft:.1f}m (3h soft threshold)"
        )

    if usage["in_flight_stale"]:
        reasons_warn.append(
            f"STALE_ACTIVE_SESSION: session exceeded {state.policy.budget.stale_session_timeout_minutes:.0f}m cap and should be stopped"
        )

    if est > state.policy.budget.max_session_minutes:
        reasons_warn.append(
            f"SESSION_LENGTH_EXCEEDS_RECOMMENDED: est {est:.1f}m > max_session {state.policy.budget.max_session_minutes:.0f}m"
        )

    # 2. Session concurrency & WIP evaluation
    if action == "start_session":
        if state.active_session is not None:
            reasons_block.append(
                f"SESSION_ALREADY_ACTIVE: {state.active_session.session_id} (task={state.active_session.task_id})"
            )
        if task_id:
            existing = state.tasks.get(task_id)
            if existing is None:
                if wip["active_limit_reached"]:
                    reasons_block.append(
                        f"WIP_ACTIVE_LIMIT_REACHED: {wip['active_count']}/{wip['max_active_tasks']}"
                    )
                if wip["total_limit_reached"]:
                    reasons_block.append(
                        f"WIP_TOTAL_LIMIT_REACHED: {wip['total_open_count']}/{wip['max_total_open_wip']}"
                    )
            elif existing.status == "waiting":
                if wip["active_limit_reached"]:
                    reasons_block.append(
                        f"WIP_ACTIVE_LIMIT_REACHED: cannot activate waiting task {task_id} ({wip['active_count']}/{wip['max_active_tasks']})"
                    )
            elif existing.status in ("done", "cancelled"):
                if wip["active_limit_reached"]:
                    reasons_block.append(
                        f"WIP_ACTIVE_LIMIT_REACHED: cannot reopen {task_id} ({wip['active_count']}/{wip['max_active_tasks']})"
                    )
                if wip["total_limit_reached"]:
                    reasons_block.append(
                        f"WIP_TOTAL_LIMIT_REACHED: cannot reopen {task_id} ({wip['total_open_count']}/{wip['max_total_open_wip']})"
                    )

    elif action == "add_wip":
        if task_id and task_id in state.tasks and state.tasks[task_id].status in OPEN_WIP_STATUSES:
            reasons_block.append(f"WIP_TASK_ALREADY_OPEN: {task_id}")
        else:
            if target_wip_status == "active" and wip["active_limit_reached"]:
                reasons_block.append(
                    f"WIP_ACTIVE_LIMIT_REACHED: {wip['active_count']}/{wip['max_active_tasks']}"
                )
            if target_wip_status == "waiting" and wip["waiting_limit_reached"]:
                reasons_block.append(
                    f"WIP_WAITING_LIMIT_REACHED: {wip['waiting_count']}/{wip['max_waiting_tasks']}"
                )
            if target_wip_status in OPEN_WIP_STATUSES and wip["total_limit_reached"]:
                reasons_block.append(
                    f"WIP_TOTAL_LIMIT_REACHED: {wip['total_open_count']}/{wip['max_total_open_wip']}"
                )

    elif action == "activate_wip":
        if wip["active_limit_reached"]:
            reasons_block.append(
                f"WIP_ACTIVE_LIMIT_REACHED: {wip['active_count']}/{wip['max_active_tasks']}"
            )

    elif action == "status":
        if wip["active_count"] > wip["max_active_tasks"]:
            reasons_block.append(
                f"WIP_ACTIVE_OVER_LIMIT: {wip['active_count']}/{wip['max_active_tasks']}"
            )
        if wip["waiting_count"] > wip["max_waiting_tasks"]:
            reasons_block.append(
                f"WIP_WAITING_OVER_LIMIT: {wip['waiting_count']}/{wip['max_waiting_tasks']}"
            )
        if wip["total_open_count"] > wip["max_total_open_wip"]:
            reasons_block.append(
                f"WIP_TOTAL_OVER_LIMIT: {wip['total_open_count']}/{wip['max_total_open_wip']}"
            )

    override_used = False
    if reasons_block:
        if force_reason is not None:
            if not force_reason.strip():
                raise ValueError("--force-reason must not be empty")
            decision = "override"
            allowed = True
            override_used = True
        else:
            decision = "block"
            allowed = False
    elif reasons_warn:
        decision = "warn"
        allowed = True
    else:
        decision = "allow"
        allowed = True

    return {
        "mode": state.mode,
        "action": action,
        "decision": decision,
        "allowed": allowed,
        "override_used": override_used,
        "override_reason": force_reason.strip() if override_used and force_reason else None,
        "projected_minutes": projected_minutes,
        "block_reasons": reasons_block,
        "warn_reasons": reasons_warn,
        "usage": usage,
        "wip": wip,
        "active_session": (
            {
                "session_id": state.active_session.session_id,
                "task_id": state.active_session.task_id,
                "started_at": state.active_session.started_at,
            }
            if state.active_session
            else None
        ),
        "corrupted_ledger_lines": state.corrupted_lines,
    }


def build_weekly_report(
    state: LedgerState,
    now: datetime,
    weeks: int = 2,
) -> dict[str, Any]:
    weeks = validate_positive_int(weeks, "weeks")
    tz = resolve_tz(state.timezone_name)
    now_local = now.astimezone(tz)
    _, current_monday, _ = iso_week_bounds(now_local)

    rows: list[dict[str, Any]] = []
    for offset in range(weeks - 1, -1, -1):
        target_monday = current_monday - timedelta(days=7 * offset)
        week_id, _, _ = iso_week_bounds(target_monday)
        u = compute_week_usage(state, now_local, week_spec=week_id)
        rows.append(
            {
                "week_id": week_id,
                "total_minutes": u["total_minutes"],
                "total_hours": u["total_hours"],
                "soft_limit_minutes": u["soft_limit_minutes"],
                "hard_limit_minutes": u["hard_limit_minutes"],
                "status": (
                    "OVER_HARD"
                    if u["total_minutes"] > u["hard_limit_minutes"]
                    else ("OVER_SOFT" if u["soft_exceeded"] else "WITHIN_BUDGET")
                ),
                "clamped_sessions": u["clamped_sessions"],
                "overrides": u["overrides"],
                "by_task_minutes": u["by_task_minutes"],
            }
        )

    return {
        "mode": state.mode,
        "generated_at": now_local.isoformat(),
        "weeks_covered": weeks,
        "summary": {
            "total_minutes_all_weeks": round(sum(r["total_minutes"] for r in rows), 2),
            "weeks_within_hard_limit": sum(
                1 for r in rows if r["status"] != "OVER_HARD"
            ),
            "weeks_within_soft_limit": sum(
                1 for r in rows if r["status"] == "WITHIN_BUDGET"
            ),
            "total_overrides": len(state.override_times),
            "total_clamped_sessions": state.clamped_count,
        },
        "weeks": rows,
        "wip": compute_wip_summary(state),
    }


def _print_result(payload: dict[str, Any], as_json: bool) -> None:
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return

    if "usage" in payload:
        u = payload["usage"]
        w = payload["wip"]
        print(
            f"[{payload['mode'].upper()}] decision={payload['decision'].upper()} "
            f"week={u['week_id']} time={u['total_minutes']:.1f}m/{u['soft_limit_minutes']:.0f}m(soft)/{u['hard_limit_minutes']:.0f}m(hard) "
            f"wip=active:{w['active_count']}/{w['max_active_tasks']},waiting:{w['waiting_count']}/{w['max_waiting_tasks']},total:{w['total_open_count']}/{w['max_total_open_wip']}"
        )
        for r in payload["block_reasons"]:
            print(f"  BLOCK: {r}")
        for r in payload["warn_reasons"]:
            print(f"  WARN:  {r}")
        if payload.get("override_used"):
            print(f"  OVERRIDE: {payload['override_reason']}")
        if payload.get("corrupted_ledger_lines"):
            print(f"  WARN:  CORRUPTED_LEDGER_LINES: {payload['corrupted_ledger_lines']} line(s) skipped")
    elif "weeks" in payload:
        print(f"[{payload['mode'].upper()}] Weekly Report ({payload['weeks_covered']}w)")
        for row in payload["weeks"]:
            print(
                f"  {row['week_id']}: {row['total_minutes']:.1f}m ({row['total_hours']:.2f}h) "
                f"[{row['status']}] clamped={row['clamped_sessions']} overrides={row['overrides']}"
            )
    else:
        print(json.dumps(payload, ensure_ascii=False))


def cmd_init(args: argparse.Namespace, config: dict[str, Any], ledger: Path) -> int:
    tz = resolve_tz(config.get("timezone", "Asia/Tokyo"))
    now = parse_iso_datetime(args.now, tz)
    mode = args.mode or config.get("default_mode", "leave")
    policy = build_policy(config, mode)
    event = {
        "type": "mode_changed",
        "ts": now.isoformat(),
        "mode": policy.mode,
        "reason": "init",
        "overrides": {},
    }
    append_event(ledger, event)
    out = {"ok": True, "event": "mode_changed", "mode": policy.mode, "ledger": str(ledger)}
    _print_result(out, args.json)
    return 0


def cmd_mode_set(args: argparse.Namespace, config: dict[str, Any], ledger: Path) -> int:
    tz = resolve_tz(config.get("timezone", "Asia/Tokyo"))
    now = parse_iso_datetime(args.now, tz)
    overrides: dict[str, Any] = {}
    if args.soft_hours is not None:
        overrides["soft_limit_minutes"] = round(args.soft_hours * 60.0, 2)
    if args.hard_hours is not None:
        overrides["hard_limit_minutes"] = round(args.hard_hours * 60.0, 2)
    if args.max_active is not None:
        overrides["max_active_tasks"] = args.max_active
    if args.max_waiting is not None:
        overrides["max_waiting_tasks"] = args.max_waiting
    if args.max_total is not None:
        overrides["max_total_open_wip"] = args.max_total

    policy = build_policy(config, args.mode, overrides)
    append_event(
        ledger,
        {
            "type": "mode_changed",
            "ts": now.isoformat(),
            "mode": policy.mode,
            "reason": args.reason or "manual",
            "overrides": overrides,
        },
    )
    out = {
        "ok": True,
        "mode": policy.mode,
        "soft_limit_minutes": policy.budget.soft_limit_minutes,
        "hard_limit_minutes": policy.budget.hard_limit_minutes,
        "wip_limits": {
            "max_active_tasks": policy.wip.max_active_tasks,
            "max_waiting_tasks": policy.wip.max_waiting_tasks,
            "max_total_open_wip": policy.wip.max_total_open_wip,
        },
    }
    _print_result(out, args.json)
    return 0


def cmd_status(args: argparse.Namespace, config: dict[str, Any], ledger: Path) -> int:
    state = replay_ledger(ledger, config)
    tz = resolve_tz(state.timezone_name)
    now = parse_iso_datetime(args.now, tz)
    result = evaluate_gate(state, now, action="status")
    if args.week:
        result["usage"] = compute_week_usage(state, now, week_spec=args.week)
    _print_result(result, args.json)
    return 0


def cmd_check(args: argparse.Namespace, config: dict[str, Any], ledger: Path) -> int:
    state = replay_ledger(ledger, config)
    tz = resolve_tz(state.timezone_name)
    now = parse_iso_datetime(args.now, tz)
    result = evaluate_gate(
        state,
        now,
        action=args.action,
        estimated_minutes=args.estimated_minutes,
        task_id=args.task_id,
        target_wip_status=args.wip_status,
        force_reason=args.force_reason,
    )
    if args.record:
        append_event(
            ledger,
            {
                "type": "gate_checked",
                "ts": now.isoformat(),
                "action": args.action,
                "decision": result["decision"],
                "task_id": args.task_id,
                "estimated_minutes": args.estimated_minutes,
                "block_reasons": result["block_reasons"],
                "warn_reasons": result["warn_reasons"],
                "override_used": result["override_used"],
                "override_reason": result["override_reason"],
            },
        )
    _print_result(result, args.json)
    if not result["allowed"]:
        return 1
    if result["decision"] == "warn" and args.strict_soft:
        return 2
    return 0


def cmd_session_start(args: argparse.Namespace, config: dict[str, Any], ledger: Path) -> int:
    state = replay_ledger(ledger, config)
    tz = resolve_tz(state.timezone_name)
    now = parse_iso_datetime(args.now, tz)
    gate = evaluate_gate(
        state,
        now,
        action="start_session",
        estimated_minutes=args.estimated_minutes,
        task_id=args.task_id,
        force_reason=args.force_reason,
    )
    if not gate["allowed"]:
        _print_result(gate, args.json)
        return 1

    existing = state.tasks.get(args.task_id)
    if existing is None:
        append_event(
            ledger,
            {
                "type": "wip_added",
                "ts": now.isoformat(),
                "task_id": args.task_id,
                "title": args.title or args.task_id,
                "status": "active",
                "source": "session_start",
                "override_used": gate["override_used"],
                "override_reason": gate["override_reason"],
            },
        )
    elif existing.status != "active":
        append_event(
            ledger,
            {
                "type": "wip_transitioned",
                "ts": now.isoformat(),
                "task_id": args.task_id,
                "status": "active",
                "override_used": gate["override_used"],
                "override_reason": gate["override_reason"],
            },
        )

    session_id = f"sess-{uuid.uuid4().hex[:8]}"
    append_event(
        ledger,
        {
            "type": "session_started",
            "ts": now.isoformat(),
            "session_id": session_id,
            "task_id": args.task_id,
            "started_at": now.isoformat(),
            "note": args.note or "",
            "override_used": gate["override_used"],
            "override_reason": gate["override_reason"],
        },
    )
    out = {
        "ok": True,
        "session_id": session_id,
        "task_id": args.task_id,
        "started_at": now.isoformat(),
        "decision": gate["decision"],
        "warn_reasons": gate["warn_reasons"],
        "override_used": gate["override_used"],
    }
    _print_result(out, args.json)
    return 0


def cmd_session_stop(args: argparse.Namespace, config: dict[str, Any], ledger: Path) -> int:
    state = replay_ledger(ledger, config)
    if state.active_session is None:
        out = {"ok": False, "error": "NO_ACTIVE_SESSION"}
        _print_result(out, args.json)
        return 1

    if args.session_id and args.session_id != state.active_session.session_id:
        out = {
            "ok": False,
            "error": "SESSION_ID_MISMATCH",
            "active_session_id": state.active_session.session_id,
        }
        _print_result(out, args.json)
        return 1

    tz = resolve_tz(state.timezone_name)
    now = parse_iso_datetime(args.now, tz)
    started_dt = parse_iso_datetime(state.active_session.started_at, tz)
    if now < started_dt:
        raise ValueError("Stop time cannot be earlier than session start time")

    raw_minutes = (now - started_dt).total_seconds() / 60.0
    cap = state.policy.budget.stale_session_timeout_minutes
    clamped = raw_minutes > cap
    recorded_minutes = round(min(raw_minutes, cap), 2)

    append_event(
        ledger,
        {
            "type": "session_stopped",
            "ts": now.isoformat(),
            "session_id": state.active_session.session_id,
            "task_id": state.active_session.task_id,
            "started_at": state.active_session.started_at,
            "ended_at": now.isoformat(),
            "raw_minutes": round(raw_minutes, 2),
            "duration_minutes": recorded_minutes,
            "clamped": clamped,
            "note": args.note or "",
        },
    )
    new_state = replay_ledger(ledger, config)
    usage = compute_week_usage(new_state, now)
    out = {
        "ok": True,
        "session_id": state.active_session.session_id,
        "task_id": state.active_session.task_id,
        "raw_minutes": round(raw_minutes, 2),
        "duration_minutes": recorded_minutes,
        "clamped": clamped,
        "week_total_minutes": usage["total_minutes"],
        "soft_exceeded": usage["soft_exceeded"],
        "hard_exceeded": usage["hard_exceeded"],
    }
    _print_result(out, args.json)
    return 0


def cmd_log(args: argparse.Namespace, config: dict[str, Any], ledger: Path) -> int:
    minutes = validate_finite_number(args.minutes, "minutes")
    state = replay_ledger(ledger, config)
    tz = resolve_tz(state.timezone_name)
    at_dt = parse_iso_datetime(args.at, tz)

    gate = evaluate_gate(
        state,
        at_dt,
        action="status",
        estimated_minutes=minutes,
        force_reason=args.force_reason,
    )
    if not gate["allowed"] and not args.allow_post_facto:
        _print_result(gate, args.json)
        return 1

    append_event(
        ledger,
        {
            "type": "time_logged",
            "ts": at_dt.isoformat(),
            "logged_at": at_dt.isoformat(),
            "task_id": args.task_id,
            "duration_minutes": round(minutes, 2),
            "note": args.note or "",
            "override_used": gate["override_used"],
            "override_reason": gate["override_reason"],
        },
    )
    new_state = replay_ledger(ledger, config)
    usage = compute_week_usage(new_state, at_dt)
    out = {
        "ok": True,
        "task_id": args.task_id,
        "duration_minutes": round(minutes, 2),
        "week_id": usage["week_id"],
        "week_total_minutes": usage["total_minutes"],
        "soft_exceeded": usage["soft_exceeded"],
        "hard_exceeded": usage["hard_exceeded"],
        "override_used": gate["override_used"],
    }
    _print_result(out, args.json)
    return 0


def cmd_wip_add(args: argparse.Namespace, config: dict[str, Any], ledger: Path) -> int:
    if args.status not in OPEN_WIP_STATUSES:
        raise ValueError(f"Initial WIP status must be one of {OPEN_WIP_STATUSES}")
    state = replay_ledger(ledger, config)
    tz = resolve_tz(state.timezone_name)
    now = parse_iso_datetime(args.now, tz)
    gate = evaluate_gate(
        state,
        now,
        action="add_wip",
        task_id=args.task_id,
        target_wip_status=args.status,
        force_reason=args.force_reason,
    )
    if not gate["allowed"]:
        _print_result(gate, args.json)
        return 1

    append_event(
        ledger,
        {
            "type": "wip_added",
            "ts": now.isoformat(),
            "task_id": args.task_id,
            "title": args.title,
            "status": args.status,
            "source": args.source,
            "override_used": gate["override_used"],
            "override_reason": gate["override_reason"],
        },
    )
    out = {
        "ok": True,
        "task_id": args.task_id,
        "title": args.title,
        "status": args.status,
        "decision": gate["decision"],
        "override_used": gate["override_used"],
    }
    _print_result(out, args.json)
    return 0


def cmd_wip_move(args: argparse.Namespace, config: dict[str, Any], ledger: Path) -> int:
    if args.status not in VALID_WIP_STATUSES:
        raise ValueError(f"Invalid status: {args.status}")
    state = replay_ledger(ledger, config)
    if args.task_id not in state.tasks:
        out = {"ok": False, "error": f"TASK_NOT_FOUND: {args.task_id}"}
        _print_result(out, args.json)
        return 1

    current = state.tasks[args.task_id]
    tz = resolve_tz(state.timezone_name)
    now = parse_iso_datetime(args.now, tz)
    gate_override = False
    override_reason = None

    if (
        args.status != "active"
        and state.active_session is not None
        and state.active_session.task_id == args.task_id
    ):
        if args.force_reason:
            if not args.force_reason.strip():
                raise ValueError("--force-reason must not be empty")
            gate_override = True
            override_reason = args.force_reason.strip()
        else:
            out = {
                "ok": False,
                "decision": "block",
                "block_reasons": [
                    f"SESSION_ACTIVE_FOR_TASK: stop session {state.active_session.session_id} before moving {args.task_id}"
                ],
            }
            _print_result(out, args.json)
            return 1

    if args.status == "active" and current.status != "active":
        gate = evaluate_gate(
            state,
            now,
            action="activate_wip",
            task_id=args.task_id,
            force_reason=args.force_reason,
        )
        if not gate["allowed"]:
            _print_result(gate, args.json)
            return 1
        gate_override = gate["override_used"]
        override_reason = gate["override_reason"]
    elif args.status == "waiting" and current.status != "waiting":
        wip = compute_wip_summary(state)
        blocked = False
        reasons = []
        if wip["waiting_limit_reached"]:
            blocked = True
            reasons.append(
                f"WIP_WAITING_LIMIT_REACHED: {wip['waiting_count']}/{wip['max_waiting_tasks']}"
            )
        if current.status not in OPEN_WIP_STATUSES and wip["total_limit_reached"]:
            blocked = True
            reasons.append(
                f"WIP_TOTAL_LIMIT_REACHED: {wip['total_open_count']}/{wip['max_total_open_wip']}"
            )
        if blocked:
            if args.force_reason:
                if not args.force_reason.strip():
                    raise ValueError("--force-reason must not be empty")
                gate_override = True
                override_reason = args.force_reason.strip()
            else:
                out = {"ok": False, "decision": "block", "block_reasons": reasons}
                _print_result(out, args.json)
                return 1

    append_event(
        ledger,
        {
            "type": "wip_transitioned",
            "ts": now.isoformat(),
            "task_id": args.task_id,
            "from_status": current.status,
            "status": args.status,
            "override_used": gate_override,
            "override_reason": override_reason,
        },
    )
    out = {
        "ok": True,
        "task_id": args.task_id,
        "from_status": current.status,
        "status": args.status,
        "override_used": gate_override,
    }
    _print_result(out, args.json)
    return 0


def cmd_wip_list(args: argparse.Namespace, config: dict[str, Any], ledger: Path) -> int:
    state = replay_ledger(ledger, config)
    tasks = list(state.tasks.values())
    if not args.all:
        tasks = [t for t in tasks if t.status in OPEN_WIP_STATUSES]
    out = {
        "mode": state.mode,
        "wip": compute_wip_summary(state),
        "tasks": [
            {
                "task_id": t.task_id,
                "title": t.title,
                "status": t.status,
                "source": t.source,
                "updated_at": t.updated_at,
            }
            for t in tasks
        ],
    }
    _print_result(out, args.json)
    return 0


def cmd_report(args: argparse.Namespace, config: dict[str, Any], ledger: Path) -> int:
    state = replay_ledger(ledger, config)
    tz = resolve_tz(state.timezone_name)
    now = parse_iso_datetime(args.now, tz)
    out = build_weekly_report(state, now, weeks=args.weeks)
    _print_result(out, args.json)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="leave_mode",
        description="育休モード (週3〜5時間上限 + WIP制限) ガバナンスCLI",
    )
    p.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG_PATH,
        help="Path to config.json",
    )
    p.add_argument(
        "--ledger",
        type=Path,
        default=DEFAULT_LEDGER_PATH,
        help="Path to append-only JSONL ledger",
    )
    p.add_argument("--json", action="store_true", help="Output JSON")

    sub = p.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Initialize leave mode ledger")
    p_init.add_argument("--mode", choices=VALID_MODES, default="leave")
    p_init.add_argument("--now", default=None)

    p_mode = sub.add_parser("mode", help="Manage mode")
    mode_sub = p_mode.add_subparsers(dest="mode_cmd", required=True)
    p_mode_set = mode_sub.add_parser("set", help="Set mode and optional limits")
    p_mode_set.add_argument("mode", choices=VALID_MODES)
    p_mode_set.add_argument("--soft-hours", type=float, default=None)
    p_mode_set.add_argument("--hard-hours", type=float, default=None)
    p_mode_set.add_argument("--max-active", type=int, default=None)
    p_mode_set.add_argument("--max-waiting", type=int, default=None)
    p_mode_set.add_argument("--max-total", type=int, default=None)
    p_mode_set.add_argument("--reason", default=None)
    p_mode_set.add_argument("--now", default=None)

    p_status = sub.add_parser("status", help="Show current budget and WIP status")
    p_status.add_argument("--week", default=None, help="ISO week YYYY-Www")
    p_status.add_argument("--now", default=None)

    p_check = sub.add_parser("check", help="Evaluate leave mode gate")
    p_check.add_argument("--action", choices=VALID_ACTIONS, default="start_session")
    p_check.add_argument("--estimated-minutes", type=float, default=0.0)
    p_check.add_argument("--task-id", default=None)
    p_check.add_argument("--wip-status", choices=OPEN_WIP_STATUSES, default="active")
    p_check.add_argument("--strict-soft", action="store_true")
    p_check.add_argument("--record", action="store_true")
    p_check.add_argument("--force-reason", default=None)
    p_check.add_argument("--now", default=None)

    p_sess = sub.add_parser("session", help="Manage work sessions")
    sess_sub = p_sess.add_subparsers(dest="session_cmd", required=True)
    p_s_start = sess_sub.add_parser("start", help="Start a work session")
    p_s_start.add_argument("--task-id", required=True)
    p_s_start.add_argument("--title", default=None)
    p_s_start.add_argument("--note", default=None)
    p_s_start.add_argument("--estimated-minutes", type=float, default=0.0)
    p_s_start.add_argument("--force-reason", default=None)
    p_s_start.add_argument("--now", default=None)

    p_s_stop = sess_sub.add_parser("stop", help="Stop active work session")
    p_s_stop.add_argument("--session-id", default=None)
    p_s_stop.add_argument("--note", default=None)
    p_s_stop.add_argument("--now", default=None)

    p_log = sub.add_parser("log", help="Log completed work minutes directly")
    p_log.add_argument("--minutes", type=float, required=True)
    p_log.add_argument("--task-id", required=True)
    p_log.add_argument("--note", default=None)
    p_log.add_argument("--at", default=None)
    p_log.add_argument("--allow-post-facto", action="store_true")
    p_log.add_argument("--force-reason", default=None)

    p_wip = sub.add_parser("wip", help="Manage WIP tasks")
    wip_sub = p_wip.add_subparsers(dest="wip_cmd", required=True)
    p_w_add = wip_sub.add_parser("add", help="Add a WIP task")
    p_w_add.add_argument("--task-id", required=True)
    p_w_add.add_argument("--title", required=True)
    p_w_add.add_argument("--status", choices=OPEN_WIP_STATUSES, default="active")
    p_w_add.add_argument("--source", default="manual")
    p_w_add.add_argument("--force-reason", default=None)
    p_w_add.add_argument("--now", default=None)

    p_w_move = wip_sub.add_parser("move", help="Transition WIP task status")
    p_w_move.add_argument("--task-id", required=True)
    p_w_move.add_argument("--status", choices=VALID_WIP_STATUSES, required=True)
    p_w_move.add_argument("--force-reason", default=None)
    p_w_move.add_argument("--now", default=None)

    p_w_list = wip_sub.add_parser("list", help="List WIP tasks")
    p_w_list.add_argument("--all", action="store_true")

    p_rep = sub.add_parser("report", help="Generate multi-week summary report")
    p_rep.add_argument("--weeks", type=int, default=2)
    p_rep.add_argument("--now", default=None)

    return p


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    parser = build_parser()
    args = parser.parse_args(argv)
    config = load_config(args.config)

    try:
        if args.command == "init":
            return cmd_init(args, config, args.ledger)
        if args.command == "mode" and args.mode_cmd == "set":
            return cmd_mode_set(args, config, args.ledger)
        if args.command == "status":
            return cmd_status(args, config, args.ledger)
        if args.command == "check":
            return cmd_check(args, config, args.ledger)
        if args.command == "session" and args.session_cmd == "start":
            return cmd_session_start(args, config, args.ledger)
        if args.command == "session" and args.session_cmd == "stop":
            return cmd_session_stop(args, config, args.ledger)
        if args.command == "log":
            return cmd_log(args, config, args.ledger)
        if args.command == "wip" and args.wip_cmd == "add":
            return cmd_wip_add(args, config, args.ledger)
        if args.command == "wip" and args.wip_cmd == "move":
            return cmd_wip_move(args, config, args.ledger)
        if args.command == "wip" and args.wip_cmd == "list":
            return cmd_wip_list(args, config, args.ledger)
        if args.command == "report":
            return cmd_report(args, config, args.ledger)
    except ValueError as exc:
        err = {"ok": False, "error": str(exc)}
        _print_result(err, getattr(args, "json", False))
        return 2
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

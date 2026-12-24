"""Tests for append-only State Transition Ledger & Writing Log (scripts/viewer/state_ledger.py)."""
from __future__ import annotations

import hashlib
import http.client
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
VIEWER_DIR = ROOT / "scripts" / "viewer"
if str(VIEWER_DIR) not in sys.path:
    sys.path.insert(0, str(VIEWER_DIR))

import build_viewer  # noqa: E402
import negative_ledger  # noqa: E402
import state_ledger  # noqa: E402
import viewer_cli  # noqa: E402

WORK_ID = "000148_000751"


def test_append_verify_supersede_and_tamper_detection(tmp_path: Path):
    p = tmp_path / "state_ledger.jsonl"
    assert state_ledger.verify_ledger(p)["ok"] is True

    e1 = state_ledger.append_entry(
        p,
        work=WORK_ID,
        kind="transition",
        action="confirm",
        target_type="character",
        target_id="c1",
        target_label="圭さん",
        from_state="candidate",
        to_state="confirmed",
        reason="冒頭から中心人物として確定",
    )
    assert e1["seq"] == 1
    assert e1["id"] == "stl-000001"
    assert e1["prev_sha256"] == state_ledger.GENESIS_SHA

    e2 = state_ledger.append_entry(
        p,
        work=WORK_ID,
        kind="writing_log",
        action="revise",
        target_type="scene",
        target_id="scene:3",
        target_label="場面3 宿屋の会話",
        from_state="draft",
        to_state="revised",
        reason="圭さんの確定設定に合わせて語尾を調整",
        trigger="revision",
        caused_by=[e1["id"]],
        writing={
            "scenes": [3],
            "before_sha256": hashlib.sha256(b"before").hexdigest(),
            "after_sha256": hashlib.sha256(b"after-longer").hexdigest(),
            "before_chars": 120,
            "after_chars": 135,
            "diff_summary": "対話の末尾を簡潔化（+15字）",
        },
    )
    assert e2["seq"] == 2
    assert e2["prev_sha256"] == e1["entry_sha256"]
    assert e2["writing"]["char_delta"] == 15

    e3 = state_ledger.append_entry(
        p,
        work=WORK_ID,
        kind="supersede",
        action="supersede",
        target_type="scene",
        target_id="scene:3",
        reason="場面番号の誤記を訂正（正しくは場面4）",
        supersedes_id=e2["id"],
    )
    assert e3["seq"] == 3
    assert e2["id"] in e3["cause"]["caused_by"]

    v = state_ledger.verify_ledger(p)
    assert v["ok"] is True
    assert v["count"] == 3
    assert v["active_count"] == 2
    assert v["superseded_count"] == 1

    # Tamper line 1 and confirm detection + append refusal
    raw_lines = p.read_text(encoding="utf-8").splitlines()
    tampered = raw_lines[0].replace("圭さん", "圭様")
    p.write_text("\n".join([tampered, *raw_lines[1:]]) + "\n", encoding="utf-8")
    v_bad = state_ledger.verify_ledger(p)
    assert v_bad["ok"] is False
    assert any("entry_sha256 mismatch" in err for err in v_bad["errors"])

    with pytest.raises(state_ledger.StateLedgerIntegrityError):
        state_ledger.append_entry(
            p,
            work=WORK_ID,
            kind="writing_log",
            action="note",
            target_type="work",
            target_id=WORK_ID,
            reason="改ざん後の追記は拒否されるべき",
        )


def test_causal_dag_trace_and_timeline_filtering(tmp_path: Path):
    p = tmp_path / "state_ledger.jsonl"
    e1 = state_ledger.append_entry(
        p, work=WORK_ID, kind="transition", action="confirm",
        target_type="character", target_id="c1", target_label="圭さん",
        from_state="candidate", to_state="confirmed", reason="登場確認",
    )
    e2 = state_ledger.append_entry(
        p, work=WORK_ID, kind="writing_log", action="revise",
        target_type="manuscript", target_id="ch1",
        reason="c1確定に伴う改稿", trigger="revision",
        caused_by=[e1["id"], "diag:S1-001"],
    )
    e3 = state_ledger.append_entry(
        p, work=WORK_ID, kind="transition", action="reject",
        target_type="character", target_id="c_noise", target_label="豆腐屋",
        from_state="candidate", to_state="rejected",
        reason="職業名詞であり登場人物ではない",
        trigger="negative_feedback",
        caused_by=[e2["id"]],
        negative_entry_ids=["neg-000001"],
    )
    # Other work entry for isolation check
    state_ledger.append_entry(
        p, work="other_work", kind="writing_log", action="note",
        target_type="work", target_id="other_work", reason="別作品ログ",
    )

    entries = state_ledger.load_entries(p, verify=True)
    tr = state_ledger.trace_causality(entries, e2["id"], direction="both")
    assert tr["root"]["id"] == e2["id"]
    assert [a["id"] for a in tr["ancestors"]] == [e1["id"]]
    assert [d["id"] for d in tr["descendants"]] == [e3["id"]]
    assert tr["external_refs"][e2["id"]] == ["diag:S1-001"]
    assert tr["external_refs"][e3["id"]] == ["neg-000001"]

    summ = state_ledger.summarize_ledger(entries, work=WORK_ID)
    assert summ["total"] == 3
    assert summ["causal_links"] == 3  # e2 has 2, e3 has 1
    assert summ["negative_links"] == 1
    assert summ["latest_states"]["character:c1"]["state"] == "confirmed"
    assert summ["latest_states"]["character:c_noise"]["state"] == "rejected"

    tl = state_ledger.reconstruct_timeline(entries, work=WORK_ID, target_id="c1")
    assert [x["id"] for x in tl] == [e1["id"]]


def test_validation_rejects_dangling_refs_and_bad_inputs(tmp_path: Path):
    p = tmp_path / "state_ledger.jsonl"
    # Dangling internal stl-* ref
    with pytest.raises(state_ledger.StateLedgerValidationError):
        state_ledger.append_entry(
            p, work=WORK_ID, kind="writing_log", action="revise",
            target_type="manuscript", target_id="m1",
            reason="存在しないID参照", caused_by=["stl-000099"],
        )
    # Control character in reason
    with pytest.raises(state_ledger.StateLedgerValidationError):
        state_ledger.append_entry(
            p, work=WORK_ID, kind="writing_log", action="note",
            target_type="work", target_id=WORK_ID, reason="bad\x00char",
        )
    # Missing reason for writing_log
    with pytest.raises(state_ledger.StateLedgerValidationError):
        state_ledger.append_entry(
            p, work=WORK_ID, kind="writing_log", action="note",
            target_type="work", target_id=WORK_ID, reason="",
        )
    # Invalid sha256
    with pytest.raises(state_ledger.StateLedgerValidationError):
        state_ledger.append_entry(
            p, work=WORK_ID, kind="writing_log", action="revise",
            target_type="manuscript", target_id="m1", reason="bad hash",
            writing={"before_sha256": "not-a-sha"},
        )


def _http_req(port: int, method: str, path: str, payload: dict | None = None) -> tuple[int, dict]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    headers = {"Host": f"127.0.0.1:{port}"}
    body = None
    if payload is not None:
        headers["Origin"] = f"http://127.0.0.1:{port}"
        headers["Content-Type"] = "application/json"
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    conn.request(method, path, body=body, headers=headers)
    resp = conn.getresponse()
    raw = resp.read().decode("utf-8")
    conn.close()
    return resp.status, json.loads(raw)


def test_viewer_server_ops_and_state_log_integration_on_real_work(tmp_path: Path):
    ledger_path = tmp_path / "characters.yaml"
    ledger_path.write_text(
        "characters:\n"
        "  - id: c1\n"
        "    name: 圭さん\n"
        "    status: candidate\n"
        "    foreshadowings:\n"
        "      - id: fs1\n"
        "        label: 噴火の予兆\n"
        "        state: open\n"
        "        status: confirmed\n"
        "  - id: c2\n"
        "    name: 豆腐屋\n"
        "    status: candidate\n"
        "entries: []\n",
        encoding="utf-8",
    )
    neg_path = tmp_path / "negative_ledger.jsonl"
    st_path = tmp_path / "state_ledger.jsonl"

    srv = viewer_cli.make_server(
        WORK_ID,
        ledger_path,
        port=0,
        negative_ledger_path=neg_path,
        state_ledger_path=st_path,
    )
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        # 1. Confirm c1, reject c2 (with rejectionReason -> cross-links negative_ledger), resolve fs1
        code, body = _http_req(port, "POST", "/api/ops", {
            "reason": "第1回精査",
            "ops": [
                {"op": "upsert", "kind": "character", "id": "c1",
                 "fields": {"name": "圭さん", "status": "confirmed"}},
                {"op": "upsert", "kind": "character", "id": "c2",
                 "rejectionReason": "職業名であり登場人物ではない",
                 "reasonCode": "not_a_person",
                 "fields": {"name": "豆腐屋", "status": "rejected"}},
                {"op": "upsert", "kind": "foreshadowing", "host": "c1", "id": "fs1",
                 "fields": {"label": "噴火の予兆", "state": "resolved", "resolvedScene": 2, "status": "confirmed"}},
                {"op": "upsert", "kind": "character",
                 "fields": {"name": "碌さん", "status": "confirmed"}},
            ],
        })
        assert code == 200 and body["ok"] is True
        assert len(body["negativeEntries"]) == 1
        assert len(body["stateEntries"]) == 4

        # 2. No-op upsert must NOT emit a duplicate state transition
        code_noop, body_noop = _http_req(port, "POST", "/api/ops", {
            "ops": [
                {"op": "upsert", "kind": "character", "id": "c1",
                 "fields": {"name": "圭さん", "status": "confirmed"}},
            ],
        })
        assert code_noop == 200 and "stateEntries" not in body_noop

        # 3. Append a writing_log referencing the confirm transition via POST /api/state-log
        confirm_id = body["stateEntries"][0]
        code_wl, body_wl = _http_req(port, "POST", "/api/state-log", {
            "kind": "writing_log",
            "action": "revise",
            "target_type": "scene",
            "target_id": "scene:1",
            "reason": "圭さん確定に合わせて冒頭表現を改稿",
            "caused_by": [confirm_id],
            "writing": {"scenes": [1], "before_chars": 500, "after_chars": 520, "diff_summary": "冒頭20字加筆"},
        })
        assert code_wl == 200 and body_wl["ok"] is True
        wl_id = body_wl["entry"]["id"]

        # 4. Query GET /api/state-log and causal trace
        code_get, body_get = _http_req(port, "GET", "/api/state-log?limit=10")
        assert code_get == 200 and body_get["ok"] is True
        assert body_get["summary"]["total"] == 5
        assert body_get["summary"]["negative_links"] == 1

        code_tr, body_tr = _http_req(port, "GET", f"/api/state-log?trace={confirm_id}")
        assert code_tr == 200 and body_tr["ok"] is True
        assert [d["id"] for d in body_tr["trace"]["descendants"]] == [wl_id]

        # Verify negative_ledger cross-reference on c2 rejection
        entries = state_ledger.load_entries(st_path, verify=True)
        c2_entry = next(e for e in entries if e["target_id"] == "c2")
        assert c2_entry["action"] == "reject"
        assert c2_entry["cause"]["negative_entry_ids"] == body["negativeEntries"]
        assert negative_ledger.verify_ledger(neg_path)["ok"] is True

        # 5. build_viewer STATS integration
        build_viewer.build(WORK_ID, ledger_path=ledger_path, state_ledger_path=st_path)
        assert build_viewer.STATS[WORK_ID]["state_ledger"]["total"] == 5
        assert build_viewer.STATS[WORK_ID]["state_ledger"]["negative_links"] == 1
    finally:
        srv.shutdown()
        srv.server_close()


def test_cli_end_to_end_and_stress_100(tmp_path: Path):
    p = tmp_path / "cli_state.jsonl"
    before_f = tmp_path / "before.txt"
    after_f = tmp_path / "after.txt"
    before_f.write_text("昔々あるところに。", encoding="utf-8")
    after_f.write_text("昔々あるところに、二人の旅人がいた。", encoding="utf-8")

    r1 = subprocess.run(
        [
            sys.executable, str(VIEWER_DIR / "state_ledger.py"), "append", str(p),
            "--work", WORK_ID, "--kind", "writing_log", "--action", "revise",
            "--target-type", "manuscript", "--target-id", "draft-1",
            "--reason", "導入の情景を加筆", "--scenes", "1,2",
            "--before-file", str(before_f), "--after-file", str(after_f),
            "--diff-summary", "旅人の登場を追加",
        ],
        capture_output=True, text=True, encoding="utf-8", check=True,
    )
    e1 = json.loads(r1.stdout)
    assert e1["writing"]["char_delta"] == len("昔々あるところに、二人の旅人がいた。") - len("昔々あるところに。")
    assert e1["writing"]["scenes"] == [1, 2]

    r_ver = subprocess.run(
        [sys.executable, str(VIEWER_DIR / "state_ledger.py"), "verify", str(p)],
        capture_output=True, text=True, encoding="utf-8", check=True,
    )
    assert json.loads(r_ver.stdout)["ok"] is True

    # 100-entry stress test
    sp = tmp_path / "stress_100.jsonl"
    t0 = time.perf_counter()
    prev_id = None
    for i in range(1, 101):
        ent = state_ledger.append_entry(
            sp,
            work=WORK_ID,
            kind="transition" if i % 2 else "writing_log",
            action="confirm" if i % 2 else "revise",
            target_type="character" if i % 2 else "scene",
            target_id=f"item-{i}",
            from_state="candidate" if i % 2 else "draft",
            to_state="confirmed" if i % 2 else "revised",
            reason=f"step {i}",
            caused_by=[prev_id] if prev_id else [],
        )
        prev_id = ent["id"]
    t_append = time.perf_counter() - t0
    v = state_ledger.verify_ledger(sp)
    assert v["ok"] is True and v["count"] == 100
    entries = state_ledger.load_entries(sp, verify=False)
    tr = state_ledger.trace_causality(entries, "stl-000100", direction="ancestors", max_depth=100)
    assert len(tr["ancestors"]) == 99
    assert t_append < 10.0

"""Tests for Append-only Negative Knowledge Ledger (negative_ledger_v1) and its integrations."""
from __future__ import annotations

import http.client
import json
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
VIEWER = ROOT / "scripts" / "viewer"
sys.path.insert(0, str(VIEWER))

import annotation_suggest as asug  # noqa: E402
import build_items  # noqa: E402
import build_viewer as bv  # noqa: E402
import negative_ledger as nl  # noqa: E402
import viewer_cli  # noqa: E402
from usir_py import pairwise_judge  # noqa: E402

WORK = "000148_000751"
SAMPLE_LEDGER = ROOT / "docs" / "viewer" / "sample_nihyakutoka_ledger.yaml"


# ---------------------------------------------------------------- 1. Append-only & integrity

def test_append_only_byte_prefix_and_hash_chain(tmp_path):
    p = tmp_path / "negative_ledger.jsonl"
    e1 = nl.append_entry(
        p,
        kind="rejection",
        target_type="person",
        reason_code="not_a_person",
        reason="地名であり登場人物ではない",
        match={"term": "阿蘇", "aliases": ["阿蘇山"]},
        work=WORK,
        scope="work",
        source="manual",
    )
    snap1 = p.read_bytes()
    assert e1["seq"] == 1
    assert e1["prev_sha256"] == nl.GENESIS_SHA

    e2 = nl.append_entry(
        p,
        kind="over_edit",
        target_type="rewrite",
        reason_code="archaic_over_normalized",
        reason="夏目漱石の当て字『這入る』を『入る』へ現代語化した過編集",
        match={"before_pattern": "這入", "after_pattern": "入", "max_edit_ratio": 0.25},
        work=WORK,
        scope="work",
        source="judge_feedback",
    )
    snap2 = p.read_bytes()
    assert snap2.startswith(snap1), "existing bytes must never be mutated on append"
    assert e2["seq"] == 2
    assert e2["prev_sha256"] == e1["entry_sha256"]

    ver = nl.verify_ledger(p)
    assert ver["ok"] is True
    assert ver["count"] == 2
    assert ver["active_count"] == 2


def test_tamper_detection_and_append_refusal(tmp_path):
    p = tmp_path / "negative_ledger.jsonl"
    nl.append_entry(
        p, kind="rejection", target_type="person", reason_code="not_a_person",
        reason="誤抽出", match={"term": "豆腐屋"}, work=WORK,
    )
    nl.append_entry(
        p, kind="rejection", target_type="move", reason_code="not_a_place",
        reason="比喩的移動", match={"place": "地獄", "kind": "to"}, work=WORK,
    )
    # Tamper line 1
    tampered = p.read_text(encoding="utf-8").replace("誤抽出", "改ざん")
    p.write_text(tampered, encoding="utf-8", newline="\n")
    ver = nl.verify_ledger(p)
    assert ver["ok"] is False
    assert any("entry_sha256" in err for err in ver["errors"])

    with pytest.raises(nl.LedgerIntegrityError):
        nl.append_entry(
            p, kind="rejection", target_type="person", reason_code="other",
            reason="追記不可", match={"term": "X"}, work=WORK,
        )


def test_validation_rejects_bad_inputs(tmp_path):
    p = tmp_path / "negative_ledger.jsonl"
    with pytest.raises(nl.LedgerValidationError):
        nl.append_entry(p, kind="rejection", target_type="person", reason="", match={"term": "A"}, work=WORK)
    with pytest.raises(nl.LedgerValidationError):
        nl.append_entry(p, kind="rejection", target_type="person", reason="x", match={"term": "A"}, work=None, scope="work")
    with pytest.raises(nl.LedgerValidationError):
        nl.append_entry(p, kind="over_edit", target_type="rewrite", reason="x", match={"before_pattern": "[broken"}, work=WORK)
    with pytest.raises(nl.LedgerValidationError):
        nl.append_entry(p, kind="over_edit", target_type="rewrite", reason="x", match={"max_edit_ratio": 1.5}, work=WORK)
    with pytest.raises(nl.LedgerValidationError):
        nl.append_entry(p, kind="over_edit", target_type="rewrite", reason="x", match={}, work=WORK)
    assert not p.exists()


def test_supersede_retracts_without_mutating_history(tmp_path):
    p = tmp_path / "negative_ledger.jsonl"
    e1 = nl.append_entry(
        p, kind="rejection", target_type="person", reason_code="not_a_person",
        reason="一旦棄却", match={"term": "圭さん"}, work=WORK,
    )
    before_bytes = p.read_bytes()
    nl.append_entry(
        p, kind="supersede", reason="実在の主要人物だったため棄却を撤回",
        supersedes_id=e1["id"], work=WORK,
    )
    assert p.read_bytes().startswith(before_bytes)
    ver = nl.verify_ledger(p)
    assert ver["ok"] is True
    assert ver["count"] == 2
    assert ver["active_count"] == 0
    assert ver["superseded_count"] == 1

    rules = nl.load_exclusions(p, work=WORK)
    assert rules.is_empty()
    assert "圭さん" not in rules.excluded_person_terms


# ---------------------------------------------------------------- 2. Scope isolation

def test_scope_isolation_prevents_cross_work_leakage(tmp_path):
    p = tmp_path / "negative_ledger.jsonl"
    nl.append_entry(
        p, kind="rejection", target_type="person", reason_code="not_a_person",
        reason="作品A固有の誤抽出", match={"term": "作品A固有名詞"}, work="work_A", scope="work",
    )
    nl.append_entry(
        p, kind="over_edit", target_type="rewrite", reason_code="excessive_diff",
        reason="全作品共通の過編集上限", match={"max_edit_ratio": 0.3}, work=None, scope="global",
    )
    rules_a = nl.load_exclusions(p, work="work_A")
    rules_b = nl.load_exclusions(p, work="work_B")
    assert "作品A固有名詞" in rules_a.excluded_person_terms
    assert "作品A固有名詞" not in rules_b.excluded_person_terms
    assert len(rules_a.over_edit_guards) == 1
    assert len(rules_b.over_edit_guards) == 1


# ---------------------------------------------------------------- 3. Over-edit guards

def test_over_edit_guards_detect_violations_without_false_positives(tmp_path):
    p = tmp_path / "negative_ledger.jsonl"
    nl.append_entry(
        p, kind="over_edit", target_type="rewrite", reason_code="voice_destroyed",
        reason="語りの口調を事務的な現代語に置き換えた",
        match={
            "forbidden_replacements": ["したがって", "要約すると"],
            "before_pattern": "這入",
            "after_pattern": "入",
            "max_edit_ratio": 0.35,
        },
        work=WORK,
    )
    rules = nl.load_exclusions(p, work=WORK)

    # Clean small edit: no violation
    ok = rules.check_edit("二人は宿へ這入った。", "二人は宿へ這入ったのだ。")
    assert ok["ok"] is True
    assert ok["violations"] == []

    # Already-present word in before_text must NOT trigger forbidden_replacement FP
    already = rules.check_edit("したがって二人は宿へ這入った。", "したがって二人は静かに宿へ這入った。")
    assert already["ok"] is True

    # Over-edit: archaic normalized + forbidden replacement introduced + excessive diff
    bad = rules.check_edit(
        "二人は宿へ這入った。",
        "したがって、要約すると二人は完全に新しいホテルの中へと入ってしまったのである。",
    )
    assert bad["ok"] is False
    checks = {v["check"] for v in bad["violations"]}
    assert "forbidden_replacement" in checks
    assert "pattern_replacement" in checks
    assert "max_edit_ratio" in checks


# ---------------------------------------------------------------- 4. Real literary work integration

def test_annotation_suggest_and_build_items_exclude_recorded_rejections(tmp_path):
    # Real bundled literary text: 二百十日 (000148_000751)
    text, scenes = asug.load_work(WORK)
    base_sugg = asug.suggest(text, scenes)
    base_cands = [p["name"] for p in base_sugg["people"] if not p["confirmed"]]
    assert base_cands, "expected baseline person candidates on bundled work"
    target_person = base_cands[0]

    target_move = None
    target_move_scene = None
    for idx, row in enumerate(base_sugg["moves"], 1):
        if row:
            target_move = row[0]
            target_move_scene = idx
            break
    assert target_move is not None, "expected at least one baseline move candidate"

    # Baseline judgment items
    base_items, _, _ = build_items.build(work_filter={WORK}, scene_base=1)
    s1_items = [it for it in base_items if it["stratum"] == "S1"]
    assert s1_items, "expected baseline S1 diagnostic items"
    target_diag = s1_items[0]

    # Record all three rejections in append-only negative ledger
    neg_path = tmp_path / "negative_ledger.jsonl"
    nl.append_entry(
        neg_path, kind="rejection", target_type="person", reason_code="not_a_person",
        reason="テスト棄却: 人物候補除外", match={"term": target_person}, work=WORK,
    )
    nl.append_entry(
        neg_path, kind="rejection", target_type="move", reason_code="not_a_place",
        reason="テスト棄却: 移動候補除外",
        match={"place": target_move["place"], "kind": target_move["kind"], "scene": target_move_scene},
        work=WORK,
    )
    nl.append_entry(
        neg_path, kind="rejection", target_type="diagnostic", reason_code="false_positive_rule",
        reason="テスト棄却: 誤検知指摘除外",
        match={"rule": target_diag["rule"], "scene": target_diag["scene"] + 1, "ref": target_diag["ref"]},
        work=WORK,
    )

    rules = nl.load_exclusions(neg_path, work=WORK)

    # Next-time candidate generation excludes both the person and the move
    filtered_sugg = asug.suggest(text, scenes, negative_exclusions=rules)
    filtered_cands = [p["name"] for p in filtered_sugg["people"] if not p["confirmed"]]
    assert target_person not in filtered_cands
    assert any(
        m["scene"] == target_move_scene and m["move"]["place"] == target_move["place"]
        for m in filtered_sugg["excludedMoves"]
    )
    assert all(
        not (m["place"] == target_move["place"] and m["kind"] == target_move["kind"])
        for m in filtered_sugg["moves"][target_move_scene - 1]
    )

    # Next-time judgment item build excludes the rejected diagnostic
    dropped = []
    filtered_items, _, _ = build_items.build(
        work_filter={WORK}, scene_base=1, negative_exclusions=rules, excluded_items=dropped,
    )
    assert len(dropped) == 1
    assert dropped[0]["item"]["ref"] == target_diag["ref"]
    assert all(it["ref"] != target_diag["ref"] for it in filtered_items)

    # build_viewer picks up negative_ledger_path and records STATS
    bv.build(WORK, ledger_path=SAMPLE_LEDGER, negative_ledger_path=neg_path)
    assert bv.STATS[WORK]["negative_excluded_diagnostics"] == 1

    # Prompt constraints injection into pairwise_judge
    prompt_block = rules.to_prompt_constraints()
    assert "[負の知識台帳・除外条件（厳守）]" in prompt_block
    assert target_person in prompt_block
    p_plain = pairwise_judge.build_pairwise_prompt("文A", "文B")
    p_with_neg = pairwise_judge.build_pairwise_prompt("文A", "文B", negative_constraints=prompt_block)
    assert "[負の知識台帳・除外条件（厳守）]" not in p_plain
    assert "[負の知識台帳・除外条件（厳守）]" in p_with_neg


# ---------------------------------------------------------------- 5. Viewer HTTP API & CLI

def test_viewer_http_api_negative_and_ops_auto_append(tmp_path):
    ledger = tmp_path / "characters.yaml"
    shutil.copy(SAMPLE_LEDGER, ledger)
    srv = viewer_cli.make_server(WORK, ledger, port=0)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        port = srv.server_address[1]
        origin = f"http://127.0.0.1:{port}"
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)

        # Direct POST /api/negative
        body = json.dumps({
            "kind": "over_edit",
            "target_type": "rewrite",
            "reason_code": "excessive_diff",
            "reason": "文末を全面改変した失敗事例",
            "match": {"max_edit_ratio": 0.2},
        }, ensure_ascii=False).encode("utf-8")
        conn.request("POST", "/api/negative", body=body, headers={
            "Host": f"127.0.0.1:{port}", "Origin": origin, "Content-Type": "application/json",
        })
        resp = conn.getresponse()
        data = json.loads(resp.read().decode("utf-8"))
        assert resp.status == 200 and data["ok"] is True
        assert data["entry"]["seq"] == 1

        # POST /api/ops rejecting a character with rejectionReason auto-appends to negative_ledger.jsonl
        ops_body = json.dumps({"ops": [{
            "op": "upsert", "kind": "character", "id": None,
            "fields": {"id": "neg_test_char", "name": "架空誤抽出", "status": "rejected"},
            "rejectionReason": "地の文の一般名詞を誤って人物化した",
            "reasonCode": "not_a_person",
        }]}, ensure_ascii=False).encode("utf-8")
        conn.request("POST", "/api/ops", body=ops_body, headers={
            "Host": f"127.0.0.1:{port}", "Origin": origin, "Content-Type": "application/json",
        })
        resp2 = conn.getresponse()
        data2 = json.loads(resp2.read().decode("utf-8"))
        assert resp2.status == 200 and data2["ok"] is True
        assert len(data2.get("negativeEntries") or []) == 1

        ver = nl.verify_ledger(srv.negative_ledger_path)
        assert ver["ok"] is True and ver["count"] == 2
        conn.close()
    finally:
        srv.shutdown()
        srv.server_close()


def test_negative_ledger_cli_roundtrip(tmp_path):
    neg = tmp_path / "neg.jsonl"
    script = str(VIEWER / "negative_ledger.py")
    r1 = subprocess.run([
        sys.executable, script, "append", str(neg),
        "--kind", "over_edit", "--target-type", "rewrite", "--reason-code", "voice_destroyed",
        "--reason", "語尾の統一で文体破壊", "--work", WORK,
        "--match-json", json.dumps({"forbidden_replacements": ["であると言える"]}, ensure_ascii=False),
    ], capture_output=True, text=True, encoding="utf-8", check=True)
    assert json.loads(r1.stdout)["ok"] is True

    r2 = subprocess.run([sys.executable, script, "verify", str(neg)], capture_output=True, text=True, encoding="utf-8", check=True)
    assert json.loads(r2.stdout)["ok"] is True

    r3 = subprocess.run([
        sys.executable, script, "compile", str(neg), "--work", WORK, "--format", "prompt",
    ], capture_output=True, text=True, encoding="utf-8", check=True)
    assert "過編集禁止ガード" in r3.stdout

    b_file = tmp_path / "before.txt"
    a_file = tmp_path / "after.txt"
    b_file.write_text("雨は静かに降っていた。", encoding="utf-8")
    a_file.write_text("雨は静かに降っていたであると言える。", encoding="utf-8")
    r4 = subprocess.run([
        sys.executable, script, "check-edit", str(neg), "--work", WORK,
        "--before", str(b_file), "--after", str(a_file),
    ], capture_output=True, text=True, encoding="utf-8")
    assert r4.returncode == 1
    assert json.loads(r4.stdout)["ok"] is False

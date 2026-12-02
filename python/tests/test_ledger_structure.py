"""Tests for scripts/viewer/ledger_structure.py."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "viewer"))
import ledger_structure as ls  # noqa: E402

FORBIDDEN_JUDGMENT_TOKENS = (
    "矛盾",
    "エラー",
    "違反",
    "警告",
    "破綻",
    "修正案",
    "書き直し",
    "不整合",
    "漏れ",
    "孤児",
    "孤立",
    "問題",
    "欠落",
    "不足",
    "異常",
    "不備",
    "欠陥",
    "要確認",
    "要修正",
    "⚠",
    "🚨",
    "❗",
)


def _assert_no_judgment_vocab(text: str) -> None:
    for tok in FORBIDDEN_JUDGMENT_TOKENS:
        assert tok not in text, f"Forbidden token found: {tok}"
    lowered = text.lower()
    assert "warning" not in lowered
    assert "error" not in lowered


def test_unconnected_items_boundaries(tmp_path):
    p = tmp_path / "characters.yaml"
    p.write_text(
        """
schemaVersion: "1.0"
kind: characters
status: confirmed
characters:
  - id: c-isolated
    name: 単独人物
    status: confirmed
    foreshadowings:
      - id: fs-out-only
        label: 張り元のみの伏線
        status: confirmed
        dependsOn:
          - targetId: item-in-only
            relation: premise
      - id: fs-both
        label: 双方向関連の伏線
        status: confirmed
        dependsOn:
          - targetId: item-in-only
            relation: related
  - id: c-cand
    name: 候補人物
    status: candidate
    dependsOn:
      - targetId: item-cand-targeted
        relation: related
entries:
  - id: item-in-only
    name: 張り先のみの道具
    category: item
    status: confirmed
  - id: item-mid
    name: 参照元項目
    category: event
    status: confirmed
    dependsOn:
      - targetId: fs-both
        relation: causal
  - id: item-relchar-only
    name: 関連人物のみの道具
    category: item
    status: confirmed
    relatedCharacterIds: [c-isolated]
  - id: item-bad-deps-only
    name: 無効参照のみの項目
    category: term
    status: confirmed
    dependsOn:
      - targetId: item-bad-deps-only
        relation: premise
      - targetId: unknown-id
        relation: related
      - targetId: c-cand
        relation: related
  - id: item-cand-targeted
    name: 候補からのみ参照される項目
    category: motif
    status: confirmed
""",
        encoding="utf-8",
    )
    res = ls.load_and_analyze_ledger(p)
    l1_ids = [it["id"] for it in res["lists"]["unconnectedItems"]["items"]]
    assert res["lists"]["unconnectedItems"]["count"] == len(l1_ids)
    assert l1_ids == [
        "c-isolated",
        "item-relchar-only",
        "item-bad-deps-only",
        "item-cand-targeted",
    ]
    for connected_id in ("fs-out-only", "fs-both", "item-in-only", "item-mid"):
        assert connected_id not in l1_ids


def test_items_not_in_scene_premises_boundaries(tmp_path):
    p = tmp_path / "characters.yaml"
    p.write_text(
        """
schemaVersion: "1.0"
kind: characters
status: confirmed
characters:
  - id: c-cand
    name: 候補人物
    status: candidate
    dependsOn:
      - targetId: item-cand-target
        relation: premise
entries:
  - id: item-own-premise
    name: 自身に場面前提あり
    category: item
    status: confirmed
    scenePremises:
      - label: 場面1の前提
        scenes: [1]
  - id: item-dep-target
    name: 他項目のdependsOn対象
    category: location
    status: confirmed
  - id: item-dep-source-only
    name: 張り元のみ（被参照なし）
    category: event
    status: confirmed
    dependsOn:
      - targetId: item-dep-target
        relation: premise
  - id: item-cand-target
    name: 候補のみから参照
    category: term
    status: confirmed
  - id: item-self-ref
    name: 自己参照のみ
    category: motif
    status: confirmed
    dependsOn:
      - targetId: item-self-ref
        relation: related
  - id: item-malformed-premise
    name: 不正な場面前提のみ
    category: other
    status: confirmed
    scenePremises:
      - label: 場面指定なし
""",
        encoding="utf-8",
    )
    res = ls.load_and_analyze_ledger(p)
    l2_ids = [it["id"] for it in res["lists"]["itemsNotInScenePremises"]["items"]]
    assert res["lists"]["itemsNotInScenePremises"]["count"] == len(l2_ids)
    assert l2_ids == [
        "item-dep-source-only",
        "item-cand-target",
        "item-self-ref",
        "item-malformed-premise",
    ]
    assert "item-own-premise" not in l2_ids
    assert "item-dep-target" not in l2_ids
    assert "item-dep-source-only" not in [it["id"] for it in res["lists"]["unconnectedItems"]["items"]]


def test_open_state_intervals_boundaries(tmp_path):
    p = tmp_path / "characters.yaml"
    p.write_text(
        """
schemaVersion: "1.0"
kind: characters
status: confirmed
entries:
  - id: iv-null
    name: 末尾null区間
    category: item
    status: confirmed
    stateIntervals:
      - state: 携行中
        fromScene: 3
        toScene: null
  - id: iv-omitted
    name: toScene省略区間
    category: item
    status: confirmed
    stateIntervals:
      - state: 点灯中
        fromScene: 5
  - id: iv-unsorted-last-open
    name: 未ソートで最後が開いた区間
    category: location
    status: confirmed
    stateIntervals:
      - state: 後半未了
        fromScene: 10
        toScene: null
      - state: 前半完了
        fromScene: 1
        toScene: 9
  - id: iv-earlier-null-later-closed
    name: 前半nullで最終区間は閉鎖
    category: event
    status: confirmed
    stateIntervals:
      - state: 初期状態
        fromScene: 1
        toScene: null
      - state: 確定状態
        fromScene: 5
        toScene: 20
  - id: iv-closed
    name: 閉鎖区間
    category: term
    status: confirmed
    stateIntervals:
      - state: 完了
        fromScene: 1
        toScene: 12
  - id: iv-none-fs-open
    name: 状態区間なし伏線open
    category: motif
    status: confirmed
    foreshadowing:
      state: open
      plantedScene: 2
""",
        encoding="utf-8",
    )
    res = ls.load_and_analyze_ledger(p)
    l3_items = res["lists"]["openStateIntervalItems"]["items"]
    assert res["lists"]["openStateIntervalItems"]["count"] == 3
    assert [(it["id"], it["state"], it["fromScene"]) for it in l3_items] == [
        ("iv-null", "携行中", 3),
        ("iv-omitted", "点灯中", 5),
        ("iv-unsorted-last-open", "後半未了", 10),
    ]


def test_confirmed_only_gate_excludes_candidate_and_rejected(tmp_path):
    p = tmp_path / "characters.yaml"
    p.write_text(
        """
schemaVersion: "1.0"
kind: characters
status: confirmed
characters:
  - id: c-ok
    name: 確定キャラ
    status: confirmed
    foreshadowings:
      - id: fs-cand
        label: 候補伏線
        status: candidate
      - id: fs-rej
        label: 却下伏線
        status: rejected
  - id: c-cand
    name: 候補キャラ
    status: candidate
    foreshadowings:
      - id: fs-under-cand
        label: 候補配下の確定伏線
        status: confirmed
  - id: c-rej
    name: 却下キャラ
    status: rejected
entries:
  - id: e-cand
    name: 候補項目
    category: item
    status: candidate
    stateIntervals:
      - state: 未確定状態
        fromScene: 1
        toScene: null
  - id: e-rej
    name: 却下項目
    category: item
    status: rejected
""",
        encoding="utf-8",
    )
    res = ls.load_and_analyze_ledger(p)
    assert res["confirmedItemCount"] == 1
    assert [it["id"] for it in res["lists"]["unconnectedItems"]["items"]] == ["c-ok"]
    assert [it["id"] for it in res["lists"]["itemsNotInScenePremises"]["items"]] == ["c-ok"]
    assert res["lists"]["openStateIntervalItems"]["items"] == []


def test_empty_lists_output_and_neutral_vocabulary(tmp_path):
    p = tmp_path / "characters.yaml"
    p.write_text(
        """
schemaVersion: "1.0"
kind: characters
workTitle: テスト作品
status: confirmed
entries:
  - id: item-a
    name: 項目A
    category: item
    status: confirmed
    stateIntervals:
      - state: 完了
        fromScene: 1
        toScene: 2
    dependsOn:
      - targetId: item-b
        relation: related
    scenePremises:
      - label: 場面1
        scenes: [1]
  - id: item-b
    name: 項目B
    category: location
    status: confirmed
    stateIntervals:
      - state: 完了
        fromScene: 1
        toScene: 2
    dependsOn:
      - targetId: item-a
        relation: related
""",
        encoding="utf-8",
    )
    res = ls.load_and_analyze_ledger(p)
    assert res["confirmedItemCount"] == 2
    assert res["lists"]["unconnectedItems"]["count"] == 0
    assert res["lists"]["itemsNotInScenePremises"]["count"] == 0
    assert res["lists"]["openStateIntervalItems"]["count"] == 0

    rendered = ls.format_structure_text(res)
    assert rendered.count("該当項目はありません。") == 3
    _assert_no_judgment_vocab(rendered)
    _assert_no_judgment_vocab(json.dumps(res, ensure_ascii=False))


def test_nihyakutoka_sample_ledger_exact_results_and_readonly():
    ledger_path = ROOT / "docs" / "viewer" / "sample_nihyakutoka_ledger.yaml"
    before_hash = hashlib.sha256(ledger_path.read_bytes()).hexdigest()

    res = ls.load_and_analyze_ledger(ledger_path)
    assert res["workTitle"] == "夏目漱石『二百十日』"
    assert res["confirmedItemCount"] == 15

    l1 = res["lists"]["unconnectedItems"]
    assert l1["count"] == 6
    assert [it["id"] for it in l1["items"]] == [
        "keisan",
        "rokusan",
        "gejo",
        "motif-kajiya",
        "item-tamago",
        "loc-onsen",
    ]

    l2 = res["lists"]["itemsNotInScenePremises"]
    assert l2["count"] == 10
    assert [it["id"] for it in l2["items"]] == [
        "keisan",
        "fs-keisan-kazoku",
        "rokusan",
        "gejo",
        "motif-kajiya",
        "item-tamago",
        "motif-yona",
        "item-umbrella",
        "item-handkerchief",
        "loc-onsen",
    ]

    l3 = res["lists"]["openStateIntervalItems"]
    assert l3["count"] == 1
    assert l3["items"][0]["id"] == "item-watch"
    assert l3["items"][0]["name"] == "圭さんの懐中時計"
    assert l3["items"][0]["state"] == "正常（携行中）"
    assert l3["items"][0]["fromScene"] == 1

    rendered = ls.format_structure_text(res)
    _assert_no_judgment_vocab(rendered)
    _assert_no_judgment_vocab(json.dumps(res, ensure_ascii=False))

    after_hash = hashlib.sha256(ledger_path.read_bytes()).hexdigest()
    assert before_hash == after_hash


def test_cli_subprocess_end_to_end(tmp_path):
    script = ROOT / "scripts" / "viewer" / "ledger_structure.py"
    ledger = ROOT / "docs" / "viewer" / "sample_nihyakutoka_ledger.yaml"

    p_text = subprocess.run(
        [sys.executable, str(script), "--ledger", str(ledger)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert p_text.returncode == 0, p_text.stderr
    assert "つながりのない項目の一覧（6件）" in p_text.stdout
    assert "場面前提に現れない項目の一覧（10件）" in p_text.stdout
    assert "状態区間が開いたままの項目の一覧（1件）" in p_text.stdout
    assert "正常（携行中）" in p_text.stdout
    _assert_no_judgment_vocab(p_text.stdout)

    p_json = subprocess.run(
        [sys.executable, str(script), "--ledger", str(ledger), "--format", "json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert p_json.returncode == 0, p_json.stderr
    _assert_no_judgment_vocab(p_json.stdout)
    payload = json.loads(p_json.stdout)
    assert payload["confirmedItemCount"] == 15
    assert payload["lists"]["unconnectedItems"]["count"] == 6
    assert payload["lists"]["itemsNotInScenePremises"]["count"] == 10
    assert payload["lists"]["openStateIntervalItems"]["count"] == 1

    out_md = tmp_path / "nested" / "structure.md"
    p_md = subprocess.run(
        [
            sys.executable,
            str(script),
            "--ledger",
            str(ledger),
            "--format",
            "markdown",
            "-o",
            str(out_md),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert p_md.returncode == 0, p_md.stderr
    md_text = out_md.read_text(encoding="utf-8")
    assert md_text == p_text.stdout

    p_missing = subprocess.run(
        [sys.executable, str(script), "--ledger", str(tmp_path / "missing.yaml")],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert p_missing.returncode == 2


def test_scenes_without_premises_boundaries(tmp_path):
    scenes_dir = tmp_path / "scenes"
    scenes_dir.mkdir()
    for idx in range(1, 7):
        (scenes_dir / f"{idx:03d}.txt").write_text(f"場面{idx}の本文冒頭。", encoding="utf-8")

    ledger_path = tmp_path / "characters.yaml"
    ledger_path.write_text(
        """
schemaVersion: "1.0"
kind: characters
status: confirmed
characters:
  - id: c-ok
    name: 確定人物
    status: confirmed
    foreshadowings:
      - id: fs-range
        label: 範囲前提
        status: confirmed
        scenePremises:
          - label: 中盤の範囲前提
            fromScene: 3
            toScene: 4
      - id: fs-cand
        label: 候補伏線
        status: candidate
        scenePremises:
          - label: 候補の前提は除外
            scenes: [1, 2]
entries:
  - id: item-explicit
    name: 明示前提
    category: item
    status: confirmed
    scenePremises:
      - label: 場面2の前提
        scenes: [2]
  - id: item-interval-only
    name: 区間と依存のみ
    category: location
    status: confirmed
    stateIntervals:
      - state: 滞在中
        fromScene: 1
        toScene: 6
    dependsOn:
      - targetId: item-explicit
        relation: premise
        scenes: [5]
  - id: item-cand
    name: 候補項目
    category: event
    status: candidate
    scenePremises:
      - label: 候補項目の前提も除外
        scenes: [6]
""",
        encoding="utf-8",
    )

    res = ls.load_and_analyze_ledger(ledger_path, scenes_dir=scenes_dir)
    assert res["totalScenes"] == 6
    l4 = res["lists"]["scenesWithoutPremises"]
    assert l4["count"] == 3
    assert l4["totalScenes"] == 6
    assert l4["coveredSceneCount"] == 3
    assert l4["scenes"] == [1, 5, 6]
    assert [it["scene"] for it in l4["items"]] == [1, 5, 6]
    assert l4["items"][0]["leadExcerpt"] == "場面1の本文冒頭。"
    assert l4["items"][0]["file"] == "001.txt"

    rendered = ls.format_structure_text(res)
    assert "前提登録が 0 件の場面の一覧（3場面 / 全6場面）" in rendered
    assert "**場面1** — 場面1の本文冒頭。" in rendered
    _assert_no_judgment_vocab(rendered)
    _assert_no_judgment_vocab(json.dumps(res, ensure_ascii=False))

    # Full coverage case (toScene omitted -> covers through end)
    full_ledger = tmp_path / "full.yaml"
    full_ledger.write_text(
        """
schemaVersion: "1.0"
kind: characters
status: confirmed
entries:
  - id: item-all
    name: 全場面前提
    category: setting
    status: confirmed
    scenePremises:
      - label: 全場面
        fromScene: 1
""",
        encoding="utf-8",
    )
    res_full = ls.load_and_analyze_ledger(full_ledger, scenes_dir=scenes_dir)
    assert res_full["lists"]["scenesWithoutPremises"]["count"] == 0
    assert res_full["lists"]["scenesWithoutPremises"]["scenes"] == []
    rendered_full = ls.format_structure_text(res_full)
    assert "該当場面はありません。" in rendered_full
    _assert_no_judgment_vocab(rendered_full)


def test_nihyakutoka_scenes_without_premises_and_no_work_backward_compat():
    script = ROOT / "scripts" / "viewer" / "ledger_structure.py"
    ledger = ROOT / "docs" / "viewer" / "sample_nihyakutoka_ledger.yaml"
    before_hash = hashlib.sha256(ledger.read_bytes()).hexdigest()

    # Without --work: existing 3-list JSON/text must stay free of 4th list
    p_nowork_json = subprocess.run(
        [sys.executable, str(script), "--ledger", str(ledger), "--format", "json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert p_nowork_json.returncode == 0, p_nowork_json.stderr
    payload_nowork = json.loads(p_nowork_json.stdout)
    assert "totalScenes" not in payload_nowork
    assert "scenesWithoutPremises" not in payload_nowork["lists"]

    p_nowork_txt = subprocess.run(
        [sys.executable, str(script), "--ledger", str(ledger)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert p_nowork_txt.returncode == 0, p_nowork_txt.stderr
    assert "前提登録が 0 件の場面" not in p_nowork_txt.stdout

    # With --work 000148_000751: 40 total scenes, 11 scenes without premises
    p_work_json = subprocess.run(
        [sys.executable, str(script), "--ledger", str(ledger), "--work", "000148_000751", "--format", "json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert p_work_json.returncode == 0, p_work_json.stderr
    _assert_no_judgment_vocab(p_work_json.stdout)
    payload_work = json.loads(p_work_json.stdout)
    assert payload_work["totalScenes"] == 40
    l4 = payload_work["lists"]["scenesWithoutPremises"]
    assert l4["count"] == 11
    assert l4["coveredSceneCount"] == 29
    assert l4["scenes"] == [1, 2, 3, 4, 5, 6, 7, 10, 11, 13, 14]
    assert all(it["leadExcerpt"] for it in l4["items"])

    p_work_txt = subprocess.run(
        [sys.executable, str(script), "--ledger", str(ledger), "--work", "000148_000751"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert p_work_txt.returncode == 0, p_work_txt.stderr
    _assert_no_judgment_vocab(p_work_txt.stdout)
    assert "対象作品の全場面数**: 40 場面" in p_work_txt.stdout
    assert "前提登録が 0 件の場面**: 11 場面" in p_work_txt.stdout
    assert "## 4. 前提登録が 0 件の場面の一覧（11場面 / 全40場面）" in p_work_txt.stdout
    # Existing 3 lists remain intact
    assert "つながりのない項目の一覧（6件）" in p_work_txt.stdout
    assert "場面前提に現れない項目の一覧（10件）" in p_work_txt.stdout
    assert "状態区間が開いたままの項目の一覧（1件）" in p_work_txt.stdout

    after_hash = hashlib.sha256(ledger.read_bytes()).hexdigest()
    assert before_hash == after_hash

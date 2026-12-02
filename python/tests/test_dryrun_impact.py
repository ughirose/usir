"""Dry-Run Stage 1 tests for scripts/viewer/dryrun_impact.py."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "viewer"))
import dryrun_impact as di  # noqa: E402

FORBIDDEN_JUDGMENT_TOKENS = (
    "矛盾",
    "エラー",
    "違反",
    "警告",
    "破綻",
    "修正案",
    "書き直し",
    "不整合",
    "⚠",
    "🚨",
    "❗",
)


def _make_scenes(parts: list[str]) -> tuple[str, list[dict]]:
    text = ""
    scenes = []
    pos = 0
    for idx, body in enumerate(parts, 1):
        start = pos
        end = start + len(body)
        text += body + "\n"
        scenes.append({"scene": idx, "span": {"start": start, "end": end}})
        pos = end + 1
    return text, scenes


def test_backward_compatible_plain_ledger(tmp_path):
    p = tmp_path / "characters.yaml"
    p.write_text(
        """
schemaVersion: "1.0"
kind: characters
status: confirmed
characters:
  - id: c1
    name: 圭さん
    status: confirmed
    aliases: [圭]
    foreshadowings:
      - id: fs-tofuya
        label: 豆腐屋主義
        keywords: [豆腐屋]
        state: open
        plantedScene: 1
entries:
  - id: item-egg
    name: 玉子
    category: item
    status: confirmed
    foreshadowing: true
""",
        encoding="utf-8",
    )
    ledger = di.load_dryrun_ledger(p)
    assert set(ledger["nodes"].keys()) == {"c1", "fs-tofuya", "item-egg"}
    assert ledger["warnings"] == []

    text, scenes = _make_scenes([
        "場面1では豆腐屋の話が出る。",
        "場面2では風景だけで何も出ない。",
        "場面3では再び豆腐屋と玉子が出る。",
    ])
    res = di.simulate_dryrun(ledger, scenes, text, target_id="fs-tofuya", from_scene=2)
    assert res["preChangeScenes"] == [1]
    assert [s["scene"] for s in res["impactedScenes"]] == [3]
    assert res["impactedScenes"][0]["excerpts"][0]["matched"] == "豆腐屋"


def test_confirmed_only_gate_and_unconfirmed_dependency_exclusion(tmp_path):
    p = tmp_path / "characters.yaml"
    p.write_text(
        """
schemaVersion: "1.0"
kind: characters
status: confirmed
characters:
  - id: char-ok
    name: 確定人物
    status: confirmed
    foreshadowings:
      - id: fs-cand
        label: 候補伏線
        keywords: [秘密]
        status: candidate
        dependsOn:
          - targetId: item-a
            relation: premise
  - id: char-cand
    name: 候補人物
    status: candidate
    dependsOn:
      - targetId: item-a
        relation: premise
entries:
  - id: item-a
    name: 鍵
    category: item
    status: confirmed
  - id: item-b
    name: 扉
    category: item
    status: confirmed
    dependsOn:
      - targetId: item-a
        relation: premise
      - targetId: char-cand
        relation: related
      - targetId: fs-cand
        relation: causal
      - targetId: missing-id
        relation: related
      - targetId: item-b
        relation: premise
""",
        encoding="utf-8",
    )
    ledger = di.load_dryrun_ledger(p)
    assert set(ledger["nodes"].keys()) == {"char-ok", "item-a", "item-b"}
    assert [d["targetId"] for d in ledger["nodes"]["item-b"]["dependsOn"]] == ["item-a"]
    assert any("char-cand" in w for w in ledger["warnings"])
    assert any("fs-cand" in w for w in ledger["warnings"])
    assert any("missing-id" in w for w in ledger["warnings"])
    assert any("self-reference" in w for w in ledger["warnings"])

    text, scenes = _make_scenes([
        "秘密の扉が開く。",
        "候補人物が扉の前に立つ。",
    ])
    res = di.simulate_dryrun(ledger, scenes, text, target_id="item-a", from_scene=1)
    assert [d["id"] for d in res["reachedDependents"]] == ["item-b"]
    assert [s["scene"] for s in res["impactedScenes"]] == [1, 2]


def test_state_interval_window_gating_and_cycle_safety(tmp_path):
    p = tmp_path / "characters.yaml"
    p.write_text(
        """
schemaVersion: "1.0"
kind: characters
status: confirmed
characters: []
entries:
  - id: node-a
    name: 時計
    category: item
    status: confirmed
    stateIntervals:
      - state: 正常
        fromScene: 1
        toScene: 2
      - state: 破損後
        fromScene: 3
        toScene: 4
    dependsOn:
      - targetId: node-b
        relation: related
        fromScene: 2
        toScene: 4
  - id: node-b
    name: 予定
    category: event
    status: confirmed
    dependsOn:
      - targetId: node-a
        relation: causal
        fromScene: 2
        toScene: 4
    scenePremises:
      - label: 時計前提の移動
        scenes: [3]
  - id: node-c
    name: 救出
    category: event
    status: confirmed
    dependsOn:
      - targetId: node-b
        relation: causal
        fromScene: 3
        toScene: 4
  - id: node-d
    name: 事後報告
    category: event
    status: confirmed
    dependsOn:
      - targetId: node-a
        relation: related
        fromScene: 5
        toScene: 6
""",
        encoding="utf-8",
    )
    ledger = di.load_dryrun_ledger(p)
    text, scenes = _make_scenes([
        "場面1: 時計を確認。",
        "場面2: 予定通りに出発する。",
        "場面3: 無言で山道を歩く。",
        "場面4: 救出が終わる。",
    ])
    res = di.simulate_dryrun(ledger, scenes, text, target_id="node-a", from_scene=2, to_scene=4)
    assert res["preChangeScenes"] == [1]
    assert [iv["state"] for iv in res["overlappingIntervals"]] == ["正常", "破損後"]
    assert [d["id"] for d in res["reachedDependents"]] == ["node-b", "node-c"]
    assert [s["scene"] for s in res["impactedScenes"]] == [2, 3, 4]


def test_scenes_dir_mode_and_non_judgmental_output(tmp_path):
    scenes_dir = tmp_path / "final"
    scenes_dir.mkdir()
    (scenes_dir / "001_start.txt").write_text("宿で懐中時計を見る。", encoding="utf-8")
    (scenes_dir / "002_hike.txt").write_text("霧の中を黙々と歩く。", encoding="utf-8")
    (scenes_dir / "003_end.txt").write_text("麓の宿へ戻る。", encoding="utf-8")

    ledger_path = tmp_path / "characters.yaml"
    ledger_path.write_text(
        """
schemaVersion: "1.0"
kind: characters
status: confirmed
entries:
  - id: item-watch
    name: 懐中時計
    category: item
    status: confirmed
    scenePremises:
      - label: 時刻確認に基づく歩行
        scenes: [2]
""",
        encoding="utf-8",
    )
    ledger = di.load_dryrun_ledger(ledger_path)
    text, scenes = di.load_scenes_from_dir(scenes_dir)
    res = di.simulate_dryrun(
        ledger,
        scenes,
        text,
        target_id="item-watch",
        from_scene=1,
        change_note="第1場面で破損した設定に変更",
    )
    assert [s["scene"] for s in res["impactedScenes"]] == [1, 2]
    assert res["impactedScenes"][1]["excerptKind"] == "scene_lead"
    assert "霧の中を黙々と歩く。" in res["impactedScenes"][1]["excerpts"][0]["text"]

    rendered = di.format_dryrun_text(res)
    for bad in FORBIDDEN_JUDGMENT_TOKENS:
        assert bad not in rendered


def test_nihyakutoka_stage1_scenarios_and_readonly_guarantee():
    ledger_path = ROOT / "docs" / "viewer" / "sample_nihyakutoka_ledger.yaml"
    before_hash = hashlib.sha256(ledger_path.read_bytes()).hexdigest()

    ledger = di.load_dryrun_ledger(ledger_path)
    text, scenes = di.load_work_scenes("000148_000751")
    assert len(scenes) == 40
    s40 = text[scenes[39]["span"]["start"]:scenes[39]["span"]["end"]]
    assert "なるものか、そんな約束はしやしない" in s40

    # Scenario 1: item-watch breaks at scene 20 -> catches 28..36 (Stage 0 caught only 28)
    s1 = di.simulate_dryrun(ledger, scenes, text, target_id="item-watch", from_scene=20)
    assert [s["scene"] for s in s1["impactedScenes"]] == [28, 29, 30, 31, 32, 33, 34, 35, 36]
    assert s1["preChangeScenes"] == []
    # Scene 30 has zero keyword hits, so scene_lead excerpt must be supplied
    scene_30 = next(s for s in s1["impactedScenes"] if s["scene"] == 30)
    assert scene_30["excerptKind"] == "scene_lead"
    assert scene_30["excerpts"][0]["text"]

    # Scenario 1 shifted to scene 30 -> 28, 29 move to preChangeScenes
    s1_late = di.simulate_dryrun(ledger, scenes, text, target_id="item-watch", from_scene=30)
    assert s1_late["preChangeScenes"] == [28, 29]
    assert [s["scene"] for s in s1_late["impactedScenes"]] == [30, 31, 32, 33, 34, 35, 36]

    # Scenario 2: fs-keisan-tofuya abandoned at scene 16 -> splits 2..15 vs 16..40, catches 27 & 39 & 40
    s2_mid = di.simulate_dryrun(ledger, scenes, text, target_id="fs-keisan-tofuya", from_scene=16)
    assert s2_mid["preChangeScenes"] == [2, 3, 4, 5, 6, 7, 8, 9, 12, 13, 15]
    assert [s["scene"] for s in s2_mid["impactedScenes"]] == [16, 17, 21, 26, 27, 36, 37, 38, 39, 40]
    assert 25 not in [s["scene"] for s in s2_mid["impactedScenes"]]  # unannotated blind spot preserved

    # Scenario 2 from scene 1 -> 22 scenes vs Stage 0's 14
    s2_all = di.simulate_dryrun(ledger, scenes, text, target_id="fs-keisan-tofuya", from_scene=1)
    assert len(s2_all["impactedScenes"]) == 22

    # Scenario 3: fs-gejo-oyama false from scene 15 -> 13 scenes vs Stage 0's 4
    s3 = di.simulate_dryrun(ledger, scenes, text, target_id="fs-gejo-oyama", from_scene=15)
    assert [s["scene"] for s in s3["impactedScenes"]] == [15, 16, 17, 18, 19, 20, 23, 27, 28, 30, 33, 35, 40]

    # Scenario 4: loc-aso cancelled from scene 8 -> all 15/15 climbing scenes 21..35 + 36..40 + planning
    s4 = di.simulate_dryrun(ledger, scenes, text, target_id="loc-aso", from_scene=8)
    s4_scenes = [s["scene"] for s in s4["impactedScenes"]]
    assert all(n in s4_scenes for n in range(21, 36))
    assert all(n in s4_scenes for n in range(36, 41))
    assert len(s4_scenes) == 31
    assert 7 not in s4_scenes  # subtle unregistered scene preserved honestly

    # Scenario 4 from scene 21 -> planning scenes separated into preChangeScenes
    s4_climb = di.simulate_dryrun(ledger, scenes, text, target_id="loc-aso", from_scene=21)
    assert s4_climb["preChangeScenes"] == [8, 9, 12, 13, 14, 15, 17, 18, 19, 20]
    assert [s["scene"] for s in s4_climb["impactedScenes"]] == list(range(21, 41))

    # Scenario 5A / 5B controls: no over-propagation
    s5a = di.simulate_dryrun(ledger, scenes, text, target_id="item-tamago", from_scene=1)
    assert [s["scene"] for s in s5a["impactedScenes"]] == [15, 17, 18]
    s5b = di.simulate_dryrun(ledger, scenes, text, target_id="motif-kajiya", from_scene=1)
    assert [s["scene"] for s in s5b["impactedScenes"]] == [1, 2]

    after_hash = hashlib.sha256(ledger_path.read_bytes()).hexdigest()
    assert before_hash == after_hash


def test_cli_subprocess_end_to_end(tmp_path):
    script = ROOT / "scripts" / "viewer" / "dryrun_impact.py"
    ledger = ROOT / "docs" / "viewer" / "sample_nihyakutoka_ledger.yaml"

    p_list = subprocess.run(
        [sys.executable, str(script), "--ledger", str(ledger), "--work", "000148_000751", "--list-items"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert p_list.returncode == 0, p_list.stderr
    assert "item-watch" in p_list.stdout
    assert "fs-candidate-noise" not in p_list.stdout

    out_md = tmp_path / "out.md"
    p_text = subprocess.run(
        [
            sys.executable,
            str(script),
            "--ledger",
            str(ledger),
            "--work",
            "000148_000751",
            "--item",
            "item-watch",
            "--from-scene",
            "20",
            "--change",
            "第20場面で懐中時計が破損",
            "-o",
            str(out_md),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert p_text.returncode == 0, p_text.stderr
    md_text = out_md.read_text(encoding="utf-8")
    assert "影響候補場面数**: 9 場面" in md_text
    for bad in FORBIDDEN_JUDGMENT_TOKENS:
        assert bad not in md_text

    p_json = subprocess.run(
        [
            sys.executable,
            str(script),
            "--ledger",
            str(ledger),
            "--work",
            "000148_000751",
            "--item",
            "fs-keisan-tofuya",
            "--from-scene",
            "16",
            "--format",
            "json",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert p_json.returncode == 0, p_json.stderr
    payload = json.loads(p_json.stdout)
    assert payload["impactedSceneCount"] == 10
    assert payload["preChangeScenes"] == [2, 3, 4, 5, 6, 7, 8, 9, 12, 13, 15]

    p_missing = subprocess.run(
        [
            sys.executable,
            str(script),
            "--ledger",
            str(ledger),
            "--work",
            "000148_000751",
            "--item",
            "nonexistent-id",
            "--from-scene",
            "1",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert p_missing.returncode == 2


def test_log_option_appends_jsonl_and_omitted_keeps_identical_output(tmp_path):
    script = ROOT / "scripts" / "viewer" / "dryrun_impact.py"
    ledger = ROOT / "docs" / "viewer" / "sample_nihyakutoka_ledger.yaml"
    log_path = tmp_path / "logs" / "trials.jsonl"

    base_args = [
        sys.executable,
        str(script),
        "--ledger",
        str(ledger),
        "--work",
        "000148_000751",
        "--item",
        "item-watch",
        "--from-scene",
        "20",
        "--to-scene",
        "36",
        "--change",
        "第20場面で懐中時計が破損",
    ]

    p_nolog_text = subprocess.run(base_args, capture_output=True, text=True, encoding="utf-8")
    assert p_nolog_text.returncode == 0, p_nolog_text.stderr
    assert not log_path.exists()

    p_log_text = subprocess.run(
        [*base_args, "--log", str(log_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert p_log_text.returncode == 0, p_log_text.stderr
    assert p_log_text.stdout == p_nolog_text.stdout

    p_nolog_json = subprocess.run(
        [*base_args, "--format", "json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert p_nolog_json.returncode == 0, p_nolog_json.stderr

    first_raw = log_path.read_text(encoding="utf-8")
    first_lines = first_raw.splitlines()
    assert len(first_lines) == 1

    # Second run (json format + different item) must append without modifying line 1
    second_args = [
        sys.executable,
        str(script),
        "--ledger",
        str(ledger),
        "--work",
        "000148_000751",
        "--item",
        "fs-keisan-tofuya",
        "--from-scene",
        "16",
        "--change",
        "第16場面で豆腐屋主義を放棄",
        "--format",
        "json",
        "--log",
        str(log_path),
    ]
    p_log_2 = subprocess.run(second_args, capture_output=True, text=True, encoding="utf-8")
    assert p_log_2.returncode == 0, p_log_2.stderr

    # Verify omitted vs logged json stdout parity as well
    p_nolog_2 = subprocess.run(second_args[:-2], capture_output=True, text=True, encoding="utf-8")
    assert p_log_2.stdout == p_nolog_2.stdout
    assert p_nolog_json.stdout != ""

    all_lines = log_path.read_text(encoding="utf-8").splitlines()
    assert len(all_lines) == 2
    assert all_lines[0] == first_lines[0]

    rec1 = json.loads(all_lines[0])
    rec2 = json.loads(all_lines[1])
    assert rec1["trialId"] != rec2["trialId"]
    assert rec1["executedAt"].endswith("Z")
    assert rec1["targetItemId"] == "item-watch"
    assert rec1["fromScene"] == 20
    assert rec1["toScene"] == 36
    assert rec1["totalScenes"] == 40
    assert rec1["changeNote"] == "第20場面で懐中時計が破損"
    assert rec1["impactedSceneCount"] == 9
    assert rec1["impactedScenes"] == [28, 29, 30, 31, 32, 33, 34, 35, 36]

    assert rec2["targetItemId"] == "fs-keisan-tofuya"
    assert rec2["fromScene"] == 16
    assert rec2["toScene"] == 40
    assert rec2["impactedSceneCount"] == 10
    assert rec2["impactedScenes"] == [16, 17, 21, 26, 27, 36, 37, 38, 39, 40]

    for bad in FORBIDDEN_JUDGMENT_TOKENS:
        assert bad not in all_lines[0]
        assert bad not in all_lines[1]

    # --list-items and error runs must not append to the log
    p_list = subprocess.run(
        [
            sys.executable,
            str(script),
            "--ledger",
            str(ledger),
            "--work",
            "000148_000751",
            "--list-items",
            "--log",
            str(log_path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert p_list.returncode == 0
    p_err = subprocess.run(
        [
            sys.executable,
            str(script),
            "--ledger",
            str(ledger),
            "--work",
            "000148_000751",
            "--item",
            "nonexistent-id",
            "--from-scene",
            "1",
            "--log",
            str(log_path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert p_err.returncode == 2
    assert log_path.read_text(encoding="utf-8").splitlines() == all_lines

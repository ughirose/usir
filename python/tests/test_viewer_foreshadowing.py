"""Step 4 tests: parasitic foreshadowing threads & quiet inventory list in build_viewer.py."""
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "viewer"))
import build_viewer as bv  # noqa: E402


def test_load_author_ledger_excludes_non_confirmed(tmp_path):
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
      - id: fs-ok
        label: 豆腐屋主義
        keywords: [豆腐屋]
        state: open
        plantedScene: 2
      - id: fs-cand
        label: 候補ノイズ
        status: candidate
      - id: fs-rej
        label: 却下ノイズ
        status: rejected
  - id: c2
    name: 候補キャラ
    status: candidate
    foreshadowings:
      - id: fs-under-cand
        label: 親が候補の伏線
        status: confirmed
entries:
  - id: e-lazy
    name: 錆びた鍵
    category: item
    aliases: [古い鍵]
    status: confirmed
    foreshadowing: true
  - id: e-plain
    name: 宿の温泉
    category: location
    status: confirmed
    foreshadowing: false
  - id: e-cand
    name: 候補設定
    status: candidate
    foreshadowing: true
""",
        encoding="utf-8",
    )
    loaded = bv.load_author_ledger(p)
    assert [c["id"] for c in loaded["characters"]] == ["c1"]
    assert [e["id"] for e in loaded["entries"]] == ["e-lazy", "e-plain"]
    assert [f["id"] for f in loaded["foreshadowings"]] == ["fs-ok", "e-lazy"]
    assert loaded["foreshadowings"][1]["keywords"] == ["錆びた鍵", "古い鍵"]
    assert loaded["foreshadowings"][1]["state"] == "open"


def test_extract_scene_excerpts_chronological_and_capped():
    text = "場面一の豆腐屋の話。\r\n次。\r\n場面二は風景だけ。\r\n場面三の豆腐屋と豆腐屋と豆腐屋。"
    scenes = [
        {"span": {"start": 0, "end": 16}},
        {"span": {"start": 16, "end": 27}},
        {"span": {"start": 27, "end": len(text)}},
    ]
    res = bv.extract_scene_excerpts(scenes, text, ["豆腐屋"], context_chars=6, max_per_scene=2)
    assert [r["scene"] for r in res] == [1, 3]
    assert res[0]["match_count"] == 1
    assert res[0]["omitted"] == 0
    assert res[0]["snippets"][0][1] == "豆腐屋"
    assert res[1]["match_count"] == 3
    assert res[1]["omitted"] == 1
    assert len(res[1]["snippets"]) == 2
    assert bv.extract_scene_excerpts(scenes, text, ["存在しない語"]) == []


def test_build_inventory_list_quiet_and_sorted():
    fs = [
        {"id": "a", "label": "最近触れた", "sourceKind": "entry", "hostName": "A", "hostCategory": "item", "state": "open", "plantedScene": 1, "excerpts": [{"scene": 38}], "note": ""},
        {"id": "b", "label": "遠い伏線", "sourceKind": "entry", "hostName": "B", "hostCategory": "motif", "state": "open", "plantedScene": 1, "excerpts": [{"scene": 2}], "note": "古"},
        {"id": "c", "label": "境界値", "sourceKind": "entry", "hostName": "C", "hostCategory": "motif", "state": "open", "plantedScene": 19, "excerpts": [{"scene": 35}], "note": ""},
        {"id": "d", "label": "未出現", "sourceKind": "entry", "hostName": "D", "hostCategory": "term", "state": "open", "plantedScene": None, "excerpts": [], "note": ""},
        {"id": "e", "label": "回収済み", "sourceKind": "entry", "hostName": "E", "hostCategory": "item", "state": "resolved", "plantedScene": 1, "excerpts": [{"scene": 2}], "note": ""},
        {"id": "f", "label": "保留", "sourceKind": "entry", "hostName": "F", "hostCategory": "item", "state": "shelved", "plantedScene": 1, "excerpts": [{"scene": 2}], "note": ""},
    ]
    inv = bv.build_inventory_list(fs, total_scenes=40, stale_scenes=5)
    assert [it["id"] for it in inv] == ["d", "b", "c"]
    assert inv[0]["last_scene"] is None and inv[0]["gap"] is None
    assert inv[1]["last_scene"] == 2 and inv[1]["gap"] == 38
    assert inv[2]["last_scene"] == 35 and inv[2]["gap"] == 5


def test_nihyakutoka_sample_html_and_no_auto_warnings():
    ledger = ROOT / "docs" / "viewer" / "sample_nihyakutoka_ledger.yaml"
    html_out = bv.build("000148_000751", ledger_path=ledger, stale_scenes=5)

    # Confirm all 40 scenes (including CRLF-offset scene 40) are populated.
    assert 'id="scene-40"' in html_out
    assert "なるものか、そんな約束はしやしない" in html_out

    # Confirm non-confirmed dummies never leak into HTML.
    for forbidden in ("自動抽出候補ノイズテスト", "自動抽出人物候補", "却下済み人物候補", "自動抽出伏線候補テスト"):
        assert forbidden not in html_out

    # Confirm stats & inventory order (stale >= 5).
    st = bv.STATS["000148_000751"]["foreshadowing"]
    assert st == {"total": 11, "open": 7, "resolved": 3, "shelved": 1, "inventory": 5}
    inv_block = html_out.split('id="inventory-block"')[1].split('id="foreshadowing-block"')[0]
    for label in ("山里の鍛冶屋の槌音", "宿の玉子と素朴な膳", "圭さんの懐中時計", "下女の忠告「御山は荒れておりますたい」", "阿蘇の火山灰「よな」"):
        assert label in inv_block
    assert inv_block.index("山里の鍛冶屋の槌音") < inv_block.index("宿の玉子と素朴な膳") < inv_block.index("圭さんの懐中時計")
    assert "圭さんの豆腐屋主義" not in inv_block
    assert "阿蘇山と噴火口" not in inv_block

    # No auto-warning UI, no external URLs, valid JS syntax.
    for bad_token in ("⚠", "🚨", "❗", "warning", "danger", "alert(", "http://", "https://"):
        assert bad_token not in html_out
    s1_section = html_out.split('<section id="s1"')[1].split('</section>')[0]
    assert "未回収" not in s1_section

    m = re.search(r"<script>(.*)</script>", html_out, re.DOTALL)
    assert m is not None
    node = shutil.which("node")
    if node:
        proc = subprocess.run([node, "-e", "new Function(process.argv[1])", m.group(1)], capture_output=True, text=True)
        assert proc.returncode == 0, proc.stderr


def test_step3_stats_unchanged_without_ledger_across_all_9_works():
    data_dir = ROOT / "scripts" / "viewer" / "data"
    works = sorted(p.name for p in data_dir.iterdir() if p.is_dir())
    assert len(works) == 9
    total_confirmed = 0
    total_rejoin = 0
    total_cands = 0
    total_obs = 0
    for w in works:
        html_out = bv.build(w)
        assert 'id="inventory-block"' not in html_out
        st = bv.STATS[w]
        assert "foreshadowing" not in st
        total_confirmed += st["confirmed"]
        total_rejoin += st["rejoin_hidden"]
        total_cands += st["candidate_cards"]
        total_obs += st["observation"]
    assert total_confirmed == 0
    assert total_rejoin == 4
    assert total_cands == 25
    assert total_obs == 4

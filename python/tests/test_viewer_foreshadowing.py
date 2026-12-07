"""Step 4 tests: parasitic foreshadowing threads & quiet inventory list in build_viewer.py."""
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "viewer"))
import build_items  # noqa: E402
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


def test_overlapping_excerpts_are_merged_for_display():
    text = "場面一の豆腐屋の話。\r\n次。\r\n場面二は風景だけ。\r\n場面三の豆腐屋と豆腐屋と豆腐屋。"
    scenes = [
        {"span": {"start": 0, "end": 16}},
        {"span": {"start": 16, "end": 27}},
        {"span": {"start": 27, "end": len(text)}},
    ]
    res = bv.extract_scene_excerpts(scenes, text, ["豆腐屋"], context_chars=6, max_per_scene=2)
    # Scene 3: the two windows overlap -> one displayed excerpt, all three matches highlighted, nothing omitted.
    disp = res[1]["display"]
    assert len(disp) == 1
    assert [t for t, kw in disp[0] if kw] == ["豆腐屋", "豆腐屋", "豆腐屋"]
    assert res[1]["display_omitted"] == 0
    html_out = bv._render_snippets_html(res)
    assert html_out.count('<div class="snip">') == 2
    assert "省略" not in html_out
    # Windows that do not overlap stay separate.
    far = "豆腐屋" + "あ" * 40 + "豆腐屋"
    res2 = bv.extract_scene_excerpts([{"span": {"start": 0, "end": len(far)}}], far, ["豆腐屋"], context_chars=5, max_per_scene=2)
    assert len(res2[0]["display"]) == 2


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
        html_out = bv.build(w, show_pov_candidates=True)  # pov_contamination is dormant by default (D3)
        assert 'id="inventory-block"' not in html_out
        st = bv.STATS[w]
        assert "foreshadowing" not in st
        total_confirmed += st["confirmed"]
        total_rejoin += st["rejoin_hidden"]
        total_cands += st["candidate_cards"]
        total_obs += st["observation"]
    assert total_confirmed == 0
    assert total_rejoin == 4
    # 25 cards before the 2026-12-06 arbitration (27 raw candidate flags, place_conflict 3->1);
    # arbitration also bundles 二百十日 move scene 6 (2->1) and 人間失格 pov scene 2 (2 adjacent -> 1).
    assert total_cands == 23
    assert total_obs == 4


def test_nihyakutoka_lf_matches_crlf_and_reference_v4_sample(tmp_path):
    raw_bytes = (ROOT / "scripts" / "viewer" / "data" / "000148_000751" / "text.txt").read_bytes()
    assert b"\r\n" not in raw_bytes

    ledger = ROOT / "docs" / "viewer" / "sample_nihyakutoka_ledger.yaml"
    ref_html = (ROOT / "docs" / "viewer" / "sample_nihyakutoka_v4_foreshadowing.html").read_text(encoding="utf-8")

    rebuilt_lf = bv.build("000148_000751", ledger_path=ledger, stale_scenes=5)
    assert bv.STATS["000148_000751"]["foreshadowing"] == {
        "total": 11,
        "open": 7,
        "resolved": 3,
        "shelved": 1,
        "inventory": 5,
    }

    scene_pat = re.compile(r'<details class="scene" id="scene-(\d+)">.*?</details>', re.DOTALL)
    lf_scenes = scene_pat.findall(rebuilt_lf)
    ref_scenes = scene_pat.findall(ref_html)
    assert len(lf_scenes) == 40
    assert lf_scenes == [str(i) for i in range(1, 41)]
    assert ref_scenes == lf_scenes

    lf_blocks = [m.group(0) for m in scene_pat.finditer(rebuilt_lf)]
    ref_blocks = [m.group(0) for m in scene_pat.finditer(ref_html)]
    assert lf_blocks == ref_blocks
    assert "なるものか、そんな約束はしやしない" in lf_blocks[39]
    # Non-Tab-3 HTML (Tab 1, Tab 2, header, CSS, JS, footer) remains identical to the v4 snapshot,
    # while Tab 3 (<section id="s3">) now reflects the fixed LF/CRLF alignment from build_items.py.
    s3_pat = re.compile(r'<section id="s3">.*?</section>', re.DOTALL)
    assert s3_pat.sub("", rebuilt_lf) == s3_pat.sub("", ref_html)
    s3_rebuilt = s3_pat.search(rebuilt_lf).group(0)
    s3_ref = s3_pat.search(ref_html).group(0)
    assert s3_rebuilt != s3_ref
    assert '<div class="ctxl">場面6（指摘された場面）</div><div class="quote"><p>二</p><p>「この湯は何に利くんだろう」' in s3_rebuilt
    assert '<div class="ctxl">場面6（指摘された場面）</div><div class="quote"><p>「味も何もない」' not in s3_rebuilt
    assert '<div class="ctxl">場面38（指摘された場面）</div><div class="quote"><p>「誰に済まないんだ」</p>' in s3_rebuilt

    crlf_data = tmp_path / "data"
    shutil.copytree(ROOT / "scripts" / "viewer" / "data", crlf_data)
    crlf_txt = crlf_data / "000148_000751" / "text.txt"
    crlf_txt.write_bytes(raw_bytes.decode("utf-8").replace("\n", "\r\n").encode("utf-8"))

    orig_data = build_items.DATA
    try:
        rebuilt_crlf = bv.build("000148_000751", data_root=crlf_data, ledger_path=ledger, stale_scenes=5)
    finally:
        build_items.DATA = orig_data
    assert rebuilt_lf == rebuilt_crlf


def test_align_text_to_scene_spans_lf_and_crlf_directions(tmp_path):
    # LF -> CRLF and CRLF -> LF unit edge cases (including trailing empty line)
    lf_sample = "あ\nい\n\n"  # len=5, rstrip('\n') len=3
    crlf_sample = "あ\r\nい\r\n\r\n"  # len=8, rstrip('\r\n') len=4
    scenes_lf = [{"span": {"start": 0, "end": 3}}]
    scenes_crlf = [{"span": {"start": 0, "end": 4}}]
    assert bv.align_text_to_scene_spans(crlf_sample, scenes_lf) == lf_sample
    assert bv.align_text_to_scene_spans(lf_sample, scenes_crlf) == crlf_sample
    assert bv.align_text_to_scene_spans(crlf_sample, scenes_crlf) == crlf_sample
    assert bv.align_text_to_scene_spans(lf_sample, scenes_lf) == lf_sample

    # LF-indexed work (000035_000301) checked out with CRLF must match original LF build
    lf_html = bv.build("000035_000301")
    crlf_data = tmp_path / "data"
    shutil.copytree(ROOT / "scripts" / "viewer" / "data", crlf_data)
    p = crlf_data / "000035_000301" / "text.txt"
    p.write_bytes(p.read_bytes().decode("utf-8").replace("\n", "\r\n").encode("utf-8"))

    orig_data = build_items.DATA
    try:
        crlf_html = bv.build("000035_000301", data_root=crlf_data)
    finally:
        build_items.DATA = orig_data

    scene_pat = re.compile(r'<details class="scene" id="scene-\d+">.*?</details>', re.DOTALL)
    assert [m.group(0) for m in scene_pat.finditer(crlf_html)] == [
        m.group(0) for m in scene_pat.finditer(lf_html)
    ]


def test_build_items_aligns_lf_and_crlf_excerpts(tmp_path):
    # 1. LF -> CRLF (000148_000751): LF repository data matches CRLF copy exactly
    items_lf, pt_lf, cp_lf = build_items.build({"000148_000751"})
    crlf_data = tmp_path / "data_crlf"
    shutil.copytree(ROOT / "scripts" / "viewer" / "data", crlf_data)
    p_nih = crlf_data / "000148_000751" / "text.txt"
    p_nih.write_bytes(p_nih.read_bytes().decode("utf-8").replace("\n", "\r\n").encode("utf-8"))

    orig_data = build_items.DATA
    try:
        build_items.DATA = crlf_data
        items_crlf, pt_crlf, cp_crlf = build_items.build({"000148_000751"})
    finally:
        build_items.DATA = orig_data
    assert (items_lf, pt_lf, cp_lf) == (items_crlf, pt_crlf, cp_crlf)

    by_ref = {it["ref"]: it for it in items_lf if it["stratum"] == "S1"}
    assert by_ref["sasae#0"]["context"][1]["text"].startswith("二\r\n\r\n「この湯は何に利くんだろう」")
    assert by_ref["sasae#6"]["context"][1]["text"].startswith("「誰に済まないんだ」")

    # 2. CRLF -> LF (000035_000301): LF-indexed work checked out as CRLF matches LF in build_items and full HTML
    items_301_lf, pt_301_lf, cp_301_lf = build_items.build({"000035_000301"})
    html_301_lf = bv.build("000035_000301")
    p_301 = crlf_data / "000035_000301" / "text.txt"
    p_301.write_bytes(p_301.read_bytes().decode("utf-8").replace("\n", "\r\n").encode("utf-8"))

    orig_data = build_items.DATA
    try:
        build_items.DATA = crlf_data
        items_301_crlf, pt_301_crlf, cp_301_crlf = build_items.build({"000035_000301"})
        html_301_crlf = bv.build("000035_000301", data_root=crlf_data)
    finally:
        build_items.DATA = orig_data
    assert (items_301_lf, pt_301_lf, cp_301_lf) == (items_301_crlf, pt_301_crlf, cp_301_crlf)
    assert html_301_lf == html_301_crlf

    # 3. EOF marked() span recovery (data_E/000119_001738): sasae#16 and sasae#17 no longer produce empty 【】
    e_root = ROOT / "scripts" / "viewer" / "data_E"
    e_crlf = tmp_path / "data_E_crlf"
    shutil.copytree(e_root, e_crlf)
    p_119 = e_crlf / "000119_001738" / "text.txt"
    p_119.write_bytes(p_119.read_bytes().decode("utf-8").replace("\n", "\r\n").encode("utf-8"))

    orig_data = build_items.DATA
    try:
        build_items.DATA = e_root
        items_e_lf, pt_e_lf, cp_e_lf = build_items.build({"000119_001738"}, 20, 8)
        build_items.DATA = e_crlf
        items_e_crlf, pt_e_crlf, cp_e_crlf = build_items.build({"000119_001738"}, 20, 8)
    finally:
        build_items.DATA = orig_data
    assert (items_e_lf, pt_e_lf, cp_e_lf) == (items_e_crlf, pt_e_crlf, cp_e_crlf)

    e_by_ref = {it["ref"]: it for it in items_e_lf if it["stratum"] == "S1"}
    assert "【子路の屍が醢にされたと聞くや、家中の塩漬類をことごとく捨てさせ、爾後、醢は一切食膳に上さなかったということである。】" in e_by_ref["sasae#16"]["context"][0]["text"]
    assert "【（昭和十八年二月）】" in e_by_ref["sasae#17"]["context"][0]["text"]

"""Semi-automatic scene annotations (2026-12-09).

Imported works have no scene annotations, so the 物語構造 tab showed no characters or moves. Now:
  - annotation_suggest extracts candidates (person / presence / move) from the text with generic surface patterns;
  - the 物語構造 tab shows them as 候補 (machine-extracted, unconfirmed) only where a scene has no annotation;
  - the author confirms them in the 編集 tab; ledger_edit writes `sceneAnnotations` to the ledger YAML;
  - confirmed parts win over machine annotations per part (present / moves), shown as 作者確定.
diagnose.json and the flags (確定 / 候補 / 観察) are not touched. Synthetic text and bundled public texts only.
"""
import copy
import json
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import annotation_suggest as A  # noqa: E402
import build_items  # noqa: E402
import build_viewer as bv  # noqa: E402
import ledger_edit as le  # noqa: E402
import viewer_cli  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SAMPLE_LEDGER = ROOT / "docs" / "viewer" / "sample_nihyakutoka_ledger.yaml"

SCENE1 = "お雪さんは江戸へ帰った。お雪さんが笑った。姉さんは座敷へ往った。\n"
SCENE2 = "母親が来た。秀さんは部屋を出た。秀さんは「よし」と言った。お雪さんは風呂敷へ入れた。\n"
TEXT = SCENE1 + "\n" + SCENE2


@pytest.fixture
def work(tmp_path):
    """A work folder as `viewer_cli.py import` writes it (no annotations), with a stand-in diagnose.json."""
    root = tmp_path / "root"
    d = root / "w"
    d.mkdir(parents=True)
    (d / "text.txt").write_bytes(TEXT.encode("utf-8"))
    cut = len(SCENE1) + 1
    diag = {"schema": "nishiki.diagnose/3", "input": {"chars": len(TEXT)},
            "scenes": [{"index": 0, "span": {"start": 0, "end": cut}}, {"index": 1, "span": {"start": cut, "end": len(TEXT)}}],
            "lenses": [], "ledger_candidates": [], "span_candidates": [], "anomaly": {}, "warnings": []}
    (d / "diagnose.json").write_text(json.dumps(diag, ensure_ascii=False), encoding="utf-8")
    (d / "annotations.json").write_text("[]\n", encoding="utf-8")
    (d / "characters.json").write_text("[]\n", encoding="utf-8")
    orig = build_items.DATA
    yield root
    build_items.DATA = orig


def ledger(path, chars=(), scene_ann=None):
    doc = {"characters": [dict(c) for c in chars], "entries": []}
    if scene_ann is not None:
        doc["sceneAnnotations"] = scene_ann
    path.write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return path


YUKI = {"id": "p01", "name": "お雪さん", "aliases": ["お雪"], "status": "confirmed"}
ANE = {"id": "p02", "name": "姉さん", "status": "confirmed"}


# ---------------------------------------------------------------- extraction

def test_person_candidates_generic_patterns():
    t = ("お雪さんが来た。お雪さんは笑った。秀さん、秀さん、秀さん。母が言った。母は寝た。母の手。"
         "ランスロットは行く。ランスロットが来る。ランスロットの馬。ランスロットは見た。ランスロットが去る。"
         "安江は来た。安江の家。安江が笑う。様子は変だ。様子が違う。様子の。ちゃんとした。ちゃんと見た。"
         "もう一度さん。一度さんは。")
    names = {c["name"]: c for c in A.person_candidates(t)}
    assert "お雪さん" in names and "お雪" in names["お雪さん"]["aliases"] and names["お雪さん"]["evidence"] == ["honorific"]
    assert "秀さん" in names                      # one-character name (3 times or more) is shown with its honorific
    assert "母" in names and "role" in names["母"]["evidence"]
    assert "ランスロット" in names                  # katakana subject, 5 times
    assert "安江" in names and "name_form" in names["安江"]["evidence"]
    assert "様子" not in names and "一度" not in names and not any(n.startswith("ちゃん") for n in names)


def test_known_names_are_not_proposed_again():
    t = "お雪さんが来た。お雪さんは笑った。秀さんが来た。秀さんは笑った。秀さんの声。"
    names = {c["name"] for c in A.person_candidates(t, known={"お雪", "秀さん"})}
    assert names == set()
    t = "その時葉子は来た。その時葉子は笑った。その時葉子が見た。瞬間葉子は。瞬間葉子が。瞬間葉子の。"
    assert {c["name"] for c in A.person_candidates(t, known={"葉子"})} == set()


def test_mentions_respect_word_boundaries():
    s = "母親が来た。祖母が来た。母が来た。圭が来た。圭さんが来た。"
    assert [s[a:b] for a, b in A.mention_spans(s, "母", [])] == ["母"]
    assert [s[a:b] for a, b in A.mention_spans(s, "圭さん", ["圭"])] == ["圭さん"]  # bare one-character name is not matched


def test_move_candidates_and_exclusions():
    scenes = A.scene_texts(TEXT, [{"span": {"start": 0, "end": len(SCENE1) + 1}}, {"span": {"start": len(SCENE1) + 1, "end": len(TEXT)}}])
    people = [{"key": "p01", "name": "お雪さん", "aliases": ["お雪"]}, {"key": "c", "name": "秀さん", "aliases": []},
              {"key": "a", "name": "姉さん", "aliases": []}]
    mv = A.moves(scenes, people)
    assert [(m["kind"], m["place"], m["subject"]) for m in mv[0]] == [("to", "江戸", "p01"), ("to", "座敷", "a")]
    assert [(m["kind"], m["place"], m["subject"]) for m in mv[1]] == [("from", "部屋", "c")]  # 風呂敷へ入れた is not a move
    s = [(0, "時分にはいろいろあった。叔父に向って言った。娘のいる座敷へ往った。気に入った。その夜家へ帰った。庸三に寄り添った。新生活に入った。")]
    got = [(m["place"], m["subject"]) for m in A.moves(s, [{"key": "y", "name": "庸三", "aliases": []}, {"key": "m", "name": "娘", "aliases": []}])[0]]
    assert got == [("座敷", None), ("家", None)]  # 娘の is not a subject; 時分には・向って・気に入る・人・生活 are not moves
    s = [(0, "学校を出て結婚した。先生にも来ていただく。梅雨期に入った。思想に走った。肉体的にも参った。食膳に上った。質問を発した。東京を発った。二階へ上った。")]
    assert [(m["kind"], m["place"]) for m in A.moves(s, [])[0]] == [("from", "東京"), ("to", "二階")]


def test_suggest_output_shape_on_bundled_text():
    text, scenes = A.load_work("001875_059897")
    r = A.suggest(text, scenes)
    assert r["version"] == A.VERSION and len(r["presence"]) == len(scenes) == len(r["moves"])
    names = {p["name"] for p in r["people"]}
    assert {"安江", "文吉", "音枝"} <= names
    assert all(not p["confirmed"] and p["key"].startswith("cand:") for p in r["people"])
    assert len(r["people"]) <= A.MAX_PERSON_CANDIDATES


# ---------------------------------------------------------------- ledger ops

def _doc(tmp_path, chars=(YUKI, ANE), scene_ann=None):
    return le.load_ledger_doc(ledger(tmp_path / "characters.yaml", chars, scene_ann))


def test_scene_upsert_partial_and_delete(tmp_path):
    doc = _doc(tmp_path)
    res = le.apply_ops(doc, [{"op": "upsert", "kind": "scene", "id": 2, "fields": {"present": ["p01", "p01", "p02"]}}], 2)
    assert res["ok"], res
    assert doc.data["sceneAnnotations"] == [{"scene": 2, "present": ["p01", "p02"]}]
    res = le.apply_ops(doc, [{"op": "upsert", "kind": "scene", "id": "2", "fields": {"moves": [
        {"subject": "p01", "kind": "to", "place": " 江戸 "}, {"subject": None, "kind": "from", "place": "部屋"}]}},
        {"op": "upsert", "kind": "scene", "id": 1, "fields": {"present": [], "moves": []}}], 2)
    assert res["ok"], res
    assert doc.data["sceneAnnotations"] == [
        {"scene": 1, "present": [], "moves": []},
        {"scene": 2, "present": ["p01", "p02"], "moves": [{"subject": "p01", "kind": "to", "place": "江戸"}, {"kind": "from", "place": "部屋"}]}]
    p = tmp_path / "characters.yaml"
    le.save_ledger_doc(p, doc)
    assert yaml.safe_load(p.read_text(encoding="utf-8"))["sceneAnnotations"] == doc.data["sceneAnnotations"]
    assert le.ledger_to_edit_json(doc)["sceneAnnotations"][0] == {"scene": 1, "present": [], "moves": []}
    assert le.apply_ops(doc, [{"op": "delete", "kind": "scene", "id": 1}], 2)["ok"]
    assert [a["scene"] for a in doc.data["sceneAnnotations"]] == [2]
    assert le.apply_ops(doc, [{"op": "delete", "kind": "scene", "id": 2}], 2)["ok"]
    assert "sceneAnnotations" not in doc.data
    res = le.apply_ops(doc, [{"op": "delete", "kind": "scene", "id": 2}], 2)
    assert not res["ok"] and "確定した注釈がありません" in res["errors"][0]


@pytest.mark.parametrize("op,msg", [
    ({"op": "upsert", "kind": "scene", "id": 3, "fields": {"present": []}}, "1〜2 の範囲"),
    ({"op": "upsert", "kind": "scene", "id": None, "fields": {"present": []}}, "場面番号は必須"),
    ({"op": "upsert", "kind": "scene", "id": 1, "fields": {}}, "present（登場人物）か moves"),
    ({"op": "upsert", "kind": "scene", "id": 1, "fields": {"present": ["p03"]}}, "確定（confirmed）の人物ではありません: p03"),
    ({"op": "upsert", "kind": "scene", "id": 1, "fields": {"present": "p01"}}, "人物 id の配列"),
    ({"op": "upsert", "kind": "scene", "id": 1, "fields": {"moves": [{"place": ""}]}}, "場所を入力"),
    ({"op": "upsert", "kind": "scene", "id": 1, "fields": {"moves": [{"place": "江戸\n京"}]}}, "制御文字なし"),
    ({"op": "upsert", "kind": "scene", "id": 1, "fields": {"moves": [{"place": "あ" * 41}]}}, "40 字以内"),
    ({"op": "upsert", "kind": "scene", "id": 1, "fields": {"moves": [{"place": "江戸", "kind": "via"}]}}, "kind は to"),
    ({"op": "upsert", "kind": "scene", "id": 1, "fields": {"moves": [{"place": "江戸", "subject": "p09"}]}}, "p09"),
    ({"op": "upsert", "kind": "scene", "id": 1, "fields": {"moves": [{"place": "江戸"}] * 31}}, "30 件まで"),
])
def test_scene_op_validation(tmp_path, op, msg):
    doc = _doc(tmp_path, chars=(YUKI, ANE, {"id": "p03", "name": "秀さん", "status": "candidate"}))
    before = copy.deepcopy(doc.data)
    res = le.apply_ops(doc, [op], 2)
    assert not res["ok"] and any(msg in e for e in res["errors"]), res
    assert doc.data == before


def test_character_delete_and_demotion_touch_scene_annotations(tmp_path):
    sa = [{"scene": 1, "present": ["p01", "p02"], "moves": [{"subject": "p01", "kind": "to", "place": "江戸"}]}]
    doc = _doc(tmp_path, scene_ann=sa)
    res = le.apply_ops(doc, [{"op": "upsert", "kind": "character", "id": "p02", "fields": {"status": "candidate"}}], 2)
    assert res["ok"] and any("場面注釈 1 場面" in w for w in res["warnings"])
    assert doc.data["sceneAnnotations"][0]["present"] == ["p01", "p02"]  # kept; the viewer shows confirmed ones only
    res = le.apply_ops(doc, [{"op": "delete", "kind": "character", "id": "p01"}], 2)
    assert res["ok"] and any("p01 を場面注釈 1 場面から外しました" in w for w in res["warnings"])
    assert doc.data["sceneAnnotations"] == [{"scene": 1, "present": ["p02"], "moves": [{"kind": "to", "place": "江戸"}]}]


# ---------------------------------------------------------------- page

def _scene_html(page, n):
    a = page.index(f'id="scene-{n}"')
    return page[a:page.index("</details>", a)]


def test_imported_work_shows_candidates_marked_as_unconfirmed(work):
    page = bv.build("w", work)
    s1 = _scene_html(page, 1)
    assert '<span class="tag">候補</span> 機械抽出（未確認）' in s1
    assert "言及された人物 お雪さん＊・姉さん＊" in s1 and "（＊は台帳に未登録の人物候補）" in s1
    assert "移動 お雪さん→江戸、姉さん→座敷" in s1
    assert '<span class="meta">登場人物の登録なし</span>' in s1 and "移動の登録：なし" in s1
    st = bv.STATS["w"]["annotation_candidates"]
    assert st["scenes_with_presence"] == 2 and st["moves"] == 3
    # the flag summary is built from diagnose.json as before (no flags in this stand-in)
    assert bv.STATS["w"]["confirmed"] == 0


def test_confirmed_parts_replace_candidates_per_part(work):
    led = ledger(work / "w" / "characters.yaml", (YUKI, ANE, {"id": "p03", "name": "母", "status": "rejected"}), [
        {"scene": 1, "present": ["p01", "p03"]},
        {"scene": 2, "present": [], "moves": [{"subject": "p02", "kind": "from", "place": "部屋"}, {"kind": "to", "place": "庭"}]}])
    page = bv.build("w", work, ledger_path=led)
    s1, s2 = _scene_html(page, 1), _scene_html(page, 2)
    assert "登場人物（作者確定）：お雪さん、" in s1 and "p03（未確定）" in s1
    assert "言及された人物" not in s1 and "移動 お雪さん→江戸、姉さん→座敷" in s1  # moves not reviewed: still candidates
    assert "登場人物（作者確定）：なし" in s2 and '<span class="meta">登場人物なし</span>' in s2
    assert "移動（作者確定）：姉さん：部屋を出る、人物未定→庭" in s2 and "span class=\"tag\"" not in s2
    assert bv.STATS["w"]["scene_annotations"] == 2


def test_bundled_works_unchanged_without_scene_annotations():
    """Every bundled work has a machine annotation for every scene: no candidate line, no extraction."""
    for w in ("000148_000751", "001875_059897"):
        led = SAMPLE_LEDGER if w == "000148_000751" else None
        page = bv.build(w, ledger_path=led)
        assert "機械抽出（未確認）" not in page and "作者確定" not in page
        assert "annotation_candidates" not in bv.STATS[w]


def test_confirmed_annotation_overrides_bundled_machine_annotation_only_there(tmp_path):
    led = tmp_path / "l.yaml"
    d = yaml.safe_load(SAMPLE_LEDGER.read_text(encoding="utf-8"))
    base_page = bv.build("000148_000751", ledger_path=SAMPLE_LEDGER)
    base_stats = copy.deepcopy(bv.STATS["000148_000751"])
    d["sceneAnnotations"] = [{"scene": 3, "present": ["keisan"], "moves": [{"subject": "keisan", "kind": "to", "place": "阿蘇"}]}]
    led.write_text(yaml.safe_dump(d, allow_unicode=True, sort_keys=False), encoding="utf-8")
    page = bv.build("000148_000751", ledger_path=led)
    s3 = _scene_html(page, 3)
    assert "登場人物（作者確定）：圭さん" in s3 and "移動（作者確定）：圭さん→阿蘇" in s3
    assert _scene_html(page, 4) == _scene_html(base_page, 4)
    stats = copy.deepcopy(bv.STATS["000148_000751"])
    assert stats.pop("scene_annotations") == 1
    assert stats == base_stats  # flags and counts are the same


def test_editable_page_carries_candidates_and_annotation_view(work):
    led = ledger(work / "w" / "characters.yaml", (YUKI,), [{"scene": 2, "moves": []}])
    page = bv.build("w", work, ledger_path=led, editable=True)
    payload = json.loads(page.split('<script type="application/json" id="ed-data">', 1)[1].split("</script>", 1)[0])
    assert payload["sceneAnnotations"] == [{"scene": 2, "moves": []}]
    ann = payload["annot"]
    assert [p["name"] for p in ann["people"] if p["confirmed"]] == ["お雪さん"]
    cand = [p for p in ann["people"] if not p["confirmed"]]
    assert [p["name"] for p in cand] == ["姉さん"] and cand[0]["examples"]  # 秀さん (twice, one character) is below the bar
    assert ann["scenes"][0]["present"][0] == "p01" and ann["scenes"][0]["counts"]["p01"] == 2
    assert ann["scenes"][1]["moves"][0]["kind"] == "from"
    assert 'data-m="ann"' in page and 'id="an-grid"' in page and "function anSave" in page


def test_served_scene_op_round_trip(work):
    led = ledger(work / "w" / "characters.yaml", (YUKI, ANE))
    srv = viewer_cli.make_server("w", None, work)
    try:
        assert srv.ledger == led.resolve()
        code, body = viewer_cli.apply_and_save(srv, [
            {"op": "upsert", "kind": "character", "id": None, "fields": {"id": "p03", "name": "秀さん", "status": "confirmed"}},
            {"op": "upsert", "kind": "scene", "id": 2, "fields": {"present": ["p03"], "moves": [{"subject": "p03", "kind": "from", "place": "部屋"}]}}])
        assert code == 200 and body["ok"], body
        saved = yaml.safe_load(led.read_text(encoding="utf-8"))
        assert saved["sceneAnnotations"] == [{"scene": 2, "present": ["p03"], "moves": [{"subject": "p03", "kind": "from", "place": "部屋"}]}]
        assert "移動（作者確定）：秀さん：部屋を出る" in srv.render()
        code, body = viewer_cli.apply_and_save(srv, [{"op": "upsert", "kind": "scene", "id": 9, "fields": {"present": []}}])
        assert code == 400 and "1〜2 の範囲" in body["errors"][0]
    finally:
        srv.server_close()


def test_suggest_command(work, capsys, tmp_path):
    ledger(work / "w" / "characters.yaml", (YUKI,))
    assert viewer_cli.main(["suggest", "w", "--data-root", str(work)]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["people"][0] == {"key": "p01", "name": "お雪さん", "aliases": ["お雪"], "confirmed": True}
    out = tmp_path / "s.json"
    assert viewer_cli.main(["suggest", "w", "--data-root", str(work), "--out", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8")) == r
    assert viewer_cli.main(["suggest", "w", "--data-root", str(work), "--ledger", str(tmp_path / "none.yaml")]) == 2

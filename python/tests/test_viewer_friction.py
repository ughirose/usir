"""U-004 (Aozora notation at import), U-005 (automatic character id), U-006 (scene text in the annotation form).
Synthetic text only; the stand-in nishiki of test_viewer_import is used."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import annotation_suggest  # noqa: E402
import ledger_edit  # noqa: E402
import measure_annotations  # noqa: E402
import viewer_cli  # noqa: E402
import viewer_editor  # noqa: E402
from test_viewer_import import fake_nishiki  # noqa: E402,F401  (fixture)

AOZORA = (
    "題名\r\n作者\r\n\r\n"
    "-------------------------------------------------------\r\n"
    "【テキスト中に現れる記号について】\r\n\r\n《》：ルビ\r\n"
    "-------------------------------------------------------\r\n\r\n"
    "　｜十間《じっけん》の橋を［＃「橋」に傍点］渡った。\r\n\r\n"
    "　次の段落。\r\n\r\n\r\n"
    "底本：「架空全集」架空出版\r\n青空文庫作成ファイル：\r\n"
)
OWN = "自作の原稿《はじめ》。\r\n\r\n｜二つ目［＃注］の段落。\r\n"


def _import(tmp_path, exe, body, **kw):
    src = tmp_path / "s.txt"
    src.write_bytes(body.encode("utf-8"))
    res = viewer_cli.import_work(src, "w", tmp_path / "root", exe, **kw)
    return res, (tmp_path / "root" / "w" / "text.txt").read_bytes().decode("utf-8")


def test_aozora_notation_is_removed(tmp_path, fake_nishiki, monkeypatch):
    # the stand-in splits scenes at CRLF CRLF; the cleaned text is LF
    fake = Path(fake_nishiki).parent / "fake_nishiki.py"
    fake.write_text(fake.read_text(encoding="utf-8").replace("\\r\\n\\r\\n", "\\n\\n").replace("「二つ目", "次の段落"),
                    encoding="utf-8")
    res, text = _import(tmp_path, fake_nishiki, AOZORA)
    assert res["aozora_cleaned"] is True
    assert text == "十間の橋を渡った。\n\n次の段落。\n"


def test_own_manuscript_and_keep_option_are_unchanged(tmp_path, fake_nishiki):
    res, text = _import(tmp_path, fake_nishiki, OWN.replace("｜二つ目", "「二つ目"))
    assert res["aozora_cleaned"] is False and text == OWN.replace("｜二つ目", "「二つ目")
    body = AOZORA.replace("　次の段落", "「二つ目")
    res, text = _import(tmp_path, fake_nishiki, body, force=True, keep_aozora_notation=True)
    assert res["aozora_cleaned"] is False and text == body


def test_reimport_with_changed_text_reports_annotated_scenes(tmp_path, fake_nishiki):
    res, _ = _import(tmp_path, fake_nishiki, OWN.replace("｜二つ目", "「二つ目"))
    assert res["annotated_scenes"] == 0
    ledger = tmp_path / "root" / "w" / "characters.yaml"
    ledger.write_text("characters: []\nentries: []\nsceneAnnotations:\n- {scene: 1, present: []}\n", encoding="utf-8")
    res, _ = _import(tmp_path, fake_nishiki, OWN.replace("｜二つ目", "「二つ目"), force=True)
    assert res["annotated_scenes"] == 0  # same text
    res, _ = _import(tmp_path, fake_nishiki, "前を足した。" + OWN.replace("｜二つ目", "「二つ目"), force=True)
    assert res["annotated_scenes"] == 1


def _doc(tmp_path, body="characters: []\nentries: []\n"):
    p = tmp_path / "characters.yaml"
    p.write_text(body, encoding="utf-8")
    return ledger_edit.load_ledger_doc(p)


def _new(kind, **fields):
    return {"op": "upsert", "kind": kind, "id": None, "fields": fields}


def test_blank_character_id_is_assigned(tmp_path):
    doc = _doc(tmp_path, "characters:\n- {id: p01, name: 甲, status: confirmed}\nentries:\n- {id: p02, name: 物, category: other}\n")
    res = ledger_edit.apply_ops(doc, [_new("character", id="", name="良平"), _new("character", name="乙")])
    assert res["ok"], res["errors"]
    assert [c["id"] for c in doc.data["characters"]] == ["p01", "p03", "p04"]
    assert "id は p03 にしました（自動）" in res["warnings"]


def test_typed_id_and_other_kinds_keep_their_rules(tmp_path):
    res = ledger_edit.apply_ops(_doc(tmp_path), [_new("character", id="良平", name="良平")])
    assert not res["ok"] and "半角英数字" in res["errors"][0]
    res = ledger_edit.apply_ops(_doc(tmp_path), [_new("entry", id="", name="橋", category="other")])
    assert not res["ok"] and "id は必須" in res["errors"][0]


def test_scene_form_shows_the_scene_text():
    js = viewer_editor.EDITOR_JS
    assert "document.querySelector('#scene-'+n+' .body')" in js and 'class="an-body"' in js


def test_quote_only_presence_is_marked_and_not_counted(tmp_path):
    text = "「花子はどこだ」と太郎は言った。\n花子は庭にいた。\n"
    cut = text.index("\n") + 1
    scenes = [{"span": {"start": 0, "end": cut}}, {"span": {"start": cut, "end": len(text)}}]
    people = [{"id": "taro", "name": "太郎"}, {"id": "hanako", "name": "花子"}]
    sugg = annotation_suggest.suggest(text, scenes, people)
    rows = [{x["key"]: x.get("quoteOnly", False) for x in r} for r in sugg["presence"]]
    assert rows == [{"hanako": True, "taro": False}, {"hanako": False}]
    pl = annotation_suggest.edit_payload(text, scenes, sugg, [False, False])
    assert [s["quoted"] for s in pl["scenes"]] == [["hanako"], []]
    assert pl["scenes"][0]["present"] == ["hanako", "taro"]  # the mention itself is kept

    d = tmp_path / "w"
    d.mkdir()
    (d / "text.txt").write_bytes(text.encode("utf-8"))
    (d / "diagnose.json").write_text(json.dumps({"scenes": scenes}), encoding="utf-8")
    (d / "characters.yaml").write_text(
        "characters:\n- {id: taro, name: 太郎, status: confirmed}\n- {id: hanako, name: 花子, status: confirmed}\n"
        "entries: []\nsceneAnnotations:\n- {scene: 1, present: [taro]}\n", encoding="utf-8")
    res = measure_annotations.measure_work("w", tmp_path, annotation_suggest)
    assert res["presence"] == {"tp": 1, "candidates": 1, "gold": 1}


def test_candidate_seen_only_in_quotes_is_flagged():
    text = "「お星さまは寒いね」と言った。「お星さまは遠いね」\n"
    scenes = [{"span": {"start": 0, "end": len(text)}}]
    pl = annotation_suggest.edit_payload(text, scenes, annotation_suggest.suggest(text, scenes), [False])
    assert {p["name"]: p["quoteOnly"] for p in pl["people"]} == {"お星さま": True}

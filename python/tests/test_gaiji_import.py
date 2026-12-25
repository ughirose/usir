"""Aozora gaiji notes (※［＃…］) must not disappear from an imported text."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT / "scripts", ROOT / "scripts" / "viewer"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import fetch_aozora as fa  # noqa: E402
import viewer_cli  # noqa: E402

HEAD = "題\n作者\n\n" + "-" * 30 + "\n【テキスト中に現れる記号について】\n" + "-" * 30 + "\n\n"
TAIL = "\n\n底本：「架空」\n青空文庫作成ファイル：\n"


@pytest.mark.parametrize("note,want", [
    ("※［＃「奚＋隹」、第3水準1-93-66］", "雞"),
    ("※［＃「耳＋貴」、第4水準2-85-14］", "聵"),
    ("※［＃二の字点、1-2-22］", "〻"),
    ("※［＃「さんずい＋散」、U+6F75、140-10］", "潵"),
    ("※［＃「虫＋罔」の「亡」に代えて「曷－日－勹」、U+27351、169-4］", "\U00027351"),
    ("※［＃「てへん＋扇」、18-上-14］", "〓"),
    ("※［＃「にんべん＋孱」、51-3］", "〓"),
    ("※［＃「架空」、第3水準1-99-99］", "〓"),
    ("※［＃「架空」、U+D800］", "〓"),
    ("※［＃「架空」、U+110000］", "〓"),
    ("※［＃改行、U+000A］", "〓"),
])
def test_one_note(note, want):
    out, stats = fa.decode_gaiji(f"前{note}後")
    assert out == f"前{want}後"
    assert stats == {"total": 1, "decoded": int(want != "〓"), "unknown": [note] if want == "〓" else []}


def test_note_nested_in_an_annotation_leaves_no_residue():
    raw = HEAD + "※［＃「奚＋隹」、第3水準1-93-66］の声［＃「※［＃「奚＋隹」、第3水準1-93-66］の声」に傍点］。" + TAIL
    assert fa.clean_aozora_text(fa.decode_gaiji(raw)[0]) == "雞の声。\n"


def test_other_marks_are_untouched():
    text = "※印の注。［＃改ページ］漢字《かんじ》"
    assert fa.decode_gaiji(text) == (text, {"total": 0, "decoded": 0, "unknown": []})


def test_the_default_cleaner_is_unchanged_for_the_research_scripts():
    assert fa.clean_aozora_text("雄※［＃「奚＋隹」、第3水準1-93-66］、") == "雄、\n"


def _import(tmp_path, monkeypatch, body, **kw):
    seen = {}

    def stop(_exe, text, _characters, _timeout):
        seen["text"] = text.read_text(encoding="utf-8")
        raise viewer_cli.ImportFailed("stop")

    monkeypatch.setattr(viewer_cli, "find_nishiki", lambda _e=None: "x")
    monkeypatch.setattr(viewer_cli, "run_diagnose", stop)
    src = tmp_path / "w.txt"
    src.write_text(body, encoding="utf-8")
    with pytest.raises(viewer_cli.ImportFailed, match="stop"):
        viewer_cli.import_work(src, "w", tmp_path / "root", **kw)
    return seen["text"]


BODY = "雄※［＃「奚＋隹」、第3水準1-93-66］《おんどり》と※［＃「てへん＋扇」、18-上-14］。"


def test_import_keeps_the_characters(tmp_path, monkeypatch):
    assert _import(tmp_path, monkeypatch, HEAD + BODY + TAIL) == "雄雞と〓。\n"


def test_import_leaves_a_manuscript_and_the_keep_option_alone(tmp_path, monkeypatch):
    assert _import(tmp_path, monkeypatch, BODY) == BODY
    assert BODY in _import(tmp_path, monkeypatch, HEAD + BODY + TAIL, keep_aozora_notation=True)

"""`viewer_cli.py import` (2026-12-09): body text -> work folder for the viewer, replacing the 4 manual steps of
docs/viewer/data_conventions.md §4. CLI entry only; the diagnose output is stored as nishiki wrote it (no judging here).

A stand-in `nishiki` (a Python script behind a .cmd / shell wrapper) is run through the real subprocess path, so the
arguments and the failure handling are tested without the Rust binary. With NISHIKI_BIN set to a real binary, one extra
test imports a small synthetic text with it. Synthetic text only.
"""
import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import build_items  # noqa: E402
import build_viewer as bv  # noqa: E402
import viewer_cli  # noqa: E402

TEXT = "「一つ目」と言った。\r\n地の文。\r\n\r\n「二つ目\r\n地の文の続き。\r\n"

FAKE = textwrap.dedent('''
    import json, os, sys
    args = sys.argv[1:]
    log = os.environ.get("FAKE_NISHIKI_LOG")
    if log:
        open(log, "w", encoding="utf-8").write(json.dumps(args))
    mode = os.environ.get("FAKE_NISHIKI_MODE", "ok")
    if mode == "fail":
        sys.stderr.write("fake failure")
        sys.exit(3)
    if mode == "notjson":
        sys.stdout.write("not json")
        sys.exit(0)
    t = open(args[1], encoding="utf-8", newline="").read()
    if "\\r\\n\\r\\n" in t:
        cut = t.index("\\r\\n\\r\\n") + 4
        scenes = [{"index": 0, "span": {"start": 0, "end": cut}}, {"index": 1, "span": {"start": cut, "end": len(t)}}]
    elif "\\n\\n" in t:
        cut = t.index("\\n\\n") + 2
        scenes = [{"index": 0, "span": {"start": 0, "end": cut}}, {"index": 1, "span": {"start": cut, "end": len(t)}}]
    else:
        scenes = [{"index": 0, "span": {"start": 0, "end": len(t)}}]
    spans = []
    if "「二つ目" in t:
        o = t.index("「二つ目")
        sc = 1 if len(scenes) > 1 and o >= scenes[1]["span"]["start"] else 0
        spans = [{"rule": "quote_bracket", "scene": sc, "score": 1.0, "start": o, "end": o + 1,
                  "basis": {"kind": "unclosed_at_eof"}}]
    schema = "nishiki.diagnose/2" if mode == "v2" else "nishiki.diagnose/3"
    sys.stdout.buffer.write(json.dumps({"schema": schema, "input": {"chars": len(t)}, "scenes": scenes,
        "lenses": [{"id": "sasae", "spans": spans}], "ledger_candidates": [], "span_candidates": [],
        "warnings": []}, ensure_ascii=False).encode("utf-8"))
''')


@pytest.fixture
def fake_nishiki(tmp_path, monkeypatch):
    d = tmp_path / "bin"
    d.mkdir()
    (d / "fake_nishiki.py").write_text(FAKE, encoding="utf-8")
    if os.name == "nt":
        exe = d / "nishiki.cmd"
        exe.write_text(f'@"{sys.executable}" "{d / "fake_nishiki.py"}" %*\r\n', encoding="utf-8")
    else:
        exe = d / "nishiki"
        exe.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{d / "fake_nishiki.py"}" "$@"\n', encoding="utf-8")
        exe.chmod(0o755)
    monkeypatch.setenv("FAKE_NISHIKI_LOG", str(tmp_path / "args.json"))
    monkeypatch.delenv("NISHIKI_BIN", raising=False)
    orig = build_items.DATA
    yield str(exe)
    build_items.DATA = orig


@pytest.fixture
def src(tmp_path):
    p = tmp_path / "src" / "sakuhin.txt"
    p.parent.mkdir()
    p.write_bytes(TEXT.encode("utf-8"))
    return p


def _leftovers(root: Path):
    return [p.name for p in root.iterdir() if p.name.startswith(".import-")] if root.exists() else []


def test_import_writes_the_four_files_and_the_page_builds(tmp_path, src, fake_nishiki):
    root = tmp_path / "root"
    data_before = build_items.DATA
    res = viewer_cli.import_work(src, "w", root, fake_nishiki)
    d = root / "w"
    assert sorted(p.name for p in d.iterdir()) == ["annotations.json", "characters.json", "diagnose.json", "text.txt"]
    assert (d / "text.txt").read_bytes() == TEXT.encode("utf-8")  # CRLF kept: diagnose spans count it
    assert json.loads((d / "annotations.json").read_text(encoding="utf-8")) == []
    assert json.loads((d / "characters.json").read_text(encoding="utf-8")) == []
    assert json.loads((d / "diagnose.json").read_text(encoding="utf-8"))["schema"] == "nishiki.diagnose/3"
    assert res["scenes"] == 2 and res["stats"]["confirmed"] == 1 and res["ledger_kept"] is False
    assert _leftovers(root) == []
    assert build_items.DATA == data_before
    page = bv.build("w", root)
    assert "場面2" in page and page.count('<article class="flag"') >= 1


def test_nishiki_is_called_with_an_empty_character_list(tmp_path, src, fake_nishiki):
    """--characters is what makes nishiki emit diagnose/3 with span_candidates (data_conventions §4 step 2)."""
    viewer_cli.import_work(src, "w", tmp_path / "root", fake_nishiki)
    args = json.loads((tmp_path / "args.json").read_text(encoding="utf-8"))
    assert args[0] == "diagnose" and Path(args[1]).name == "text.txt"
    assert args[args.index("--format") + 1] == "json"
    assert args[args.index("--scene-split") + 1] == "auto"
    assert Path(args[args.index("--characters") + 1]).name == "characters.json"
    assert "--annotations" not in args


def test_existing_data_needs_force_and_the_ledger_is_always_kept(tmp_path, src, fake_nishiki):
    root = tmp_path / "root"
    viewer_cli.import_work(src, "w", root, fake_nishiki)
    ledger = root / "w" / "characters.yaml"
    ledger.write_text("characters:\n  - id: a\n    name: 甲\n    status: confirmed\nentries: []\n", encoding="utf-8")
    before = {p.name: p.read_bytes() for p in (root / "w").iterdir()}
    with pytest.raises(viewer_cli.ImportFailed, match="--force"):
        viewer_cli.import_work(src, "w", root, fake_nishiki)
    assert {p.name: p.read_bytes() for p in (root / "w").iterdir()} == before
    src.write_bytes(TEXT.replace("地の文。", "地の文を変えた。").encode("utf-8"))
    res = viewer_cli.import_work(src, "w", root, fake_nishiki, force=True)
    assert res["ledger_kept"] is True
    assert ledger.read_bytes() == before["characters.yaml"]
    assert "変えた" in (root / "w" / "text.txt").read_text(encoding="utf-8")


@pytest.mark.parametrize("mode,msg", [
    ("fail", "終了コード 3"),
    ("notjson", "JSON ではありません"),
    ("v2", "nishiki.diagnose/3 ではありません"),
])
def test_a_failed_diagnose_leaves_nothing_behind(tmp_path, src, fake_nishiki, monkeypatch, mode, msg):
    monkeypatch.setenv("FAKE_NISHIKI_MODE", mode)
    root = tmp_path / "root"
    with pytest.raises(viewer_cli.ImportFailed, match=msg):
        viewer_cli.import_work(src, "w", root, fake_nishiki)
    assert not (root / "w").exists()
    assert _leftovers(root) == []


def test_a_page_that_cannot_be_built_is_not_put_in_place(tmp_path, src, fake_nishiki, monkeypatch):
    root = tmp_path / "root"
    (root / "w").mkdir(parents=True)
    monkeypatch.setattr(bv, "build", lambda *a, **k: (_ for _ in ()).throw(ValueError("broken")))
    with pytest.raises(viewer_cli.ImportFailed, match="閲覧ページを作れません"):
        viewer_cli.import_work(src, "w", root, fake_nishiki)
    assert list((root / "w").iterdir()) == []
    assert _leftovers(root) == []


def test_encoding_and_bom(tmp_path, src, fake_nishiki):
    sjis = tmp_path / "src" / "sjis.txt"
    sjis.write_bytes(TEXT.encode("cp932"))
    with pytest.raises(viewer_cli.ImportFailed, match="--encoding cp932"):
        viewer_cli.import_work(sjis, "a", tmp_path / "root", fake_nishiki)
    viewer_cli.import_work(sjis, "a", tmp_path / "root", fake_nishiki, encoding="cp932")
    assert (tmp_path / "root" / "a" / "text.txt").read_bytes() == TEXT.encode("utf-8")
    bom = tmp_path / "src" / "bom.txt"
    bom.write_bytes(b"\xef\xbb\xbf" + TEXT.encode("utf-8"))
    viewer_cli.import_work(bom, "b", tmp_path / "root", fake_nishiki)
    assert (tmp_path / "root" / "b" / "text.txt").read_bytes() == TEXT.encode("utf-8")
    empty = tmp_path / "src" / "empty.txt"
    empty.write_bytes(b"\r\n \r\n")
    with pytest.raises(viewer_cli.ImportFailed, match="本文が空"):
        viewer_cli.import_work(empty, "c", tmp_path / "root", fake_nishiki)


@pytest.mark.parametrize("work", ["", "../x", "a/b", "a\\b", ".hidden", "a b", "a.b"])
def test_work_ids_that_are_not_plain_folder_names_are_refused(tmp_path, src, fake_nishiki, work):
    with pytest.raises(viewer_cli.ImportFailed, match="作品ID"):
        viewer_cli.import_work(src, work, tmp_path / "root", fake_nishiki)
    assert not (tmp_path / "root").exists()


@pytest.mark.parametrize("work", ["001083_042290", "hatsukoi", "初恋", "a-b"])
def test_plain_work_ids_are_accepted(tmp_path, src, fake_nishiki, work):
    viewer_cli.import_work(src, work, tmp_path / "root", fake_nishiki)
    assert (tmp_path / "root" / work / "diagnose.json").exists()


def test_finding_nishiki(tmp_path, fake_nishiki, monkeypatch):
    monkeypatch.setattr(viewer_cli.shutil, "which", lambda name: None)
    with pytest.raises(viewer_cli.ImportFailed, match="NISHIKI_BIN"):
        viewer_cli.find_nishiki(None)
    with pytest.raises(viewer_cli.ImportFailed, match="見つかりません"):
        viewer_cli.find_nishiki(str(tmp_path / "missing.exe"))
    monkeypatch.setenv("NISHIKI_BIN", fake_nishiki)
    assert viewer_cli.find_nishiki(None) == str(Path(fake_nishiki))
    assert viewer_cli.find_nishiki(fake_nishiki) == str(Path(fake_nishiki))  # --nishiki wins over the variable


def test_cli_reports_in_japanese_without_a_traceback(tmp_path, src, fake_nishiki, capsys):
    root = tmp_path / "root"
    assert viewer_cli.main(["import", str(src), "--data-root", str(root), "--nishiki", fake_nishiki]) == 0
    out = capsys.readouterr().out
    assert "取り込みました" in out and "serve sakuhin --data-root" in out  # work id defaults to the file name
    assert viewer_cli.main(["import", str(src), "--data-root", str(root), "--nishiki", fake_nishiki]) == 2
    err = capsys.readouterr().err
    assert err.startswith("取り込めません:") and "Traceback" not in err


def test_cli_serve_option_starts_serve_on_the_imported_work(tmp_path, src, fake_nishiki, monkeypatch):
    seen = {}
    monkeypatch.setattr(viewer_cli, "cmd_serve", lambda a: seen.update(vars(a)) or 0)
    root = tmp_path / "root"
    rc = viewer_cli.main(["import", str(src), "--data-root", str(root), "--nishiki", fake_nishiki, "--work", "w",
                          "--serve", "--no-browser", "--port", "0"])
    assert rc == 0
    assert seen["work"] == "w" and seen["data_root"] == str(root) and seen["ledger"] is None
    assert seen["no_browser"] is True and seen["port"] == 0
    # serve itself (real make_server) then starts with an empty ledger on the imported work
    srv = viewer_cli.make_server("w", None, root)
    try:
        assert srv.created_ledger and "影響試算" in srv.render()
    finally:
        srv.server_close()


def test_the_subcommand_is_reachable_as_a_script(tmp_path, src, fake_nishiki):
    cli = Path(viewer_cli.__file__)
    r = subprocess.run([sys.executable, "-X", "utf8", str(cli), "import", str(src), "--data-root", str(tmp_path / "r"),
                        "--nishiki", fake_nishiki], capture_output=True, timeout=120)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    assert (tmp_path / "r" / "sakuhin" / "diagnose.json").exists()


def test_import_aozora_without_header_block_keeps_body_across_dash_lines(tmp_path, fake_nishiki):
    """Aozora text detected via 底本： + 青空文庫 without 【テキスト中に現れる記号について】
    keeps body text across dash rules and does not fail as empty when a dash rule ends the body."""
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    root = tmp_path / "root"

    letter = src_dir / "letter.txt"
    letter.write_text(
        "冒頭の本文《ほんぶん》である。\n\n"
        "-------------------------\n"
        "手紙《てがみ》の本文である。\n"
        "-------------------------\n\n"
        "結びの本文である。\n\n"
        "底本：「架空全集 第一巻」架空出版\n"
        "青空文庫作成ファイル：\n",
        encoding="utf-8",
    )
    res1 = viewer_cli.import_work(letter, "letter", root, fake_nishiki)
    assert res1["aozora_cleaned"] is True
    body1 = (root / "letter" / "text.txt").read_text(encoding="utf-8")
    assert "冒頭の本文である。" in body1
    assert "手紙の本文である。" in body1
    assert "結びの本文である。" in body1
    assert "《" not in body1 and "底本" not in body1 and "青空文庫作成" not in body1

    trailing = src_dir / "trailing.txt"
    trailing.write_text(
        "第一章の本文《ほんぶん》である。\n"
        "-------------------------\n"
        "第二章の本文である。\n"
        "-------------------------\n\n"
        "底本：「架空全集 第一巻」架空出版\n"
        "青空文庫作成ファイル：\n",
        encoding="utf-8",
    )
    res2 = viewer_cli.import_work(trailing, "trailing", root, fake_nishiki)
    assert res2["aozora_cleaned"] is True
    body2 = (root / "trailing" / "text.txt").read_text(encoding="utf-8")
    assert "第一章の本文である。" in body2
    assert "第二章の本文である。" in body2
    assert "《" not in body2 and "底本" not in body2 and "青空文庫作成" not in body2


def test_import_aozora_with_header_block_strips_header_and_keeps_body_dash_lines(tmp_path, fake_nishiki):
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    root = tmp_path / "root"

    p = src_dir / "with_header.txt"
    p.write_text(
        "テスト作品\n"
        "架空 作者\n\n"
        "-------------------------------------------------------\n"
        "【テキスト中に現れる記号について】\n\n"
        "《》：ルビ\n"
        "-------------------------------------------------------\n\n"
        "冒頭の本文《ほんぶん》である。\n\n"
        "-------------------------\n"
        "手紙の本文である。\n"
        "-------------------------\n\n"
        "末尾の本文である。\n\n"
        "底本：「架空全集 第一巻」架空出版\n"
        "青空文庫作成ファイル：\n",
        encoding="utf-8",
    )
    res = viewer_cli.import_work(p, "with_header", root, fake_nishiki)
    assert res["aozora_cleaned"] is True
    body = (root / "with_header" / "text.txt").read_text(encoding="utf-8")
    assert "テスト作品" not in body and "架空 作者" not in body
    assert "記号について" not in body
    assert "冒頭の本文である。" in body
    assert "手紙の本文である。" in body
    assert "末尾の本文である。" in body
    assert "《" not in body and "底本" not in body and "青空文庫作成" not in body


@pytest.mark.skipif(not os.environ.get("NISHIKI_BIN") or not Path(os.environ["NISHIKI_BIN"]).is_file(),
                    reason="NISHIKI_BIN (real nishiki binary) not set")
def test_real_nishiki(tmp_path, src):
    orig = build_items.DATA
    try:
        res = viewer_cli.import_work(src, "w", tmp_path / "root", os.environ["NISHIKI_BIN"])
    finally:
        build_items.DATA = orig
    assert res["schema"] == "nishiki.diagnose/3" and res["scenes"] >= 1

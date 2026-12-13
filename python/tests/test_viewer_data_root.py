"""Regression tests for data_root isolation, non-directory skipping, and build_items.DATA preservation."""
import http.client
import json
import shutil
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
VIEWER = ROOT / "scripts" / "viewer"
if str(VIEWER) not in sys.path:
    sys.path.insert(0, str(VIEWER))

import build_items  # noqa: E402
import build_viewer as bv  # noqa: E402
import viewer_cli  # noqa: E402

WORK = "000148_000751"
PUBLIC_WORK_DIR = VIEWER / "data" / WORK


def _make_synthetic_work(root: Path, work: str) -> Path:
    d = root / work
    d.mkdir(parents=True, exist_ok=True)
    text = "「未閉じの台詞\n地の文。\n"
    (d / "text.txt").write_bytes(text.encode("utf-8"))
    (d / "annotations.json").write_text("[]\n", encoding="utf-8")
    (d / "characters.json").write_text("[]\n", encoding="utf-8")
    diag = {
        "schema": "nishiki.diagnose/3",
        "input": {"chars": len(text)},
        "scenes": [{"index": 0, "span": {"start": 0, "end": len(text)}}],
        "lenses": [
            {
                "id": "sasae",
                "spans": [
                    {
                        "rule": "quote_bracket",
                        "scene": 0,
                        "score": 1.0,
                        "start": 0,
                        "end": 1,
                        "basis": {"kind": "unclosed_at_eof"},
                    }
                ],
            }
        ],
        "ledger_candidates": [],
        "span_candidates": [],
        "warnings": [],
    }
    (d / "diagnose.json").write_text(json.dumps(diag, ensure_ascii=False), encoding="utf-8")
    return d


def _populate_clutter(root: Path) -> None:
    """Place regular files and unrelated directories directly under data_root."""
    (root / "manuscript.txt").write_text("原稿メモ\n", encoding="utf-8")
    (root / "exported.html").write_text("<!DOCTYPE html><title>out</title>\n", encoding="utf-8")
    (root / ".DS_Store").write_bytes(b"\x00\x00")
    unrelated = root / "notes"
    unrelated.mkdir(exist_ok=True)
    (unrelated / "memo.txt").write_text("メモ\n", encoding="utf-8")
    (root / "empty_folder").mkdir(exist_ok=True)
    other_broken = root / "other_broken"
    other_broken.mkdir(exist_ok=True)
    (other_broken / "diagnose.json").write_text("{not valid json", encoding="utf-8")


def test_build_viewer_and_cli_build_ignore_mixed_files_and_unrelated_dirs(tmp_path):
    custom_root = tmp_path / "data_root"
    shutil.copytree(PUBLIC_WORK_DIR, custom_root / WORK)
    _populate_clutter(custom_root)

    expected = bv.build(WORK)
    actual = bv.build(WORK, data_root=custom_root)
    assert actual == expected

    # Writing HTML directly into data_root via viewer_cli.py build must also succeed (including repeated builds).
    out_html = custom_root / "viewer_out.html"
    assert viewer_cli.main(["build", WORK, str(out_html), "--data-root", str(custom_root)]) == 0
    assert out_html.read_text(encoding="utf-8") == expected
    assert viewer_cli.main(["build", WORK, str(out_html), "--data-root", str(custom_root)]) == 0
    assert out_html.read_text(encoding="utf-8") == expected


def test_viewer_serve_with_mixed_files_in_data_root_returns_200(tmp_path):
    custom_root = tmp_path / "serve_root"
    _make_synthetic_work(custom_root, "synth_work")
    _populate_clutter(custom_root)

    srv = viewer_cli.make_server("synth_work", None, data_root=custom_root, port=0)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        port = srv.server_address[1]
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        try:
            conn.request("GET", "/", headers={"Host": f"127.0.0.1:{port}"})
            resp = conn.getresponse()
            body = resp.read().decode("utf-8")
        finally:
            conn.close()
        assert resp.status == 200, body
        assert 'id="scene-1"' in body
        assert "確定1" in body
    finally:
        srv.shutdown()
        srv.server_close()


def test_build_items_skips_non_directory_entries(tmp_path, monkeypatch):
    items_root = tmp_path / "items_root"
    shutil.copytree(PUBLIC_WORK_DIR, items_root / WORK)
    (items_root / "draft.txt").write_text("本文メモ\n", encoding="utf-8")
    (items_root / "preview.html").write_text("<html></html>\n", encoding="utf-8")

    expected = build_items.build(work_filter={WORK})

    # Passing data_root directly skips regular files and does not touch build_items.DATA.
    orig_data = build_items.DATA
    via_arg = build_items.build(data_root=items_root)
    assert build_items.DATA == orig_data
    assert via_arg == expected

    # Module-level DATA override (without data_root arg) also skips regular files.
    monkeypatch.setattr(build_items, "DATA", items_root)
    via_global = build_items.build()
    assert via_global == expected


def test_build_viewer_preserves_build_items_data_across_calls_and_errors(tmp_path, monkeypatch):
    orig_data = build_items.DATA
    expected_default = bv.build(WORK)
    assert build_items.DATA == orig_data

    # Build a synthetic work from a custom data_root that does not contain WORK.
    custom_root = tmp_path / "only_synth"
    _make_synthetic_work(custom_root, "synth_work")
    synth_html = bv.build("synth_work", data_root=custom_root)
    assert "確定1" in synth_html
    assert build_items.DATA == orig_data

    # Subsequent default call (data_root=None) must still read default DATA and produce identical output.
    after_default = bv.build(WORK)
    assert build_items.DATA == orig_data
    assert after_default == expected_default

    # Missing work error must not leave build_items.DATA pointing at custom_root.
    with pytest.raises(FileNotFoundError):
        bv.build("nonexistent_work", data_root=custom_root)
    assert build_items.DATA == orig_data

    # Failure inside build_items.build must also preserve build_items.DATA.
    def _boom(*args, **kwargs):
        raise RuntimeError("injected failure")

    monkeypatch.setattr(build_items, "build", _boom)
    with pytest.raises(RuntimeError, match="injected failure"):
        bv.build("synth_work", data_root=custom_root)
    assert build_items.DATA == orig_data

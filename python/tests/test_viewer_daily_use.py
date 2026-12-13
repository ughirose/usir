"""Daily-use walkthrough fixes (2026-12-09). Display and CLI entry only; no diagnose logic. Synthetic text only.

1. The card wording must not point at 【】: the viewer shows the flagged range with a highlight (<mark>), not brackets.
2. `viewer_cli.py serve` on a work with no ledger file starts with an empty ledger instead of stopping;
   an unreadable ledger is reported in Japanese without a traceback.
"""
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import build_items  # noqa: E402
import build_viewer as bv  # noqa: E402
import viewer_cli  # noqa: E402

KINDS = ["unclosed_at_eof", "stray_closer", "unclosed_recovered"]


def _work(root: Path, name="w"):
    """One scene per kind: stray closer / recovered by a new 「 at line start / never closed (none pairs across scenes)."""
    parts = ["余り」後\n地の文。\n", "「一つ目\n「二つ目」\n", "地の文。\n前「閉じ忘れ\n"]
    pos, scenes = 0, []
    for p in parts:
        scenes.append({"index": len(scenes), "span": {"start": pos, "end": pos + len(p)}})
        pos += len(p)
    t = "".join(parts)
    at = {"stray_closer": (0, t.index("」")), "unclosed_recovered": (1, t.index("「一つ目")),
          "unclosed_at_eof": (2, t.index("「閉じ忘れ"))}
    spans = [{"rule": "quote_bracket", "scene": at[k][0], "score": 1.0, "start": at[k][1], "end": at[k][1] + 1,
              "basis": {"kind": k}} for k in KINDS]
    d = root / name
    d.mkdir()
    (d / "text.txt").write_bytes(t.encode("utf-8"))
    diag = {"schema": "test", "scenes": scenes, "lenses": [{"id": "sasae", "spans": spans}], "span_candidates": []}
    (d / "diagnose.json").write_text(json.dumps(diag), encoding="utf-8")
    (d / "annotations.json").write_text("[]", encoding="utf-8")
    (d / "characters.json").write_text("[]", encoding="utf-8")
    return d


@pytest.fixture
def data_root(tmp_path):
    orig = build_items.DATA
    _work(tmp_path)
    yield tmp_path
    build_items.DATA = orig


def _cards(page):
    s3 = page.split('<section id="s3">', 1)[1].split('id="flagsmuted"', 1)[0]
    return re.findall(r'<article class="flag".*?</article>', s3, re.S)


def test_confirmed_cards_do_not_refer_to_brackets_that_are_not_shown(data_root):
    page = bv.build("w", data_root)
    cards = _cards(page)
    assert len(cards) == 3
    for c in cards:
        assert "<mark>" in c
        visible = re.sub(r"<[^>]+>", "", c)
        assert "【" not in visible and "】" not in visible
        assert "印を付けた" in re.search(r'<div class="ctxl">(.*?)</div>', c, re.S).group(1)
    claims = [re.search(r'<p class="claim">(.*?)</p>', c, re.S).group(1) for c in cards]
    assert sum(cl.startswith("印を付けた") for cl in claims) == 2  # unclosed_at_eof / stray_closer


def test_wording_change_is_display_only(data_root):
    """items (measurement keys) keep the 【】 wording; only the page changes."""
    bv.build("w", data_root)
    items, _pt, _cp = build_items.build(scene_base=1, data_root=data_root)
    mine = [it for it in items if it["work"] == "w"]
    assert len(mine) == 3
    assert sum("【】" in it["claim"] for it in mine) == 2  # unclosed_at_eof / stray_closer (unclosed_recovered has none)
    assert all("【" in c["text"] and "【】が" in c["label"] for it in mine for c in it["context"])


@pytest.mark.parametrize("claim,shown", [
    ("【】の開き括弧に対応する", "印を付けた開き括弧に対応する"),
    ("【】の箇所は『甲』の", "印を付けた箇所は『甲』の"),
    ("開き括弧の位置から先（【】が開き括弧）", "開き括弧の位置から先（印を付けた部分が開き括弧）"),
    ("場面3の該当箇所（【】が指摘範囲）", "場面3の該当箇所（印を付けた部分が指摘範囲）"),
    ("括弧の無い文", "括弧の無い文"),
])
def test_marker_wording(claim, shown):
    assert bv.marker_wording(claim) == shown


def test_serve_without_ledger_starts_with_empty_ledger(data_root):
    ledger = data_root / "w" / "characters.yaml"
    assert not ledger.exists()
    srv = viewer_cli.make_server("w", None, data_root, port=0)
    try:
        assert ledger.exists()
        assert "編集" in srv.render()
        status, body = viewer_cli.apply_and_save(
            srv, [{"op": "upsert", "kind": "character", "isNew": True,
                   "fields": {"id": "hero", "name": "私", "status": "confirmed"}}])
        assert status == 200 and body["ok"], body
    finally:
        srv.server_close()
    import yaml
    assert yaml.safe_load(ledger.read_text(encoding="utf-8"))["characters"][0]["id"] == "hero"


def test_serve_never_overwrites_an_existing_ledger(data_root):
    ledger = data_root / "w" / "characters.yaml"
    ledger.write_text("# mine\ncharacters: []\nentries: []\n", encoding="utf-8")
    before = ledger.read_bytes()
    srv = viewer_cli.make_server("w", None, data_root, port=0)
    srv.server_close()
    assert ledger.read_bytes() == before


@pytest.mark.parametrize("content", ["", "# only a comment\n", "- a\n- b\n"])
def test_unreadable_ledger_is_reported_in_japanese(data_root, capsys, content):
    ledger = data_root / "bad.yaml"
    ledger.write_text(content, encoding="utf-8")
    rc = viewer_cli.main(["serve", "w", "--data-root", str(data_root), "--ledger", str(ledger), "--no-browser", "--port", "0"])
    err = capsys.readouterr().err
    assert rc == 2
    assert "台帳" in err and "Traceback" not in err
    assert ledger.read_text(encoding="utf-8") == content

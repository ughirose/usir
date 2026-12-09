"""Title option for `viewer_cli.py import` and the dark-scheme highlight contrast (2026-12-09).

Title: `import --title` stores the title in <data-root>/<work>/title.txt; the page heading and <title> use it ahead of
the built-in table (build_viewer.TITLES) and the work id. Display only.
Contrast: in the dark scheme the highlight (<mark>, and the dry-run hit) must stand out from the excerpt background
(non-text contrast >= 3:1, WCAG 2.x 1.4.11) and keep its text readable (>= 4.5:1, 1.4.3). The light scheme is unchanged.
Synthetic text and the bundled public text 000148_000751 only.
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import build_viewer as bv  # noqa: E402
import viewer_cli  # noqa: E402
from test_viewer_import import TEXT, fake_nishiki, src  # noqa: E402,F401  (stand-in nishiki and body text)

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / "scripts" / "viewer" / "viewer_cli.py"


def _h1(page):
    return re.search(r"<h1>(.*?)</h1>", page).group(1), re.search(r"<title>(.*?)</title>", page).group(1)


# ---------------------------------------------------------------- title

def test_import_title_is_stored_and_shown(tmp_path, src, fake_nishiki):
    root = tmp_path / "root"
    res = viewer_cli.import_work(src, "w", root, fake_nishiki, title="  有島武郎『初恋』  ")
    assert (root / "w" / "title.txt").read_bytes() == "有島武郎『初恋』\n".encode("utf-8")
    assert res["title"] == "有島武郎『初恋』"
    h1, title = _h1(bv.build("w", root))
    assert h1 == "有島武郎『初恋』"
    assert title == "読み返しビューア — 有島武郎『初恋』"


def test_import_without_title_shows_the_work_id_and_writes_no_title_file(tmp_path, src, fake_nishiki):
    root = tmp_path / "root"
    res = viewer_cli.import_work(src, "w", root, fake_nishiki)
    assert not (root / "w" / "title.txt").exists()
    assert res["title"] == "w"
    assert _h1(bv.build("w", root))[0] == "w"


def test_force_reimport_keeps_the_title_unless_a_new_one_is_given(tmp_path, src, fake_nishiki):
    root = tmp_path / "root"
    viewer_cli.import_work(src, "w", root, fake_nishiki, title="題名一")
    res = viewer_cli.import_work(src, "w", root, fake_nishiki, force=True)
    assert res["title"] == "題名一" and _h1(bv.build("w", root))[0] == "題名一"
    viewer_cli.import_work(src, "w", root, fake_nishiki, force=True, title="題名二")
    assert (root / "w" / "title.txt").read_text(encoding="utf-8") == "題名二\n"


def test_title_alone_does_not_bypass_the_force_check(tmp_path, src, fake_nishiki):
    root = tmp_path / "root"
    viewer_cli.import_work(src, "w", root, fake_nishiki, title="題名一")
    with pytest.raises(viewer_cli.ImportFailed, match="--force"):
        viewer_cli.import_work(src, "w", root, fake_nishiki, title="題名二")
    assert (root / "w" / "title.txt").read_text(encoding="utf-8") == "題名一\n"


@pytest.mark.parametrize("bad", ["", "   ", "一行目\n二行目", "タブ\tあり", "x" * 101])
def test_unusable_titles_are_refused_before_anything_is_written(tmp_path, src, fake_nishiki, bad):
    root = tmp_path / "root"
    with pytest.raises(viewer_cli.ImportFailed, match="題名"):
        viewer_cli.import_work(src, "w", root, fake_nishiki, title=bad)
    assert not (root / "w").exists()
    assert not (tmp_path / "args.json").exists()  # nishiki was not run


def test_title_is_escaped_in_the_page(tmp_path, src, fake_nishiki):
    root = tmp_path / "root"
    viewer_cli.import_work(src, "w", root, fake_nishiki, title="<b>A&B</b>")
    page = bv.build("w", root)
    assert _h1(page)[0] == "&lt;b&gt;A&amp;B&lt;/b&gt;"
    assert "<b>A&B</b>" not in page


def test_title_file_takes_precedence_over_the_builtin_table(tmp_path):
    root = tmp_path / "root"
    shutil.copytree(ROOT / "scripts" / "viewer" / "data" / "000148_000751", root / "000148_000751")
    assert _h1(bv.build("000148_000751", root))[0] == "夏目漱石『二百十日』"
    (root / "000148_000751" / "title.txt").write_text("二百十日（手元版）\n", encoding="utf-8")
    assert _h1(bv.build("000148_000751", root))[0] == "二百十日（手元版）"


def test_empty_title_file_falls_back(tmp_path, src, fake_nishiki):
    root = tmp_path / "root"
    viewer_cli.import_work(src, "w", root, fake_nishiki)
    (root / "w" / "title.txt").write_text("\n", encoding="utf-8")
    assert _h1(bv.build("w", root))[0] == "w"


def test_cli_title_option(tmp_path, src, fake_nishiki):
    root = tmp_path / "root"
    r = subprocess.run([sys.executable, str(CLI), "import", str(src), "--work", "w", "--data-root", str(root),
                        "--nishiki", fake_nishiki, "--title", "有島武郎『初恋』"],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    assert "題名: 有島武郎『初恋』" in r.stdout
    assert (root / "w" / "title.txt").read_text(encoding="utf-8") == "有島武郎『初恋』\n"
    r = subprocess.run([sys.executable, str(CLI), "import", str(src), "--work", "w2", "--data-root", str(root),
                        "--nishiki", fake_nishiki, "--title", ""],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 2 and "取り込めません" in r.stderr and "題名" in r.stderr
    assert not (root / "w2").exists()


def test_serve_page_shows_the_stored_title(tmp_path, src, fake_nishiki):
    root = tmp_path / "root"
    viewer_cli.import_work(src, "w", root, fake_nishiki, title="有島武郎『初恋』")
    srv = viewer_cli.make_server("w", None, root)  # creates the empty ledger, as serve does
    try:
        assert _h1(srv.render())[0] == "有島武郎『初恋』"
    finally:
        srv.server_close()


# ---------------------------------------------------------------- contrast

def _lum(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def _ratio(a, b):
    la, lb = _lum(a), _lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def _vars(block):
    return dict(re.findall(r"--([\w-]+):(#[0-9a-fA-F]{6})", block))


@pytest.fixture(scope="module")
def schemes():
    page = bv.build("000148_000751")
    light_block = re.search(r":root\{color-scheme:light;(.*?)\}", page, re.S).group(1)
    dark_block = re.search(r"prefers-color-scheme:dark\)\{:root\{color-scheme:dark;(.*?)\}\}", page, re.S).group(1)
    return page, _vars(light_block), _vars(dark_block)


def test_dark_highlight_stands_out_from_every_background_it_sits_on(schemes):
    _, _, dark = schemes
    for bg in ("quote", "card", "bg", "box"):
        assert _ratio(dark["mark"], dark[bg]) >= 3.0, (bg, round(_ratio(dark["mark"], dark[bg]), 2))


def test_highlight_text_is_readable_in_both_schemes(schemes):
    _, light, dark = schemes
    assert _ratio(dark["mark-fg"], dark["mark"]) >= 4.5
    assert _ratio(light["mark-fg"], light["mark"]) >= 4.5


def test_light_scheme_highlight_is_unchanged(schemes):
    _, light, _ = schemes
    assert light["mark"] == "#ffe58f" and light["mark-fg"] == light["fg"]


def test_highlights_use_the_highlight_text_colour(schemes):
    page, _, _ = schemes
    assert "mark{background:var(--mark);color:var(--mark-fg)}" in page
    editable = bv.build("000148_000751", ledger_path=ROOT / "docs" / "viewer" / "sample_nihyakutoka_ledger.yaml", editable=True)
    assert ".dr-hit{background:var(--mark);color:var(--mark-fg);" in editable

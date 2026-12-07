"""D3: pov_contamination is dormant by default (scripts/viewer/build_viewer.py). Display only, public data only."""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
VIEWER = ROOT / "scripts" / "viewer"
sys.path.insert(0, str(VIEWER))
import build_items  # noqa: E402
import build_viewer as bv  # noqa: E402
import viewer_cli  # noqa: E402

DATA = VIEWER / "data"
DATA_E = VIEWER / "data_E"
WORKS = [(p.name, DATA) for p in sorted(DATA.iterdir()) if p.is_dir()] + [("000119_001738", DATA_E)]
NOTE = "視点の混ざり候補"


@pytest.fixture(autouse=True)
def _restore_data_root():
    orig = build_items.DATA
    yield
    build_items.DATA = orig


def _build(work, root, **kw):
    page = bv.build(work, root, **kw)
    return page, bv.STATS[work]


def _refs(stats, rule):
    return [r for b in stats["arbitration"]["bundles"] if b["rule"] == rule for r in b["refs"]]


def test_ten_works_hide_27_flags_and_keep_every_ref():
    total = {"hidden": 0, "raw": [0, 0], "cards": [0, 0], "pov_cards": 0}
    for work, root in WORKS:
        page, st = _build(work, root)
        page_in, opt = _build(work, root, show_pov_candidates=True)
        assert st["candidates"]["pov_contamination"] == 0
        assert _refs(st, "pov_contamination") == []
        assert sorted(st["pov_suppressed_refs"]) == sorted(_refs(opt, "pov_contamination"))
        assert st["pov_suppressed"] == len(st["pov_suppressed_refs"])
        assert opt["pov_suppressed"] == 0 and opt["pov_suppressed_refs"] == []
        # other rules, confirmed, rejoined and observation are untouched
        for key in ("confirmed", "rejoin_hidden", "observation"):
            assert st[key] == opt[key]
        assert {k: v for k, v in st["candidates"].items() if k != "pov_contamination"} == \
            {k: v for k, v in opt["candidates"].items() if k != "pov_contamination"}
        # page: no card for a hidden ref; the note appears only when something was hidden
        shown = {r for m in re.findall(r'data-refs="([^"]*)"', page) for r in m.split()}
        assert not shown & set(st["pov_suppressed_refs"])
        assert "視点の混ざり（候補）" not in page
        assert (NOTE in page) == bool(st["pov_suppressed"])
        assert NOTE not in page_in
        total["hidden"] += st["pov_suppressed"]
        total["pov_cards"] += opt["candidates"]["pov_contamination"]
        for i, s in enumerate((st, opt)):
            total["raw"][i] += s["arbitration"]["raw"]["candidate"]
            total["cards"][i] += s["candidate_cards"]
    assert total == {"hidden": 27, "raw": [18, 45], "cards": [15, 38], "pov_cards": 23}


def test_inserted_k2_violation_returns_with_opt_in():
    root = VIEWER / "h2" / "viewer_k2"
    _, st = _build("000129_000689_h2b", root)
    assert st["pov_suppressed"] == 1 and st["candidates"]["pov_contamination"] == 0
    _, opt = _build("000129_000689_h2b", root, show_pov_candidates=True)
    assert opt["candidates"]["pov_contamination"] == 1
    assert _refs(opt, "pov_contamination") == st["pov_suppressed_refs"]


@pytest.mark.parametrize("flag, shown", [([], 0), (["--show-pov-candidates"], 2)])
def test_cli_build_flag(tmp_path, capsys, flag, shown):
    out = tmp_path / "p.html"
    assert viewer_cli.main(["build", "001798_056779", str(out), "--data-root", str(DATA), *flag]) == 0
    assert ("視点の混ざり（候補） 2件" in out.read_text(encoding="utf-8")) == bool(shown)
    assert bv.STATS["001798_056779"]["candidates"]["pov_contamination"] == shown


@pytest.mark.parametrize("opt_in", [False, True])
def test_serve_passes_flag_to_render(tmp_path, opt_in):
    ledger = tmp_path / "ledger.yaml"
    ledger.write_bytes((ROOT / "docs" / "viewer" / "sample_nihyakutoka_ledger.yaml").read_bytes())
    srv = viewer_cli.make_server("001798_056779", ledger, DATA, show_pov_candidates=opt_in)
    try:
        assert ("視点の混ざり（候補） 2件" in srv.render()) == opt_in
    finally:
        srv.server_close()

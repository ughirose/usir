"""Negative ledger: defects shared with the state ledger (U+0085 line split, silently dropped rejections)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
VIEWER_DIR = ROOT / "scripts" / "viewer"
if str(VIEWER_DIR) not in sys.path:
    sys.path.insert(0, str(VIEWER_DIR))

import negative_ledger as nl  # noqa: E402
import viewer_cli  # noqa: E402

WORK = "001801_001786"
CHARS = "characters:\n  - id: c1\n    name: 人物1\n    status: candidate\nentries: []\n"


@pytest.fixture()
def srv(tmp_path: Path):
    path = tmp_path / "characters.yaml"
    path.write_text(CHARS, encoding="utf-8")
    s = viewer_cli.make_server(WORK, path, port=0)
    yield s
    s.server_close()


def _reject(reason: str, name: str = "人物1") -> list[dict]:
    return [{"op": "upsert", "kind": "character", "id": "c1", "rejectionReason": reason,
             "fields": {"name": name, "status": "rejected"}}]


def _append(path: Path, term: str, reason: str) -> dict:
    return nl.append_entry(path, kind="rejection", target_type="person", reason=reason, match={"term": term}, work=WORK)


def test_nel_in_reason_keeps_the_ledger_readable(tmp_path: Path):
    p = tmp_path / "n.jsonl"
    _append(p, "甲", "前\u0085後")
    first = p.read_bytes()
    _append(p, "乙", "次の記録")
    ver = nl.verify_ledger(p)
    assert ver["ok"] and ver["count"] == 2
    assert nl.load_entries(p)[0]["reason"] == "前\u0085後"
    assert p.read_bytes().startswith(first)
    assert nl.load_exclusions(p, work=WORK).excluded_person_terms == {"甲", "乙"}


def test_nel_does_not_hide_tampering(tmp_path: Path):
    p = tmp_path / "n.jsonl"
    _append(p, "甲", "前\u0085後")
    p.write_text(p.read_text(encoding="utf-8").replace("後", "改"), encoding="utf-8", newline="\n")
    ver = nl.verify_ledger(p)
    assert not ver["ok"] and any("entry_sha256" in e for e in ver["errors"])


def test_long_reason_does_not_drop_the_rejection(srv):
    code, out = viewer_cli.apply_and_save(srv, _reject("理" * 401))
    assert code == 200 and len(out.get("negativeEntries", [])) == 1
    e = nl.load_entries(srv.negative_ledger_path)[0]
    assert e["match"]["term"] == "人物1"
    assert e["reason"] == "理" * (nl.REASON_MAX - 1) + "…"


def test_unrecordable_name_is_reported_and_edit_is_kept(srv):
    code, out = viewer_cli.apply_and_save(srv, _reject("人物ではない", name="長" * 81))
    assert code == 200 and "negativeEntries" not in out
    assert any("負の知識台帳への記録に失敗" in c for c in out["cautions"])
    assert "長" * 81 in srv.ledger.read_text(encoding="utf-8")


def test_broken_chain_is_reported_and_edit_is_kept(srv):
    p = srv.negative_ledger_path
    _append(p, "別人", "元の理由")
    p.write_text(p.read_text(encoding="utf-8").replace("元の理由", "改ざん"), encoding="utf-8", newline="\n")
    before = p.read_bytes()
    code, out = viewer_cli.apply_and_save(srv, _reject("人物ではない"))
    assert code == 200 and "negativeEntries" not in out
    assert any("負の知識台帳への記録に失敗" in c for c in out["cautions"])
    assert p.read_bytes() == before
    assert "rejected" in srv.ledger.read_text(encoding="utf-8")

"""却下 op の rejectionReason / reasonCode / aliases が不正な型のとき、保存前に 400 で拒否する。"""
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


def _op(**extra) -> list[dict]:
    fields = {"name": "A", "status": "rejected"}
    fields.update(extra.pop("fields", {}))
    return [{"op": "upsert", "kind": "character", "id": "c1", "fields": fields, **extra}]


@pytest.mark.parametrize("bad", [123, [1, 2], {"a": "b"}, 1.5, True])
def test_bad_rejection_reason_is_400_and_ledger_unchanged(srv, bad):
    before = srv.ledger.read_bytes()
    code, out = viewer_cli.apply_and_save(srv, _op(rejectionReason=bad))
    assert code == 400 and not out["ok"]
    assert any("rejectionReason" in e for e in out["errors"])
    assert srv.ledger.read_bytes() == before
    assert not srv.negative_ledger_path.exists()


@pytest.mark.parametrize("bad", [123, ["x"], {"a": 1}])
def test_bad_reason_code_is_400_and_ledger_unchanged(srv, bad):
    before = srv.ledger.read_bytes()
    code, out = viewer_cli.apply_and_save(srv, _op(rejectionReason="理由", reasonCode=bad))
    assert code == 400 and any("reasonCode" in e for e in out["errors"])
    assert srv.ledger.read_bytes() == before


@pytest.mark.parametrize("bad", ["abc", {"a": 1}, [1], ["a", None], 5])
def test_bad_aliases_is_400_and_ledger_unchanged(srv, bad):
    before = srv.ledger.read_bytes()
    code, out = viewer_cli.apply_and_save(srv, _op(rejectionReason="理由", fields={"aliases": bad}))
    assert code == 400 and any("aliases" in e for e in out["errors"])
    assert srv.ledger.read_bytes() == before


def test_bad_reason_in_fields_is_400(srv):
    before = srv.ledger.read_bytes()
    code, _ = viewer_cli.apply_and_save(srv, _op(fields={"rejectionReason": 7}))
    assert code == 400 and srv.ledger.read_bytes() == before


def test_valid_types_still_record_one_negative_entry(srv):
    code, out = viewer_cli.apply_and_save(
        srv, _op(rejectionReason="人物ではない", reasonCode="other", fields={"aliases": ["B", "C"]}))
    assert code == 200 and len(out.get("negativeEntries", [])) == 1
    entries = nl.load_entries(srv.negative_ledger_path)
    assert len(entries) == 1 and entries[0]["match"]["aliases"] == ["B", "C"]

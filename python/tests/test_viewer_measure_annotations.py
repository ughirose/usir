"""measure_annotations: counts against confirmed annotations. Synthetic text and a fixed candidate module only."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "viewer"))
import measure_annotations as M  # noqa: E402

FAKE = '''
VERSION = "fake.v1"
def suggest(text, scenes, ledger_people=None, known_names=None):
    if not ledger_people:
        return {"people": [{"name": n, "aliases": a, "confirmed": False}
                           for n, a in (("太郎", []), ("次郎", ["次郎さん"]), ("机", []))]}
    return {"presence": [[{"key": "p01"}, {"key": "p02"}, {"key": "cand:机"}], [{"key": "p01"}]],
            "moves": [[{"kind": "to", "place": "町の方", "subject": "p01"}, {"kind": "to", "place": "町", "subject": None},
                       {"kind": "from", "place": "家", "subject": None}], [{"kind": "to", "place": "川"}]]}
'''

LEDGER = """
characters:
  - {id: p01, name: 太郎, status: confirmed}
  - {id: p02, name: 次郎, status: confirmed}
  - {id: p03, name: 花子, status: confirmed}
  - {id: p04, name: 机, status: rejected}
sceneAnnotations:
  - scene: 1
    present: [p01, p03]
    moves:
      - {subject: p01, kind: to, place: 町}
      - {kind: to, place: 家}
"""


def make(root, ledger):
    d = root / "w"
    d.mkdir()
    text = "一場面目。\n二場面目。"
    (d / "text.txt").write_bytes(text.encode("utf-8"))
    scenes = [{"span": {"start": 0, "end": 6}}, {"span": {"start": 6, "end": len(text)}}]
    (d / "diagnose.json").write_text(json.dumps({"scenes": scenes}), encoding="utf-8")
    (d / "characters.yaml").write_text(ledger, encoding="utf-8")
    fake = root / "fake_suggest.py"
    fake.write_text(FAKE, encoding="utf-8")
    return fake


def run(tmp_path, ledger):
    fake = make(tmp_path, ledger)
    out = tmp_path / "out.json"
    assert M.main(["w", "--data-root", str(tmp_path), "--module", str(fake), "--out", str(out)]) == 0
    return json.loads(out.read_text(encoding="utf-8"))


def test_counts(tmp_path, capsys):
    res = run(tmp_path, LEDGER)
    r = res["works"]["w"]
    assert res["version"] == "fake.v1"
    assert r["people"] == {"tp": 2, "candidates": 3, "gold": 3}
    # scene 2 is not confirmed; cand:机 is not a confirmed character
    assert r["presence"] == {"tp": 1, "candidates": 2, "gold": 2}
    # 町 matches one of 町の方 / 町 only once; 家 is a "from" candidate, so kind differs
    assert r["moves"] == {"tp": 1, "candidates": 3, "gold": 2}
    assert r["subject"] == {"tp": 1, "gold": 1}
    assert r["scenes"] == {"total": 2, "presence": 1, "moves": 1}
    assert "適合率 0.333 (1/3)" in capsys.readouterr().out


def test_nothing_confirmed_is_not_a_number(tmp_path, capsys):
    res = run(tmp_path, "characters: []\n")
    assert res["total"]["moves"] == {"tp": 0, "candidates": 0, "gold": 0}
    assert "移動: 適合率 未算出  再現率 未算出" in capsys.readouterr().out


def test_missing_ledger(tmp_path, capsys):
    assert M.main(["none", "--data-root", str(tmp_path)]) == 2
    assert "台帳ファイルが見つかりません" in capsys.readouterr().err


def test_matching_is_the_largest():
    ok = lambda g, c: c in g  # noqa: E731
    assert len(M.match(["ab", "a"], ["a", "b"], ok, lambda g, c: False)) == 2

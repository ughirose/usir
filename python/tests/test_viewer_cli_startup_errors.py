"""viewer_cli serve: 範囲外ポート・不正な diagnose.json・bind 失敗を「起動できません」で終了コード 2 にする。"""
import json
import socket
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
VIEWER = ROOT / "scripts" / "viewer"
if str(VIEWER) not in sys.path:
    sys.path.insert(0, str(VIEWER))

import viewer_cli  # noqa: E402

WORK = "w_startup"


def _work(root: Path, diagnose_text: str) -> None:
    d = root / WORK
    d.mkdir(parents=True, exist_ok=True)
    (d / "text.txt").write_text("地の文。\n", encoding="utf-8")
    (d / "annotations.json").write_text("[]\n", encoding="utf-8")
    (d / "characters.json").write_text("[]\n", encoding="utf-8")
    (d / "diagnose.json").write_text(diagnose_text, encoding="utf-8")


def _serve(tmp_path, port):
    return viewer_cli.main(["serve", WORK, "--data-root", str(tmp_path), "--port", str(port), "--no-browser"])


@pytest.mark.parametrize("port", [70000, -1])
def test_out_of_range_port_returns_2(tmp_path, capsys, port):
    _work(tmp_path, json.dumps({"scenes": []}))
    assert _serve(tmp_path, port) == 2
    assert "起動できません" in capsys.readouterr().err


@pytest.mark.parametrize("body", ["{broken", json.dumps({"no_scenes": 1})])
def test_bad_diagnose_json_returns_2(tmp_path, capsys, body):
    _work(tmp_path, body)
    assert _serve(tmp_path, 0) == 2
    assert "起動できません" in capsys.readouterr().err


def test_port_in_use_returns_2(tmp_path, capsys):
    _work(tmp_path, json.dumps({"scenes": []}))
    s = socket.socket()
    if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):  # Windows: HTTPServer の SO_REUSEADDR でも bind できないようにする
        s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    try:
        s.bind(("127.0.0.1", 0))
        s.listen(1)
        port = s.getsockname()[1]
        assert _serve(tmp_path, port) == 2
    finally:
        s.close()
    assert "起動できません" in capsys.readouterr().err

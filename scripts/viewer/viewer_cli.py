"""Viewer entry point: build a static page, or generate + serve + open the editable viewer with one command.

usage:
  python scripts/viewer/viewer_cli.py build <work_id> <out.html> [--ledger PATH] [--data-root DIR] [--stale-scenes N]
  python scripts/viewer/viewer_cli.py serve <work_id> [--ledger PATH] [--data-root DIR] [--stale-scenes N] [--port N] [--no-browser]

serve: binds 127.0.0.1 only. GET / regenerates the page from the ledger file each time (editable=True).
POST /api/ops applies edit operations (ledger_edit.apply_ops), writes the ledger back (previous file kept as
<name>.bak) and answers JSON {ok, errors, cautions}. POST /api/dryrun runs the read-only impact simulation for the
「影響試算」 tab (viewer_dryrun) and writes nothing. Requests whose Host / Origin is not this server are refused.
The ledger path is fixed at start; the browser cannot choose which file is written.
If the default ledger (<data-root>/<work>/characters.yaml) does not exist, serve creates an empty one there first.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_viewer  # noqa: E402
import dryrun_impact  # noqa: E402
import ledger_edit  # noqa: E402
import ledger_structure  # noqa: E402

MAX_BODY = 1_000_000


def resolve_ledger(work: str, data_root, ledger) -> Path:
    if ledger:
        return Path(ledger).resolve()
    d = (Path(data_root) if data_root else HERE / "data") / work
    return (d / "characters.yaml").resolve()


def n_scenes_of(work: str, data_root) -> int:
    d = (Path(data_root) if data_root else HERE / "data") / work
    return len(json.loads((d / "diagnose.json").read_text(encoding="utf-8"))["scenes"])


class ViewerServer(HTTPServer):
    """Single-threaded on purpose: build_viewer.build() mutates module globals."""

    def __init__(self, port, work, ledger: Path, data_root=None, stale_scenes=5, show_pov_candidates=False):
        self.work = work
        self.ledger = ledger
        self.data_root = data_root
        self.stale_scenes = stale_scenes
        self.show_pov_candidates = show_pov_candidates
        self.n_scenes = n_scenes_of(work, data_root)
        self._scenes = None
        super().__init__(("127.0.0.1", port), Handler)

    def scenes(self):
        """(text, scenes) of the work for the Dry-Run; the text does not change while serving, so it is read once."""
        if self._scenes is None:
            self._scenes = dryrun_impact.load_work_scenes(self.work, Path(self.data_root) if self.data_root else None)
        return self._scenes

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}/"

    def render(self) -> str:
        return build_viewer.build(self.work, self.data_root, ledger_path=self.ledger,
                                  stale_scenes=self.stale_scenes, editable=True,
                                  show_pov_candidates=self.show_pov_candidates)


class Handler(BaseHTTPRequestHandler):
    server: ViewerServer

    def log_message(self, fmt, *args):  # quiet; errors are returned to the page
        pass

    def _send(self, code: int, body: bytes, ctype: str):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj: dict):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _host_ok(self) -> bool:
        port = self.server.server_address[1]
        allowed = {f"127.0.0.1:{port}", f"localhost:{port}"}
        if self.headers.get("Host") not in allowed:
            return False
        origin = self.headers.get("Origin")
        return origin is None or origin in {f"http://{a}" for a in allowed}

    def do_GET(self):
        if not self._host_ok():
            return self._send(403, b"forbidden", "text/plain; charset=utf-8")
        path = self.path.split("?", 1)[0]
        if path != "/":
            return self._send(404, b"not found", "text/plain; charset=utf-8")
        try:
            page = self.server.render()
        except Exception as e:  # show the reason instead of a blank page
            return self._send(500, f"build failed: {e}".encode("utf-8"), "text/plain; charset=utf-8")
        self._send(200, page.encode("utf-8"), "text/html; charset=utf-8")

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        raw = self.rfile.read(length) if 0 < length <= MAX_BODY else b""  # read before any reply
        if not self._host_ok() or self.headers.get("Origin") is None:
            return self._json(403, {"ok": False, "errors": ["この要求は受け付けません（送信元が一致しません）"]})
        if self.path not in ("/api/ops", "/api/dryrun"):
            return self._json(404, {"ok": False, "errors": ["not found"]})
        if (self.headers.get("Content-Type") or "").split(";")[0].strip() != "application/json":
            return self._json(415, {"ok": False, "errors": ["Content-Type は application/json にしてください"]})
        if length <= 0 or length > MAX_BODY:
            self.close_connection = True
            return self._json(413, {"ok": False, "errors": ["本文の大きさが不正です"]})
        try:
            req = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return self._json(400, {"ok": False, "errors": ["JSON を読めません"]})
        if self.path == "/api/dryrun":
            status, body = run_dryrun(self.server, req)
            return self._json(status, body)
        ops = req.get("ops") if isinstance(req, dict) else None
        status, body = apply_and_save(self.server, ops)
        self._json(status, body)


def apply_and_save(server: ViewerServer, ops) -> tuple[int, dict]:
    doc = ledger_edit.load_ledger_doc(server.ledger)
    res = ledger_edit.apply_ops(doc, ops, server.n_scenes)
    if not res["ok"]:
        return 400, {"ok": False, "errors": res["errors"], "cautions": res["warnings"]}
    bak = ledger_edit.save_ledger_doc(server.ledger, doc)
    try:
        server.render()  # the saved ledger must still produce a page
    except Exception as e:
        shutil.copy2(bak, server.ledger)
        return 500, {"ok": False, "errors": [f"保存後の再生成に失敗したため元に戻しました: {e}"]}
    return 200, {"ok": True, "errors": [], "cautions": res["warnings"]}


def _int_or_none(v):
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def run_dryrun(server: ViewerServer, req) -> tuple[int, dict]:
    """Read-only impact simulation on the current ledger file (no file is written).

    Runs dryrun_impact.simulate_dryrun and ledger_structure.analyze_ledger_structure unchanged and adds what the ledger
    covers: scenes with / without scenePremises, dependsOn entries left out at load, and whether the item has any
    Dry-Run metadata (own scenePremises or dependsOn pointing at it).
    """
    if not isinstance(req, dict):
        return 400, {"ok": False, "errors": ["JSON はオブジェクトにしてください"]}
    n = server.n_scenes
    errs = []
    item = req.get("item")
    if not isinstance(item, str) or not item.strip():
        errs.append("item（対象項目の id）を指定してください")
    fr = _int_or_none(req.get("fromScene"))
    if fr is None or not 1 <= fr <= n:
        errs.append(f"fromScene は 1〜{n} の整数にしてください（{req.get('fromScene')!r}）")
    to = req.get("toScene")
    if to is not None and (_int_or_none(to) is None or fr is None or not fr <= to <= n):
        errs.append(f"toScene は空か、開始場面〜{n} の整数にしてください（{to!r}）")
    hops = req.get("maxHops", 3)
    if _int_or_none(hops) is None or not 1 <= hops <= 5:
        errs.append(f"maxHops は 1〜5 の整数にしてください（{hops!r}）")
    if errs:
        return 400, {"ok": False, "errors": errs}
    ledger = dryrun_impact.load_dryrun_ledger(server.ledger)
    item = item.strip()
    if item not in ledger["nodes"]:
        return 400, {"ok": False, "errors": [f"確定項目 {item} が台帳にありません（試算できるのは確定（confirmed）の項目だけです）"]}
    text, scenes = server.scenes()
    try:
        result = dryrun_impact.simulate_dryrun(ledger, scenes, text, item, fr, to, max_hops=hops)
    except (KeyError, ValueError) as e:
        return 400, {"ok": False, "errors": [str(e)]}
    struct = ledger_structure.analyze_ledger_structure(ledger, scenes=scenes, text=text)["lists"]["scenesWithoutPremises"]
    notes = result["warnings"]
    incoming = {dep["targetId"] for node in ledger["nodes"].values() for dep in node["dependsOn"]}
    return 200, {
        "ok": True,
        "result": result,
        "coverage": {"covered": struct["coveredSceneCount"], "total": struct["totalScenes"], "uncovered": struct["scenes"]},
        "excludedDeps": [x for x in notes if "dependsOn" in x],
        "otherLoadNotes": [x for x in notes if "dependsOn" not in x],
        "metadataMissing": not ledger["nodes"][item]["scenePremises"] and item not in incoming,
    }


EMPTY_LEDGER = "# 作家登録の設定台帳（viewer_cli.py serve が空の台帳として作成）\ncharacters: []\nentries: []\n"


def make_server(work: str, ledger, data_root=None, port: int = 0, stale_scenes: int = 5,
                show_pov_candidates: bool = False) -> ViewerServer:
    """A work with no ledger at the default path (<data-root>/<work>/characters.yaml) starts with an empty ledger file there,
    so a new work can be edited from the page. An existing file is never overwritten; a missing --ledger path is an error."""
    path = resolve_ledger(work, data_root, ledger)
    created = False
    if not path.exists():
        if ledger:
            raise FileNotFoundError(f"台帳ファイルが見つかりません: {path}")
        if not (path.parent / "diagnose.json").exists():
            raise FileNotFoundError(f"作品データ（diagnose.json）が見つかりません: {path.parent}")
        path.write_text(EMPTY_LEDGER, encoding="utf-8", newline="\n")
        created = True
    srv = ViewerServer(port, work, path, data_root, stale_scenes, show_pov_candidates)
    srv.created_ledger = created
    return srv


def cmd_build(a) -> int:
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build_viewer.build(a.work, a.data_root, ledger_path=a.ledger, stale_scenes=a.stale_scenes,
                                      show_pov_candidates=a.show_pov_candidates), encoding="utf-8")
    print(json.dumps(build_viewer.STATS[a.work], ensure_ascii=False))
    print("wrote", out, out.stat().st_size, "bytes")
    return 0


def cmd_serve(a) -> int:
    try:
        srv = make_server(a.work, a.ledger, a.data_root, a.port, a.stale_scenes, a.show_pov_candidates)
    except FileNotFoundError as e:
        print(f"起動できません: {e}", file=sys.stderr, flush=True)
        return 2
    try:
        srv.render()  # fail fast before opening the browser
    except (ValueError, yaml.YAMLError) as e:
        srv.server_close()
        print(f"起動できません: 台帳ファイル {srv.ledger} を読めません（{e}）。"
              "台帳は「characters:」「entries:」を持つ YAML にしてください。", file=sys.stderr, flush=True)
        return 2
    if srv.created_ledger:
        print(f"台帳ファイルが無かったため、空の台帳を作成しました: {srv.ledger}", flush=True)
    print(f"serving {a.work} at {srv.url}  (ledger: {srv.ledger})", flush=True)
    print("Ctrl+C で終了", flush=True)
    if not a.no_browser:
        threading.Timer(0.3, webbrowser.open, args=(srv.url,)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="usir viewer: build / serve (edit)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("work", help="work id, e.g. 000148_000751")
    common.add_argument("--ledger", default=None, help="author ledger YAML (default: <data-root>/<work>/characters.yaml)")
    common.add_argument("--data-root", default=None)
    common.add_argument("--stale-scenes", type=int, default=5)
    common.add_argument("--show-pov-candidates", action="store_true", help="list the dormant pov_contamination flags as candidates")
    b = sub.add_parser("build", parents=[common], help="write a static page (same output as build_viewer.py)")
    b.add_argument("out")
    s = sub.add_parser("serve", parents=[common], help="generate, serve on 127.0.0.1 and open the editable viewer")
    s.add_argument("--port", type=int, default=8765)
    s.add_argument("--no-browser", action="store_true")
    a = ap.parse_args(argv)
    return cmd_build(a) if a.cmd == "build" else cmd_serve(a)


if __name__ == "__main__":
    sys.exit(main())

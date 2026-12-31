"""Viewer entry point: build a static page, or generate + serve + open the editable viewer with one command.

usage:
  python scripts/viewer/viewer_cli.py build <work_id> <out.html> [--ledger PATH] [--data-root DIR] [--stale-scenes N]
  python scripts/viewer/viewer_cli.py serve <work_id> [--ledger PATH] [--data-root DIR] [--stale-scenes N] [--port N] [--no-browser]
  python scripts/viewer/viewer_cli.py import <text> --data-root DIR [--work ID] [--nishiki PATH] [--encoding ENC] [--title TITLE] [--force] [--serve] [--keep-aozora-notation]
  python scripts/viewer/viewer_cli.py suggest <work_id> [--ledger PATH] [--data-root DIR] [--out FILE]

suggest: prints the machine-extracted scene annotation candidates (annotation_suggest; person / presence / move) as
JSON. Read only; the same candidates are shown in the 物語構造 tab and in the 編集 tab (場面注釈), where the author
confirms them into the ledger (sceneAnnotations).

import: writes <data-root>/<work>/ (text.txt, diagnose.json from `nishiki diagnose`, empty annotations.json / characters.json,
and title.txt with --title) and checks that the page builds; with --serve it then starts serve on that work.
A text recognised as an Aozora Bunko distribution has its notation removed first (fetch_aozora.clean_aozora_text);
--keep-aozora-notation keeps it.

serve: binds 127.0.0.1 only. GET / regenerates the page from the ledger file each time (editable=True).
POST /api/ops applies edit operations (ledger_edit.apply_ops), writes the ledger back (previous file kept as
<name>.bak) and answers JSON {ok, errors, cautions}. POST /api/dryrun runs the read-only impact simulation for the
「影響試算」 tab (viewer_dryrun) and writes nothing. Requests whose Host / Origin is not this server are refused.
The ledger path is fixed at start; the browser cannot choose which file is written.
If the default ledger (<data-root>/<work>/characters.yaml) does not exist, serve creates an empty one there first.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.parse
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
import negative_ledger  # noqa: E402
import state_ledger  # noqa: E402

sys.path.append(str(HERE.parent))
from fetch_aozora import clean_aozora_text, decode_gaiji  # noqa: E402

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

    def __init__(self, port, work, ledger: Path, data_root=None, stale_scenes=5, show_pov_candidates=False,
                 negative_ledger_path: Path | None = None, state_ledger_path: Path | None = None):
        self.work = work
        self.ledger = ledger
        self.negative_ledger_path = Path(negative_ledger_path).resolve() if negative_ledger_path else negative_ledger.default_ledger_path(ledger)
        self.state_ledger_path = Path(state_ledger_path).resolve() if state_ledger_path else state_ledger.default_ledger_path(ledger)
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

    def move_rows(self) -> list[list[dict]]:
        import annotation_suggest
        return annotation_suggest.move_rows(self.work, self.data_root, self.ledger)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}/"

    def render(self) -> str:
        return build_viewer.build(self.work, self.data_root, ledger_path=self.ledger,
                                  stale_scenes=self.stale_scenes, editable=True,
                                  show_pov_candidates=self.show_pov_candidates,
                                  negative_ledger_path=self.negative_ledger_path,
                                  state_ledger_path=self.state_ledger_path)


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
        parsed = urllib.parse.urlsplit(self.path)
        if parsed.path == "/api/state-log":
            params = urllib.parse.parse_qs(parsed.query)
            try:
                status, body = read_state_log(self.server, params)
            except Exception as e:
                return self._json(500, {"ok": False, "errors": [f"状態遷移台帳の読込に失敗しました: {e}"]})
            return self._json(status, body)
        if parsed.path != "/":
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
        if self.path not in ("/api/ops", "/api/dryrun", "/api/negative", "/api/state-log"):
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
        try:
            if self.path == "/api/dryrun":
                status, body = run_dryrun(self.server, req)
            elif self.path == "/api/negative":
                status, body = append_negative(self.server, req)
            elif self.path == "/api/state-log":
                status, body = append_state_log(self.server, req)
            else:
                ops = req.get("ops") if isinstance(req, dict) else None
                reason = str(req.get("reason") or "") if isinstance(req, dict) else ""
                caused_by = req.get("caused_by") if isinstance(req, dict) and isinstance(req.get("caused_by"), list) else None
                status, body = apply_and_save(self.server, ops, reason=reason, caused_by=caused_by)
        except Exception as e:  # 台帳ファイルの不正など。保存前の例外なので台帳は元のまま
            what_map = {
                "/api/dryrun": "試算",
                "/api/negative": "負の知識台帳への追記",
                "/api/state-log": "状態遷移台帳への追記",
            }
            what = what_map.get(self.path, "保存")
            return self._json(500, {"ok": False, "errors": [
                f"台帳ファイルを読めないか、内容が不正なため{what}できませんでした（台帳は変更していません）: {e}"]})
        self._json(status, body)


def append_negative(server: ViewerServer, req) -> tuple[int, dict]:
    """Append one validated rejection / over_edit / supersede record to the work's negative_ledger.jsonl."""
    if not isinstance(req, dict):
        return 400, {"ok": False, "errors": ["JSON はオブジェクトにしてください"]}
    cautions: list[str] = []
    try:
        work = req.get("work") if req.get("work") is not None else server.work
        entry = negative_ledger.append_entry(
            server.negative_ledger_path,
            kind=str(req.get("kind") or "rejection"),
            reason=req.get("reason") or "",
            target_type=str(req.get("target_type") or "rewrite"),
            reason_code=str(req.get("reason_code") or "other"),
            match=req.get("match"),
            work=work,
            scope=str(req.get("scope") or "work"),
            source=str(req.get("source") or "viewer_ops"),
            evidence=req.get("evidence"),
            supersedes_id=req.get("supersedes_id"),
            # the page numbers the candidates of this work with this character ledger
            move_scenes=server.move_rows() if req.get("target_type") == "move" and work == server.work else None,
            data_root=server.data_root,
            warnings=cautions,
        )
    except (negative_ledger.LedgerValidationError, negative_ledger.LedgerIntegrityError) as e:
        return 400, {"ok": False, "errors": [str(e)]}
    return 200, {"ok": True, "entry": entry, "errors": [], **({"cautions": cautions} if cautions else {})}


def read_state_log(server: ViewerServer, params: dict[str, list[str]]) -> tuple[int, dict]:
    """Read-only query over the work's state_ledger.jsonl (summary + timeline, or causal trace)."""
    try:
        entries = state_ledger.load_entries(server.state_ledger_path, verify=True)
    except state_ledger.StateLedgerIntegrityError as e:
        return 500, {"ok": False, "errors": [str(e)]}
    trace_id = (params.get("trace") or [None])[0]
    if trace_id:
        direction = (params.get("direction") or ["both"])[0]
        raw_depth = (params.get("max_depth") or [str(state_ledger.DEFAULT_TRACE_DEPTH)])[0]
        if not (raw_depth.isascii() and raw_depth.isdigit() and 1 <= int(raw_depth) <= 100000):
            return 400, {"ok": False, "errors": ["max_depth は 1〜100000 の整数にしてください"]}
        try:
            traced = state_ledger.trace_causality(entries, trace_id, direction=direction, max_depth=int(raw_depth))
        except state_ledger.StateLedgerValidationError as e:
            return 400, {"ok": False, "errors": [str(e)]}
        return 200, {"ok": True, "trace": traced, "errors": []}
    target_id = (params.get("target_id") or [None])[0]
    kind = (params.get("kind") or [None])[0]
    action = (params.get("action") or [None])[0]
    include_sup = ((params.get("include_superseded") or ["0"])[0] in ("1", "true", "True"))
    raw_limit = (params.get("limit") or ["50"])[0]
    try:
        limit = max(1, min(200, int(raw_limit)))
    except ValueError:
        return 400, {"ok": False, "errors": ["limit は整数にしてください"]}
    summary = state_ledger.summarize_ledger(entries, work=server.work)
    timeline = state_ledger.reconstruct_timeline(
        entries,
        work=server.work,
        target_id=target_id,
        kind=kind,
        action=action,
        include_superseded=include_sup,
        limit=limit,
    )
    return 200, {"ok": True, "summary": summary, "entries": timeline, "errors": []}


def append_state_log(server: ViewerServer, req) -> tuple[int, dict]:
    """Append one validated transition / writing_log / supersede record to the work's state_ledger.jsonl."""
    if not isinstance(req, dict):
        return 400, {"ok": False, "errors": ["JSON はオブジェクトにしてください"]}
    try:
        entry = state_ledger.append_entry(
            server.state_ledger_path,
            work=req.get("work") if req.get("work") is not None else server.work,
            kind=str(req.get("kind") or "writing_log"),
            action=str(req.get("action") or "revise"),
            target_type=str(req.get("target_type") or "manuscript"),
            target_id=str(req.get("target_id") or server.work),
            target_label=str(req.get("target_label") or ""),
            from_state=req.get("from_state"),
            to_state=req.get("to_state"),
            reason=req.get("reason") or "",
            trigger=str(req.get("trigger") or "author_decision"),
            caused_by=req.get("caused_by"),
            negative_entry_ids=req.get("negative_entry_ids"),
            writing=req.get("writing"),
            changes=req.get("changes"),
            source=str(req.get("source") or "api"),
            supersedes_id=req.get("supersedes_id"),
        )
    except (state_ledger.StateLedgerValidationError, state_ledger.StateLedgerIntegrityError) as e:
        return 400, {"ok": False, "errors": [str(e)]}
    return 200, {"ok": True, "entry": entry, "errors": []}


def _rejection_type_errors(ops) -> list[str]:
    """status=rejected の upsert op で、rejectionReason / reasonCode が文字列、aliases が文字列の配列であることを確かめる。"""
    errors: list[str] = []
    for i, op in enumerate(ops or []):
        if not isinstance(op, dict) or op.get("op") != "upsert":
            continue
        fields = op.get("fields")
        if not isinstance(fields, dict) or fields.get("status") != "rejected":
            continue
        for name in ("rejectionReason", "reasonCode"):
            for where, src in (("op", op), ("fields", fields)):
                v = src.get(name)
                if v is not None and not isinstance(v, str):
                    errors.append(f"ops[{i}]: {where}.{name} は文字列にしてください（{type(v).__name__} は受け付けません）")
        aliases = fields.get("aliases")
        if aliases is not None and not (isinstance(aliases, list) and all(isinstance(a, str) for a in aliases)):
            errors.append(f"ops[{i}]: fields.aliases は文字列の配列にしてください")
    return errors


def apply_and_save(server: ViewerServer, ops, *, reason: str = "", caused_by: list[str] | None = None) -> tuple[int, dict]:
    doc = ledger_edit.load_ledger_doc(server.ledger)
    before_data = copy.deepcopy(doc.data)
    res = ledger_edit.apply_ops(doc, ops, server.n_scenes)
    if not res["ok"]:
        return 400, {"ok": False, "errors": res["errors"], "cautions": res["warnings"]}
    type_errors = _rejection_type_errors(ops)
    if type_errors:  # 保存前に拒否する（台帳ファイルは書き換えない）
        return 400, {"ok": False, "errors": type_errors, "cautions": res["warnings"]}
    bak = ledger_edit.save_ledger_doc(server.ledger, doc)
    try:
        server.render()  # the saved ledger must still produce a page
    except Exception as e:
        shutil.copy2(bak, server.ledger)
        return 500, {"ok": False, "errors": [f"保存後の再生成に失敗したため元に戻しました: {e}"]}
    neg_added = []
    neg_by_target: dict[str, list[str]] = {}
    for op in ops or []:
        if not isinstance(op, dict) or op.get("op") != "upsert":
            continue
        fields = op.get("fields") or {}
        if not isinstance(fields, dict) or fields.get("status") != "rejected":
            continue
        rej_reason = (op.get("rejectionReason") or fields.get("rejectionReason") or "").strip()
        if not rej_reason:
            continue
        kind_map = {"character": "character", "entry": "entry", "foreshadowing": "foreshadowing"}
        tt = kind_map.get(op.get("kind"))
        term = fields.get("name") or fields.get("label") or op.get("id")
        if tt and term:
            try:
                entry = negative_ledger.append_entry(
                    server.negative_ledger_path,
                    kind="rejection",
                    target_type=tt,
                    reason_code=str(op.get("reasonCode") or fields.get("reasonCode") or "other"),
                    reason=state_ledger._clip(rej_reason, negative_ledger.REASON_MAX),
                    match={"term": str(term), "aliases": fields.get("aliases") or [], "id": op.get("id")},
                    work=server.work,
                    scope="work",
                    source="viewer_ops",
                )
                neg_added.append(entry["id"])
                if op.get("id"):
                    neg_by_target.setdefault(str(op["id"]), []).append(entry["id"])
            except (negative_ledger.LedgerValidationError, negative_ledger.LedgerIntegrityError) as e:
                res["warnings"].append(f"設定は保存しましたが、負の知識台帳への記録に失敗しました（次回の候補から除外されません）: {e}")
    state_added: list[str] = []
    try:
        st_entries = state_ledger.record_ops_transitions(
            server.state_ledger_path,
            work=server.work,
            before_doc=before_data,
            after_doc=doc.data,
            ops=ops,
            negative_by_target=neg_by_target,
            caused_by=caused_by,
            reason=reason,
        )
        state_added = [e["id"] for e in st_entries]
    except (state_ledger.StateLedgerValidationError, state_ledger.StateLedgerIntegrityError) as e:
        res["warnings"].append(f"設定は保存しましたが、状態遷移台帳への記録に失敗しました（この保存の変更は 1 件も記録していません）: {e}")
    out = {"ok": True, "errors": [], "cautions": res["warnings"]}
    if neg_added:
        out["negativeEntries"] = neg_added
    if state_added:
        out["stateEntries"] = state_added
    return 200, out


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
                show_pov_candidates: bool = False, negative_ledger_path=None,
                state_ledger_path=None) -> ViewerServer:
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
    srv = ViewerServer(port, work, path, data_root, stale_scenes, show_pov_candidates,
                       negative_ledger_path=negative_ledger_path, state_ledger_path=state_ledger_path)
    srv.created_ledger = created
    return srv


class ImportFailed(Exception):
    """A work could not be imported; the message is shown to the user as is (Japanese)."""


IMPORT_FILES = ("text.txt", "diagnose.json", "annotations.json", "characters.json")
DIAGNOSE_SCHEMA = "nishiki.diagnose/3"
WORK_ID = re.compile(r"[^\W.][\w\-]*")
TITLE_MAX = 100


def find_nishiki(explicit=None) -> str:
    """--nishiki, then the NISHIKI_BIN environment variable (same name as scripts/sensor_runner), then `nishiki` on PATH."""
    for c in (explicit, os.environ.get("NISHIKI_BIN")):
        if c:
            if Path(c).is_file():
                return str(Path(c))
            raise ImportFailed(f"nishiki が見つかりません: {c}")
    found = shutil.which("nishiki")
    if found:
        return found
    raise ImportFailed("nishiki が見つかりません。--nishiki <nishiki.exe のパス> を付けるか、環境変数 NISHIKI_BIN に設定してください")


def run_diagnose(nishiki: str, text: Path, characters: Path, timeout: float) -> bytes:
    """`nishiki diagnose` with an empty character list: --characters makes it emit nishiki.diagnose/3 (span_candidates)."""
    cmd = [nishiki, "diagnose", str(text), "--format", "json", "--scene-split", "auto", "--characters", str(characters)]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise ImportFailed(f"nishiki diagnose が {timeout:g} 秒で終わりませんでした") from None
    except OSError as e:
        raise ImportFailed(f"nishiki を起動できません: {e}") from None
    if r.returncode != 0:
        err = r.stderr.decode("utf-8", "replace").strip()[-500:]
        raise ImportFailed(f"nishiki diagnose が失敗しました（終了コード {r.returncode}）: {err}")
    return r.stdout


def check_title(title: str) -> str:
    """The page title given to import --title: one line, no control characters, at most TITLE_MAX characters."""
    t = title.strip()
    if not t:
        raise ImportFailed("題名が空です。--title には作品の題名を書いてください")
    if any(ord(c) < 0x20 or 0x7f <= ord(c) < 0xa0 or c in "  " for c in t):
        raise ImportFailed("題名に改行・タブなどの制御文字は使えません")
    if len(t) > TITLE_MAX:
        raise ImportFailed(f"題名が長すぎます（{len(t)} 字。{TITLE_MAX} 字まで）")
    return t


def is_aozora_text(text: str) -> bool:
    """A text as distributed by Aozora Bunko: the block explaining its symbols, or the 底本 trailer together with
    青空文庫. 《》 or ｜ alone do not count, so an author's own manuscript is not rewritten."""
    if "【テキスト中に現れる記号について】" in text:
        return True
    return "青空文庫" in text and re.search(r"^底本[：:]", text, re.M) is not None


def scene_annotation_count(ledger: Path) -> int:
    try:
        return len(build_viewer.load_scene_annotations(ledger)[0]) if ledger.is_file() else 0
    except (OSError, ValueError, yaml.YAMLError):
        return 0


def import_work(text_path, work, data_root, nishiki=None, encoding="utf-8", force=False, timeout=600.0,
                title=None, keep_aozora_notation=False) -> dict:
    """Body text -> <data-root>/<work>/{text.txt, diagnose.json, annotations.json [], characters.json []}.

    Replaces the four manual steps of docs/viewer/data_conventions.md §4. The diagnose output is stored as nishiki wrote it;
    nothing is judged here. An Aozora Bunko distribution text (is_aozora_text) has ruby, ｜, ［＃…］, the header block and
    the 底本 trailer removed before anything else reads it, unless keep_aozora_notation. Files are made in a temporary folder under <data-root>, checked by building the page once,
    and only then moved into place, so a failed import leaves the work folder as it was. characters.yaml (the author
    ledger) is never written or removed. Existing data files are replaced only with force=True.
    title (display only) is written to <work>/title.txt; without it an existing title.txt is kept.
    """
    src = Path(text_path)
    if not WORK_ID.fullmatch(work or ""):
        raise ImportFailed(f"作品ID「{work}」は使えません（英数字・かな漢字・_・- だけ。先頭に . は不可）。--work で指定してください")
    if title is not None:
        title = check_title(title)
    try:
        raw = src.read_bytes()
    except OSError as e:
        raise ImportFailed(f"本文ファイルを読めません: {src}（{e.strerror or e}）") from None
    try:
        text = raw.decode(encoding)
    except LookupError:
        raise ImportFailed(f"文字コード {encoding} は使えません") from None
    except UnicodeDecodeError:
        raise ImportFailed(f"本文ファイルを {encoding} として読めません: {src}。"
                           "Shift_JIS の青空文庫テキストなら --encoding cp932 を付けてください") from None
    text = text.removeprefix("﻿")
    cleaned = not keep_aozora_notation and is_aozora_text(text)
    gaiji = {"total": 0, "decoded": 0, "unknown": []}
    if cleaned:
        text, gaiji = decode_gaiji(text)
        text = clean_aozora_text(text)
    if not text.strip():
        raise ImportFailed(f"本文が空です: {src}")
    root = Path(data_root)
    dest = root / work
    if not force:
        present = [f for f in IMPORT_FILES if (dest / f).exists()]
        if present:
            raise ImportFailed(f"{dest} には取り込み済みのデータ（{'、'.join(present)}）があります。"
                               "作り直す時は --force を付けてください（台帳 characters.yaml は残します）")
    exe = find_nishiki(nishiki)
    root.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".import-", dir=root))
    try:
        st = staging / work
        st.mkdir()
        (st / "text.txt").write_bytes(text.encode("utf-8"))
        (st / "annotations.json").write_bytes(b"[]\n")
        (st / "characters.json").write_bytes(b"[]\n")
        files = list(IMPORT_FILES)
        if title is not None:
            (st / "title.txt").write_bytes((title + "\n").encode("utf-8"))
            files.append("title.txt")
        elif (dest / "title.txt").is_file():
            shutil.copyfile(dest / "title.txt", st / "title.txt")  # the check build shows the title that stays
        out = run_diagnose(exe, st / "text.txt", st / "characters.json", timeout)
        try:
            diag = json.loads(out.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ImportFailed("nishiki diagnose の出力が JSON ではありません") from None
        if not isinstance(diag, dict) or diag.get("schema") != DIAGNOSE_SCHEMA:
            got = diag.get("schema") if isinstance(diag, dict) else type(diag).__name__
            raise ImportFailed(f"nishiki diagnose の出力形式が {DIAGNOSE_SCHEMA} ではありません（{got}）")
        if not diag.get("scenes") or "span_candidates" not in diag:
            raise ImportFailed("nishiki diagnose の出力に場面（scenes）または span_candidates がありません")
        (st / "diagnose.json").write_bytes(out)
        data_before = build_viewer.build_items.DATA  # build() points this module global at its data root
        try:
            build_viewer.build(work, staging)  # the imported data must produce a page before it is put in place
        except Exception as e:
            raise ImportFailed(f"取り込んだデータから閲覧ページを作れません: {e}") from None
        finally:
            build_viewer.build_items.DATA = data_before
        stats = dict(build_viewer.STATS.get(work, {}))
        old = dest / "text.txt"
        annotated = 0
        if old.is_file() and old.read_bytes() != (st / "text.txt").read_bytes():
            annotated = scene_annotation_count(dest / "characters.yaml")
        dest.mkdir(parents=True, exist_ok=True)
        for f in files:
            os.replace(st / f, dest / f)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return {"work": work, "dir": dest, "scenes": len(diag["scenes"]), "schema": diag["schema"], "stats": stats,
            "ledger_kept": (dest / "characters.yaml").exists(), "aozora_cleaned": cleaned, "gaiji": gaiji, "annotated_scenes": annotated,
            "title": build_viewer.read_title(dest) or build_viewer.TITLES.get(work, work)}


def cmd_import(a) -> int:
    work = a.work or Path(a.text).stem
    try:
        res = import_work(a.text, work, a.data_root, a.nishiki, a.encoding, a.force, title=a.title,
                          keep_aozora_notation=a.keep_aozora_notation)
    except ImportFailed as e:
        print(f"取り込めません: {e}", file=sys.stderr, flush=True)
        return 2
    print(f"取り込みました: {res['dir']}（{res['scenes']} 場面、診断 {res['schema']}）", flush=True)
    print(f"題名: {res['title']}", flush=True)
    if res["aozora_cleaned"]:
        print("青空文庫の記号（ルビ《》・｜・［＃…］）と冒頭の記号説明・底本欄を除いて取り込みました。"
              "残す場合は --keep-aozora-notation を付けてください。", flush=True)
    if res["gaiji"]["total"]:
        unknown = res["gaiji"]["unknown"]
        print(f"外字の注記 {res['gaiji']['total']} か所のうち {res['gaiji']['decoded']} か所を文字に置き換えました。"
              + (f"文字コードのない {len(unknown)} か所は「〓」にしました: {'、'.join(sorted(set(unknown))[:5])}"
                 + (" ほか" if len(set(unknown)) > 5 else "") if unknown else ""), flush=True)
    if res["annotated_scenes"]:
        print(f"注意: 本文が前回の取り込みと変わりました。台帳の場面注釈（{res['annotated_scenes']} 場面）は書き換えていないため、"
              "場面番号がずれている可能性があります。編集タブで確かめてください。", flush=True)
    if res["ledger_kept"]:
        print(f"既存の台帳はそのまま使います: {res['dir'] / 'characters.yaml'}", flush=True)
    print("場面注釈: 登場人物・移動は機械抽出の候補として表示します。serve の編集タブ「場面注釈」で確かめて確定できます。", flush=True)
    if not a.serve:
        print(f'開く: python scripts/viewer/viewer_cli.py serve {work} --data-root "{a.data_root}"', flush=True)
        return 0
    return cmd_serve(argparse.Namespace(work=work, ledger=None, data_root=a.data_root, port=a.port,
                                        stale_scenes=a.stale_scenes, show_pov_candidates=False, no_browser=a.no_browser))


def cmd_build(a) -> int:
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build_viewer.build(a.work, a.data_root, ledger_path=a.ledger, stale_scenes=a.stale_scenes,
                                      show_pov_candidates=a.show_pov_candidates,
                                      negative_ledger_path=getattr(a, "negative_ledger", None),
                                      state_ledger_path=getattr(a, "state_ledger", None)), encoding="utf-8")
    print(json.dumps(build_viewer.STATS[a.work], ensure_ascii=False))
    print("wrote", out, out.stat().st_size, "bytes")
    return 0


def cmd_suggest(a) -> int:
    import annotation_suggest
    text, scenes = annotation_suggest.load_work(a.work, a.data_root)
    path = resolve_ledger(a.work, a.data_root, a.ledger)
    people, names = [], set()
    if path.exists():
        people = build_viewer.load_author_ledger(path)["characters"]
        names = build_viewer.load_scene_annotations(path)[1]
    elif a.ledger:
        print(f"台帳ファイルが見つかりません: {path}", file=sys.stderr, flush=True)
        return 2
    neg_exclusions = None
    neg_path = Path(a.negative_ledger) if getattr(a, "negative_ledger", None) else negative_ledger.default_ledger_path(path)
    if neg_path.exists():
        neg_exclusions = negative_ledger.load_exclusions(neg_path, work=a.work)
        if neg_exclusions.is_empty():
            neg_exclusions = None
    elif getattr(a, "negative_ledger", None):
        print(f"負の知識台帳が見つかりません: {neg_path}", file=sys.stderr, flush=True)
        return 2
    res = annotation_suggest.suggest(text, scenes, people, names, negative_exclusions=neg_exclusions)
    body = json.dumps(res, ensure_ascii=False, indent=1) + "\n"
    if a.out:
        Path(a.out).write_text(body, encoding="utf-8", newline="\n")
        print(f"wrote {a.out}: 人物候補 {sum(1 for p in res['people'] if not p['confirmed'])} 件、"
              f"移動候補 {sum(len(r) for r in res['moves'])} 件", flush=True)
    else:
        sys.stdout.buffer.write(body.encode("utf-8"))
    return 0


def cmd_serve(a) -> int:
    if not isinstance(a.port, int) or isinstance(a.port, bool) or not 0 <= a.port <= 65535:
        print(f"起動できません: --port は 0〜65535 の整数で指定してください（指定値: {a.port}）。",
              file=sys.stderr, flush=True)
        return 2
    try:
        srv = make_server(a.work, a.ledger, a.data_root, a.port, a.stale_scenes, a.show_pov_candidates,
                          negative_ledger_path=getattr(a, "negative_ledger", None),
                          state_ledger_path=getattr(a, "state_ledger", None))
    except FileNotFoundError as e:
        print(f"起動できません: {e}", file=sys.stderr, flush=True)
        return 2
    except (ValueError, KeyError, TypeError) as e:
        print(f"起動できません: 作品データ diagnose.json を読めません（{type(e).__name__}: {e}）。"
              "「scenes」を持つ JSON にしてください。", file=sys.stderr, flush=True)
        return 2
    except OSError as e:
        print(f"起動できません: サーバーを開始できません（{e}）。"
              "ポートが他のプロセスで使用中でないか、ファイルを読み書きできるか確認してください。",
              file=sys.stderr, flush=True)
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
    common.add_argument("--negative-ledger", default=None, help="append-only negative knowledge JSONL (default: sibling negative_ledger.jsonl)")
    common.add_argument("--state-ledger", default=None, help="append-only state transition & writing log JSONL (default: sibling state_ledger.jsonl)")
    common.add_argument("--data-root", default=None)
    common.add_argument("--stale-scenes", type=int, default=5)
    common.add_argument("--show-pov-candidates", action="store_true", help="list the dormant pov_contamination flags as candidates")
    b = sub.add_parser("build", parents=[common], help="write a static page (same output as build_viewer.py)")
    b.add_argument("out")
    s = sub.add_parser("serve", parents=[common], help="generate, serve on 127.0.0.1 and open the editable viewer")
    s.add_argument("--port", type=int, default=8765)
    s.add_argument("--no-browser", action="store_true")
    i = sub.add_parser("import", help="import a body text: run nishiki diagnose and write the work folder (then optionally serve)")
    i.add_argument("text", help="body text file (Aozora-style plain text)")
    i.add_argument("--work", default=None, help="work id = folder name (default: the text file name without extension)")
    i.add_argument("--data-root", required=True, help="folder that holds the work folders (keep it outside the repository)")
    i.add_argument("--nishiki", default=None, help="nishiki executable (default: NISHIKI_BIN, then nishiki on PATH)")
    i.add_argument("--encoding", default="utf-8", help="text encoding of the input (e.g. cp932); text.txt is written as UTF-8")
    i.add_argument("--title", default=None, help="page title, e.g. 有島武郎『初恋』 (stored in <work>/title.txt; default: the work id)")
    i.add_argument("--force", action="store_true", help="replace data files already imported (characters.yaml is kept)")
    i.add_argument("--keep-aozora-notation", action="store_true",
                   help="keep ruby / ［＃…］ / header block / 底本 trailer of an Aozora Bunko text (default: removed)")
    i.add_argument("--serve", action="store_true", help="start serve right after importing")
    i.add_argument("--port", type=int, default=8765)
    i.add_argument("--no-browser", action="store_true")
    i.add_argument("--stale-scenes", type=int, default=5)
    g = sub.add_parser("suggest", parents=[common], help="print machine-extracted scene annotation candidates as JSON (read only)")
    g.add_argument("--out", default=None, help="write the JSON to this file instead of stdout")
    a = ap.parse_args(argv)
    return {"build": cmd_build, "serve": cmd_serve, "import": cmd_import, "suggest": cmd_suggest}[a.cmd](a)


if __name__ == "__main__":
    # Piped/redirected stdio defaults to cp932 on Japanese Windows; emit UTF-8.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())

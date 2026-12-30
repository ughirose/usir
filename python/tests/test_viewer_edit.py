"""Viewer edit UI + CLI wiring: ledger write-back (ledger_edit), editable page (viewer_editor), local server (viewer_cli)."""
import http.client
import json
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

ROOT = Path(__file__).resolve().parents[2]
VIEWER = ROOT / "scripts" / "viewer"
sys.path.insert(0, str(VIEWER))

import build_viewer as bv  # noqa: E402
import ledger_edit as le  # noqa: E402
import viewer_cli  # noqa: E402

WORK = "000148_000751"
SAMPLE = ROOT / "docs" / "viewer" / "sample_nihyakutoka_ledger.yaml"
REF_HTML = ROOT / "docs" / "viewer" / "sample_nihyakutoka_v4_foreshadowing.html"
FORBIDDEN = ["⚠", "🚨", "❗", "warning", "danger", "alert(", "http://", "https://"]


@pytest.fixture()
def ledger(tmp_path):
    p = tmp_path / "characters.yaml"
    shutil.copy(SAMPLE, p)
    return p


def _all_noop_ops(doc):
    ej = le.ledger_to_edit_json(doc)
    ops = []
    for c in ej["characters"]:
        ops.append({"op": "upsert", "kind": "character", "id": c["id"], "fields": {k: c[k] for k in le.CHAR_FIELDS}})
        for f in c["foreshadowings"]:
            ops.append({"op": "upsert", "kind": "foreshadowing", "host": c["id"], "id": f["id"],
                        "fields": {k: f[k] for k in le.FS_FIELDS}})
    for e in ej["entries"]:
        fields = {k: e[k] for k in le.ENTRY_FIELDS if k != "foreshadowing"}
        if e["hasForeshadowingKey"]:
            fields["foreshadowing"] = e["foreshadowing"]
        ops.append({"op": "upsert", "kind": "entry", "id": e["id"], "fields": fields})
    return ops


# ---------------------------------------------------------------- ledger_edit

def test_noop_save_is_byte_identical(ledger):
    original = ledger.read_bytes()
    doc = le.load_ledger_doc(ledger)
    res = le.apply_ops(doc, _all_noop_ops(doc), 40)
    assert res["ok"], res
    le.save_ledger_doc(ledger, doc)
    assert ledger.read_bytes() == original
    assert (ledger.parent / "characters.yaml.bak").read_bytes() == original


def test_add_modify_delete_foreshadowing_keeps_other_fields(ledger):
    doc = le.load_ledger_doc(ledger)
    res = le.apply_ops(doc, [
        {"op": "upsert", "kind": "foreshadowing", "host": "rokusan", "id": None,
         "fields": {"id": "fs-rokusan-new", "label": "碌さんの新しい伏線", "keywords": "ビール、半熟",
                    "state": "resolved", "plantedScene": 3, "resolvedScene": 12, "note": "検証用", "status": "confirmed"}},
        {"op": "upsert", "kind": "foreshadowing", "host": "keisan", "id": "fs-keisan-tofuya",
         "fields": {"note": "修正したメモ"}},
        {"op": "delete", "kind": "foreshadowing", "host": "keisan", "id": "fs-keisan-kazoku"},
    ], 40)
    assert res["ok"], res
    le.save_ledger_doc(ledger, doc)
    data = yaml.safe_load(ledger.read_text(encoding="utf-8"))
    chars = {c["id"]: c for c in data["characters"]}
    new = [f for f in chars["rokusan"]["foreshadowings"] if f["id"] == "fs-rokusan-new"][0]
    assert new == {"id": "fs-rokusan-new", "label": "碌さんの新しい伏線", "state": "resolved", "keywords": ["ビール", "半熟"],
                   "plantedScene": 3, "resolvedScene": 12, "note": "検証用"}
    tofuya = [f for f in chars["keisan"]["foreshadowings"] if f["id"] == "fs-keisan-tofuya"][0]
    assert tofuya["note"] == "修正したメモ"
    assert tofuya["stateIntervals"] and tofuya["scenePremises"]  # not edited by the UI, kept
    assert "fs-keisan-kazoku" not in {f["id"] for f in chars["keisan"]["foreshadowings"]}
    # candidate / rejected dummies and the leading comment block survive
    assert "fs-candidate-noise" in {f["id"] for f in chars["keisan"]["foreshadowings"]}
    assert {"char-candidate-dummy", "char-rejected-dummy"} <= set(chars)
    assert ledger.read_text(encoding="utf-8").startswith("# 公開テキスト『二百十日』向け")


def test_character_and_entry_crud(ledger):
    doc = le.load_ledger_doc(ledger)
    res = le.apply_ops(doc, [
        {"op": "upsert", "kind": "character", "id": None,
         "fields": {"id": "char-new", "name": "新しい人物", "role": "", "summary": "概要", "aliases": [], "status": "confirmed"}},
        {"op": "upsert", "kind": "character", "id": "gejo", "fields": {"summary": "書き換えた概要"}},
        {"op": "upsert", "kind": "entry", "id": None,
         "fields": {"id": "item-new", "name": "新しい道具", "category": "item", "relatedCharacterIds": ["char-new"],
                    "foreshadowing": {"state": "open", "plantedScene": 7, "keywords": [], "note": ""}}},
        {"op": "upsert", "kind": "entry", "id": "loc-onsen", "fields": {"foreshadowing": None}},
        {"op": "delete", "kind": "entry", "id": "item-umbrella"},
        {"op": "delete", "kind": "character", "id": "char-rejected-dummy"},
    ], 40)
    assert res["ok"], res
    d = doc.data
    new_c = [c for c in d["characters"] if c["id"] == "char-new"][0]
    assert new_c == {"id": "char-new", "name": "新しい人物", "status": "confirmed", "summary": "概要"}
    assert [c for c in d["characters"] if c["id"] == "gejo"][0]["summary"] == "書き換えた概要"
    new_e = [e for e in d["entries"] if e["id"] == "item-new"][0]
    assert new_e["foreshadowing"] == {"state": "open", "plantedScene": 7}
    assert "foreshadowing" not in [e for e in d["entries"] if e["id"] == "loc-onsen"][0]
    assert "item-umbrella" not in {e["id"] for e in d["entries"]}
    assert "char-rejected-dummy" not in {c["id"] for c in d["characters"]}


@pytest.mark.parametrize("op,needle", [
    ({"op": "upsert", "kind": "foreshadowing", "host": "keisan", "id": None,
      "fields": {"id": "fs-keisan-tofuya", "label": "重複"}}, "既に使われています"),
    ({"op": "upsert", "kind": "foreshadowing", "host": "keisan", "id": None,
      "fields": {"id": "bad id", "label": "x"}}, "半角英数字"),
    ({"op": "upsert", "kind": "foreshadowing", "host": "keisan", "id": "fs-keisan-tofuya",
      "fields": {"plantedScene": 41}}, "1〜40"),
    ({"op": "upsert", "kind": "foreshadowing", "host": "keisan", "id": "fs-keisan-tofuya",
      "fields": {"state": "resolved", "resolvedScene": 1}}, "より前"),
    ({"op": "upsert", "kind": "foreshadowing", "host": "keisan", "id": "fs-keisan-tofuya",
      "fields": {"state": "done"}}, "state は"),
    ({"op": "upsert", "kind": "character", "id": "keisan", "fields": {"name": ""}}, "必須"),
    ({"op": "upsert", "kind": "entry", "id": "loc-aso", "fields": {"category": "planet"}}, "category は"),
    ({"op": "upsert", "kind": "entry", "id": "loc-aso", "fields": {"relatedCharacterIds": ["nobody"]}}, "人物にありません"),
    ({"op": "delete", "kind": "character", "id": "nobody"}, "見つかりません"),
    ({"op": "rename", "kind": "character", "id": "keisan"}, "不正な操作"),
])
def test_invalid_ops_change_nothing(ledger, op, needle):
    doc = le.load_ledger_doc(ledger)
    before = json.dumps(doc.data, ensure_ascii=False, sort_keys=True)
    res = le.apply_ops(doc, [{"op": "upsert", "kind": "character", "id": "gejo", "fields": {"summary": "変更"}}, op], 40)
    assert not res["ok"]
    assert any(needle in e for e in res["errors"]), res["errors"]
    assert json.dumps(doc.data, ensure_ascii=False, sort_keys=True) == before


@pytest.mark.parametrize("op,needle", [
    ({"kind": "scene", "op": "delete", "id": float("inf")}, "整数"),
    ({"kind": "scene", "op": "upsert", "id": True, "fields": {"present": []}}, "整数"),
    ({"kind": "character", "op": "upsert", "fields": {"id": "x1", "name": "a", "aliases": 5}}, "aliases"),
    ({"kind": "character", "op": "upsert", "fields": "str"}, "fields はオブジェクト"),
])
def test_wrong_typed_values_become_errors(ledger, op, needle):
    doc = le.load_ledger_doc(ledger)
    before = json.dumps(doc.data, ensure_ascii=False, sort_keys=True)
    res = le.apply_ops(doc, [op], 40)
    assert res["ok"] is False
    assert any(needle in e for e in res["errors"]), res["errors"]
    assert json.dumps(doc.data, ensure_ascii=False, sort_keys=True) == before


def test_delete_referenced_item_reports_caution(ledger):
    doc = le.load_ledger_doc(ledger)
    res = le.apply_ops(doc, [{"op": "delete", "kind": "foreshadowing", "host": "keisan", "id": "fs-keisan-tofuya"}], 40)
    assert res["ok"]
    assert any("fs-keisan-tofuya" in w and "dependsOn" in w for w in res["warnings"])


def test_delete_character_cleans_entry_related_ids(ledger):
    doc = le.load_ledger_doc(ledger)
    ids = {e["id"]: e.get("relatedCharacterIds") for e in doc.data["entries"]}
    assert "gejo" in ids["item-tamago"]
    judgment = ("矛盾", "エラー", "違反", "警告", "破綻", "修正案", "書き直し", "不整合")

    def check_words(warnings):
        for w in warnings:
            for bad in list(FORBIDDEN) + list(judgment):
                assert bad not in w, (bad, w)

    # keisan is the only referenced id of these entries -> the key is removed when the list becomes empty
    only_keisan = [k for k, v in ids.items() if v == ["keisan"]]
    assert "motif-kajiya" in only_keisan and "item-watch" in only_keisan

    res = le.apply_ops(doc, [{"op": "delete", "kind": "character", "id": "gejo"}], 40)
    assert res["ok"], res
    entries = {e["id"]: e for e in doc.data["entries"]}
    assert entries["item-tamago"]["relatedCharacterIds"] == ["rokusan"]
    assert all("gejo" not in (e.get("relatedCharacterIds") or []) for e in entries.values())
    msgs = [w for w in res["warnings"] if "relatedCharacterIds" in w]
    assert msgs and "item-tamago" in msgs[0]
    check_words(res["warnings"])

    res_k = le.apply_ops(doc, [{"op": "delete", "kind": "character", "id": "keisan"}], 40)
    assert res_k["ok"], res_k
    entries = {e["id"]: e for e in doc.data["entries"]}
    for k in only_keisan:
        assert "relatedCharacterIds" not in entries[k], k
    assert entries["item-umbrella"]["relatedCharacterIds"] == ["rokusan"]
    msgs_k = [w for w in res_k["warnings"] if "relatedCharacterIds" in w]
    assert msgs_k and all(k in msgs_k[0] for k in only_keisan)
    check_words(res_k["warnings"])

    # save, reload, then re-edit the referencing entries (sending their current values) and save again
    le.save_ledger_doc(ledger, doc)
    doc2 = le.load_ledger_doc(ledger)
    entries2 = {e["id"]: e for e in doc2.data["entries"]}
    assert entries2["item-tamago"]["relatedCharacterIds"] == ["rokusan"]
    assert "relatedCharacterIds" not in entries2["item-watch"]
    ej = le.ledger_to_edit_json(doc2)
    ops = []
    for eid in ("item-tamago", "item-watch"):
        e = [x for x in ej["entries"] if x["id"] == eid][0]
        ops.append({"op": "upsert", "kind": "entry", "id": eid,
                    "fields": {"summary": "編集後の概要", "relatedCharacterIds": e["relatedCharacterIds"]}})
    res2 = le.apply_ops(doc2, ops, 40)
    assert res2["ok"], res2
    check_words(res2["warnings"])
    le.save_ledger_doc(ledger, doc2)
    doc3 = le.load_ledger_doc(ledger)
    entries3 = {e["id"]: e for e in doc3.data["entries"]}
    assert entries3["item-tamago"]["summary"] == "編集後の概要"
    assert entries3["item-watch"]["summary"] == "編集後の概要"


def test_body_comment_count():
    assert le.count_body_comments(SAMPLE.read_text(encoding="utf-8")) == 0
    assert le.count_body_comments("# head\na: 1\n# body\nb: 2\n  # nested\n") == 2


# ---------------------------------------------------------------- editable page

def test_default_build_unchanged_by_editable_option():
    a = bv.build(WORK, ledger_path=SAMPLE, stale_scenes=5)
    b = bv.build(WORK, ledger_path=SAMPLE, stale_scenes=5, editable=False)
    assert a == b
    assert 'data-tab="s4"' not in a and "ed-data" not in a


def test_editable_build_has_edit_tab_and_no_auto_warnings():
    page = bv.build(WORK, ledger_path=SAMPLE, stale_scenes=5, editable=True)
    assert page.count('<button data-tab="s4"') == 1 and '<section id="s4">' in page
    for w in FORBIDDEN:
        assert w not in page, w
    payload = json.loads(re.search(r'<script type="application/json" id="ed-data">(.*?)</script>', page, re.S).group(1))
    assert payload["nScenes"] == 40
    ids = {c["id"] for c in payload["characters"]}
    assert {"keisan", "char-candidate-dummy"} <= ids  # the edit tab also lists candidates
    # reading tabs are the same as the static page
    static = bv.build(WORK, ledger_path=SAMPLE, stale_scenes=5)
    for sid in ("s1", "s2", "s3"):
        pat = re.compile(rf'<section id="{sid}"[^>]*>.*?</section>', re.S)
        assert pat.search(page).group(0) == pat.search(static).group(0)
    node = shutil.which("node")
    if node:
        js = re.findall(r"<script>(.*?)</script>", page, re.S)
        assert len(js) == 1
        r = subprocess.run([node, "-e", "new Function(require('fs').readFileSync(0,'utf8'))"], input=js[0],
                           capture_output=True, text=True, encoding="utf-8")
        assert r.returncode == 0, r.stderr


def test_reference_sample_still_matches_static_build():
    page = bv.build(WORK, ledger_path=SAMPLE, stale_scenes=5)
    s3 = re.compile(r'<section id="s3">.*?</section>', re.S)
    assert s3.sub("", page) == s3.sub("", REF_HTML.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- server

@pytest.fixture()
def server(ledger):
    srv = viewer_cli.make_server(WORK, ledger, port=0)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield srv
    srv.shutdown()
    srv.server_close()


def _req(srv, method, path, body=None, headers=None):
    port = srv.server_address[1]
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    h = {"Host": f"127.0.0.1:{port}"}
    h.update(headers or {})
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    conn.request(method, path, body=data, headers=h)
    r = conn.getresponse()
    out = r.status, r.read().decode("utf-8")
    conn.close()
    return out


def _origin(srv):
    return {"Origin": f"http://127.0.0.1:{srv.server_address[1]}", "Content-Type": "application/json"}


def test_server_edit_round_trip(server, ledger):
    st, page = _req(server, "GET", "/")
    assert st == 200 and '<section id="s4">' in page and "汽車の時間表" not in page
    op = {"op": "upsert", "kind": "foreshadowing", "host": "rokusan", "id": None,
          "fields": {"id": "fs-rokusan-timetable", "label": "汽車の時間表", "keywords": ["時間"], "state": "open",
                     "plantedScene": 4, "resolvedScene": None, "note": "", "status": "confirmed"}}
    st, body = _req(server, "POST", "/api/ops", {"ops": [op]}, _origin(server))
    assert st == 200 and json.loads(body)["ok"], body
    assert "fs-rokusan-timetable" in ledger.read_text(encoding="utf-8")
    st, page = _req(server, "GET", "/")
    s2 = re.search(r'<section id="s2">.*?</section>', page, re.S).group(0)
    assert "汽車の時間表" in s2  # regenerated reading tab shows the new thread
    # static build from the saved ledger shows it too
    assert "汽車の時間表" in bv.build(WORK, ledger_path=ledger, stale_scenes=5)


def test_server_rejects_invalid_and_foreign_requests(server, ledger):
    before = ledger.read_bytes()
    bad = {"op": "upsert", "kind": "character", "id": "keisan", "fields": {"name": ""}}
    st, body = _req(server, "POST", "/api/ops", {"ops": [bad]}, _origin(server))
    assert st == 400 and not json.loads(body)["ok"]
    ok = {"op": "upsert", "kind": "character", "id": "gejo", "fields": {"summary": "x"}}
    st, _ = _req(server, "POST", "/api/ops", {"ops": [ok]},
                 {"Origin": "http://evil.example", "Content-Type": "application/json"})
    assert st == 403
    st, _ = _req(server, "POST", "/api/ops", {"ops": [ok]}, {"Content-Type": "application/json"})
    assert st == 403  # no Origin
    st, _ = _req(server, "POST", "/api/ops", {"ops": [ok]}, {**_origin(server), "Content-Type": "text/plain"})
    assert st == 415
    st, _ = _req(server, "GET", "/", headers={"Host": "attacker.test"})
    assert st == 403
    assert ledger.read_bytes() == before


@pytest.mark.parametrize("broken", ["characters: [\n  - : :\n", "- a\n- b\n"])
def test_server_broken_ledger_returns_json_500(server, ledger, broken):
    ledger.write_text(broken, encoding="utf-8")
    before = ledger.read_bytes()
    op = {"op": "upsert", "kind": "character", "id": "gejo", "fields": {"summary": "x"}}
    st, body = _req(server, "POST", "/api/ops", {"ops": [op]}, _origin(server))
    j = json.loads(body)
    assert st == 500 and j["ok"] is False and len(j["errors"]) >= 1, body
    st, body = _req(server, "POST", "/api/dryrun", {"item": "item-watch", "fromScene": 20}, _origin(server))
    j = json.loads(body)
    assert st == 500 and j["ok"] is False and len(j["errors"]) >= 1, body
    assert ledger.read_bytes() == before


def test_cli_build_matches_build_viewer(tmp_path, capsys):
    out = tmp_path / "v.html"
    assert viewer_cli.main(["build", WORK, str(out), "--ledger", str(SAMPLE)]) == 0
    assert out.read_text(encoding="utf-8") == bv.build(WORK, ledger_path=SAMPLE, stale_scenes=5)


def test_editor_reload_restore_and_annext_wrap():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not available")
    page = bv.build(WORK, ledger_path=SAMPLE, stale_scenes=5, editable=True)
    js = re.findall(r"<script>(.*?)</script>", page, re.S)[0]
    ed_data = json.loads(re.search(r'<script type="application/json" id="ed-data">(.*?)</script>', page, re.S).group(1))

    runner = r"""
const vm = require('vm');
const input = JSON.parse(require('fs').readFileSync(0, 'utf8'));

function makeClassList(initial) {
  const set = new Set(initial || []);
  return {
    add: (...xs) => xs.forEach(x => set.add(x)),
    remove: (...xs) => xs.forEach(x => set.delete(x)),
    toggle: (x, force) => {
      if (force === undefined) { if (set.has(x)) set.delete(x); else set.add(x); }
      else if (force) set.add(x);
      else set.delete(x);
    },
    contains: x => set.has(x),
  };
}

function makeStorage(seed) {
  const m = Object.assign({}, seed || {});
  return {
    getItem: k => (Object.prototype.hasOwnProperty.call(m, k) ? m[k] : null),
    setItem: (k, v) => { m[k] = String(v); },
    removeItem: k => { delete m[k]; },
    dump: () => Object.assign({}, m),
  };
}

function boot(edDataObj, storage, fieldOverrides, fetchResp) {
  const sections = ['s1', 's2', 's3', 's4'].map((id, idx) => ({
    id, classList: makeClassList(idx === 0 ? ['on'] : []),
  }));
  const navBtns = ['s1', 's2', 's3', 's4'].map((tab, idx) => ({
    dataset: { tab }, classList: makeClassList(idx === 0 ? ['on'] : []),
  }));
  const modeBtns = ['led', 'ann'].map((m, idx) => ({
    dataset: { m }, classList: makeClassList(idx === 0 ? ['primary'] : []),
  }));
  const els = {
    'ed-data': { textContent: JSON.stringify(edDataObj) },
    'ed-msg': { textContent: '', className: 'ed-msg', scrollIntoView() {} },
    'ed-q': { value: '' },
    'ed-items': { innerHTML: '' },
    'ed-form': { innerHTML: '' },
    'ed-grid': { style: { display: '' } },
    'an-grid': { style: { display: 'none' } },
    'ed-del': { textContent: '削除' },
    'dr-data': { textContent: JSON.stringify({ nScenes: 40, items: [], kindLabel: {}, relationLabel: {} }) },
    'dr-item': { innerHTML: '' },
  };
  let reloaded = false;
  const document = {
    addEventListener() {},
    getElementById(id) {
      if (els[id]) return els[id];
      if (id.startsWith('f-') && fieldOverrides && Object.prototype.hasOwnProperty.call(fieldOverrides, id.slice(2))) {
        return { value: fieldOverrides[id.slice(2)] };
      }
      return null;
    },
    querySelector(sel) {
      if (sel === 'nav button[data-tab="s4"]') return navBtns[3];
      return null;
    },
    querySelectorAll(sel) {
      if (sel === 'section') return sections;
      if (sel === 'nav button') return navBtns;
      if (sel === '#ed-mode button') return modeBtns;
      return [];
    },
  };
  const ctx = {
    document,
    sessionStorage: storage,
    location: { protocol: 'http:', hostname: '127.0.0.1', reload() { reloaded = true; } },
    history: { scrollRestoration: 'auto' },
    innerHeight: 800,
    scrollY: 0,
    scrollTo() {},
    addEventListener() {},
    getSelection() { return null; },
    fetch: () => Promise.resolve({ json: () => Promise.resolve(fetchResp || { ok: true, cautions: [] }) }),
  };
  ctx.window = ctx;
  vm.createContext(ctx);
  vm.runInContext(input.js, ctx);
  return {
    ctx, els, sections,
    isReloaded: () => reloaded,
    activeTab: () => (sections.find(s => s.classList.contains('on')) || {}).id || null,
  };
}

async function run() {
  // 1. Existing entry save -> reload restores entry form
  const st1 = makeStorage();
  const a1 = boot(input.edData, st1, { name: '阿蘇山と噴火口', category: 'location', summary: '更新', aliases: '', relatedCharacterIds: '', status: 'confirmed', fsmode: 'none' });
  a1.ctx.edOpen('entry', 'loc-aso', '');
  a1.ctx.edSave({ preventDefault() {} });
  await new Promise(r => setImmediate(r));
  const b1 = boot(input.edData, st1);

  // 2. New character with blank id -> cautions auto id restores form after reload
  const st2 = makeStorage();
  const a2 = boot(input.edData, st2, { id: '', name: '新キャラA', role: '', summary: '', aliases: '', pronouns: '', status: 'confirmed' }, { ok: true, cautions: ['id は p01 にしました（自動）'] });
  a2.ctx.edNew('character');
  a2.ctx.edSave({ preventDefault() {} });
  await new Promise(r => setImmediate(r));
  const ed2 = JSON.parse(JSON.stringify(input.edData));
  ed2.characters.push({ id: 'p01', name: '新キャラA', role: '', summary: '', aliases: [], pronouns: [], status: 'confirmed', foreshadowings: [] });
  const b2 = boot(ed2, st2);

  // 3. New character with blank id and no id in cautions -> fallback by name
  const st3 = makeStorage();
  const a3 = boot(input.edData, st3, { id: '', name: '新キャラB', role: '', summary: '', aliases: '', pronouns: '', status: 'confirmed' }, { ok: true, cautions: [] });
  a3.ctx.edNew('character');
  a3.ctx.edSave({ preventDefault() {} });
  await new Promise(r => setImmediate(r));
  const ed3 = JSON.parse(JSON.stringify(input.edData));
  ed3.characters.push({ id: 'p02', name: '新キャラB', role: '', summary: '', aliases: [], pronouns: [], status: 'confirmed', foreshadowings: [] });
  const b3 = boot(ed3, st3);

  // 4. Delete -> reload clears edOpen and does not crash
  const st4 = makeStorage();
  const a4 = boot(input.edData, st4);
  a4.ctx.edOpen('character', 'gejo', '');
  a4.ctx.edDelete();
  a4.ctx.edDelete();
  await new Promise(r => setImmediate(r));
  const ed4 = JSON.parse(JSON.stringify(input.edData));
  ed4.characters = ed4.characters.filter(c => c.id !== 'gejo');
  const b4 = boot(ed4, st4);

  // 5. Stale edOpen pointing to deleted id -> safe fallback
  const st5 = makeStorage({ edOpen: JSON.stringify({ kind: 'character', id: 'gejo', host: '', name: '下女' }) });
  const b5 = boot(ed4, st5);

  // 6. anNext(n) wraps around 0..n-1 when no pending scene after n
  const ed6 = JSON.parse(JSON.stringify(input.edData));
  ed6.annot = {
    people: [],
    scenes: [1, 2, 3, 4].map(n => ({ n, head: 'h' + n, present: [], quoted: [], single: [], counts: {}, moves: [], movesExtra: [] })),
  };
  ed6.sceneAnnotations = [
    { scene: 1, present: [], moves: [] },
    { scene: 3, present: [], moves: [] },
    { scene: 4, present: [], moves: [] },
  ];
  const a6 = boot(ed6, makeStorage());
  const nextFrom3Wrap = a6.ctx.anNext(3); // 4 is done, wraps to 2
  const nextFrom1Forward = a6.ctx.anNext(1); // 2 is pending
  ed6.sceneAnnotations.push({ scene: 2, present: [], moves: [] });
  const a6All = boot(ed6, makeStorage());
  const nextAllDone = a6All.ctx.anNext(3); // nothing pending -> stays 3

  process.stdout.write(JSON.stringify({
    s1: { reloaded: a1.isReloaded(), tab: b1.activeTab(), edCur: b1.ctx.edCur, msg: b1.els['ed-msg'].textContent, leftover: st1.getItem('edOpen') },
    s2: { reloaded: a2.isReloaded(), tab: b2.activeTab(), edCur: b2.ctx.edCur, form: b2.els['ed-form'].innerHTML },
    s3: { reloaded: a3.isReloaded(), tab: b3.activeTab(), edCur: b3.ctx.edCur, form: b3.els['ed-form'].innerHTML },
    s4: { reloaded: a4.isReloaded(), tab: b4.activeTab(), edCur: b4.ctx.edCur, msg: b4.els['ed-msg'].textContent, leftover: st4.getItem('edOpen') },
    s5: { edCur: b5.ctx.edCur },
    s6: { nextFrom3Wrap, nextFrom1Forward, nextAllDone },
  }));
}
run().catch(e => { console.error(e); process.exit(1); });
"""
    r = subprocess.run(
        [node, "-e", runner],
        input=json.dumps({"js": js, "edData": ed_data}, ensure_ascii=False),
        capture_output=True, text=True, encoding="utf-8",
    )
    assert r.returncode == 0, r.stderr
    res = json.loads(r.stdout)

    assert res["s1"]["reloaded"] is True
    assert res["s1"]["tab"] == "s4"
    assert res["s1"]["edCur"] == {"kind": "entry", "id": "loc-aso", "host": ""}
    assert "保存しました" in res["s1"]["msg"]
    assert res["s1"]["leftover"] is None

    assert res["s2"]["reloaded"] is True
    assert res["s2"]["tab"] == "s4"
    assert res["s2"]["edCur"] == {"kind": "character", "id": "p01", "host": ""}
    assert "人物：新キャラA" in res["s2"]["form"]

    assert res["s3"]["reloaded"] is True
    assert res["s3"]["tab"] == "s4"
    assert res["s3"]["edCur"] == {"kind": "character", "id": "p02", "host": ""}
    assert "人物：新キャラB" in res["s3"]["form"]

    assert res["s4"]["reloaded"] is True
    assert res["s4"]["tab"] == "s4"
    assert res["s4"]["edCur"] is None
    assert "削除しました：gejo" in res["s4"]["msg"]
    assert res["s4"]["leftover"] is None

    assert res["s5"]["edCur"] is None

    assert res["s6"]["nextFrom3Wrap"] == "s:2"
    assert res["s6"]["nextFrom1Forward"] == "s:2"
    assert res["s6"]["nextAllDone"] == "s:3"

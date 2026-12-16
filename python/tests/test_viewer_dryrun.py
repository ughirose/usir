"""Dry-Run stage 2 (reshaped): read-only impact tab on `viewer_cli.py serve` + the three silent gaps (Case A/B/C).

Data: public text 000148_000751 and docs/viewer/sample_nihyakutoka_ledger.yaml only (copied to tmp before edits).
"""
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
import dryrun_impact as di  # noqa: E402
import ledger_edit as le  # noqa: E402
import ledger_structure as ls  # noqa: E402
import viewer_cli  # noqa: E402

WORK = "000148_000751"
SAMPLE = ROOT / "docs" / "viewer" / "sample_nihyakutoka_ledger.yaml"
JUDGMENT = ("矛盾", "エラー", "違反", "警告", "破綻", "修正案", "書き直し", "不整合")
FORBIDDEN_PAGE = ["⚠", "🚨", "❗", "warning", "danger", "alert(", "http://", "https://"]
LOC_ASO_DEPENDENTS = {"fs-rokusan-nail", "fs-gejo-oyama", "item-watch", "motif-yona", "item-umbrella",
                      "item-handkerchief"}


@pytest.fixture()
def ledger(tmp_path):
    p = tmp_path / "characters.yaml"
    shutil.copy(SAMPLE, p)
    return p


def _apply(path, ops):
    doc = le.load_ledger_doc(path)
    res = le.apply_ops(doc, ops, 40)
    return doc, res


def _no_judgment(texts):
    for t in texts:
        for w in JUDGMENT:
            assert w not in t, (w, t)


# ---------------------------------------------------------------- Case B: status demotion

def test_case_b_status_demotion_reports_depends_refs(ledger):
    doc, res = _apply(ledger, [{"op": "upsert", "kind": "entry", "id": "loc-aso", "fields": {"status": "candidate"}}])
    assert res["ok"]
    joined = "\n".join(res["warnings"])
    assert "loc-aso" in joined
    for dep in LOC_ASO_DEPENDENTS:
        assert dep in joined, dep
    _no_judgment(res["warnings"])
    # the demotion itself is still applied (notice only)
    le.save_ledger_doc(ledger, doc)
    loaded = di.load_dryrun_ledger(ledger)
    assert "loc-aso" not in loaded["nodes"]


def test_case_b_character_demotion_covers_its_foreshadowings(ledger):
    # gejo hosts fs-gejo-oyama, which motif-yona depends on
    _, res = _apply(ledger, [{"op": "upsert", "kind": "character", "id": "gejo", "fields": {"status": "rejected"}}])
    assert res["ok"]
    joined = "\n".join(res["warnings"])
    assert "fs-gejo-oyama" in joined and "motif-yona" in joined


def test_case_b_foreshadowing_demotion(ledger):
    _, res = _apply(ledger, [{"op": "upsert", "kind": "foreshadowing", "host": "keisan", "id": "fs-keisan-tofuya",
                              "fields": {"status": "candidate"}}])
    assert res["ok"]
    assert any("fs-keisan-tofuya" in w and "fs-keisan-kazoku" in w for w in res["warnings"])


def test_case_b_no_notice_when_unreferenced_or_still_confirmed(ledger):
    _, res = _apply(ledger, [{"op": "upsert", "kind": "entry", "id": "loc-onsen", "fields": {"status": "candidate"}}])
    assert res["ok"] and res["warnings"] == []
    _, res = _apply(ledger, [{"op": "upsert", "kind": "entry", "id": "loc-aso", "fields": {"status": "confirmed"}}])
    assert res["ok"] and res["warnings"] == []


# ---------------------------------------------------------------- Case C: resolvedScene before intervals / premises

def test_case_c_resolved_scene_before_intervals_and_premises(ledger):
    before = yaml.safe_load(ledger.read_text(encoding="utf-8"))
    doc, res = _apply(ledger, [{"op": "upsert", "kind": "foreshadowing", "host": "keisan", "id": "fs-keisan-tofuya",
                                "fields": {"state": "resolved", "resolvedScene": 20}}])
    assert res["ok"]
    joined = "\n".join(res["warnings"])
    assert "fs-keisan-tofuya" in joined and "20" in joined
    assert "主義維持・表明" in joined and "2〜40" in joined       # stateInterval 2..40
    assert "27" in joined and "39" in joined                  # premises after scene 20
    _no_judgment(res["warnings"])
    # nothing is changed automatically
    fs_before = before["characters"][0]["foreshadowings"][0]
    fs_after = doc.data["characters"][0]["foreshadowings"][0]
    assert fs_after["stateIntervals"] == fs_before["stateIntervals"]
    assert fs_after["scenePremises"] == fs_before["scenePremises"]


def test_case_c_entry_foreshadowing_uses_entry_metadata(ledger):
    _, res = _apply(ledger, [{"op": "upsert", "kind": "entry", "id": "item-watch",
                              "fields": {"foreshadowing": {"state": "resolved", "resolvedScene": 30}}}])
    assert res["ok"], res
    # item-watch: plantedScene 28; entry-level stateIntervals end open (toScene null)
    assert any("item-watch" in w and "30" in w and "末尾" in w for w in res["warnings"])


def test_case_c_no_notice_when_resolved_scene_covers_everything_or_unchanged(ledger):
    _, res = _apply(ledger, [{"op": "upsert", "kind": "foreshadowing", "host": "keisan", "id": "fs-keisan-tofuya",
                              "fields": {"state": "resolved", "resolvedScene": 40}}])
    assert res["ok"] and res["warnings"] == []
    # fs-keisan-kazoku already has resolvedScene 40: re-saving the same value gives no notice
    _, res = _apply(ledger, [{"op": "upsert", "kind": "foreshadowing", "host": "keisan", "id": "fs-keisan-kazoku",
                              "fields": {"resolvedScene": 40, "state": "resolved"}}])
    assert res["ok"] and res["warnings"] == []


# ---------------------------------------------------------------- Case A: CLI text shows excluded references

def test_case_a_text_output_lists_excluded_depends_on(ledger):
    doc, res = _apply(ledger, [{"op": "delete", "kind": "entry", "id": "loc-aso"}])
    assert res["ok"]
    le.save_ledger_doc(ledger, doc)
    loaded = di.load_dryrun_ledger(ledger)
    text, scenes = di.load_work_scenes(WORK)
    r = di.simulate_dryrun(loaded, scenes, text, "item-watch", 20)
    assert len([w for w in r["warnings"] if "loc-aso" in w]) == 6
    txt = di.format_dryrun_text(r)
    assert "loc-aso" in txt
    assert "台帳読み込み時に除外した記述（6 件）" in txt
    _no_judgment([txt])


def test_case_a_text_output_unchanged_without_load_notes():
    loaded = di.load_dryrun_ledger(SAMPLE)
    assert loaded["warnings"] == []
    text, scenes = di.load_work_scenes(WORK)
    r = di.simulate_dryrun(loaded, scenes, text, "item-watch", 20)
    assert "台帳読み込み時に除外した記述" not in di.format_dryrun_text(r)


# ---------------------------------------------------------------- page (s5 tab)

def _section(page, sid):
    return re.search(rf'<section id="{sid}"[^>]*>.*?</section>', page, re.S).group(0)


def test_static_build_has_no_dryrun_tab():
    page = bv.build(WORK, ledger_path=SAMPLE, stale_scenes=5)
    assert 'data-tab="s5"' not in page and "dr-data" not in page


def test_editable_build_has_dryrun_tab_once_and_reading_tabs_unchanged():
    page = bv.build(WORK, ledger_path=SAMPLE, stale_scenes=5, editable=True)
    assert page.count('<button data-tab="s5"') == 1 and page.count('<section id="s5">') == 1
    assert page.index('data-tab="s4"') < page.index('data-tab="s5"')
    for w in FORBIDDEN_PAGE:
        assert w not in page, w
    _no_judgment([_section(page, "s5")])
    static = bv.build(WORK, ledger_path=SAMPLE, stale_scenes=5)
    for sid in ("s1", "s2", "s3"):
        assert _section(page, sid) == _section(static, sid)
    node = shutil.which("node")
    if node:
        js = re.findall(r"<script>(.*?)</script>", page, re.S)
        assert len(js) == 1
        r = subprocess.run([node, "-e", "new Function(require('fs').readFileSync(0,'utf8'))"], input=js[0],
                           capture_output=True, text=True, encoding="utf-8")
        assert r.returncode == 0, r.stderr


def test_dryrun_payload_lists_confirmed_items_with_counts():
    page = bv.build(WORK, ledger_path=SAMPLE, stale_scenes=5, editable=True)
    payload = json.loads(re.search(r'<script type="application/json" id="dr-data">(.*?)</script>', page, re.S).group(1))
    assert payload["nScenes"] == 40
    items = {i["id"]: i for i in payload["items"]}
    assert set(items) == set(di.load_dryrun_ledger(SAMPLE)["nodes"])
    assert "char-candidate-dummy" not in items
    assert items["loc-aso"]["dependents"] == 6 and items["loc-aso"]["premises"] == 3
    assert items["motif-kajiya"]["dependents"] == 0 and items["motif-kajiya"]["premises"] == 0


def test_dr_edit_switches_from_annotation_mode_to_ledger_mode():
    page = bv.build(WORK, ledger_path=SAMPLE, stale_scenes=5, editable=True)
    js_blocks = re.findall(r"<script>(.*?)</script>", page, re.S)
    assert len(js_blocks) == 1
    js = js_blocks[0]
    m_dr = re.search(r"function drEdit\([^)]*\)\{([^}]*)\}", js)
    assert m_dr, "drEdit not found in editable page script"
    body = m_dr.group(1)
    assert "edMode('led')" in body and "edOpen(" in body
    assert body.index("edMode('led')") < body.index("edOpen(")

    node = shutil.which("node")
    if not node:
        pytest.skip("node is not available")
    ed_data = re.search(r'<script type="application/json" id="ed-data">(.*?)</script>', page, re.S).group(1)
    dr_data = re.search(r'<script type="application/json" id="dr-data">(.*?)</script>', page, re.S).group(1)
    runner = r"""
const fs = require('fs');
const vm = require('vm');
const input = JSON.parse(fs.readFileSync(0, 'utf8'));

function makeClassList(init) {
  const set = new Set(init || []);
  return {
    toggle(name, force) {
      if (force === undefined) {
        if (set.has(name)) { set.delete(name); return false; }
        set.add(name); return true;
      }
      if (force) set.add(name); else set.delete(name);
      return !!force;
    },
    contains(name) { return set.has(name); },
  };
}

function makeEl(id, extra) {
  return Object.assign({
    id: id || '',
    innerHTML: '',
    textContent: '',
    value: '',
    checked: false,
    disabled: false,
    className: '',
    dataset: {},
    style: { display: '' },
    classList: makeClassList(),
    scrollIntoView() {},
    getBoundingClientRect() { return { top: 0 }; },
  }, extra || {});
}

function boot(initStorage) {
  const store = new Map(Object.entries(initStorage || {}));
  const sessionStorage = {
    getItem(k) { return store.has(k) ? store.get(k) : null; },
    setItem(k, v) { store.set(k, String(v)); },
    removeItem(k) { store.delete(k); },
  };
  const sections = ['s1', 's2', 's3', 's4', 's5'].map(id =>
    makeEl(id, { classList: makeClassList(id === 's1' ? ['on'] : []) })
  );
  const byTab = Object.fromEntries(sections.map(s => [s.id, s]));
  const navBtns = ['s1', 's2', 's3', 's4', 's5'].map(id =>
    makeEl('', { dataset: { tab: id }, classList: makeClassList(id === 's1' ? ['on'] : []) })
  );
  const modeBtns = [
    makeEl('', { dataset: { m: 'led' }, classList: makeClassList(['primary']) }),
    makeEl('', { dataset: { m: 'ann' } }),
  ];
  const els = Object.assign({}, byTab, {
    'ed-data': makeEl('ed-data', { textContent: input.edData }),
    'dr-data': makeEl('dr-data', { textContent: input.drData }),
    'ed-grid': makeEl('ed-grid', { style: { display: '' } }),
    'an-grid': makeEl('an-grid', { style: { display: 'none' } }),
    'ed-q': makeEl('ed-q'),
    'ed-items': makeEl('ed-items'),
    'ed-form': makeEl('ed-form'),
    'ed-msg': makeEl('ed-msg'),
    'an-q': makeEl('an-q'),
    'an-open': makeEl('an-open'),
    'an-items': makeEl('an-items'),
    'an-form': makeEl('an-form'),
    'dr-item': makeEl('dr-item'),
    'dr-from': makeEl('dr-from', { value: '1' }),
    'dr-to': makeEl('dr-to'),
    'dr-hops': makeEl('dr-hops', { value: '3' }),
    'dr-run': makeEl('dr-run'),
    'dr-msg': makeEl('dr-msg'),
    'dr-out': makeEl('dr-out'),
  });
  const focusLog = [];
  const document = {
    documentElement: { style: { setProperty() {} } },
    addEventListener() {},
    getElementById(id) { return Object.prototype.hasOwnProperty.call(els, id) ? els[id] : null; },
    querySelector(sel) {
      if (sel === 'section.on') return sections.find(s => s.classList.contains('on')) || null;
      const m = /^nav button\[data-tab="([^"]+)"\]$/.exec(sel);
      if (m) return navBtns.find(b => b.dataset.tab === m[1]) || null;
      if (sel === '#ed-form input:not([readonly]),#ed-form textarea') {
        return {
          focus() {
            focusLog.push({
              s4On: byTab.s4.classList.contains('on'),
              edGridDisplay: els['ed-grid'].style.display,
              anGridDisplay: els['an-grid'].style.display,
              edMode: sessionStorage.getItem('edMode'),
            });
          },
        };
      }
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
    sessionStorage,
    location: { protocol: 'http:', hostname: '127.0.0.1' },
    history: { scrollRestoration: 'auto' },
    innerHeight: 800,
    scrollY: 0,
    scrollTo() {},
    addEventListener() {},
    getSelection() { return null; },
  };
  ctx.window = ctx;
  vm.createContext(ctx);
  vm.runInContext(input.js, ctx);
  const snap = () => ({
    activeTab: (sections.find(s => s.classList.contains('on')) || {}).id || null,
    activeNav: (navBtns.find(b => b.classList.contains('on')) || { dataset: {} }).dataset.tab || null,
    ledPrimary: modeBtns[0].classList.contains('primary'),
    annPrimary: modeBtns[1].classList.contains('primary'),
    edGridDisplay: els['ed-grid'].style.display,
    anGridDisplay: els['an-grid'].style.display,
    storedMode: sessionStorage.getItem('edMode'),
    edCur: ctx.edCur,
    anCur: ctx.anCur,
    edFormHtml: els['ed-form'].innerHTML,
    focusLog: focusLog.slice(),
  });
  return { ctx, navBtns, snap };
}

// Scenario 1: edMode('ann') + open scene, switch to s5, call drEdit for entry
const a = boot({});
a.ctx.tab('s4', a.navBtns[3]);
a.ctx.edMode('ann');
a.ctx.anOpen('s', '1');
a.ctx.tab('s5', a.navBtns[4]);
const beforeEntry = a.snap();
a.ctx.drEdit('entry', 'loc-aso', '');
const afterEntry = a.snap();

// Scenario 2: back to edMode('ann'), switch to s5, call drEdit for foreshadowing
a.ctx.edMode('ann');
a.ctx.tab('s5', a.navBtns[4]);
a.ctx.drEdit('foreshadowing', 'fs-keisan-tofuya', 'keisan');
const afterFs = a.snap();

// Scenario 3: reload with sessionStorage.edMode === 'ann' persisted, switch to s5, call drEdit for character
const b = boot({ edMode: 'ann' });
const afterReload = b.snap();
b.ctx.tab('s5', b.navBtns[4]);
b.ctx.drEdit('character', 'keisan', '');
const afterChar = b.snap();

process.stdout.write(JSON.stringify({ beforeEntry, afterEntry, afterFs, afterReload, afterChar }));
"""
    r = subprocess.run(
        [node, "-e", runner],
        input=json.dumps({"js": js, "edData": ed_data, "drData": dr_data}, ensure_ascii=False),
        capture_output=True, text=True, encoding="utf-8",
    )
    assert r.returncode == 0, r.stderr
    res = json.loads(r.stdout)

    before = res["beforeEntry"]
    assert before["activeTab"] == "s5"
    assert before["edGridDisplay"] == "none" and before["anGridDisplay"] == ""
    assert before["storedMode"] == "ann" and before["anCur"] == {"kind": "s", "id": "1"}

    ae = res["afterEntry"]
    assert ae["activeTab"] == "s4" and ae["activeNav"] == "s4"
    assert ae["ledPrimary"] is True and ae["annPrimary"] is False
    assert ae["edGridDisplay"] == "" and ae["anGridDisplay"] == "none"
    assert ae["storedMode"] == "led" and ae["anCur"] is None
    assert ae["edCur"] == {"kind": "entry", "id": "loc-aso", "host": ""}
    assert "設定項目：阿蘇山と噴火口" in ae["edFormHtml"] and 'value="loc-aso"' in ae["edFormHtml"]
    assert ae["focusLog"][-1] == {"s4On": True, "edGridDisplay": "", "anGridDisplay": "none", "edMode": "led"}

    af = res["afterFs"]
    assert af["activeTab"] == "s4" and af["edGridDisplay"] == "" and af["anGridDisplay"] == "none"
    assert af["storedMode"] == "led"
    assert af["edCur"] == {"kind": "foreshadowing", "id": "fs-keisan-tofuya", "host": "keisan"}
    assert "伏線：圭さんの豆腐屋主義" in af["edFormHtml"] and 'value="fs-keisan-tofuya"' in af["edFormHtml"]
    assert af["focusLog"][-1] == {"s4On": True, "edGridDisplay": "", "anGridDisplay": "none", "edMode": "led"}

    ar = res["afterReload"]
    assert ar["edGridDisplay"] == "none" and ar["anGridDisplay"] == "" and ar["storedMode"] == "ann"
    ac = res["afterChar"]
    assert ac["activeTab"] == "s4" and ac["activeNav"] == "s4"
    assert ac["ledPrimary"] is True and ac["annPrimary"] is False
    assert ac["edGridDisplay"] == "" and ac["anGridDisplay"] == "none"
    assert ac["storedMode"] == "led"
    assert ac["edCur"] == {"kind": "character", "id": "keisan", "host": ""}
    assert "人物：圭さん" in ac["edFormHtml"] and 'value="keisan"' in ac["edFormHtml"]
    assert ac["focusLog"][-1] == {"s4On": True, "edGridDisplay": "", "anGridDisplay": "none", "edMode": "led"}


# ---------------------------------------------------------------- server API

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


def test_api_dryrun_matches_direct_simulation_and_coverage(server, ledger):
    st, body = _req(server, "POST", "/api/dryrun", {"item": "item-watch", "fromScene": 20}, _origin(server))
    assert st == 200, body
    j = json.loads(body)
    assert j["ok"]
    loaded = di.load_dryrun_ledger(SAMPLE)
    text, scenes = di.load_work_scenes(WORK)
    direct = di.simulate_dryrun(loaded, scenes, text, "item-watch", 20)
    assert j["result"] == json.loads(json.dumps(direct, ensure_ascii=False))  # judgment logic unchanged
    assert j["result"]["impactedSceneCount"] == 9
    struct = ls.analyze_ledger_structure(loaded, scenes=scenes, text=text)["lists"]["scenesWithoutPremises"]
    assert j["coverage"] == {"covered": struct["coveredSceneCount"], "total": 40, "uncovered": struct["scenes"]}
    assert j["coverage"]["covered"] == 29 and len(j["coverage"]["uncovered"]) == 11
    assert j["excludedDeps"] == [] and j["otherLoadNotes"] == []
    assert j["metadataMissing"] is False


def test_api_dryrun_options_and_metadata_missing(server):
    st, body = _req(server, "POST", "/api/dryrun",
                    {"item": "motif-kajiya", "fromScene": 5, "toScene": 30, "maxHops": 1}, _origin(server))
    j = json.loads(body)
    assert st == 200 and j["ok"]
    assert j["metadataMissing"] is True
    assert j["result"]["window"] == {"fromScene": 5, "toScene": 30, "totalScenes": 40}
    assert j["result"]["maxHops"] == 1


def test_api_dryrun_follows_ledger_edits(server, ledger):
    op = {"op": "upsert", "kind": "entry", "id": "loc-aso", "fields": {"status": "candidate"}}
    st, body = _req(server, "POST", "/api/ops", {"ops": [op]}, _origin(server))
    assert st == 200 and json.loads(body)["cautions"], body  # Case B notice reaches the page
    st, body = _req(server, "POST", "/api/dryrun", {"item": "item-watch", "fromScene": 20}, _origin(server))
    j = json.loads(body)
    assert st == 200 and j["ok"]
    assert len(j["excludedDeps"]) == 6 and all("loc-aso" in x for x in j["excludedDeps"])
    st, page = _req(server, "GET", "/")
    payload = json.loads(re.search(r'<script type="application/json" id="dr-data">(.*?)</script>', page, re.S).group(1))
    assert "loc-aso" not in {i["id"] for i in payload["items"]}


def test_api_dryrun_is_read_only(server, ledger):
    before = ledger.read_bytes()
    st, _ = _req(server, "POST", "/api/dryrun", {"item": "loc-aso", "fromScene": 8}, _origin(server))
    assert st == 200
    assert ledger.read_bytes() == before
    assert not ledger.with_name(ledger.name + ".bak").exists()
    assert sorted(p.name for p in ledger.parent.iterdir()) == ["characters.yaml"]


@pytest.mark.parametrize("body,needle", [
    ({"item": "no-such-item", "fromScene": 1}, "no-such-item"),
    ({"item": "loc-aso", "fromScene": 0}, "fromScene"),
    ({"item": "loc-aso", "fromScene": 41}, "fromScene"),
    ({"item": "loc-aso", "fromScene": 10, "toScene": 5}, "toScene"),
    ({"item": "loc-aso", "fromScene": 1, "maxHops": 9}, "maxHops"),
    ({"item": "char-candidate-dummy", "fromScene": 1}, "char-candidate-dummy"),
    ({"fromScene": 1}, "item"),
])
def test_api_dryrun_rejects_bad_input(server, body, needle):
    st, resp = _req(server, "POST", "/api/dryrun", body, _origin(server))
    j = json.loads(resp)
    assert st == 400 and not j["ok"]
    assert any(needle in e for e in j["errors"]), j


def test_api_dryrun_refuses_foreign_requests(server):
    body = {"item": "loc-aso", "fromScene": 8}
    st, _ = _req(server, "POST", "/api/dryrun", body, {"Origin": "http://evil.example", "Content-Type": "application/json"})
    assert st == 403
    st, _ = _req(server, "POST", "/api/dryrun", body, {"Content-Type": "application/json"})
    assert st == 403
    st, _ = _req(server, "POST", "/api/dryrun", body, {**_origin(server), "Content-Type": "text/plain"})
    assert st == 415
    st, _ = _req(server, "POST", "/api/nothing", body, _origin(server))
    assert st == 404

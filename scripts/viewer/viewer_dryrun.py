"""Read-only 「影響試算」 tab (s5) for the viewer, only when served by `viewer_cli.py serve`.

`build_payload(ledger_path, n_scenes)` lists the confirmed items the Dry-Run can use, with the number of dependsOn
entries pointing at each item and its own scenePremises, so an item without Dry-Run metadata is visible before running.
`inject_dryrun(page, payload)` adds the tab after the edit tab (viewer_editor). The tab POSTs to `/api/dryrun`
(viewer_cli.run_dryrun), which runs dryrun_impact.simulate_dryrun / ledger_structure.analyze_ledger_structure as they
are and writes nothing. Each result starts with what the ledger covers (scenes with premises, dependsOn entries left
out at load). Ledger changes go through the edit tab; this tab only links to it. The static page is not touched.
"""
from __future__ import annotations

import json
from pathlib import Path

import dryrun_impact

DRYRUN_CSS = """
.dr-panel{display:flex;flex-wrap:wrap;gap:10px 14px;align-items:flex-end;background:var(--card);border:1px solid var(--line);border-radius:8px;padding:10px 14px;margin:8px 0}
.dr-panel label{display:flex;flex-direction:column;gap:3px;font-size:.82rem;color:var(--strong);font-weight:600}
.dr-panel select,.dr-panel input{font:inherit;font-size:.95rem;padding:6px 8px;border:1px solid var(--ctl-line);border-radius:6px;background:var(--ctl-bg);color:var(--fg)}
.dr-panel input{width:7.5em}.dr-panel label{min-width:0;max-width:100%}.dr-panel select{width:100%;max-width:30em;min-width:0}
.dr-box{background:var(--box);border:1px dashed var(--dash);border-radius:8px;padding:6px 14px;margin:10px 0;font-size:.9rem}
.dr-box ul,.dr-sec ul{margin:4px 0;padding-left:1.3em}.dr-box li,.dr-sec li{margin:3px 0}
.dr-sec{margin:14px 0}.dr-sec h3,.dr-box h3{font:600 .98rem "Yu Mincho",serif;margin:8px 0 6px}
.dr-card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:8px 12px;margin:8px 0}
.dr-why{font-size:.84rem;color:var(--muted);margin-left:6px}
.dr-ex{margin:5px 0 0;font-size:.92rem;line-height:1.8}.dr-hit{background:var(--mark);color:var(--mark-fg);padding:0 1px}
.dr-small{padding:2px 9px;font-size:.8rem;margin-left:6px}
.dr-order{display:flex;gap:6px;flex-wrap:wrap;margin:6px 0}.dr-order .on{background:var(--on-bg);color:var(--on-fg);border-color:var(--on-bg)}
.dr-grp{font-size:.86rem;color:var(--strong);font-weight:600;margin:14px 0 2px;border-bottom:1px solid var(--line)}
table.dr-t{border-collapse:collapse;width:100%;font-size:.86rem}table.dr-t th,table.dr-t td{border:1px solid var(--line);padding:4px 6px;text-align:left;vertical-align:top}
@media (max-width:600px){table.dr-t{display:block;overflow-x:auto}.dr-t th,.dr-t td{min-width:6em}}
@media print{section#s5,nav button[data-tab="s5"]{display:none!important}}
"""

DRYRUN_SECTION = """<section id="s5"><p class="note">台帳の確定項目（confirmed）だけを使い、ある項目を指定した場面から変えたと仮定したときに、台帳に登録された依存関係（dependsOn）・場面前提（scenePremises）・語句一致でつながる場面を一覧にします。結果は台帳に登録されている範囲の一致・前提であり、台帳に無い関係は含みません。この画面は台帳を書き換えません。台帳を直すときは「編集」タブを使ってください。</p>
<div class="dr-panel"><label for="dr-item">対象項目（確定のみ・[依存 / 前提] は登録件数）<select id="dr-item"></select></label>
<label for="dr-from">開始場面<input id="dr-from" type="number" min="1" max="{n}" value="1"></label>
<label for="dr-to">終了場面（空なら最終場面）<input id="dr-to" type="number" min="1" max="{n}"></label>
<label for="dr-hops">ホップ上限（1〜5）<input id="dr-hops" type="number" min="1" max="5" value="3"></label>
<button type="button" id="dr-run" class="ed-btn primary" onclick="drRun()">台帳の範囲で試算</button></div>
<div id="dr-msg" class="ed-msg" role="status"></div><div id="dr-out"></div>
<script type="application/json" id="dr-data">{payload}</script></section>"""

DRYRUN_JS = r"""
var DR=JSON.parse(document.getElementById('dr-data').textContent),drLast=null,drMode='scene';
var DR_ONLINE=location.protocol==='http:'&&(location.hostname==='127.0.0.1'||location.hostname==='localhost');
var DR_TYPE={direct_keyword:[0,'直接一致'],scene_premise:[1,'場面前提'],dependency_keyword:[2,'依存語一致'],dependency_premise:[3,'依存前提']};
function drMsg(t,err){var m=document.getElementById('dr-msg');m.textContent=t;m.className='ed-msg on'+(err?' err':'');}
function drScenes(a){return a.map(function(n){return '<button type="button" class="scene-link" onclick="jumpScene('+Number(n)+')">場面'+Number(n)+'</button>';}).join(' ');}
function drLoc(id){if(typeof ED==='undefined')return null;if(edChar(id))return ['character',''];if(edEntry(id))return ['entry',''];
for(var i=0;i<ED.characters.length;i++)if(edFs(ED.characters[i].id,id))return ['foreshadowing',ED.characters[i].id];return null;}
function drEditBtn(id){var l=drLoc(id);return l?'<button type="button" class="ed-btn dr-small" onclick="drEdit(\''+h(l[0])+'\',\''+h(id)+'\',\''+h(l[1])+'\')">編集タブで開く</button>':'';}
function drEdit(kind,id,host){var b=document.querySelector('nav button[data-tab="s4"]');if(b)tab('s4',b);edMode('led');edOpen(kind,id,host);}
function drItem(id){for(var i=0;i<DR.items.length;i++)if(DR.items[i].id===id)return DR.items[i];return null;}
function drText(id){var it=drItem(id);if(!it)return id;var dup=DR.items.filter(function(x){return x.label===it.label;}).length>1;return dup?it.label+'（'+id+'）':it.label;}
function drName(id){return '<span title="id: '+h(id)+'">'+h(drText(id))+'</span>';}
function drPath(p){return (p||[]).map(drName).join(' → ');}
function drReason(r){var t=DR_TYPE[r.type]||[9,r.type];if(r.type==='direct_keyword')return t[1]+'（'+drName(r.nodeId)+': '+r.matchCount+'回）';
if(r.type==='scene_premise')return t[1]+'（'+drName(r.nodeId)+': '+h(r.premiseLabel)+'）';
if(r.type==='dependency_keyword')return t[1]+'（'+drPath(r.path)+': '+r.matchCount+'回）';return t[1]+'（'+drPath(r.path)+': '+h(r.premiseLabel)+'）';}
function drKey(sc){var best=null;sc.reasons.forEach(function(r){var k=[r.hop,(DR_TYPE[r.type]||[9])[0]];if(!best||k[0]<best[0]||(k[0]===best[0]&&k[1]<best[1]))best=k;});return best||[99,9];}
function drCard(sc){var k=drKey(sc),o='<div class="dr-card"><div>'+drScenes([sc.scene])+'<span class="dr-why">最小ホップ '+k[0]+'・'+sc.reasons.map(drReason).join(' / ')+'</span></div>';
sc.excerpts.forEach(function(ex){o+=ex.kind==='keyword'?'<p class="dr-ex">['+h(ex.nodeLabel)+'] '+h(ex.before)+'<span class="dr-hit">'+h(ex.matched)+'</span>'+h(ex.after)+'</p>'
:'<p class="dr-ex">[場面冒頭抜粋（語句一致なし・前提波及）] '+h(ex.text)+'</p>';});
if(sc.keywordOmittedCount>0)o+='<p class="dr-ex">（この場面の他 '+sc.keywordOmittedCount+' 箇所の語句一致は省略）</p>';return o+'</div>';}
function drSetMode(m){drMode=m;drRender();}
function drRender(){var j=drLast;if(!j)return;var r=j.result,c=j.coverage,w=r.window,t=r.target,o='';
o+='<div class="dr-box"><h3>この試算の守備範囲（台帳の登録状況）</h3><ul>';
o+='<li>前提登録済み場面: '+c.covered+' / '+c.total+' 場面（未登録: '+c.uncovered.length+' 場面'+(c.uncovered.length?' — '+drScenes(c.uncovered):'')+'）。未登録の場面は、語句一致が無ければこの一覧に出ません。</li>';
if(j.excludedDeps.length)o+='<li>参照切れ・非確定参照のため除外された dependsOn: '+j.excludedDeps.length+' 件<ul>'+j.excludedDeps.map(function(x){return '<li>'+h(x)+'</li>';}).join('')+'</ul></li>';
if(j.otherLoadNotes.length)o+='<li>台帳読み込み時に除外したその他の記述: '+j.otherLoadNotes.length+' 件<ul>'+j.otherLoadNotes.map(function(x){return '<li>'+h(x)+'</li>';}).join('')+'</ul></li>';
if(j.metadataMissing)o+='<li>この項目は依存関係・場面前提が未登録のため、語句一致のみの結果です。</li>';
o+='</ul></div>';
o+='<div class="dr-sec"><h3>試算対象: '+drName(t.id)+'（'+h(DR.kindLabel[t.category]||t.category)+'）'+drEditBtn(t.id)+'</h3><ul><li>仮変更の区間: 場面'+w.fromScene+'〜場面'+w.toScene+'（全 '+w.totalScenes+' 場面）・ホップ上限 '+r.maxHops+'</li><li>該当場面: '+r.impactedSceneCount+' 場面</li>';
if(r.preChangeScenes.length)o+='<li>変更開始より前の参考言及（区間外）: '+drScenes(r.preChangeScenes)+'</li>';o+='</ul></div>';
if(r.overlappingIntervals.length){o+='<div class="dr-sec"><h3>変更区間と重なる登録済み状態区間</h3><ul>';r.overlappingIntervals.forEach(function(iv){o+='<li>'+h(iv.state)+'（場面'+iv.fromScene+'〜'+(iv.toScene==null?'末尾':'場面'+iv.toScene)+'）'+(iv.note?' — '+h(iv.note):'')+'</li>';});o+='</ul></div>';}
if(r.reachedDependents.length){o+='<div class="dr-sec"><h3>依存関係で波及した項目（'+r.reachedDependents.length+' 件）</h3><table class="dr-t"><tr><th>項目</th><th>ホップ</th><th>関係</th><th>経路</th><th>前提状態</th><th>メモ</th></tr>';
r.reachedDependents.forEach(function(d){o+='<tr><td>'+drName(d.id)+drEditBtn(d.id)+'</td><td>'+d.hop+'</td><td>'+h(DR.relationLabel[d.relation]||d.relation)+'</td><td>'+drPath(d.path)+'</td><td>'+h(d.requiredState||'')+'</td><td>'+h(d.note||'')+'</td></tr>';});o+='</table></div>';}
o+='<div class="dr-sec"><h3>該当場面の一覧と抜粋</h3><div class="dr-order"><button type="button" class="ed-btn'+(drMode==='scene'?' on':'')+'" onclick="drSetMode(\'scene\')">場面順</button><button type="button" class="ed-btn'+(drMode==='group'?' on':'')+'" onclick="drSetMode(\'group\')">ホップ・種別順</button></div>';
if(!r.impactedScenes.length)o+='<p class="note">台帳に登録された範囲では、該当する場面はありません。</p>';
var list=r.impactedScenes.slice();if(drMode==='group'){list.sort(function(a,b){var x=drKey(a),y=drKey(b);return x[0]-y[0]||x[1]-y[1]||a.scene-b.scene;});}
var g=null;list.forEach(function(sc){if(drMode==='group'){var k=drKey(sc),gk=k[0]+':'+k[1];if(gk!==g){g=gk;var name='';for(var n in DR_TYPE)if(DR_TYPE[n][0]===k[1])name=DR_TYPE[n][1];o+='<div class="dr-grp">ホップ '+k[0]+'・'+name+'</div>';}}o+=drCard(sc);});
document.getElementById('dr-out').innerHTML=o+'</div>';}
function drVal(id){return (document.getElementById(id).value||'').trim();}
function drRun(){if(!DR_ONLINE){drMsg('この画面はファイルとして開かれているため試算できません。python scripts/viewer/viewer_cli.py serve で開いてください。',true);return;}
var to=drVal('dr-to'),req={item:drVal('dr-item'),fromScene:Number(drVal('dr-from')),toScene:to===''?null:Number(to),maxHops:Number(drVal('dr-hops')||3)};
try{sessionStorage.setItem('drState',JSON.stringify(req));}catch(e){}
var b=document.getElementById('dr-run');b.disabled=true;
fetch('/api/dryrun',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(req)}).then(function(r){return r.json();}).then(function(j){b.disabled=false;
if(!j.ok){drMsg('試算しませんでした。\n'+(j.errors||[]).join('\n'),true);return;}document.getElementById('dr-msg').className='ed-msg';drLast=j;drRender();})
.catch(function(e){b.disabled=false;drMsg('試算できませんでした（通信の失敗：'+e+'）',true);});}
(function(){var s=document.getElementById('dr-item');s.innerHTML=DR.items.map(function(i){return '<option value="'+h(i.id)+'" title="id: '+h(i.id)+'">'+h(drText(i.id))+'（'+h(i.kindLabel)+'）[依存'+i.dependents+' / 前提'+i.premises+']</option>';}).join('');
var st=null;try{st=JSON.parse(sessionStorage.getItem('drState')||'null');}catch(e){}
if(st){if(DR.items.some(function(i){return i.id===st.item;}))s.value=st.item;if(st.fromScene)document.getElementById('dr-from').value=st.fromScene;document.getElementById('dr-to').value=st.toScene==null?'':st.toScene;if(st.maxHops)document.getElementById('dr-hops').value=st.maxHops;}
if(!DR_ONLINE){document.getElementById('dr-run').disabled=true;}})();
"""


def build_payload(ledger_path: Path, n_scenes: int) -> dict:
    ledger = dryrun_impact.load_dryrun_ledger(Path(ledger_path))
    incoming: dict[str, int] = {}
    for node in ledger["nodes"].values():
        for dep in node["dependsOn"]:
            incoming[dep["targetId"]] = incoming.get(dep["targetId"], 0) + 1
    items = [{
        "id": nid,
        "label": node["label"],
        "category": node["category"],
        "kindLabel": dryrun_impact.KIND_LABEL.get(node["category"], node["category"]),
        "dependents": incoming.get(nid, 0),
        "premises": len(node["scenePremises"]),
    } for nid, node in ledger["nodes"].items()]
    return {"nScenes": n_scenes, "items": items, "kindLabel": dryrun_impact.KIND_LABEL,
            "relationLabel": dryrun_impact.RELATION_LABEL}


def inject_dryrun(page: str, payload: dict) -> str:
    data = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    section = DRYRUN_SECTION.format(n=int(payload["nScenes"]), payload=data)
    out = page
    out = _replace_once(out, "</style>", DRYRUN_CSS + "</style>")
    out = _replace_once(out, "</nav>", '<button data-tab="s5" onclick="tab(\'s5\',this)">影響試算</button></nav>')
    out = _replace_once(out, "<footer>", section + "\n<footer>")
    out = _replace_once(out, "</script></body>", DRYRUN_JS + "</script></body>")
    return out


def _replace_once(s: str, old: str, new: str) -> str:
    if s.count(old) != 1:
        raise ValueError(f"dryrun tab injection anchor not unique: {old!r} ({s.count(old)})")
    return s.replace(old, new)


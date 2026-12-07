"""Edit tab for the viewer (only when served by `viewer_cli.py serve`).

`inject_editor(page, payload)` adds a 4th tab 「編集」 to a page produced by `build_viewer.build()`.
The tab lists characters / foreshadowing threads / setting entries of the author ledger with a wide form on the
same screen; 保存 and 削除 POST one operation to `/api/ops` (see ledger_edit.apply_ops) and reload the page, which
the server regenerates from the saved ledger. The default (static) page is not touched by this module.
"""
from __future__ import annotations

import json

EDITOR_CSS = """
.ed-msg{display:none;border:1px solid var(--line);background:var(--card);border-radius:8px;padding:8px 14px;margin:8px 0;font-size:.9rem;white-space:pre-wrap;scroll-margin-top:calc(var(--navh,58px) + 8px)}
.ed-msg.on{display:block}.ed-msg.err{border-left:5px solid var(--accent)}
.ed-grid{display:grid;grid-template-columns:250px 1fr;gap:14px;align-items:start}
.ed-list{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:10px;position:sticky;top:calc(var(--navh,58px) + 8px);max-height:calc(100vh - var(--navh,58px) - 24px);overflow:auto}
.ed-add{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px}
.ed-btn{border:1px solid var(--ctl-line);background:var(--ctl-bg);color:var(--fg);border-radius:6px;padding:6px 12px;cursor:pointer;font:inherit;font-size:.88rem}
.ed-btn.primary{background:var(--on-bg);color:var(--on-fg);border-color:var(--on-bg)}
.ed-btn:disabled{opacity:.5;cursor:default}
.ed-list h3{font-size:.85rem;color:var(--muted);margin:10px 0 4px;font-weight:600}
.ed-item{display:block;width:100%;text-align:left;border:0;background:none;color:var(--fg);padding:5px 6px;border-radius:5px;cursor:pointer;font:inherit;font-size:.88rem;line-height:1.4}
.ed-item:hover{background:var(--tag)}.ed-item.on{background:var(--role);font-weight:600}.ed-item small{color:var(--muted);display:block;font-size:.76rem}
.ed-form{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:14px 16px}
.ed-form h3{margin:0 0 10px;font:600 1rem "Yu Mincho",serif}
.ed-field{margin:0 0 12px}.ed-field label{display:block;font-size:.85rem;color:var(--strong);font-weight:600;margin-bottom:3px}
.ed-field .hint{font-size:.78rem;color:var(--muted);font-weight:400;margin-left:6px}
.ed-field input,.ed-field select,.ed-field textarea{width:100%;box-sizing:border-box;font:inherit;font-size:1rem;padding:8px 10px;border:1px solid var(--ctl-line);border-radius:6px;background:var(--ctl-bg);color:var(--fg)}
.ed-field textarea{min-height:7em;resize:vertical;line-height:1.7}
.ed-field input[readonly]{background:var(--tag);color:var(--muted)}
.ed-row{display:grid;grid-template-columns:1fr 1fr 1fr;gap:10px}
.ed-sub{border:1px dashed var(--dash);border-radius:8px;padding:10px 12px;margin:0 0 12px;background:var(--box)}
.ed-actions{display:flex;gap:8px;flex-wrap:wrap;align-items:center;border-top:1px solid var(--line);padding-top:12px}
.ed-actions .sp{flex:1}
@media (max-width:700px){.ed-grid{grid-template-columns:1fr}.ed-list{position:static;max-height:none}.ed-row{grid-template-columns:1fr}}
@media print{section#s4,nav button[data-tab="s4"]{display:none!important}}
"""

EDITOR_SECTION = """<section id="s4"><p class="note">作家登録の設定台帳（人物・伏線スレッド・設定項目）を追加・修正・削除します。保存すると台帳ファイル {ledger_name} に書き戻し、この画面を作り直します。候補（candidate）・却下（rejected）の項目もここには表示します（閲覧タブには確定だけが出ます）。依存関係・状態区間・場面前提（dependsOn / stateIntervals / scenePremises）はこの画面では編集せず、保存しても元のまま残します。</p>
<div id="ed-msg" class="ed-msg" role="status"></div>
<div class="ed-grid"><div class="ed-list"><div class="ed-add"><button type="button" class="ed-btn" onclick="edNew('character')">＋人物</button><button type="button" class="ed-btn" onclick="edNew('foreshadowing')">＋伏線</button><button type="button" class="ed-btn" onclick="edNew('entry')">＋設定項目</button></div>
<div class="ed-field"><input id="ed-q" type="search" placeholder="名前・idで絞り込み" oninput="edList()" aria-label="絞り込み"></div><div id="ed-items"></div></div>
<form id="ed-form" class="ed-form" onsubmit="return edSave(event)"><p class="note">左の一覧から項目を選ぶか、「＋」で新しく追加してください。</p></form></div>
<script type="application/json" id="ed-data">{payload}</script></section>"""

EDITOR_JS = r"""
var ED=JSON.parse(document.getElementById('ed-data').textContent),edCur=null,edDelArm=false;
var ED_ONLINE=location.protocol==='http:'&&(location.hostname==='127.0.0.1'||location.hostname==='localhost');
function h(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});}
function edMsg(t,err){var m=document.getElementById('ed-msg');m.textContent=t;m.className='ed-msg on'+(err?' err':'');m.scrollIntoView({block:'nearest'});}
function edStatus(s){return s&&s!=='confirmed'?(s==='candidate'?'（候補）':s==='rejected'?'（却下）':'（'+s+'）'):'';}
function edChar(id){for(var i=0;i<ED.characters.length;i++)if(ED.characters[i].id===id)return ED.characters[i];return null;}
function edEntry(id){for(var i=0;i<ED.entries.length;i++)if(ED.entries[i].id===id)return ED.entries[i];return null;}
function edFs(host,id){var c=edChar(host);if(!c)return null;for(var i=0;i<c.foreshadowings.length;i++)if(c.foreshadowings[i].id===id)return c.foreshadowings[i];return null;}
function edItem(kind,id,host,title,sub){var on=edCur&&edCur.kind===kind&&edCur.id===id&&(edCur.host||'')===(host||'');
return '<button type="button" class="ed-item'+(on?' on':'')+'" onclick="edOpen(\''+kind+'\',\''+h(id)+'\',\''+h(host||'')+'\')">'+h(title)+'<small>'+h(sub)+'</small></button>';}
function edList(){var q=(document.getElementById('ed-q').value||'').trim();var hit=function(){for(var i=0;i<arguments.length;i++)if(String(arguments[i]||'').indexOf(q)>=0)return true;return !q;};
var a='<h3>人物</h3>',b='<h3>伏線スレッド</h3>',c='<h3>設定項目</h3>';
ED.characters.forEach(function(ch){if(hit(ch.id,ch.name))a+=edItem('character',ch.id,'',ch.name+edStatus(ch.status),ch.id);
ch.foreshadowings.forEach(function(f){if(hit(f.id,f.label,ch.name))b+=edItem('foreshadowing',f.id,ch.id,f.label+edStatus(f.status),(ED.stateLabel[f.state]||f.state||'')+'・'+ch.name);});});
ED.entries.forEach(function(e){var fs=e.foreshadowing;if((fs===true||(fs&&typeof fs==='object'))&&hit(e.id,e.name))b+=edItem('entry',e.id,'',e.name+edStatus(e.status),(fs===true?'詳細未設定':(ED.stateLabel[fs.state]||fs.state||''))+'・設定項目');
if(hit(e.id,e.name))c+=edItem('entry',e.id,'',e.name+edStatus(e.status),(ED.categoryLabel[e.category]||e.category||'')+'・'+e.id);});
document.getElementById('ed-items').innerHTML=a+b+c;}
function fText(k,lab,v,o){o=o||{};return '<div class="ed-field"><label for="f-'+k+'">'+lab+(o.hint?'<span class="hint">'+o.hint+'</span>':'')+'</label><input id="f-'+k+'" name="'+k+'" type="'+(o.type||'text')+'"'+(o.type==='number'?' min="1" max="'+ED.nScenes+'"':'')+' value="'+h(v)+'"'+(o.ro?' readonly':'')+'></div>';}
function fArea(k,lab,v){return '<div class="ed-field"><label for="f-'+k+'">'+lab+'</label><textarea id="f-'+k+'" name="'+k+'">'+h(v)+'</textarea></div>';}
function fSel(k,lab,v,opts,o){o=o||{};var s='<div class="ed-field"><label for="f-'+k+'">'+lab+'</label><select id="f-'+k+'" name="'+k+'"'+(o.dis?' disabled':'')+(o.on?' onchange="'+o.on+'"':'')+'>';
opts.forEach(function(p){s+='<option value="'+h(p[0])+'"'+(String(p[0])===String(v==null?'':v)?' selected':'')+'>'+h(p[1])+'</option>';});return s+'</select></div>';}
function list(v){return (v||[]).join('、');}
var ST=[['confirmed','確定（confirmed）'],['candidate','候補（candidate）'],['rejected','却下（rejected）']];
function stateOpts(){return Object.keys(ED.stateLabel).map(function(k){return [k,ED.stateLabel[k]+'（'+k+'）'];});}
function catOpts(){return Object.keys(ED.categoryLabel).map(function(k){return [k,ED.categoryLabel[k]+'（'+k+'）'];});}
function edOpen(kind,id,host){edCur={kind:kind,id:id||'',host:host||''};edDelArm=false;var isNew=!id,f='',t='';
if(kind==='character'){var c=isNew?{status:'confirmed'}:edChar(id);t=isNew?'人物を追加':'人物：'+c.name;
f+=fText('id','id',c.id,{ro:!isNew,hint:isNew?'半角英数字・-・_（保存後は変更不可）':'変更不可'})+fText('name','名前',c.name)+fText('role','役割',c.role)+fArea('summary','概要',c.summary)+fText('aliases','別名',list(c.aliases),{hint:'「、」区切り'})+fSel('status','登録状態',c.status||'confirmed',ST);}
else if(kind==='foreshadowing'){var x=isNew?{state:'open',status:'confirmed'}:edFs(host,id);t=isNew?'伏線スレッドを追加（人物に紐づけ）':'伏線：'+x.label;
f+=fSel('host','紐づけ先の人物',host||(ED.characters[0]||{}).id,ED.characters.map(function(c){return [c.id,c.name+edStatus(c.status)];}),{dis:!isNew})+fText('id','id',x.id,{ro:!isNew,hint:isNew?'半角英数字・-・_（保存後は変更不可）':'変更不可'})+fText('label','見出し',x.label)+fText('keywords','本文から拾う語',list(x.keywords),{hint:'「、」区切り。抜粋の検索に使う'})
+'<div class="ed-row">'+fSel('state','状態',x.state||'open',stateOpts())+fText('plantedScene','仕込み場面',x.plantedScene,{type:'number',hint:'1〜'+ED.nScenes})+fText('resolvedScene','回収場面',x.resolvedScene,{type:'number',hint:'回収済みなら必須'})+'</div>'
+fArea('note','メモ',x.note)+fSel('status','登録状態',x.status||'confirmed',ST);}
else{var e=isNew?{category:'other',status:'confirmed'}:edEntry(id);t=isNew?'設定項目を追加':'設定項目：'+e.name;var fs=e.foreshadowing,mode=(fs===true)?'true':(fs===false)?'false':(fs&&typeof fs==='object')?'detail':'none';var d=(fs&&typeof fs==='object')?fs:{state:'open'};
f+=fText('id','id',e.id,{ro:!isNew,hint:isNew?'半角英数字・-・_（保存後は変更不可）':'変更不可'})+fText('name','名前',e.name)+fSel('category','分類',e.category||'other',catOpts())+fArea('summary','概要',e.summary)+fText('aliases','別名',list(e.aliases),{hint:'「、」区切り'})
+fText('relatedCharacterIds','関係する人物のid',list(e.relatedCharacterIds),{hint:'「、」区切り。'+ED.characters.map(function(c){return c.id;}).join(' ')})+fSel('status','登録状態',e.status||'confirmed',ST)
+fSel('fsmode','伏線としての扱い',mode,[['none','伏線ではない（項目なし）'],['false','伏線ではない（false と明記）'],['true','伏線（詳細は未設定）'],['detail','伏線（状態・場面を設定）']],{on:'edFsMode()'})
+'<div id="ed-fsbox" class="ed-sub"><div class="ed-row">'+fSel('fs_state','状態',d.state||'open',stateOpts())+fText('fs_plantedScene','仕込み場面',d.plantedScene,{type:'number',hint:'1〜'+ED.nScenes})+fText('fs_resolvedScene','回収場面',d.resolvedScene,{type:'number',hint:'回収済みなら必須'})+'</div>'
+fText('fs_keywords','本文から拾う語',list(d.keywords),{hint:'空なら名前と別名を使う'})+fArea('fs_note','メモ',d.note)+'</div>';}
f+='<div class="ed-actions"><button type="submit" class="ed-btn primary"'+(ED_ONLINE?'':' disabled')+'>保存</button>'+(isNew?'':'<button type="button" id="ed-del" class="ed-btn" onclick="edDelete()"'+(ED_ONLINE?'':' disabled')+'>削除</button>')+'<span class="sp"></span><button type="button" class="ed-btn" onclick="edCancel()">取消</button></div>';
document.getElementById('ed-form').innerHTML='<h3>'+h(t)+'</h3>'+f;if(kind==='entry')edFsMode();edList();var first=document.querySelector('#ed-form input:not([readonly]),#ed-form textarea');if(first)first.focus();}
function edNew(kind){edOpen(kind,'','');}
function edCancel(){edCur=null;document.getElementById('ed-form').innerHTML='<p class="note">左の一覧から項目を選ぶか、「＋」で新しく追加してください。</p>';edList();}
function edFsMode(){var m=document.getElementById('f-fsmode');var b=document.getElementById('ed-fsbox');if(m&&b)b.style.display=m.value==='detail'?'block':'none';}
function val(k){var el=document.getElementById('f-'+k);return el?el.value:undefined;}
function num(k){var v=(val(k)||'').trim();return v===''?null:Number(v);}
function terms(k){return (val(k)||'').split(/[,、，\n]/).map(function(s){return s.trim();}).filter(function(s){return s;});}
function edCollect(){var k=edCur.kind,f={},op={op:'upsert',kind:k,id:edCur.id||null};if(!edCur.id)f.id=(val('id')||'').trim();
if(k==='character'){f.name=val('name');f.role=val('role');f.summary=val('summary');f.aliases=terms('aliases');f.status=val('status');}
else if(k==='foreshadowing'){op.host=edCur.id?edCur.host:val('host');f.label=val('label');f.keywords=terms('keywords');f.state=val('state');f.plantedScene=num('plantedScene');f.resolvedScene=num('resolvedScene');f.note=val('note');f.status=val('status');}
else{f.name=val('name');f.category=val('category');f.summary=val('summary');f.aliases=terms('aliases');f.relatedCharacterIds=terms('relatedCharacterIds');f.status=val('status');var m=val('fsmode');
f.foreshadowing=m==='none'?null:m==='true'?true:m==='false'?false:{state:val('fs_state'),plantedScene:num('fs_plantedScene'),resolvedScene:num('fs_resolvedScene'),keywords:terms('fs_keywords'),note:val('fs_note')};}
op.fields=f;return op;}
function edPost(op,done){if(!ED_ONLINE){edMsg('この画面はファイルとして開かれているため保存できません。viewer_cli.py serve で開いてください。',true);return;}
fetch('/api/ops',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({ops:[op]})}).then(function(r){return r.json();}).then(function(j){
if(!j.ok){edMsg('保存しませんでした。\n'+(j.errors||[]).join('\n'),true);return;}
var t=done+(j.cautions&&j.cautions.length?'\n'+j.cautions.join('\n'):'');try{sessionStorage.setItem('edMsg',t);}catch(e){}history.scrollRestoration='manual';location.reload();}).catch(function(e){edMsg('保存できませんでした（通信エラー：'+e+'）',true);});}
function edSave(ev){ev.preventDefault();if(!edCur)return false;var op=edCollect();edPost(op,'保存しました：'+(op.id||op.fields.id)+'。閲覧タブ（物語構造・設定台帳）は保存後の台帳から作り直しています。');return false;}
function edDelete(){if(!edCur||!edCur.id)return;var b=document.getElementById('ed-del');if(!edDelArm){edDelArm=true;b.textContent='もう一度押すと削除します';return;}
edPost({op:'delete',kind:edCur.kind,id:edCur.id,host:edCur.host||null},'削除しました：'+edCur.id);}
(function(){edList();var m=null;try{m=sessionStorage.getItem('edMsg');sessionStorage.removeItem('edMsg');}catch(e){}
if(m){var b=document.querySelector('nav button[data-tab="s4"]');if(b)tab('s4',b);edMsg(m,false);}
if(!ED_ONLINE)edMsg('この画面はファイルとして開かれているため、編集内容を保存できません。python scripts/viewer/viewer_cli.py serve で開いてください。',true);
if(ED.commentNote)edMsg(ED.commentNote,true);})();
"""


def inject_editor(page: str, payload: dict, ledger_name: str) -> str:
    data = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    section = EDITOR_SECTION.format(ledger_name=_esc(ledger_name), payload=data)
    out = page
    out = _replace_once(out, "</style>", EDITOR_CSS + "</style>")
    out = _replace_once(out, "</nav>", '<button data-tab="s4" onclick="tab(\'s4\',this)">編集</button></nav>')
    out = _replace_once(out, "<footer>", section + "\n<footer>")
    out = _replace_once(out, "1枚で完結するHTMLです（外部ファイル・通信なし）。",
                        "編集モード：ローカルの viewer_cli.py serve が配信し、保存は同じPC上の台帳ファイルへ書き戻します（外部への通信なし）。")
    out = _replace_once(out, "</script></body>", EDITOR_JS + "</script></body>")
    return out


def _esc(s: str) -> str:
    import html
    return html.escape(s)


def _replace_once(s: str, old: str, new: str) -> str:
    if s.count(old) != 1:
        raise ValueError(f"editor injection anchor not unique: {old!r} ({s.count(old)})")
    return s.replace(old, new)

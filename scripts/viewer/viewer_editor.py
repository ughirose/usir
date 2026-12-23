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
.ed-mode{display:flex;gap:6px;flex-wrap:wrap;margin:6px 0 10px}
.an-checks{display:flex;flex-wrap:wrap;gap:6px 14px}.an-ck{display:inline-flex;align-items:center;gap:5px;font-size:.95rem;cursor:pointer}
.an-ck input{width:auto;margin:0}.an-ck small{color:var(--muted)}
.an-mv{display:grid;grid-template-columns:auto 1fr 1.3fr 1fr;gap:8px;align-items:center}
.an-mv select,.an-mv input[type=text]{width:100%;box-sizing:border-box;font:inherit;font-size:.95rem;padding:6px 8px;border:1px solid var(--ctl-line);border-radius:6px;background:var(--ctl-bg);color:var(--fg)}
.an-more summary{cursor:pointer;font-size:.9rem;margin:6px 0}
.an-row{display:flex;align-items:flex-start;gap:2px}.an-row .ed-item{flex:1}.an-pick{margin:9px 0 0 2px}
.an-bulk{margin:4px 0 8px}
.an-ex{grid-column:1/-1;font-size:.8rem;color:var(--muted);font-family:"Yu Mincho",serif}
.an-body{max-height:40vh;overflow:auto;border:1px solid var(--line);border-radius:6px;padding:8px 12px;margin:0 0 6px;background:var(--box)}
.an-body p{margin:0 0 6px;font-family:"Yu Mincho",serif;line-height:1.8}
.an-head{font-family:"Yu Mincho",serif;font-size:.92rem;margin:0 0 10px}.an-head a{color:var(--strong)}
@media (max-width:700px){.ed-grid{grid-template-columns:1fr}.ed-list{position:static;max-height:none}.ed-row{grid-template-columns:1fr}.an-mv{grid-template-columns:1fr}}
@media print{section#s4,nav button[data-tab="s4"]{display:none!important}}
"""

EDITOR_SECTION = """<section id="s4"><p class="note">作家登録の設定台帳（人物・伏線スレッド・設定項目・場面注釈）を追加・修正・削除します。保存すると台帳ファイル {ledger_name} に書き戻し、この画面を作り直します。候補（candidate）・却下（rejected）の項目もここには表示します（閲覧タブには確定だけが出ます）。依存関係・状態区間・場面前提（dependsOn / stateIntervals / scenePremises）はこの画面では編集せず、保存しても元のまま残します。</p>
<div id="ed-msg" class="ed-msg" role="status"></div>
<div class="ed-mode" id="ed-mode"><button type="button" class="ed-btn primary" data-m="led" onclick="edMode('led')">台帳の項目</button><button type="button" class="ed-btn" data-m="ann" onclick="edMode('ann')">場面注釈（登場人物・移動）</button></div>
<div id="an-grid" class="ed-grid" style="display:none"><div class="ed-list"><p class="note" style="margin:0 0 8px">機械抽出の候補を確かめて確定します。確定した内容だけを台帳の sceneAnnotations に書き、物語構造タブに「作者確定」として出します。</p>
<div class="ed-add"><button type="button" id="an-bulk" class="ed-btn" onclick="anBulk()">登場人物の候補を一括確定</button></div>
<div class="ed-field"><input id="an-q" type="search" placeholder="場面番号・本文・名前で絞り込み" oninput="anList()" aria-label="場面注釈の絞り込み"></div>
<label class="an-ck" style="font-size:.85rem;margin:0 0 6px"><input id="an-open" type="checkbox" onchange="anList()"> 作業が残る場面だけ</label><div id="an-items"></div></div>
<form id="an-form" class="ed-form" onsubmit="return anSave(event)"><p class="note">左の一覧から人物の候補か場面を選んでください。</p></form></div>
<div id="ed-grid" class="ed-grid"><div class="ed-list"><div class="ed-add"><button type="button" class="ed-btn" onclick="edNew('character')">＋人物</button><button type="button" class="ed-btn" onclick="edNew('foreshadowing')">＋伏線</button><button type="button" class="ed-btn" onclick="edNew('entry')">＋設定項目</button></div>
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
if(kind==='character'){var c=isNew?{status:'confirmed'}:edChar(id);if(!c){edCancel();return;}t=isNew?'人物を追加':'人物：'+c.name;
f+=fText('id','id',c.id,{ro:!isNew,hint:isNew?'空欄なら自動で付けます。入力する場合は半角英数字・-・_（保存後は変更不可）':'変更不可'})+fText('name','名前',c.name)+fText('role','役割',c.role)+fArea('summary','概要',c.summary)+fText('aliases','別名',list(c.aliases),{hint:'「、」区切り'})+fText('pronouns','地の文で指す語',list(c.pronouns||[]),{hint:'「、」区切り。例：語り手なら 自分・私、視点人物なら 彼。会話文の外で主語になった時、移動の人物に使う'})+fSel('status','登録状態',c.status||'confirmed',ST);}
else if(kind==='foreshadowing'){var x=isNew?{state:'open',status:'confirmed'}:edFs(host,id);if(!x){edCancel();return;}t=isNew?'伏線スレッドを追加（人物に紐づけ）':'伏線：'+x.label;
f+=fSel('host','紐づけ先の人物',host||(ED.characters[0]||{}).id,ED.characters.map(function(c){return [c.id,c.name+edStatus(c.status)];}),{dis:!isNew})+fText('id','id',x.id,{ro:!isNew,hint:isNew?'半角英数字・-・_（保存後は変更不可）':'変更不可'})+fText('label','見出し',x.label)+fText('keywords','本文から拾う語',list(x.keywords),{hint:'「、」区切り。抜粋の検索に使う'})
+'<div class="ed-row">'+fSel('state','状態',x.state||'open',stateOpts())+fText('plantedScene','仕込み場面',x.plantedScene,{type:'number',hint:'1〜'+ED.nScenes})+fText('resolvedScene','回収場面',x.resolvedScene,{type:'number',hint:'回収済みなら必須'})+'</div>'
+fArea('note','メモ',x.note)+fSel('status','登録状態',x.status||'confirmed',ST);}
else{var e=isNew?{category:'other',status:'confirmed'}:edEntry(id);if(!e){edCancel();return;}t=isNew?'設定項目を追加':'設定項目：'+e.name;var fs=e.foreshadowing,mode=(fs===true)?'true':(fs===false)?'false':(fs&&typeof fs==='object')?'detail':'none';var d=(fs&&typeof fs==='object')?fs:{state:'open'};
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
if(k==='character'){f.name=val('name');f.role=val('role');f.summary=val('summary');f.aliases=terms('aliases');f.pronouns=terms('pronouns');f.status=val('status');}
else if(k==='foreshadowing'){op.host=edCur.id?edCur.host:val('host');f.label=val('label');f.keywords=terms('keywords');f.state=val('state');f.plantedScene=num('plantedScene');f.resolvedScene=num('resolvedScene');f.note=val('note');f.status=val('status');}
else{f.name=val('name');f.category=val('category');f.summary=val('summary');f.aliases=terms('aliases');f.relatedCharacterIds=terms('relatedCharacterIds');f.status=val('status');var m=val('fsmode');
f.foreshadowing=m==='none'?null:m==='true'?true:m==='false'?false:{state:val('fs_state'),plantedScene:num('fs_plantedScene'),resolvedScene:num('fs_resolvedScene'),keywords:terms('fs_keywords'),note:val('fs_note')};}
op.fields=f;return op;}
function edPost(op,done,onOk){edPostOps([op],done,onOk);}
function edPostOps(ops,done,onOk){if(!ED_ONLINE){edMsg('この画面はファイルとして開かれているため保存できません。viewer_cli.py serve で開いてください。',true);return;}
fetch('/api/ops',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({ops:ops})}).then(function(r){return r.json();}).then(function(j){
if(!j.ok){edMsg('保存しませんでした。\n'+(j.errors||[]).join('\n'),true);return;}
if(onOk)onOk(j);
var t=done+(j.cautions&&j.cautions.length?'\n'+j.cautions.join('\n'):'');try{sessionStorage.setItem('edMsg',t);}catch(e){}history.scrollRestoration='manual';location.reload();}).catch(function(e){edMsg('保存できませんでした（通信エラー：'+e+'）',true);});}
function edSave(ev){ev.preventDefault();if(!edCur)return false;var op=edCollect();edPost(op,'保存しました：'+(op.id||op.fields.id||op.fields.name)+'。閲覧タブ（物語構造・設定台帳）は保存後の台帳から作り直しています。',function(j){
var nid=op.id||(op.fields&&op.fields.id)||'';
if(!nid&&j.cautions){for(var i=0;i<j.cautions.length;i++){var m=/^id は ([A-Za-z0-9][A-Za-z0-9_-]*) にしました/.exec(j.cautions[i]);if(m){nid=m[1];break;}}}
try{sessionStorage.setItem('edMode','led');sessionStorage.setItem('edOpen',JSON.stringify({kind:op.kind,id:nid,host:op.host||'',name:((op.fields&&(op.fields.name||op.fields.label))||'').trim()}));}catch(e){}});return false;}
function edDelete(){if(!edCur||!edCur.id)return;var b=document.getElementById('ed-del');if(!edDelArm){edDelArm=true;b.textContent='もう一度押すと削除します';return;}
edPost({op:'delete',kind:edCur.kind,id:edCur.id,host:edCur.host||null},'削除しました：'+edCur.id,function(){try{sessionStorage.setItem('edMode','led');sessionStorage.removeItem('edOpen');}catch(e){}});}
var AN=ED.annot||{people:[],scenes:[]},anCur=null,anArm='',anSel='';
document.addEventListener('selectionchange',function(){var s=window.getSelection(),n=s&&s.rangeCount?s.getRangeAt(0).commonAncestorContainer:null;
if(n&&n.nodeType!==1)n=n.parentNode;if(n&&n.closest&&n.closest('.an-body'))anSel=s.toString().trim();});
var AN_EV={narrator:'会話文の外で一人称が主語',honorific:'敬称付きの呼び方',role:'続柄・役割の語',speech:'発話の主語',katakana:'片仮名の主語',name_form:'人名の形の語'};
function edMode(m){document.querySelectorAll('#ed-mode button').forEach(function(b){b.classList.toggle('primary',b.dataset.m===m);});
document.getElementById('ed-grid').style.display=m==='led'?'':'none';document.getElementById('an-grid').style.display=m==='ann'?'':'none';
try{sessionStorage.setItem('edMode',m);}catch(e){}if(m==='ann'){if(edCur)edCancel();anList();}else if(anCur)anClose();}
function anConf(){return ED.characters.filter(function(c){return c.status==='confirmed';});}
function anConfIds(){var o={};anConf().forEach(function(c){o[c.id]=c.name;});return o;}
function anPerson(k){for(var i=0;i<AN.people.length;i++)if(AN.people[i].key===k)return AN.people[i];return null;}
function anAuth(n){var a=ED.sceneAnnotations||[];for(var i=0;i<a.length;i++)if(a[i].scene===n)return a[i];return null;}
function anDone(n){var a=anAuth(n);return !!(a&&('present' in a)&&('moves' in a));}
function anPending(s){var a=anAuth(s.n)||{};return !('present' in a)||(!('moves' in a)&&s.moves.length>0);}
function anCandPresent(s){var ok=anConfIds();return s.present.filter(function(k){return ok[k]!==undefined&&s.quoted.indexOf(k)<0&&s.single.indexOf(k)<0;});}
function anSub(s){var a=anAuth(s.n);if(anDone(s.n))return '確定済み（登場'+(a.present||[]).length+'人・移動'+(a.moves||[]).length+'件）';
var t=[];if(a)t.push(('present' in a)?'登場人物は確定済み':'移動は確定済み');if(s.machine)t.push('機械注釈あり');
if(a&&('present' in a)&&!s.moves.length)t.push('移動の候補なし');else t.push('候補 登場'+anCandPresent(s).length+'人・移動'+s.moves.length+'件'+(s.movesExtra.length?'（ほか'+s.movesExtra.length+'件）':''));return t.join('・');}
function anItem(kind,id,title,sub){var on=anCur&&anCur.kind===kind&&anCur.id===id;
return '<button type="button" class="ed-item'+(on?' on':'')+'" data-kind="'+kind+'" data-id="'+h(id)+'" onclick="anOpen(this.dataset.kind,this.dataset.id)">'+h(title)+'<small>'+h(sub)+'</small></button>';}
function anCandGroups(people,q){var g={likely:[],doubtful:[]};people.forEach(function(p){if(p.confirmed)return;if(q&&p.name.indexOf(q)<0&&p.aliases.join(' ').indexOf(q)<0)return;(p.doubtful?g.doubtful:g.likely).push(p);});return g;}
function anCandItem(p){return anItem('p',p.key,p.name,'言及'+p.count+'回・'+p.scenes+'場面'+(p.quoteOnly?'・会話文の中だけ':'')+(p.doubtful?'・人物でない可能性':''));}
function anList(){var q=(document.getElementById('an-q').value||'').trim(),only=document.getElementById('an-open').checked;
var all=AN.people.filter(function(p){return !p.confirmed;}),g=anCandGroups(AN.people,q);var a='<h3>人物の候補（機械抽出 '+all.length+'件）</h3>';
if(all.some(function(p){return p.key!==AN_NARR;}))a+='<div class="an-bulk"><button type="button" id="an-rej-btn" class="ed-btn" onclick="anRejectPicked()"></button><p class="note">左の欄で人物でない候補を選び、まとめて却下できます。</p></div>';
g.likely.forEach(function(p){a+=anCandRow(p);});
if(g.doubtful.length){var cp=anCur&&anCur.kind==='p'?anPerson(anCur.id):null;
a+='<details class="an-more"'+((cp&&cp.doubtful)||(q&&!g.likely.length)?' open':'')+'><summary>人物でない可能性（'+g.doubtful.length+'件）</summary><button type="button" class="ed-btn" onclick="anPickGroup()">'+(g.doubtful.every(function(p){return anRej[p.key];})?'この中の選択をすべて外す':'この中をすべて選ぶ')+'</button>'+g.doubtful.map(anCandRow).join('')+'</details>';}
if(!g.likely.length&&!g.doubtful.length)a+='<p class="note">'+(all.length?'絞り込みに合う候補はありません。':'候補はありません（台帳に登録済みか却下済みの名前は出しません）。')+'</p>';
var b='<h3>場面（'+AN.scenes.length+'）</h3>';AN.scenes.forEach(function(s){if(only&&!anPending(s))return;
if(q&&String(s.n)!==q&&s.head.indexOf(q)<0)return;b+=anItem('s',String(s.n),'場面'+s.n+'　'+s.head.slice(0,16),anSub(s));});
document.getElementById('an-items').innerHTML=a+b;anPickCount();}
var AN_NARR='cand:語り手',anRej={};
function anCandRow(p){if(p.key===AN_NARR)return anCandItem(p);return '<div class="an-row"><input type="checkbox" class="an-pick" aria-label="'+h(p.name)+'を選ぶ" data-key="'+h(p.key)+'"'+(anRej[p.key]?' checked':'')+' onchange="anPick(this.dataset.key,this.checked)">'+anCandItem(p)+'</div>';}
function anPick(k,on){if(on)anRej[k]=1;else delete anRej[k];anPickCount();}
function anPicked(){return AN.people.filter(function(p){return anRej[p.key]&&!p.confirmed&&p.key!==AN_NARR;});}
function anPickCount(){var b=document.getElementById('an-rej-btn');if(!b)return;var n=anPicked().length;b.textContent='選んだ候補を人物ではない（却下）：'+n+'件';b.disabled=!n||!ED_ONLINE;}
function anPickGroup(){var q=(document.getElementById('an-q').value||'').trim(),g=anCandGroups(AN.people,q).doubtful.filter(function(p){return p.key!==AN_NARR;});
var on=!g.every(function(p){return anRej[p.key];});g.forEach(function(p){if(on)anRej[p.key]=1;else delete anRej[p.key];});anList();var d=document.querySelector('#an-items .an-more');if(d)d.open=true;}
function anRejectOps(ps){return ps.map(function(p){return {op:'upsert',kind:'character',id:null,fields:{id:'',name:p.name,aliases:p.aliases||[],role:'',status:'rejected'}};});}
function anRejectPicked(){var ps=anPicked();if(!ps.length)return;if(anCur&&anCur.kind==='p'&&anRej[anCur.id])anCur=null;anStay();
edPostOps(anRejectOps(ps),'却下しました：'+ps.map(function(p){return p.name;}).join('・')+'（'+ps.length+'件。台帳に却下（rejected）として残し、次から候補に出しません。「台帳の項目」で確定に変えられます）');}
function anOpen(kind,id){anCur={kind:kind,id:id};anArm='';if(kind==='p')anOpenPerson(anPerson(id));else anOpenScene(Number(id));anList();
var f=document.getElementById('an-form');if(f.getBoundingClientRect().top<0||f.getBoundingClientRect().top>window.innerHeight)f.scrollIntoView({block:'start'});}
function anNewId(){var ids={};ED.characters.forEach(function(c){ids[c.id]=1;c.foreshadowings.forEach(function(f){ids[f.id]=1;});});ED.entries.forEach(function(e){ids[e.id]=1;});
for(var k=1;;k++){var n='p'+(k<10?'0':'')+k;if(!ids[n])return n;}}
function anActions(main,extra){return '<div class="ed-actions"><button type="submit" class="ed-btn primary"'+(ED_ONLINE?'':' disabled')+'>'+main+'</button>'+extra+'<span class="sp"></span><button type="button" class="ed-btn" onclick="anClose()">取消</button></div>';}
function anClose(){anCur=null;document.getElementById('an-form').innerHTML='<p class="note">左の一覧から人物の候補か場面を選んでください。</p>';anList();}
function anOpenPerson(p){if(!p){anClose();return;}if(p.key==='cand:語り手'){anOpenNarrator(p);return;}var ev=(p.evidence||[]).map(function(e){return AN_EV[e]||e;}).join('・');
var f='<h3>人物の候補：'+h(p.name)+'</h3><p class="note">機械抽出の候補です（根拠：'+h(ev)+'。本文での言及 '+p.count+' 回・'+p.scenes+' 場面'+(p.quoteOnly?'。どの場面でも会話文の中にしか出ません':'')+(p.doubtful?'。人物らしい使われ方が本文に見つからないため、人物でない可能性があります':'')+'）。人物なら名前と別名を確かめて登録してください。人物でなければ「人物ではない」で却下すると、次から候補に出ません。</p>';
f+='<div class="ed-field"><label>本文での例</label>'+(p.examples||[]).map(function(x){return '<div class="an-ex">…'+h(x)+'…</div>';}).join('')+'</div>';
f+=fText('id','id',anNewId(),{hint:'半角英数字・-・_。空欄なら自動（保存後は変更不可）'})+fText('name','名前',p.name)+fText('aliases','別名',list(p.aliases),{hint:'「、」区切り。場面の照合に使う（1字の名は敬称付きの形だけで照合）'})+fText('role','役割','');
f+=anActions('人物として登録','<button type="button" class="ed-btn" onclick="anReject()"'+(ED_ONLINE?'':' disabled')+'>人物ではない（却下）</button>');
document.getElementById('an-form').innerHTML=f;var x=document.getElementById('f-name');if(x)x.focus();}
function anOpenNarrator(p){var w=list(p.pronouns||[]);
var f='<h3>語り手の候補（'+h(w)+'）</h3><p class="note">会話文の外で「'+h(w)+'」が主語として '+p.count+' 回出ます。一人称の語りなら、語り手を人物として登録すると、主語の無い地の文の移動の人物を語り手にします。名前の分かる人物が語り手なら、その人物を選んでください。</p>';
f+='<div class="ed-field"><label>本文での例</label>'+(p.examples||[]).map(function(x){return '<div class="an-ex">…'+h(x)+'…</div>';}).join('')+'</div>';
var o='<option value="">（新しく登録する）</option>';anConf().forEach(function(c){o+='<option value="'+h(c.id)+'">'+h(c.name)+'</option>';});
f+='<div class="ed-field"><label for="f-narr">語り手にする人物</label><select id="f-narr" onchange="anNarrSel()">'+o+'</select></div>';
f+='<div id="an-narr-new">'+fText('id','id',anNewId(),{hint:'半角英数字・-・_。空欄なら自動（保存後は変更不可）'})+fText('name','名前','語り手')+'</div>'+fText('pronouns','地の文で指す語',w,{hint:'「、」区切り'});
f+=anActions('語り手として登録','<button type="button" class="ed-btn" onclick="anReject(1)"'+(ED_ONLINE?'':' disabled')+'>語り手ではない（却下）</button>');
document.getElementById('an-form').innerHTML=f;}
function anNarrSel(){document.getElementById('an-narr-new').style.display=val('narr')?'none':'';}
function anNarrOp(){var id=val('narr'),prs=terms('pronouns');if(!id)return {op:'upsert',kind:'character',id:null,fields:{id:(val('id')||'').trim(),name:val('name'),pronouns:prs,role:'語り手',status:'confirmed'}};
var c=ED.characters.filter(function(x){return x.id===id;})[0]||{};var cur=list(c.pronouns||[]).split('、').filter(function(x){return x;});prs.forEach(function(x){if(cur.indexOf(x)<0)cur.push(x);});
return {op:'upsert',kind:'character',id:id,fields:{pronouns:cur}};}
function anPersonOp(status){return {op:'upsert',kind:'character',id:null,fields:{id:(val('id')||'').trim(),name:val('name'),aliases:terms('aliases'),role:val('role'),status:status}};}
function anReject(narr){var op=anPersonOp('rejected');if(narr){op.fields.name='語り手';op.fields.aliases=[];op.fields.role='';}anStay();edPost(op,'却下しました：'+op.fields.name+'（台帳に却下（rejected）として残し、次から候補に出しません。「台帳の項目」で確定に変えられます）');}
function anSubjOpts(sel){var o='<option value="">人物未定</option>';anConf().forEach(function(c){o+='<option value="'+h(c.id)+'"'+(c.id===sel?' selected':'')+'>'+h(c.name)+'</option>';});return o;}
function anMoveRow(m){return '<div class="ed-sub an-mv"><label class="an-ck"><input type="checkbox" class="an-on"'+(m.on?' checked':'')+'> 採用</label>'
+'<select class="an-subj" aria-label="移動した人物">'+anSubjOpts(m.subject)+'</select><input type="text" class="an-place" value="'+h(m.place)+'" aria-label="場所">'
+'<select class="an-kind" aria-label="移動の向き"><option value="to"'+(m.kind!=='from'?' selected':'')+'>へ行く（行き先）</option><option value="from"'+(m.kind==='from'?' selected':'')+'>を出る（出た場所）</option></select>'
+(m.excerpt?'<div class="an-ex">'+(m.hint?h(m.hint)+'｜':'')+h(m.excerpt)+'</div>':'')+'</div>';}
function anAddMove(){var d=document.createElement('div');d.innerHTML=anMoveRow({on:true,kind:'to',place:'',subject:''});document.getElementById('an-moves').appendChild(d.firstChild);}
function anSplitPlaces(w){var parts=w.split(/([、，,→⇒]|(?<![ァ-ヶー])・|・(?![ァ-ヶー])|(?<=[一-龥々ァ-ヶー])(?:から|まで|を経由して|を経て|を通って|へ|を))/),out=[];
for(var i=0;i<parts.length;i+=2){var p=parts[i].trim();if(p)out.push({place:p,kind:parts[i+1]==='から'?'from':'to'});}return out;}
function anAddSelected(){var w=anSel,msg=document.getElementById('an-sel-msg');
if(!w){msg.textContent='本文で場所の語を選んでから押してください。';return;}
var ps=anSplitPlaces(w);
if(/[\r\n]/.test(w)||!ps.length||ps.some(function(p){return p.place.length>40;})){msg.textContent='場所は改行なしで、1件 40 字以内で選んでください。';return;}
ps.forEach(function(p){var d=document.createElement('div');d.innerHTML=anMoveRow({on:true,kind:p.kind,place:p.place,subject:''});document.getElementById('an-moves').appendChild(d.firstChild);});
anSel='';msg.textContent=ps.map(function(p){return '「'+p.place+'」';}).join('')+'を移動に追加しました（'+ps.length+'件）。人物と向きを確かめてから、注釈を確定してください。';}
function anAddPlace(w){var msg=document.getElementById('an-sel-msg'),d=document.createElement('div');
d.innerHTML=anMoveRow({on:true,kind:'to',place:w,subject:''});document.getElementById('an-moves').appendChild(d.firstChild);
msg.textContent='「'+w+'」を移動に追加しました。人物と向きを確かめてから、注釈を確定してください。';}
function anOpenScene(n){var s=AN.scenes[n-1];if(!s){anClose();return;}var au=anAuth(n)||{},conf=anConf(),pres=('present' in au)?(au.present||[]):anCandPresent(s);
var body=document.querySelector('#scene-'+n+' .body');
var f='<h3>場面'+n+'の注釈</h3><div class="an-body" tabindex="0" role="region" aria-label="場面'+n+'の本文">'+(body?body.innerHTML:'<p>'+h(s.head)+'…</p>')+'</div><p class="an-head"><a href="#scene-'+n+'" onclick="jumpScene('+n+');return false;">本文を開く</a></p>';
if(s.machine)f+='<p class="note">この場面には機械注釈（annotations.json）があります。ここで確定した部分は、物語構造タブで作者確定の内容に置き換わります。</p>';
f+='<div class="ed-field"><label>登場人物<span class="hint">'+(('present' in au)?'作者確定済み':'チェックは地の文に名前が出た人物（機械抽出の候補・未確認）。会話文の中だけの人物と、言及1回で主語でない人物は、その場にいればチェックしてください')+'</span></label><div class="an-checks">';
conf.forEach(function(c){var k=s.counts[c.id],q=s.quoted.indexOf(c.id)>=0;f+='<label class="an-ck"><input type="checkbox" name="an-p" value="'+h(c.id)+'"'+(pres.indexOf(c.id)>=0?' checked':'')+'> '+h(c.name)+(k?'<small>（'+k+'回'+(q?'・会話文の中だけ':'')+(s.single.indexOf(c.id)>=0?'）言及1回・主語でない：場面にいるか確認':'）')+'</small>':'')+'</label>';});
f+='</div>';if(!conf.length)f+='<p class="note">確定した人物がまだいません。左の「人物の候補」から登録するか、「台帳の項目」で人物を追加してください。</p>';
var uc=s.present.filter(function(k){return k.indexOf('cand:')===0;}),dn=[];
var un=uc.filter(function(k){var p=anPerson(k);if(p&&p.doubtful){dn.push(p.name);return false;}return true;}).map(function(k){var p=anPerson(k);return p?p.name+(s.single.indexOf(k)>=0?'（言及1回・主語でない：場面にいるか確認）':''):k.slice(5);});
if(un.length)f+='<p class="note">台帳に未登録の人物候補も出てきます：'+h(un.join('・'))+'（左の「人物の候補」から登録できます）</p>';
if(dn.length)f+='<p class="note">人物でない可能性のある語：'+h(dn.join('・'))+'（左の一覧では「人物でない可能性」にまとめています）</p>';f+='</div>';
var ok=anConfIds(),mv,more=[];
var cand=function(m){var cs=m.subject&&ok[m.subject]!==undefined;var p=m.subject&&!cs?anPerson(m.subject):null;
return {on:false,kind:m.kind,place:m.place,subject:cs?m.subject:'',excerpt:m.excerpt,hint:p?'候補の人物：'+p.name+'（未登録）':''};};
if('moves' in au)mv=(au.moves||[]).map(function(m){return {on:true,kind:m.kind,place:m.place,subject:m.subject||''};});
else{mv=s.moves.map(cand);more=s.movesExtra.map(cand);}
f+='<div class="ed-field"><label>移動<span class="hint">'+(('moves' in au)?'作者確定済み':'機械抽出の候補（未確認）。正しいものだけ「採用」にして、人物と場所を直してください')+'</span></label><div id="an-moves">'+mv.map(anMoveRow).join('')
+(more.length?'<details class="an-more"><summary>ほか '+more.length+' 件の候補（本文の後ろの方）</summary>'+more.map(anMoveRow).join('')+'</details>':'')+'</div>'
+(mv.length?'':'<p class="note">移動の候補はありません。</p>')+'<button type="button" class="ed-btn" onclick="anAddMove()">＋移動を追加</button> '
+'<button type="button" class="ed-btn" onmousedown="event.preventDefault()" onclick="anAddSelected()">選択した語を移動に追加</button>'
+'<p class="note" id="an-sel-msg" role="status">抽出されない移動は、上の本文で場所の語を選んでから押すと追加できます。旅程（東京から京都、大阪…）はまとめて選ぶと場所ごとに分かれます。</p>'
+((s.placeWords||[]).length?'<details class="an-more"><summary>抽出されていない場所らしい語（'+s.placeWords.length+'語）</summary><p class="note">移動の候補にない、場所の語尾（館・川・橋など）の語です。場所でない語も含みます。押すと移動に追加します。向きは「へ行く」で入ります。</p>'+s.placeWords.map(function(w){return '<button type="button" class="ed-btn" data-place="'+h(w)+'" onmousedown="event.preventDefault()" onclick="anAddPlace(this.dataset.place)">'+h(w)+'</button> ';}).join('')+'</details>':'')+'</div>';
anSel='';
f+=anActions('この場面の注釈を確定',(anAuth(n)?'<button type="button" id="an-del" class="ed-btn" onclick="anUnset()"'+(ED_ONLINE?'':' disabled')+'>確定を取り消す</button>':''));
document.getElementById('an-form').innerHTML=f;}
function anStay(next){try{sessionStorage.setItem('edMode','ann');sessionStorage.setItem('anOpen',next||(anCur?anCur.kind+':'+anCur.id:''));}catch(e){}}
function anNext(n){for(var i=n;i<AN.scenes.length;i++)if(anPending(AN.scenes[i])&&AN.scenes[i].n!==n)return 's:'+AN.scenes[i].n;for(var i=0;i<n&&i<AN.scenes.length;i++)if(anPending(AN.scenes[i])&&AN.scenes[i].n!==n)return 's:'+AN.scenes[i].n;return 's:'+n;}
function anSave(ev){ev.preventDefault();if(!anCur)return false;
if(anCur.kind==='p'&&anCur.id==='cand:語り手'){var nop=anNarrOp();anStay('');edPost(nop,'語り手を登録しました：'+(nop.fields.name||anConfIds()[nop.id]||nop.id)+'（地の文で指す語：'+nop.fields.pronouns.join('・')+'）。移動の人物に使います。');return false;}
if(anCur.kind==='p'){var op=anPersonOp('confirmed');anStay('');edPost(op,'登録しました：'+op.fields.name+(op.fields.id?'（'+op.fields.id+'）':'')+'。場面ごとの登場人物の候補に加わります。');return false;}
var n=Number(anCur.id),pres=[],mv=[];document.querySelectorAll('#an-form input[name="an-p"]:checked').forEach(function(x){pres.push(x.value);});
document.querySelectorAll('#an-moves .an-mv').forEach(function(r){if(!r.querySelector('.an-on').checked)return;mv.push({subject:r.querySelector('.an-subj').value||null,kind:r.querySelector('.an-kind').value,place:r.querySelector('.an-place').value});});
anStay(anNext(n));edPost({op:'upsert',kind:'scene',id:n,fields:{present:pres,moves:mv}},'場面'+n+'の注釈を確定しました（登場'+pres.length+'人・移動'+mv.length+'件）。作業が残る次の場面を開いています。');return false;}
function anUnset(){var n=Number(anCur.id),b=document.getElementById('an-del');if(anArm!=='del'){anArm='del';b.textContent='もう一度押すと取り消します';return;}
anStay();edPost({op:'delete',kind:'scene',id:n},'場面'+n+'の確定を取り消しました（機械抽出の候補の表示に戻ります）。');}
function anBulk(){var ops=[];AN.scenes.forEach(function(s){var a=anAuth(s.n);if((a&&('present' in a))||s.machine)return;var p=anCandPresent(s);if(p.length)ops.push({op:'upsert',kind:'scene',id:s.n,fields:{present:p}});});
var b=document.getElementById('an-bulk');if(!ops.length){edMsg('一括確定できる場面はありません（確定した人物の名前が地の文に出る未確定の場面がありません）。',true);return;}
if(anArm!=='bulk'){anArm='bulk';b.textContent=ops.length+'場面の登場人物を確定します。もう一度押すと実行';return;}
anStay();edPostOps(ops,ops.length+'場面の登場人物を、確定した人物の名前が地の文に出る場面として確定しました（移動は確定していません）。');}
function edRestore(raw){var o;try{o=JSON.parse(raw);}catch(e){return;}if(!o||!o.kind)return;
var id=o.id||'',host=o.host||'';
if(o.kind==='character'){if(!id||!edChar(id)){id='';if(o.name){for(var i=ED.characters.length-1;i>=0;i--)if(ED.characters[i].name===o.name){id=ED.characters[i].id;break;}}}
if(id&&edChar(id))edOpen('character',id,'');}
else if(o.kind==='foreshadowing'){if(!id||!edFs(host,id)){id='';var ch=edChar(host);if(ch&&o.name){for(var i=ch.foreshadowings.length-1;i>=0;i--)if(ch.foreshadowings[i].label===o.name){id=ch.foreshadowings[i].id;break;}}}
if(id&&edFs(host,id))edOpen('foreshadowing',id,host);}
else if(o.kind==='entry'){if(!id||!edEntry(id)){id='';if(o.name){for(var i=ED.entries.length-1;i>=0;i--)if(ED.entries[i].name===o.name){id=ED.entries[i].id;break;}}}
if(id&&edEntry(id))edOpen('entry',id,'');}}
(function(){edList();var m=null;try{m=sessionStorage.getItem('edMsg');sessionStorage.removeItem('edMsg');}catch(e){}
if(m){var b=document.querySelector('nav button[data-tab="s4"]');if(b)tab('s4',b);edMsg(m,false);}
var md=null,op=null,eo=null;try{md=sessionStorage.getItem('edMode');op=sessionStorage.getItem('anOpen');sessionStorage.removeItem('anOpen');eo=sessionStorage.getItem('edOpen');sessionStorage.removeItem('edOpen');}catch(e){}
if(md==='ann'){edMode('ann');if(op){var i=op.indexOf(':');anOpen(op.slice(0,i),op.slice(i+1));}}else if(eo){edRestore(eo);}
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


// --- R39 web shim (replaces pywebview bridge when running in browser/server mode) ---
(function(){
  async function j(u,o){ const r=await fetch(u,o); const t=await r.text(); let d; try{d=JSON.parse(t)}catch{d={raw:t}}; if(!r.ok) throw new Error(d.error||d.detail||('HTTP '+r.status)); return d; }
  window.__activeOCModel = window.__activeOCModel || null;
  window.__ocHistory = window.__ocHistory || [];

  function makeApi(){
    return {
    _r39shim:true,
    async models(){
      const d = await j('/api/catalog');
      const models = (d.models||[]).map(m=>({
        name: m.id, id: m.id, label: m.label || m.id,
        size: m.size ? +(m.size/1024/1024/1024).toFixed(2) : 0,
        loaded: false, state: m.state || (m.installed ? 'verified' : 'waiting'),
        role: m.role||'', ram: m.ram, source: m.source||'', certified: !!m.certified, installed: !!m.installed,
        path: m.path||'', file: m.file||'', kind: m.kind || (/embedding/i.test(String(m.role||m.label||m.id||'')) ? 'embedding' : 'chat')
      }));
      let active='';
      try{
        const s = await j('/api/team/models');
        active = s.active || s.model || '';
        (s.models||[]).forEach(sm=>{
          const m=models.find(x=>x.id===sm.id);
          if(m){ m.loaded=!!sm.loaded; m.state=sm.state||m.state; m.installed = m.installed || !!sm.installed || sm.state==='verified'; if(sm.kind) m.kind=sm.kind; }
        });
        models.forEach(m=>{ m.loaded = m.loaded || (m.id===active); });
      }catch{}
      const embedding = (d.models||[]).some(m=>m.kind==='embedding' || /embedding/i.test(String(m.role||m.label||m.id||''))) || models.some(m=>m.kind==='embedding');
      return {models, runtime:true, embedding, active, ram:d.ram||null, free:d.free||null};
    },
    async learning(){
      try{ const r=await fetch('/api/learning'); if(r.ok) return await r.json(); }catch{}
      return {rounds:0,steps:0,lessons:0,models:(window.__modelsCount||0),registry:0,legacy:0,recent:0,warnings:[],snapshot:'',updated:new Date().toLocaleString('pt-BR'),rows:[]};
    },
    async memory_info(){
      try {
        const r = await fetch('/api/ram-budget/status');
        if (r.ok) {
          const d = await r.json();
          const total = d.total_gib || d.total || (d.ram_gib) || 0;
          const avail = d.available_gib || d.available || d.free_gib || 0;
          const used = total && avail ? (total - avail) : (d.used_gib || 0);
          return {ok:true,total,available:avail,used,percent: total? (used/total*100):0,raw:d};
        }
      } catch(e) {}
      return {ok:false,error:'RAM info indisponível'};
    },
    async library_records(){
      try { return await j('/api/library/records'); } catch(e) { return {ok:false,records:[],error:String(e.message||e)}; }
    },
    async library_save(payload){
      try { return await j('/api/library/save',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload||{})}); }
      catch(e){ return {ok:false,error:String(e.message||e)}; }
    },
    async external_presence(){
      try { return await j('/api/external/presence'); } catch(e) { return {ok:false,providers:[],error:String(e.message||e)}; }
    },
    async save_package(payload){
      try { return await j('/api/export/package',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload||{})}); }
      catch(e){ return {ok:false,error:String(e.message||e)}; }
    },
    async load(name){
      if(String(name).startsWith('opencode::')){
        window.__activeOCModel = String(name).slice('opencode::'.length);
        window.__activeModel = name;
        window.__ocHistory = [];
        return {ok:true, active:name, opencode:true};
      }
      window.__activeOCModel = null; window.__ocHistory = [];
      const d = await j('/api/team/load',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({model:name})});
      window.__activeModel = name;
      return d;
    },
    async unload(){
      window.__activeOCModel = null; window.__activeModel = ''; window.__ocHistory=[];
      try{ return await j('/api/team/stop',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'}); }catch{return {ok:true}}
    },
    async save_report(text){
      try { return await j('/api/team/chat-report',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:text||'',confirmed:true,findings:[{role:'assistant',content:text||'',at:'',model:(window.__activeModel||window.__activeOCModel||'local')}]})}); }
      catch(e){
        try { return await j('/api/chat/save',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:text||'',confirmed:true})}); }
        catch(e2){ return {ok:false,error:String(e2.message||e.message||e2)}; }
      }
    },
    async memory_info(){
      try {
        const d = await j('/api/team/ram-budget');
        const total = Number(d.installed_gib || d.usable_gib || 0);
        const avail = Number(d.available_gib || 0);
        const used = Math.max(0, total - avail);
        const percent = total>0 ? Math.round((used/total)*100) : 0;
        return {ok:true, total, available:avail, used, percent, raw:d};
      } catch(e) {
        return {ok:false, error:String(e.message||e)};
      }
    },
    async answer(question, report=false, thinking='medium'){
      if (window.__activeOCModel){
        const body = {model_id:window.__activeOCModel, message:question, history:window.__ocHistory||[], system_prompt:'Você é o motor OpenCode dentro do FiveDays. Pode codar, usar PC, usar web, criar softwares e sites e executar tarefas técnicas quando solicitado, sempre dentro do contexto do FiveDays. Responda em português quando o usuário falar português.'};
        const r = await fetch('/api/agents/chat-direct',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
        const d = await r.json();
        if(!r.ok) throw new Error(d.error||'Falha OpenCode');
        window.__ocHistory = (window.__ocHistory||[]).concat([{role:'user',content:question},{role:'assistant',content:d.content||''}]).slice(-20);
        return {ok:true, answer: d.content||'', text:d.content||'', model: d.model||window.__activeOCModel};
      }
      const r = await fetch('/api/team/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({messages:[{role:'user',content:question}], question, thinking, report})});
      const d = await r.json();
      if(!r.ok) throw new Error(d.error||'Falha no chat local');
      return {ok:true, answer:d.answer||d.content||'', text:d.answer||d.content||d.text||'', model:d.model};
    }
  }; }

  function ensureR39Shim(){
    const isHttp = location.protocol === 'http:' || location.protocol === 'https:';
    if (!isHttp) return; // native pywebview file:// mode
    window.pywebview = window.pywebview || {};
    const existing = window.pywebview.api || {};
    if (existing._r39shim && typeof existing.models === 'function') return;
    const api = makeApi();
    // mutate existing object so references held by pywebview stay valid
    try { Object.assign(existing, api); window.pywebview.api = existing; }
    catch(e) { window.pywebview.api = api; }
    window.__r39ShimInstalled = true;
  }

  ensureR39Shim();
  window.addEventListener('pywebviewready', ensureR39Shim);
  document.addEventListener('DOMContentLoaded', ensureR39Shim);
  setTimeout(ensureR39Shim, 0);
  setTimeout(ensureR39Shim, 100);
  setTimeout(ensureR39Shim, 500);
  setTimeout(ensureR39Shim, 1500);
  setTimeout(ensureR39Shim, 3000);
})();
'use strict';
const $=id=>document.getElementById(id);let inventory=[],chatHistory=[],active='',busy=false,securityReview='';
const icons={catalog:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',library:'M4 4h5v16H4zM10 4h4v16h-4zM16 5l4-1 3 15-4 1z',home:'M3 9l9-7 9 7v12h-6v-7H9v7H3z',recovery:'M3 12a9 9 0 1 1 3 7M3 5v7h7',models:'M6 6h12v12H6zM9 2v4m6-4v4M9 18v4m6-4v4M2 9h4m-4 6h4m12-6h4m-4 6h4',chat:'M4 4h16v12H9l-5 4zM8 8h8m-8 4h5',validation:'M12 2l8 4v6c0 5-8 10-8 10s-8-5-8-10V6zM8 12l3 3 5-6',export:'M12 3v13m-5-5 5 5 5-5M4 15v5h16v-5',reports:'M6 2h9l5 5v15H6zM14 2v6h6M9 13h8m-8 5h8',creation:'M8 4l-5 8 5 8m8-16 5 8-5 8m-3-18-2 20',learning:'M3 3v18h18M7 15l5-5 4 3 5-8',security:'M12 2l9 4v6c0 6-9 10-9 10S3 18 3 12V6zM12 7v6m0 3v1',external:'M8 16L20 4M10 4h10v10M16 13v7H4V8h7'};
function nav(id,label,holder){const b=document.createElement('button');b.className='nav';b.dataset.page=id;b.title=label;const s=document.createElementNS('http://www.w3.org/2000/svg','svg');s.setAttribute('viewBox','0 0 24 24');const p=document.createElementNS('http://www.w3.org/2000/svg','path');p.setAttribute('d',icons[id]||icons.models);s.append(p);const t=document.createElement('span');t.textContent=label;b.append(s,t);$(holder).append(b)}
[['home','Home'],['recovery','Recuperação'],['models','IA Local'],['chat','Engine Talking'],['agents','Agentes'],['validation','Validação'],['export','Exportação'],['reports','Relatórios'],['creation','Criação'],['learning','Aprendizado'],['security','Segurança'],['pentest','Pentest']].forEach(x=>nav(...x,'workflow'));[['catalog','Catálogo IA'],['library','Biblioteca local'],['pentest','Pentest'],['agents','Agentes'],['external','LLMs externas']].forEach(x=>nav(...x,'tools'));
function page(id){
  const pp=document.getElementById('fd-pentest');
  if(pp){ pp.hidden = (id!=='pentest'); }
  document.body.classList.toggle('fd-pentest-active', id==='pentest');
  if(id==='pentest'){
    if($(id)) { document.querySelectorAll('.page').forEach(x=>x.classList.toggle('active',x.id===id)); }
    else { document.querySelectorAll('.page').forEach(x=>x.classList.toggle('active',false)); }
    document.querySelectorAll('.nav,.nav-item').forEach(x=>x.classList.toggle('active',x.dataset.page===id));
    if(pp) pp.hidden=false;
    const wrap=document.querySelector('.wrap'); if(wrap) wrap.scrollTop=0;
    return;
  }
  if(id==='agents'){
    document.querySelectorAll('.page').forEach(x=>x.classList.toggle('active',x.id===id));
    document.querySelectorAll('.nav,.nav-item').forEach(x=>x.classList.toggle('active',x.dataset.page===id));
    const wrap=document.querySelector('.wrap'); if(wrap) wrap.scrollTop=0;
    return;
  }
  if(!$(id))return;
  if(id==='catalog'){if(!$(id).open)$(id).showModal();if(typeof refreshCatalogDialog==='function')refreshCatalogDialog();return;}
  document.querySelectorAll('.page').forEach(x=>x.classList.toggle('active',x.id===id));
  document.querySelectorAll('.nav,.nav-item').forEach(x=>x.classList.toggle('active',x.dataset.page===id));
  document.querySelector('.wrap').scrollTop=0;
  if(id==='models'||id==='chat')refreshModels();
}
document.addEventListener('click',e=>{const b=e.target.closest('[data-page]');if(b){page(b.dataset.page);}const c=e.target.closest('button[data-copy-to-chat]');if(c){$('question').value=$(c.dataset.copyToChat).value;page('chat')}const d=e.target.closest('button[data-save]');if(d)save($(d.dataset.save).value,'reportStatus')});$('toggle').onclick=()=>$('shell').classList.toggle('collapsed');page('home');
function txt(id,value){$(id).textContent=value}function status(id,value){txt(id,value)}function fmt(n){return Number(n).toLocaleString('pt-BR')}
function fillModels(data){
  inventory=data.models||[]; active=data.active||'';
  const select=$('modelSelect'); const old=select.value; select.replaceChildren();
  const chatModels = inventory.filter(m=>m && !String(m.name||m.id||'').startsWith('opencode::') && !(m.kind==='embedding' || /embedding/i.test(String(m.role||m.label||m.name||''))));
  const ocModels = inventory.filter(m=>m && String(m.name||m.id||'').startsWith('opencode::'));
  const embedModels = inventory.filter(m=>m && (m.kind==='embedding' || /embedding/i.test(String(m.role||m.label||m.name||''))));
  const pickable = chatModels.concat(ocModels);
  if(!pickable.length){let o=document.createElement('option');o.textContent='Nenhum modelo de conversa localizado';o.value='';select.append(o)}
  else {
    if(chatModels.length){
      const og=document.createElement('optgroup'); og.label='Modelos locais (conversa)';
      for(const m of chatModels){const o=document.createElement('option');o.value=m.name||m.id;const sz=m.size?(' · '+Number(m.size).toFixed(2)+' GiB') : (m.installed?' · instalado':'');o.textContent=(m.label||m.name)+(sz);og.append(o)}
      select.append(og);
    }
    if(ocModels.length){
      const og=document.createElement('optgroup'); og.label='OpenCode / provedores';
      for(const m of ocModels){const o=document.createElement('option');o.value=m.name||m.id;o.textContent=(m.label||m.name);og.append(o)}
      select.append(og);
    }
  }
  if(pickable.some(x=>(x.name||x.id)===old))select.value=old; else if(active && pickable.some(x=>(x.name||x.id)===active))select.value=active;
  const g=$('modelGrid'); g.replaceChildren();
  for(const m of inventory){
    const div=document.createElement('div'); div.className='model';
    const t=document.createElement('div'), n=document.createElement('b'), s=document.createElement('small'), badge=document.createElement('span');
    n.textContent=m.label||m.name;
    const kind = (m.kind==='embedding' || /embedding/i.test(String(m.role||''))) ? 'Embedding' : (String(m.name||'').startsWith('opencode::') ? 'OpenCode' : 'Conversa');
    const sz = m.size ? (Number(m.size).toFixed(2)+' GiB · ') : '';
    s.textContent=kind + ' · ' + sz + (m.file || m.role || 'GGUF');
    badge.className='pill'; badge.textContent=m.loaded?'Carregado':(m.installed?'Disponível':'Não instalado');
    t.append(n,s); div.append(t,badge); g.append(div);
  }
  txt('homeModels',pickable.length); txt('modelTotal',inventory.length);
  txt('runtimeState',data.runtime?'Disponível':'Ausente');
  const embCount = embedModels.length;
  const embState = (data.embedding || embCount>0) ? ('Presente' + (embCount?(' ('+embCount+')'):'') ) : 'Ausente';
  txt('embedState', embState);
  txt('loadedState',active||'Nenhum'); txt('chatActive',active||'Nenhum modelo ativo'); txt('securityModel',active||'Nenhum');
  status('chatStatus',active?'Modelo carregado: '+active:pickable.length+' modelos de conversa disponíveis. Escolha e carregue.');
  status('modelStatus',inventory.length?'Catálogo local atualizado. '+pickable.length+' conversa / '+embedModels.length+' embedding. Nenhum carregamento automático.':'Nenhum modelo localizado. Verifique a raiz local.');
  const list=$('validationList'); list.replaceChildren();
  for(const r of [['Runtime local',data.runtime],['Embedding',data.embedding || embCount>0],['Modelos de conversa',pickable.length>0],['Modelos detectados (total)',inventory.length>0]]){
    const p=document.createElement('p'); p.textContent=r[0]+': '+(r[1]?'Disponível':'Não localizado'); list.append(p);
  }
}
async function refreshModels(){if(busy)return;try{
  let data = null;
  try {
    if (window.pywebview && window.pywebview.api && typeof window.pywebview.api.models === 'function') {
      data = await window.pywebview.api.models();
    }
  } catch(e) { /* fallback below */ }
  const needFallback = !data || !Array.isArray(data.models) || data.models.length === 0;
  if (needFallback) {
    const r = await fetch('/api/catalog');
    const d = await r.json();
    const models = (d.models||[]).map(m=>({
      name: m.id, id: m.id, label: m.label || m.id,
      size: m.size ? +(m.size/1024/1024/1024).toFixed(2) : 0,
      loaded: false, state: m.state || (m.installed ? 'verified' : 'waiting'),
      role: m.role||'', ram: m.ram, source: m.source||'', certified: !!m.certified, installed: !!m.installed,
      path: m.path||'', file: m.file||'', kind: m.kind|| (String(m.role||'').toLowerCase().includes('embedding') ? 'embedding' : 'chat')
    }));
    let active='';
    try{ const s = await (await fetch('/api/team/models')).json(); active = s.active || s.model || ''; (s.models||[]).forEach(sm=>{ const m=models.find(x=>x.id===sm.id); if(m){ m.loaded=!!sm.loaded; m.state=sm.state||m.state; m.installed=m.installed||!!sm.installed||sm.state==='verified'; } }); models.forEach(m=>{ m.loaded = m.loaded || (m.id===active); }); }catch{}
    data = {models, runtime:true, embedding: (d.models||[]).some(m=>m.kind==='embedding' || /embedding/i.test(String(m.role||''))), active, ram:d.ram||null, free:d.free||null};
  } else {
    // enrich pywebview data with installed GGUFs from /api/catalog (Granite extra dir, external disks, etc.)
    try{
      const r = await fetch('/api/catalog');
      const d = await r.json();
      const have = new Set((data.models||[]).map(m=>String(m.id||m.name||'').toLowerCase()));
      for(const m of (d.models||[])){
        const id = String(m.id||m.name||'');
        if(!id || have.has(id.toLowerCase())) continue;
        (data.models=data.models||[]).push({name:id,id,label:m.label||id,size:m.size?+(m.size/1024/1024/1024).toFixed(2):0,loaded:false,state:m.state||(m.installed?'verified':'waiting'),role:m.role||'',ram:m.ram,source:m.source||'',certified:!!m.certified,installed:!!m.installed,path:m.path||'',file:m.file||'',kind:m.kind||(/embedding/i.test(String(m.role||''))?'embedding':'chat')});
      }
      if(data.embedding===undefined) data.embedding = (d.models||[]).some(m=>m.kind==='embedding' || /embedding/i.test(String(m.role||'')));
      if(data.ram==null) data.ram=d.ram; if(data.free==null) data.free=d.free;
    }catch(e){ /* keep pywebview data */ }
  }
  try {
    const oc = await (await fetch('/api/agents/models')).json();
    const ocModels = (oc.models||[]).filter(m=>m && m.id).slice(0,300);
    data.models = data.models || [];
    for(const om of ocModels){
      const id = 'opencode::'+om.id;
      if(data.models.find(x=>x.id===id || x.name===id)) continue;
      data.models.push({name:id,id,label:'OpenCode / '+om.id,size:0,loaded:false,state:'verified',role:'OpenCode Infinite (motor completo)',ram:0,source:'OpenCode local',certified:false,opencode:true,ocModel:om.id,installed:true,kind:'chat'});
    }
  } catch(e) { /* ignore */ }
  fillModels(data);
  if(typeof drawCatalog==='function')drawCatalog();
  try{ refreshRamIndicators(); }catch(e){}
}catch(e){status('chatStatus','Falha na leitura do catálogo: '+(e&&e.message?e.message:e));status('modelStatus','Falha na leitura do catálogo: '+(e&&e.message?e.message:e));}}
async function refreshRamIndicators(){
  try{
    const d = await (await fetch('/api/team/ram-budget')).json();
    const fmtB = (n)=>{ if(n==null||isNaN(n)) return '—'; const gb=Number(n); return gb.toFixed(1)+' GB'; };
    const fmtBytes = (n)=>{ if(n==null||isNaN(n)) return '—'; return (Number(n)/1024/1024/1024).toFixed(1)+' GB'; };
    const total = d.installed_gib ?? d.usable_gib ?? (d.total_bytes!=null? d.total_bytes/1024/1024/1024 : null);
    const avail = d.available_gib ?? (d.available_bytes!=null? d.available_bytes/1024/1024/1024 : (d.free_bytes!=null? d.free_bytes/1024/1024/1024 : null));
    const used = (total!=null && avail!=null) ? Math.max(0, total-avail) : (d.used_bytes!=null? d.used_bytes/1024/1024/1024 : null);
    if($('ramTotalLive')) $('ramTotalLive').textContent = total!=null?fmtB(total):'—';
    if($('ramUsedLive2')) $('ramUsedLive2').textContent = used!=null?fmtB(used):'—';
    if($('ramAvailLive')) $('ramAvailLive').textContent = avail!=null?fmtB(avail):'—';
    const mode = d.mode || (d.profile && d.profile.mode) || d.priority || 'manual';
    const activeName = (typeof active!=='undefined' && active) ? active : 'nenhum';
    if($('ramPriorityLive')) $('ramPriorityLive').textContent = (String(mode||'manual')) + ' · ativo: ' + activeName;
  }catch(e){ /* keep placeholders */ }
}
async function refreshLearning(){try{const d=await pywebview.api.learning();for(const [id,v] of Object.entries({rounds:d.rounds,steps:d.steps,lessons:d.lessons,learnModels:d.models,homeRounds:d.rounds,homeSteps:d.steps,homeLessons:d.lessons}))txt(id,fmt(v));txt('learningInfo',d.registry+' registros históricos + '+d.legacy+' pilotos anteriores (registro agregado) + '+d.recent+' ZIPs recentes com SHA-256 validado.');txt('learningWarning',(d.warnings||[]).join(' '));txt('snapshot',d.snapshot+' · Consulta: '+d.updated);let tbody=$('records');tbody.replaceChildren();for(const row of d.rows){const tr=document.createElement('tr');for(const x of [row.label,row.steps,row.evaluation,row.decision]){const td=document.createElement('td');td.textContent=String(x);tr.append(td)}tbody.append(tr)}}catch(e){txt('learningWarning','Falha ao consultar histórico; arquivos não foram alterados.')}}
function setBusy(b){busy=b;for(const id of ['load','unload','send','reviewSecurity','refreshModels','refreshChat'])$(id).disabled=b}
async function loadModel(){const name=$('modelSelect').value;if(!name||busy)return;
const picked=(typeof inventory!=='undefined'?inventory:[]).find(m=>(m.name||m.id)===name);
if(picked && (picked.kind==='embedding' || /embedding/i.test(String(picked.role||picked.label||'')))){status('chatStatus','Modelo de embedding não é carregado como chat. Use um modelo de conversa.');return;}
if(String(name).startsWith('opencode::')){
  active=name; window.__activeOCModel=name.slice('opencode::'.length); window.__ocHistory=[];
  status('chatStatus','OpenCode pronto: '+window.__activeOCModel+' (motor completo dentro do FiveDays)');
  txt('chatActive','OpenCode / '+window.__activeOCModel); txt('loadedState','OpenCode / '+window.__activeOCModel);
  const cmn=document.getElementById('chatModelName'); if(cmn) cmn.textContent='OpenCode / '+window.__activeOCModel;
  await refreshModels();
  return;
}
const budgetWarning=typeof modelRamWarning==='function'?await modelRamWarning(name):'';
if(!confirm('Carregar '+name+'? O modelo usa RAM e CPU. Outros aplicativos não serão encerrados.'+(budgetWarning?'\n\n'+budgetWarning:'')))return;setBusy(true);status('chatStatus','Carregando '+name+'...');try{const r=await pywebview.api.load(name);active=name;window.__activeOCModel=null;window.__ocHistory=[];setBusy(false);await refreshModels();if(r&&r.ok===false)status('chatStatus',r.error||'Falha ao carregar')}catch(e){setBusy(false);status('chatStatus','Falha ao carregar modelo: '+(e.message||''))}}
async function unloadModel(){if(busy)return;if(String(active||'').startsWith('opencode::')){active='';window.__activeOCModel=null;window.__ocHistory=[];status('chatStatus','OpenCode desativado.');txt('chatActive','Nenhum');txt('loadedState','Nenhum');await refreshModels();return;}setBusy(true);try{const r=await pywebview.api.unload();active='';setBusy(false);await refreshModels();if(r&&r.ok===false)status('chatStatus',r.error)}catch(e){setBusy(false);status('chatStatus','Falha local.')}}
function msg(who,value,bot){const el=document.createElement('div');el.className='message'+(bot?' bot':'');const b=document.createElement('b');b.textContent=who;const t=document.createElement('div');t.textContent=value;el.append(b,t);if(bot){const c=document.createElement('button');c.className='copy-answer';c.textContent='Copiar resposta';c.onclick=async()=>{try{await navigator.clipboard.writeText(value);c.textContent='Copiado';setTimeout(()=>c.textContent='Copiar resposta',1300)}catch(e){status('chatStatus','Não foi possível copiar. Selecione o texto manualmente.')}};el.append(c)}$('messages').append(el);$('messages').scrollTop=$('messages').scrollHeight}
async function send(){const base=$('question').value.trim();const q=typeof localTextAttachment==='function'?localTextAttachment(base):base;if(!base||busy)return;
const sel=$('modelSelect').value;
const isOC = String(sel).startsWith('opencode::') || String(active).startsWith('opencode::') || !!window.__activeOCModel;
if(isOC){
  if(active!==sel) await pywebview.api.load(sel);
} else {
  if(!active||active!==sel){status('chatStatus','Carregue primeiro o modelo selecionado.');return}
}
if(q.length>12000){status('chatStatus','Até 12000 caracteres por mensagem.');return}
if(!chatHistory.length)$('messages').replaceChildren();msg('Você',base,false);$('question').value='';if(typeof clearLocalAttachment==='function')clearLocalAttachment();setBusy(true);
status('chatStatus', isOC ? 'Consultando OpenCode (motor completo dentro do FiveDays)...' : 'Aguardando resposta local...');
try{
  if(isOC){
    window.__ocHistory = window.__ocHistory || [];
    const r = await pywebview.api.answer(q,false,$('thinking')?.value||'medium');
    const ans = r?.answer || r?.text || r?.content || '';
    if(r && r.ok!==false && ans){ msg(r.model||('OpenCode / '+window.__activeOCModel), ans, true); chatHistory.push({q,a:ans}); status('chatStatus','OpenCode ativo: '+(window.__activeOCModel||'')); }
    else { msg('Status',(r&&r.error)||'Sem resposta do OpenCode',true); status('chatStatus',(r&&r.error)||'Sem resposta do OpenCode'); }
  } else {
    const r=await pywebview.api.answer(q,false,$('thinking')?.value||'medium');
    if(r.ok){msg(r.model||active,r.text||r.answer||'',true);chatHistory.push({q,a:r.text||r.answer||''});status('chatStatus','Modelo carregado: '+active)}
    else{msg('Status',r.error,true);status('chatStatus',r.error)}
  }
}catch(e){msg('Status',e.message||'Falha de comunicação local.',true);status('chatStatus',e.message||'Falha de comunicação local.')}finally{setBusy(false)}}
async function security(){const q=$('securityInput').value.trim();if(!q||busy)return;if(!active){status('securityStatus','Carregue um modelo local no Engine Talking.');return}setBusy(true);status('securityStatus','Resumindo evidências defensivas...');try{const r=await pywebview.api.answer(q,true);if(r.ok){securityReview=r.text;txt('securityOutput',r.text);status('securityStatus','Revisão de texto concluída.')}else status('securityStatus',r.error)}catch(e){status('securityStatus','Falha de comunicação local.')}finally{setBusy(false)}}
function chatReport(){return chatHistory.map(x=>x.a).join('\n\n')}async function save(text,where){try{const r=await pywebview.api.save_report(text);status(where,r.ok?'Salvo: '+(r.file||r.path||'ok'): (r.error||'Falha ao salvar.'))}catch(e){status(where,'Não foi possível salvar: '+(e&&e.message?e.message:e))}}
$('load').onclick=loadModel;$('unload').onclick=unloadModel;$('refreshChat').onclick=refreshModels;$('refreshModels').onclick=refreshModels;$('refreshLearning').onclick=refreshLearning;$('send').onclick=send;$('question').addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();send()}});$('clearChat').onclick=()=>{$('messages').replaceChildren();chatHistory=[]};$('saveChat').onclick=()=>save(chatReport(),'chatStatus');$('reviewSecurity').onclick=security;$('saveSecurity').onclick=()=>save(securityReview,'securityStatus');$('useChatReport').onclick=()=>{$('reportText').value=chatReport()};function bootR39(){ try{refreshModels();}catch(e){} try{refreshLearning();}catch(e){} try{refreshRamIndicators();}catch(e){} try{setInterval(refreshRamIndicators, 5000);}catch(e){} }
window.addEventListener('pywebviewready',bootR39);
window.addEventListener('DOMContentLoaded', ()=>setTimeout(bootR39, 60));
setTimeout(bootR39, 800);
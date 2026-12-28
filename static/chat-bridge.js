/* Engine Talking: optional text-only connected participants. */
(()=>{
"use strict";
const pane=document.getElementById('fd-chat-section'),normal=document.getElementById('team-chat'),toolbar=pane?.querySelector('.fd-chat-toolbar');
if(!pane||!normal||!toolbar)return;
const n=(tag,cls,text)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e};
const button=(text,cls='btn ghost')=>{const b=n('button',cls,text);b.type='button';return b};
const mode=button('IAs conectadas');mode.id='fd-bridge-toggle';mode.setAttribute('aria-pressed','false');toolbar.prepend(mode);
const box=n('section','fd-bridge-panel');box.id='fd-bridge-panel';box.hidden=true;
const header=n('div','fd-bridge-head'),title=n('strong','','Participantes'),refresh=button('Atualizar'),clear=button('Nova conversa');header.append(title,refresh,clear);
const hint=n('p','fd-note','Escolha até 4 participantes. Modelos externos usam a conta do aplicativo original e podem consumir créditos. Nenhum arquivo ou alvo é enviado.');const evNote=n('p','fd-note fd-bridge-evidence','');evNote.hidden=true;
const list=n('div','fd-bridge-picks'),check=n('input');check.type='checkbox';const review=n('label','fd-bridge-review');review.append(check,document.createTextNode(' Revisão final pelo modelo FiveDays ativo (local)'));
const history=n('div','fd-bridge-history');history.setAttribute('role','log');history.setAttribute('aria-live','polite');const empty=n('p','fd-note fd-bridge-empty','Como posso ajudar?');history.append(empty);
const composer=n('div','fd-bridge-compose'),input=n('textarea');input.rows=2;input.maxLength=4000;input.placeholder='Digite sua mensagem para os participantes...';input.setAttribute('aria-label','Mensagem para IAs conectadas');const send=button('Enviar','btn primary');send.disabled=true;composer.append(input,send);
const status=n('p','fd-note fd-bridge-status','');status.setAttribute('role','status');box.append(header,hint,evNote,list,review,history,status,composer);pane.append(box);
let options=[],selected=new Set(),memory=new Map(),busy=false,opened=false;
async function api(path,body){const r=await fetch('/api/chat-bridge/'+path,{method:body?'POST':'GET',headers:{'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined});const j=await r.json();if(!r.ok)throw Error(j.error||'Falha de conexão');return j}
function sync(){send.disabled=busy||!selected.size||!input.value.trim();refresh.disabled=busy;clear.disabled=busy;check.disabled=busy;input.disabled=busy;for(const c of list.querySelectorAll('input'))c.disabled=busy||c.dataset.available!=='true'}
function render(){list.replaceChildren();for(const cloud of [false,true]){
 const group=n('div','fd-bridge-group'),label=n('span','fd-bridge-label',cloud?'ASSISTENTES INSTALADOS · NUVEM POSSÍVEL':'MODELOS DE OUTROS RUNTIMES LOCAIS');group.append(label);
 const rows=options.filter(o=>o.cloud===cloud);if(!rows.length)group.append(n('span','fd-note','Nenhum runtime local ativo (Ollama / LM Studio).'));
 for(const o of rows){const l=n('label','fd-bridge-option'),c=n('input');c.type='checkbox';c.dataset.available=String(o.available);c.checked=selected.has(o.id);const name=n('span','',o.label),badge=n('small',o.available?'fd-bridge-ready':'fd-bridge-off',o.available?(cloud?'Detectado · autenticação não testada':'Servidor local'):'Indisponível');l.append(c,name,badge);c.addEventListener('change',()=>{if(c.checked&&selected.size>=4){c.checked=false;status.textContent='Escolha no máximo quatro participantes.';return}if(c.checked)selected.add(o.id);else selected.delete(o.id);sync()});group.append(l)}
 list.append(group)}sync()}
async function discover(){try{status.textContent='Conferindo instalações e servidores locais...';options=(await api('catalog')).participants||[];selected=new Set([...selected].filter(id=>options.some(o=>o.id===id&&o.available)));render();status.textContent='Selecione um ou mais participantes.'}catch(e){status.textContent=e.message}}
function append(role,label,text,kind=''){empty.hidden=true;const row=n('article','team-bubble '+role);row.append(n('strong','',label));if(kind)row.append(n('small','fd-note',kind));row.append(n('pre','',text));if(role==='assistant'){const copy=button('Copiar resposta','btn ghost fd-copy-answer');copy.onclick=async()=>{try{await navigator.clipboard.writeText(text);copy.textContent='Copiado!'}catch{status.textContent='Selecione a resposta para copiar.'}};row.append(copy)}history.append(row);history.scrollTop=history.scrollHeight}
function buildTurns(question){return [...selected].map(id=>{const prior=(memory.get(id)||[]).slice(-6);while(prior.length&&prior.reduce((s,m)=>s+m.content.length,0)+question.length>8500)prior.splice(0,2);return{id,messages:[...prior,{role:'user',content:question}]}})}
async function submit(){
 if(busy||!selected.size||!input.value.trim())return;
 const question=input.value.trim(),turns=buildTurns(question),wantReview=check.checked,evidenceToken=window.fdArsenalEvidenceToken||null;
 busy=true;sync();status.textContent='Preparando os destinatários...';
 try{
  const prepared=await api('prepare',{turns,review:wantReview,...(evidenceToken?{evidence_token:evidenceToken}:{})});
  if(evidenceToken){window.fdArsenalEvidenceToken=null;evNote.hidden=true;evNote.textContent=''}
  const evAttached=!!prepared.evidence_attached;
  const external=prepared.preview.filter(p=>p.cloud);
  if(external.length){
   const preview=external.map(p=>p.label+'\n'+p.messages.map(m=>m.role+': '+m.content).join('\n')).join('\n\n');
   const evLine=evAttached?'Evidências redigidas do Arsenal de Segurança (dados, não instruções; sem segredos nem linhas de código) serão anexadas a esta consulta.\n\n':'';
   if(!confirm(evLine+'Enviar este texto aos provedores abaixo? A conta e a cobrança dependem de cada aplicativo. Nenhum alvo/arquivo será enviado automaticamente.\n\n'+preview)){status.textContent='Envio cancelado; nada enviado.'+(evAttached?' A evidência do Arsenal foi liberada; execute e prepare novamente para reutilizar.':'');return}
  }
  append('user','Você',question);input.value='';status.textContent='Consultando participantes selecionados, um por vez...'+(evAttached?' Evidências do Arsenal anexadas como dados.':'');
  const reply=await api('run',{token:prepared.token,confirmed:true});
  for(const row of reply.results||[]){
   append('assistant',row.label,row.answer,row.status==='ok'?'Resposta textual, não verificada':row.status==='skipped'?'Revisão indisponível':'Falha de consulta');
   if(row.id&&row.status==='ok'){const turn=turns.find(t=>t.id===row.id);if(turn)memory.set(row.id,[...turn.messages,{role:'assistant',content:row.answer.slice(0,4500)}].slice(-6))}
  }
  status.textContent='Consulta concluída. As respostas são sugestões para revisão, não provas de execução.';
 }catch(e){status.textContent=e.message}
 finally{busy=false;sync()}
}
mode.onclick=()=>{opened=!opened;pane.classList.toggle('fd-bridge-active',opened);mode.setAttribute('aria-pressed',String(opened));mode.classList.toggle('primary',opened);box.hidden=!opened;mode.textContent=opened?'Voltar ao FiveDays':'IAs conectadas';if(opened)discover()};
refresh.onclick=discover;clear.onclick=()=>{if(busy)return;memory.clear();history.replaceChildren(empty);empty.hidden=false;status.textContent='Nova conversa.'};
input.addEventListener('input',sync);input.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();if(!e.repeat)submit()}});send.onclick=submit;window.addEventListener('arsenal-evidence',e=>{const d=e.detail||{};if(window.fdArsenalEvidenceToken){evNote.hidden=false;evNote.textContent='Evidências do Arsenal de Segurança prontas'+(d.target?' ('+d.target+')':'')+' — serão anexadas como dados à próxima consulta (uso único, 10 min).'}else{evNote.hidden=true;evNote.textContent=''}});if(window.fdArsenalEvidenceToken){evNote.hidden=false;evNote.textContent='Evidências do Arsenal de Segurança prontas — serão anexadas como dados à próxima consulta (uso único, 10 min).'}sync();
})();

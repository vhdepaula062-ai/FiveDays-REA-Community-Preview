'use strict';
let choiceModels=[],setupBusy=false,setupRuntime=false,chosen=new Set();
const c=id=>document.getElementById(id);
function drawChoices(){
 const root=c('setupModels');root.replaceChildren();
 for(const m of choiceModels){
  const row=document.createElement('label');row.className='setup-choice';
  const box=document.createElement('input');box.type='checkbox';box.checked=m.installed||chosen.has(m.id);box.disabled=m.installed;
  box.onchange=()=>{if(box.checked)chosen.add(m.id);else chosen.delete(m.id);updateTotal()};
  const ti=document.createElement('div'),b=document.createElement('strong'),detail=document.createElement('small'),size=document.createElement('span');
  b.textContent=m.name;detail.textContent=m.installed?'Já localizado · SHA-256 será conferido ao carregar':m.found?'Já localizado na pasta indicada · cópia após verificar SHA-256':m.note;
  size.textContent=(m.bytes/1e9).toFixed(2)+' GB';ti.append(b,detail);row.append(box,ti,size);root.append(row)
 }
 updateTotal()
}
function updateTotal(){
 const selected=choiceModels.filter(m=>!m.installed&&chosen.has(m.id));const dl=selected.filter(m=>!m.found).reduce((s,m)=>s+m.bytes,0);const cp=selected.filter(m=>m.found).reduce((s,m)=>s+m.bytes,0);
 c('setupSize').textContent=(dl/1e9).toFixed(2)+' GB';c('setupCopy').textContent=cp?'Cópia local: '+(cp/1e9).toFixed(2)+' GB':'Modelos selecionados + runtime se necessário';
 c('setupConfirm').disabled=setupBusy||(selected.length===0&&(setupRuntime||!choiceModels.some(m=>m.installed)))
}
async function openSetup(auto=false){
 const r=await pywebview.api.model_options();choiceModels=r.models||[];setupRuntime=Boolean(r.runtime);c("setupModelPath").textContent=r.destination||"";if(auto&&setupRuntime&&choiceModels.some(m=>m.installed&&m.kind==='chat'))return;
 chosen=new Set(choiceModels.filter(m=>m.found&&!m.installed).map(m=>m.id));if(!chosen.size&&!choiceModels.some(m=>m.kind==='chat'&&m.installed))chosen.add('qwen15');c('trainingOpt').checked=Boolean(r.contribute);drawChoices();c('modelSetup').showModal()
}
c('openModelSetup').onclick=()=>{c('catalog').close();openSetup()};
c('setupClose').onclick=()=>{if(!setupBusy)c('modelSetup').close()};
c('setupAll').onclick=()=>{if(setupBusy)return;const all=choiceModels.filter(m=>!m.installed);chosen=all.every(m=>chosen.has(m.id))?new Set():new Set(all.map(m=>m.id));drawChoices()};
c('setupLocate').onclick=async()=>{if(setupBusy)return;const r=await pywebview.api.locate_models();if(r.ok){choiceModels=r.models;for(const m of choiceModels)if(m.found)chosen.add(m.id);drawChoices()}};
c('setupDestination').onclick=async()=>{
 if(setupBusy)return;const r=await pywebview.api.choose_model_destination();
 if(!r.ok){c('setupProgress').textContent=r.error||'Seleção cancelada.';return}
 choiceModels=r.models;chosen=new Set(choiceModels.filter(m=>m.found&&!m.installed).map(m=>m.id));if(!chosen.size&&!choiceModels.some(m=>m.installed&&m.kind==='chat'))chosen.add('qwen15');
 c('setupModelPath').textContent=r.destination;drawChoices();await refreshModels()
};
c('setupConfirm').onclick=async()=>{
 if(setupBusy)return;
 let ids=choiceModels.filter(m=>chosen.has(m.id)&&!m.installed).map(m=>m.id);if(!ids.length&&!setupRuntime)ids=choiceModels.filter(m=>m.installed).map(m=>m.id);if(!ids.length)return;
 setupBusy=true;c('setupClose').disabled=true;c('setupLocate').disabled=true;c('setupDestination').disabled=true;c('setupAll').disabled=true;updateTotal();
 c('setupProgress').textContent='Preparando arquivos oficiais...';
 const timer=setInterval(async()=>{try{const p=await pywebview.api.model_install_progress();if(p.state!=='idle')c('setupProgress').textContent=p.state+' · '+p.file+' · '+p.percent+'%'}catch{}},700);
 try{const r=await pywebview.api.install_models(ids);c('setupProgress').textContent=r.ok?'Arquivos preparados. Atualize o catálogo e carregue um modelo.':r.error;if(r.ok){const m=await pywebview.api.model_options();choiceModels=m.models;setupRuntime=Boolean(m.runtime);chosen.clear();await refreshModels();drawChoices()}}
 catch{c('setupProgress').textContent='Não foi possível preparar os modelos. Consulte o guia.'}
 finally{clearInterval(timer);setupBusy=false;c('setupClose').disabled=false;c('setupLocate').disabled=false;c('setupDestination').disabled=false;c('setupAll').disabled=false;updateTotal()}
};
let checkingUpdate=false;
async function checkCommunityUpdate(){
 if(checkingUpdate)return;checkingUpdate=true;
 const card=c('updateCard'),button=c('checkUpdate'),status=c('updateStatus'),detail=c('updateDetail'),download=c('updateDownload');
 button.disabled=true;button.setAttribute('aria-busy','true');card.dataset.state='checking';status.textContent='Verificando atualização…';detail.textContent='Consultando GitHub…';download.hidden=true;download.removeAttribute('href');
 let timer;
 try{
  const r=await Promise.race([pywebview.api.check_update(),new Promise((_,reject)=>{timer=setTimeout(()=>reject(new Error('timeout')),15000)})]);
  if(!r||!r.ok)throw new Error(r?.error||'Não foi possível consultar o GitHub.');
  card.dataset.state=r.status||'current';
  status.textContent=r.available?'Nova versão disponível':r.status==='ahead'?'Versão local mais recente':'Você está na última versão';
  detail.textContent='Instalada: '+r.installed+' · GitHub: '+r.version;
  if(r.available&&typeof r.app_sha256==='string'){download.title='Atualizar somente o aplicativo';download.hidden=false;}
 }catch(e){card.dataset.state='error';status.textContent='Falha na verificação';detail.textContent='Sem conexão. Tente novamente.';}
 finally{clearTimeout(timer);checkingUpdate=false;button.disabled=false;button.removeAttribute('aria-busy');}
}
c('checkUpdate').onclick=checkCommunityUpdate;
let applyingUpdate=false;
c('updateDownload').onclick=async()=>{
 if(applyingUpdate||!confirm('Atualizar o FiveDays instalado? Somente o aplicativo será baixado e substituído; os modelos e dados permanecem. O aplicativo será reaberto após a atualização.'))return;
 applyingUpdate=true;c('updateDownload').disabled=true;c('checkUpdate').disabled=true;c('updateStatus').textContent='Baixando atualização interna...';
 const timer=setInterval(async()=>{try{const r=await pywebview.api.update_progress();if(r.state==='downloading')c('updateDetail').textContent='Download: '+r.percent+'%';}catch{}},600);
 try{const r=await pywebview.api.prepare_app_update(true);if(!r.ok)throw new Error(r.error||'Não foi possível preparar.');c('updateStatus').textContent='Aplicando e reiniciando...';const k=await pywebview.api.apply_app_update(true);if(k&&!k.ok)throw new Error(k.error);}
 catch(e){c('updateStatus').textContent='Atualização não concluída';c('updateDetail').textContent=e.message||'Tente novamente.';}
 finally{clearInterval(timer);applyingUpdate=false;c('updateDownload').disabled=false;c('checkUpdate').disabled=false;}
};
c('trainingOpt').onchange=async()=>{let r=await pywebview.api.training_preference(c('trainingOpt').checked);if(!r.ok)c('setupProgress').textContent='Preferência não salva.'};
window.addEventListener('pywebviewready',()=>{openSetup(true).catch(()=>{});checkCommunityUpdate()});

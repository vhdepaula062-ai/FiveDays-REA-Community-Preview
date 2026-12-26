(() => {
 const el = id => document.getElementById(id);
 let activeFiles=[], chosen=new Set(), previewed=new Set(), busy=false;
 function trainingStatus(msg){el('trainingStatus').textContent=msg}
 function refreshExport(){
  el('trainingExport').disabled=busy||!chosen.size||!el('trainingReviewed').checked;
 }
 function drawFiles(){
  const root=el('trainingFiles'); root.replaceChildren();
  if(!activeFiles.length){root.textContent='Nenhuma evidencia compatível. Inclua um resumo, métricas ou relatório UTF-8.';return}
  for(const file of activeFiles){
   const row=document.createElement('div');row.className='row spaced';
   const review=document.createElement('button');review.type='button';review.textContent='Revisar '+file.name+' ('+file.size+' B)';
   const check=document.createElement('input');check.type='checkbox';check.disabled=!previewed.has(file.id);check.checked=chosen.has(file.id);check.setAttribute('aria-label','Incluir '+file.name);
   check.onchange=()=>{if(check.checked)chosen.add(file.id);else chosen.delete(file.id);el('trainingReviewed').checked=false;refreshExport()};
   review.onclick=async()=>{
    review.disabled=true;try{
     const r=await pywebview.api.contribution_preview(file.id);
     if(!r.ok){trainingStatus(r.error||'Arquivo indisponível.');return}
     el('trainingPreview').value=r.text;el('trainingPreviewName').textContent=r.name+' | SHA-256 '+r.sha256;
     previewed.add(file.id);check.disabled=false;trainingStatus('Leia o arquivo e marque se desejar incluí-lo.');
    }catch{trainingStatus('Falha ao ler a evidência.')}finally{review.disabled=false}
   };
   row.append(check,review);root.append(row);
  }
 }
 el('trainingOpen').onclick=()=>el('trainingDialog').showModal();
 el('trainingClose').onclick=()=>{if(!busy)el('trainingDialog').close()};
 el('trainingFolder').onclick=async()=>{
  if(busy)return;busy=true;el('trainingFolder').disabled=true;refreshExport();
  try{
   const r=await pywebview.api.contribution_folder();
   if(!r.ok){trainingStatus(r.error||'Seleção cancelada.');return}
   activeFiles=r.files;chosen.clear();previewed.clear();el('trainingReviewed').checked=false;
   el('trainingPreview').value='';el('trainingPreviewName').textContent='Selecione uma evidência para revisar.';
   drawFiles();trainingStatus(activeFiles.length+' evidência(s) disponível(is); '+r.excluded+' item(ns) não incluído(s).');
  }catch{trainingStatus('Não foi possível selecionar a pasta.')}finally{busy=false;el('trainingFolder').disabled=false;refreshExport()}
 };
 el('trainingReviewed').onchange=refreshExport;
 el('trainingExport').onclick=async()=>{
  if(busy||!chosen.size||!el('trainingReviewed').checked)return;
  busy=true;refreshExport();el('trainingFolder').disabled=true;
  try{const r=await pywebview.api.contribution_export([...chosen],true);
   trainingStatus(r.ok?'ZIP salvo: '+r.file+' | SHA-256 '+r.sha256+'. Revise e envie manualmente para um PR. Nada foi transmitido.':r.error||'Exportação cancelada.');
  }catch{trainingStatus('Não foi possível exportar.')}finally{busy=false;refreshExport();el('trainingFolder').disabled=false}
 };
 let ollamaBusy=false;
 el('ollamaCheck').onclick=async()=>{
  const sel=el('ollamaModel');sel.replaceChildren();
  el('ollamaStatus').textContent='Consultando servidor de inferência local...';
  try{
   const r=await pywebview.api.ollama_models();
   if(!r.ok){el('ollamaStatus').textContent=r.error;return}
   for(const m of r.models){const o=document.createElement('option');o.value=m.name;o.textContent=m.name;sel.append(o)}
   el('ollamaStatus').textContent=r.models.length+' modelo(s) local(is) encontrado(s). Nenhum foi iniciado.';
  }catch{el('ollamaStatus').textContent='Servidor local indisponível.'}
 };
 el('ollamaSend').onclick=async()=>{
  if(ollamaBusy||!el('ollamaConsent').checked||!el('ollamaModel').value||!el('ollamaPrompt').value.trim())return;
  ollamaBusy=true;el('ollamaSend').disabled=true;el('ollamaConsent').checked=false;el('ollamaStatus').textContent='Aguardando texto do modelo local...';
  try{
   const r=await pywebview.api.ollama_text(el('ollamaModel').value,el('ollamaPrompt').value,true);
   if(r.ok){el('extResponse').value=r.text;el('ollamaStatus').textContent=(r.limited?'Limite de geração atingido. ':'Resposta pronta abaixo. ')+(r.text.length>3000?'Selecione um trecho de até 3000 caracteres antes de anexar ao Engine Talking.':'Use como contexto no Engine Talking se desejar.')}
   else el('ollamaStatus').textContent=r.error;
  }catch{el('ollamaStatus').textContent='Falha na conversa local.'}finally{ollamaBusy=false;el('ollamaSend').disabled=false}
 };
})();

(() => {
const el=id=>document.getElementById(id);let target=null;
window.addEventListener('desktop-target',e=>{target=e.detail;el('local-ai-output').textContent='Nenhum parecer para este alvo nesta sessão.'});
if(typeof state!=='undefined'&&state.currentId)target=state.currentId;
const status=async()=>{try{const r=await fetch('/api/ai-local/status');const s=await r.json();el('local-ai-ready').textContent=s.ready?'Modelo ativo: '+s.model:'Aguardando modelo local no seletor BYET';el('local-ai-run').disabled=!s.ready;}catch(e){el('local-ai-ready').textContent='Modelo indisponível';}};
el('local-ai-run').addEventListener('click',async()=>{
if(!target||!el('desktop-owner').checked){el('local-ai-output').textContent='Selecione o alvo e confirme autoria. Primeiro diagnostique a origem.';return;}
const id=target;el('local-ai-run').disabled=true;el('local-ai-output').textContent='Analisando metadados no modelo local (pode levar alguns minutos)...';
try{const response=await fetch('/api/ai-local/'+encodeURIComponent(id)+'/advise',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({owner_confirmed:true})});const r=await response.json();if(!response.ok)throw Error(r.error||response.statusText);if(target===id)el('local-ai-output').textContent=r.report;}catch(e){if(target===id)el('local-ai-output').textContent=e.message;}finally{status();}
});
status();setInterval(status,6000);
})();

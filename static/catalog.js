(() => {
const el=id=>document.getElementById(id);const dialog=document.createElement('dialog');dialog.className='fd-catalog-dialog';dialog.id='model-catalog';
const heading=document.createElement('div');heading.className='fd-catalog-head';const h=document.createElement('h2');h.textContent='Catálogo de modelos';const close=document.createElement('button');close.className='btn ghost';close.textContent='Fechar';close.onclick=()=>dialog.close();heading.append(h,close);
const desc=document.createElement('p');desc.className='fd-note';desc.textContent='Pesos oficiais ou quantizações com procedência. Nenhum download sem sua confirmação.';const metrics=document.createElement('div');metrics.className='fd-note';const list=document.createElement('div');list.className='fd-catalog-grid';const status=document.createElement('p');status.className='fd-note';dialog.append(heading,desc,metrics,list,status);document.body.append(dialog);
const open=document.createElement('button');open.className='btn ghost fd-catalog-open';open.textContent='Catálogo IA';document.querySelector('.topbar').append(open);open.onclick=()=>{dialog.showModal();refresh();};
async function req(url,body){const r=await fetch(url,{method:body?'POST':'GET',headers:{'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined});const j=await r.json();if(!r.ok)throw Error(j.error||r.statusText);return j;}
function label(t,c='fd-note'){const n=document.createElement('div');n.className=c;n.textContent=t;return n;}
async function refresh(){if(!dialog.open)return;try{const d=await req('/api/catalog');metrics.textContent=d.ram+' GiB de RAM · '+(d.free/1e9).toFixed(2)+' GB livres';list.replaceChildren();for(const m of d.models){const box=document.createElement('div');box.className='fd-catalog-card';const title=label(m.label,'fd-catalog-model');const p=label(m.role);const info=label((m.size/1e9).toFixed(2)+' GB · RAM sugerida '+m.ram+' GiB · '+m.license);const verified=m.state==='verified';const pct=m.bytes&&m.size?Math.floor(100*m.bytes/m.size):0;const detail=label(verified?'Integridade verificada':m.state==='downloading'?'Baixando '+pct+'%':m.error||m.reason);const b=document.createElement('button');b.className='btn '+(verified?'ghost':'primary');b.textContent=verified?'Carregar no painel':m.state==='downloading'?'Baixando':m.state==='failed'?'Retomar download':'Baixar sob demanda';b.disabled=verified?false:!m.compatible||d.base_busy||!!d.download||m.state==='downloading';b.onclick=async()=>{try{if(verified){if(!confirm('Carregar '+m.label+'? O modelo em uso poderá ser encerrado.'))return;await req('/api/team/load',{model:m.id});status.textContent='Modelo solicitado; veja a aba IA Local.';}else{if(!confirm('Baixar '+m.label+' ('+(m.size/1e9).toFixed(2)+' GB). Licença: '+m.license+'. Fonte: '+m.source+'. Você concorda com a licença e autoriza o download?'))return;await req('/api/catalog/download',{model:m.id,confirmed:true});status.textContent='Download iniciado.';}refresh();}catch(e){status.textContent=e.message;}};box.append(title,p,info,detail,b);list.append(box);}if(d.base_busy)status.textContent='Downloads principais em andamento. O catálogo aguarda a fila.';}catch(e){status.textContent=e.message;}}
setInterval(refresh,3500);
})();


// Discovery is independent of the installed-model grid.
(() => {
 const d=document.querySelector('#model-catalog'); if(!d)return;
 const panel=document.createElement('section');panel.className='fd-catalog-card';
 panel.style.margin='12px 0'; const title=document.createElement('strong');title.textContent='Descobrir novos modelos';
 const row=document.createElement('div');row.style.cssText='display:flex;gap:8px;flex-wrap:wrap;margin:8px 0;';
 const source=document.createElement('select');for(const [v,n] of [['huggingface','Hugging Face'],['github','GitHub Releases'],['ollama','Ollama local']]){const o=document.createElement('option');o.value=v;o.textContent=n;source.append(o);}
 const q=document.createElement('input');q.placeholder='Nome ou autor/repositório';q.style.flex='1';q.style.minWidth='150px';
 const b=document.createElement('button');b.className='btn ghost';b.textContent='Pesquisar';
 const result=document.createElement('div');result.style.cssText='display:grid;gap:6px;max-height:300px;overflow:auto;';
 const note=document.createElement('p');note.className='fd-note';note.textContent='Modelos adicionais são consultados sob demanda. Nenhum peso é baixado automaticamente.';
 row.append(source,q,b);panel.append(title,row,note,result);d.insertBefore(panel,d.querySelector('.fd-catalog-grid'));
 source.onchange=()=>{q.disabled=source.value==='ollama';q.placeholder=source.value==='github'?'autor/repositório':'Nome ou autor/repositório';b.textContent=source.value==='ollama'?'Detectar':'Pesquisar';};
 async function call(path,obj){const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(obj)});const j=await r.json();if(!r.ok)throw Error(j.error||r.statusText);return j;}
 function line(t){const e=document.createElement('div');e.className='fd-note';e.textContent=t;result.append(e);return e;}
 async function search(provider,query,mode){result.replaceChildren();line('Consultando metadados públicos…');b.disabled=true;
 try{const a=await call('/api/catalog/discover',{provider,query,mode});result.replaceChildren();if(a.note)line(a.note);
 for(const r of a.repositories||[]){const bt=document.createElement('button');bt.className='btn ghost';bt.textContent=r.repo;bt.onclick=()=>search(provider,r.repo,'files');result.append(bt);}
 for(const m of a.artifacts||[]){const c=document.createElement('div');c.className='fd-catalog-card';const t=document.createElement('strong');t.textContent=m.label;const p=document.createElement('p');p.className='fd-note';p.textContent=(m.size/1e9).toFixed(2)+' GB • RAM estimada '+m.ram+' GiB • '+m.license+' • '+m.reason;
 const bt=document.createElement('button');bt.className='btn primary';bt.textContent='Registrar e baixar';bt.disabled=!m.compatible;bt.onclick=async()=>{if(!confirm('Baixar '+m.label+'? Fonte: '+m.provider+'/'+m.source+'; tamanho '+(m.size/1e9).toFixed(2)+' GB; licença '+m.license+'. Você aceita a licença e o download?'))return;try{bt.disabled=true;const r=await call('/api/catalog/register',{model:m.id,confirmed:true});const dl=await call('/api/catalog/download',{model:r.model,confirmed:true});bt.textContent=dl.ready?'Já instalado':'Na fila de download';}catch(e){p.textContent=e.message+' (o modelo registrado fica no catálogo)';bt.disabled=false;}};
 c.append(t,p,bt);result.append(c);}
 for(const m of a.installed||[])line(m.name+' • '+((m.size||0)/1e9).toFixed(2)+' GB • detectado, ainda não integrado');
 if(!a.repositories?.length&&!a.artifacts?.length&&!a.installed?.length)line('Nenhum modelo compatível encontrado nesta consulta.');
 }catch(e){result.replaceChildren();line(e.message);}finally{b.disabled=false;}}
 b.onclick=()=>search(source.value,q.value.trim(),source.value==='huggingface'&&!q.value.includes('/')?'search':'files');
})();


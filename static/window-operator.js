(()=>{'use strict';
const el=id=>document.getElementById(id);
let observed=null;
const target=()=>typeof state!=='undefined'?state.targets.find(t=>t.id===state.currentId):null;
const mk=(tag,txt)=>{const x=document.createElement(tag);if(txt!==undefined)x.textContent=txt;return x};
async function post(url,body){const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const d=await r.json();if(!r.ok)throw Error(d.error||r.statusText);return d}
function init(){
 const notes=el('fd-chat-pc-toggle')?.parentElement;if(!notes||el('fd-operator-open'))return;
 const toggle=mk('button','Operador');toggle.type='button';toggle.id='fd-operator-open';toggle.className='btn ghost';
 const details=mk('section');details.id='fd-operator-panel';details.hidden=true;details.style.cssText='padding:8px;border:1px solid #39505b;border-radius:8px;max-height:180px;overflow:auto;font-size:12px';
 const text=mk('p','Abra manualmente uma copia autorizada do programa. O operador le somente controles da janela e permite acoes especificas confirmadas.');
 const exe=mk('input');exe.placeholder='EXE relativo (vazio se o alvo ja e EXE)';exe.style.width='100%';
 const btn=mk('button','Observar janela');btn.type='button';btn.className='btn ghost';
 const status=mk('p','');const results=mk('div');const choices=mk('select');choices.hidden=true;
 const suggest=mk('button','Sugerir controle');suggest.type='button';suggest.className='btn ghost';suggest.onclick=async()=>{if(!observed||!target())return;const goal=el('team-input')?.value.trim()||prompt('Qual tarefa quer realizar?');if(!goal||!confirm('Pedir sugestao ao modelo local, sem executar nenhuma acao?'))return;try{const d=await post('/api/operator/advise',{confirmed:true,target_id:target().id,token:observed.token,objective:goal.slice(0,300)});status.textContent=d.suggestion?'Sugestao: '+d.suggestion.nome+' | '+(d.suggestion.operation||'invocar')+'. Confirme manualmente na lista.':'Nenhum controle adequado encontrado.';}catch(e){status.textContent=e.message;}};details.append(text,exe,choices,btn,suggest,status,results);notes.append(toggle);notes.after(details);
 toggle.onclick=()=>{details.hidden=!details.hidden;toggle.setAttribute('aria-expanded',String(!details.hidden))};
 function reset(){observed=null;results.replaceChildren();choices.hidden=true;status.textContent='';window.fdOperatorToken=null;}
 window.addEventListener('desktop-target',reset);el('team-use-target')?.addEventListener('change',reset);exe.addEventListener('input',reset);
 btn.onclick=async()=>{
   const t=target();if(!t||!el('team-use-target')?.checked||el('fd-chat-pc-toggle')?.getAttribute('aria-pressed')!=='true'){status.textContent='Selecione o alvo, confirme autoria e ative PC.';return;}
   if(!confirm('Autorizar uma leitura de controles somente da janela do alvo '+t.name+'? Nenhum programa sera iniciado.'))return;
   btn.disabled=true;
   try{
    const d=await post('/api/operator/observe',{confirmed:true,target_id:t.id,exe_relative:exe.value.trim(),window:choices.hidden?null:Number(choices.value)});
    if(target()?.id!==t.id){reset();return;}
    if(d.need_window){choices.replaceChildren(...d.windows.map(w=>{const o=mk('option',w.title);o.value=w.id;return o}));choices.hidden=false;status.textContent='Escolha a janela e observe novamente.';return;}
    observed=d;window.fdOperatorToken={token:d.token,target_id:d.target_id};status.textContent='Janela observada: '+d.window_title+' | '+d.backend+' | '+d.controls.length+' controles (2 min). Pergunte ao modelo sobre ela.';
    results.replaceChildren();
    for(const row of d.controls){const line=mk('div',row.tipo+' · '+row.nome);if(row.acao_disponivel){const b=mk('button',({select:'Selecionar',value:'Preencher número',scroll_up:'Rolar acima',scroll_down:'Rolar abaixo'})[row.operation]||'Invocar');b.type='button';b.className='btn ghost';b.onclick=async()=>{
     if(!observed||target()?.id!==t.id)return;const value=row.operation==='value'?prompt('Digite um número de teste não sensível:'):null;if(row.operation==='value'&&(value===null||!/^[-+]?[0-9]{1,10}([.,][0-9]{1,6})?$/.test(value)))return;if(!confirm('Autorizar '+b.textContent+' em '+row.nome+' na janela '+d.window_title+(value!==null?' com valor '+value:'')+'?'))return;
     try{const v=await post('/api/operator/act',{confirmed:true,target_id:t.id,token:d.token,control_id:row.id,label:row.nome,value});reset();status.textContent=v.notice;}catch(e){status.textContent=e.message;}
    };line.append(' ',b)}results.append(line)}
   }catch(e){reset();status.textContent=e.message;}finally{btn.disabled=false}
 };
}
if(el('fd-chat-pc-toggle'))init();else window.addEventListener('fd-chat-init',init);
})();

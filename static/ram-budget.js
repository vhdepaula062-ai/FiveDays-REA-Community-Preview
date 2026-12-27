(()=>{"use strict";
const host=document.getElementById("team-panel");if(!host)return;
const section=document.createElement("section");section.id="fd-ram-budget";section.className="fd-memory";
section.innerHTML='<div class="fd-memory-head"><div><strong>Foco de memória</strong><div class="team-sub">Orçamento dos modelos locais</div></div><span class="chip" id="fd-memory-installed">Detectando RAM...</span></div><div class="fd-memory-row"><label for="fd-memory-range">Meta de RAM do FiveDays <strong id="fd-memory-selected">—</strong></label><input id="fd-memory-range" type="range" min="1" max="16" value="16" disabled><button type="button" class="btn primary" id="fd-memory-apply" disabled>Aplicar foco</button></div><div class="fd-memory-kpis"><span id="fd-memory-actual">Em uso —</span><span id="fd-memory-free">Livre —</span><span id="fd-memory-effective">Efetivo —</span></div><progress id="fd-memory-progress" max="16" value="0" aria-label="Memória utilizada pelos modelos"></progress><p class="team-sub" id="fd-memory-note" aria-live="polite">Meta consultiva: o modelo poderá tentar carregar abaixo da estimativa. A RAM não será reservada fisicamente.</p><details id="fd-memory-apps" class="fd-memory-apps" hidden><summary>Aplicativos que podem liberar memória</summary><p class="team-sub">Estimativas de memória, não garantia de liberação. Salve seu trabalho. Navegadores e editores só podem ser fechados manualmente.</p><div id="fd-memory-list"></div><button class="btn ghost" type="button" id="fd-memory-close" disabled>Solicitar fechamento dos selecionados</button><p class="team-sub" id="fd-memory-close-note" aria-live="polite"></p></details>';
const grid=document.getElementById("team-models");host.insertBefore(section,grid||host.firstChild);
const $=id=>document.getElementById(id),range=$("fd-memory-range"),apply=$("fd-memory-apply"),list=$("fd-memory-list"),closer=$("fd-memory-close");
let last=null,dirty=false,busy=false,chosen=new Set();
const key=a=>a.pid+"@"+a.started;
const format=n=>Number(n).toFixed(1).replace(".",",")+" GB";
async function api(path,body){const r=await fetch(path,{method:body===undefined?"GET":"POST",headers:{"Content-Type":"application/json"},body:body===undefined?undefined:JSON.stringify(body)});const d=await r.json();if(!r.ok)throw Error(d.error||r.statusText);return d;}
function updateClose(){closer.disabled=busy||chosen.size===0;}
function draw(d){
 last=d;range.max=String(Math.max(1,d.maximum_gib));range.disabled=busy||d.maximum_gib<1;apply.disabled=busy||d.maximum_gib<1;
 if(!dirty)range.value=String(Math.max(1,d.requested_gib));
 if(Number(range.value)>d.maximum_gib&&d.maximum_gib>0)range.value=String(d.maximum_gib);
 $("fd-memory-selected").textContent=d.maximum_gib<1?"—":format(Number(range.value));
 $("fd-memory-installed").textContent=format(d.installed_gib)+" instalada";
 $("fd-memory-actual").textContent="Modelos: "+format(d.managed_gib);
 $("fd-memory-free").textContent="Livre: "+format(d.available_gib);
 $("fd-memory-effective").textContent="Efetivo: "+format(d.effective_gib);
 const p=$("fd-memory-progress");p.max=Math.max(1,d.requested_gib);p.value=Math.min(p.max,d.managed_gib);
 const notes=["Meta configurada: "+format(d.requested_gib)+". RAM útil: "+format(d.usable_gib)+". Margem recomendada: "+format(d.min_free_gib)+"."];
 if(d.shortage_gib>0.05)notes.push("Faltam aproximadamente "+format(d.shortage_gib)+" para o foco escolhido.");
 if(d.over_budget)notes.push("Modelo acima da meta; permanece permitido. Pode ficar lento se o Windows paginar.");
 if(d.pressure)notes.push("Memória sob pressão: a consulta será tentada; desempenho pode cair ou o sistema pode recusar a alocação.");
 if(d.profile){notes.push("Perfil: "+d.profile.mode+" | "+d.profile.threads+" threads | lote "+d.profile.batch+" / "+d.profile.ubatch+" | "+d.profile.context+" contexto.");if(d.profile.warning)notes.push(d.profile.warning);}
 $("fd-memory-note").textContent=notes.join(" ");
 const det=$("fd-memory-apps"),apps=d.candidates||[];
 det.hidden=d.shortage_gib<=0.05;
 chosen=new Set([...chosen].filter(k=>apps.some(a=>a.closable&&key(a)===k)));
 list.replaceChildren();
 if(!apps.length&&!det.hidden){const p=document.createElement("p");p.className="team-sub";p.textContent="Nenhum aplicativo comum elegível foi encontrado. Libere RAM manualmente ou diminua o foco.";list.append(p);}
 for(const app of apps){
  const row=document.createElement("label");row.className="fd-memory-app";
  const cb=document.createElement("input");cb.type="checkbox";cb.disabled=!app.closable||busy;cb.checked=chosen.has(key(app));cb.setAttribute("aria-label","Selecionar "+app.name);
  cb.onchange=()=>{if(cb.checked)chosen.add(key(app));else chosen.delete(key(app));updateClose();};
  const name=document.createElement("span");name.textContent=app.name+(app.closable?"":" · fechar manualmente");
  const rss=document.createElement("strong");rss.textContent=format(app.rss_gib);
  row.append(cb,name,rss);list.append(row);
 }
 updateClose();
}
range.addEventListener("input",()=>{dirty=true;$("fd-memory-selected").textContent=format(Number(range.value));});
apply.addEventListener("click",async()=>{busy=true;apply.disabled=true;try{const d=await api("/api/team/ram-budget",{requested_gib:Number(range.value)});dirty=false;draw(d);}catch(e){$("fd-memory-note").textContent=e.message;}finally{busy=false;apply.disabled=false;refresh();}});
closer.addEventListener("click",async()=>{
 const apps=(last?.candidates||[]).filter(a=>a.closable&&chosen.has(key(a))).slice(0,8);
 if(!apps.length)return;
 const desc=apps.map(a=>a.name+" ("+format(a.rss_gib)+")").join("\n");
 if(!confirm("Autoriza solicitar o fechamento NORMAL destes aplicativos?\n"+desc+"\n\nSalve o trabalho antes. O aplicativo pode pedir confirmação ou continuar na bandeja. O FiveDays não forçará o encerramento."))return;
 busy=true;updateClose();
 try{const d=await api("/api/team/ram-budget/close",{confirmed:true,apps:apps.map(a=>({pid:a.pid,started:a.started}))});chosen.clear();$("fd-memory-close-note").textContent=d.results.map(x=>(x.name||"Aplicativo")+" — "+x.note).join(" ");draw(d.budget);}catch(e){$("fd-memory-close-note").textContent=e.message;}finally{busy=false;updateClose();refresh();}
});
async function refresh(){if(busy)return;try{draw(await api("/api/team/ram-budget"));}catch(e){$("fd-memory-note").textContent=e.message;}}
refresh();setInterval(refresh,5000);
})();

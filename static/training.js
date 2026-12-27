(() => {
 const main=document.querySelector(".main"),nav=document.querySelector(".fd-tabs"),sidebar=document.querySelector(".sidebar");
 if(!main||(!nav&&!sidebar)||document.getElementById("fd-training-section"))return;
 const n=(tag,cls,t)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(t!==undefined&&t!==null)e.textContent=String(t);return e};
 const btn=(t,cls="btn ghost")=>{const b=n("button",cls,t);b.type="button";return b};
 const switcher=btn("Aprendizado","fd-tab fd-nav-item");switcher.id="fd-training-open";switcher.setAttribute("aria-controls","fd-training-section");
 const icon=document.createElementNS("http://www.w3.org/2000/svg","svg");icon.setAttribute("viewBox","0 0 24 24");icon.setAttribute("aria-hidden","true");icon.classList.add("fd-nav-icon");icon.innerHTML='<path d="M4 19V5m0 14h16M7 15l4-5 4 2 5-7m-4 0h4v4"/><circle cx="11" cy="10" r="1.4"/>';switcher.prepend(icon);
 (nav||sidebar).append(switcher);
 const pane=n("section","fd-training-section");pane.id="fd-training-section";pane.hidden=true;main.append(pane);
 const head=n("div","fd-training-head"),heading=n("div"),actions=n("div","fd-training-actions"),refresh=btn("Atualizar"),back=btn("Voltar");
 heading.append(n("h1","","Aprendizado FiveDays"),n("p","fd-training-note","Histórico local, erros, feedback, evolução e evidências. Somente leitura."));
 actions.append(refresh,back);head.append(heading,actions);pane.append(head);
 const live=n("p","fd-training-note","Aguardando registros."),kpis=n("div","fd-training-kpis"),scope=n("section","fd-training-card fd-training-scope");
 const tabs=n("div","fd-training-tabs"),body=n("div","fd-training-body");pane.append(live,kpis,scope,tabs,body);
 const sections=[["history","Histórico"],["feedback","Erros e feedback"],["evolution","Evolução"],["evidence","Evidências"],["models","Modelos"]];
 let current="history",data=null,timer=null,pending=false;const buttons={};
 for(const [key,title] of sections){const b=btn(title,"btn ghost fd-training-tab");b.onclick=()=>{current=key;renderBody()};buttons[key]=b;tabs.append(b)}
 const text=(x)=>x===null||x===undefined||x===""?"—":String(x);
 const num=(x)=>Number.isFinite(x)?x.toLocaleString("pt-BR"):"—";
 const count=(rows)=>Object.entries(rows||{}).map(([k,v])=>k+": "+v).join(" · ")||"Sem etapas registradas";
 const fmtStatus=(s)=>{const t=text(s),cls=/failed|erro|invalid|blocked|truncad/i.test(t)?"bad":/passed|success|verified|complete$|source-ready|review-ready/i.test(t)?"ok":/length|pending|review|required|loading|generat|waiting|preliminary/i.test(t)?"warn":"";return n("span","fd-training-badge "+cls,t)};
 function card(title){const c=n("section","fd-training-card");c.append(n("h3","",title));return c}
 function table(headers,rows){const wrap=n("div","fd-training-tablewrap"),t=n("table","fd-training-table"),thead=n("thead"),tr=n("tr");headers.forEach(x=>tr.append(n("th","",x)));thead.append(tr);t.append(thead);const tb=n("tbody");
  for(const row of rows){const r=n("tr");for(const item of row){const td=n("td");if(item instanceof Node)td.append(item);else td.textContent=text(item);r.append(td)}tb.append(r)}t.append(tb);wrap.append(t);return wrap}
 function addNote(parent,s){if(s)parent.append(n("p","fd-training-note",s))}
 function detail(title,sub){const d=n("details","fd-training-details"),sum=n("summary","",title),inner=n("div","fd-training-details-content");d.append(sum,inner);addNote(inner,sub);return [d,inner]}
 function renderOverview(){if(!data)return;kpis.replaceChildren();const s=data.summary;for(const [label,value] of [["Rodadas registradas",s.runs],["Lições",s.lessons],["Modelos verificados",s.models_verified],["Falhas de etapa",s.failed_stages]]){const c=n("div","fd-training-kpi");c.append(n("div","fd-training-note",label),n("strong","",num(value)));kpis.append(c)}
  scope.replaceChildren(n("h3","","O que significa aprendizado nesta fase"));addNote(scope,data.scope.llm_note);addNote(scope,data.scope.classifier_note);
  if(data.read_issues.length)addNote(scope,"Atenção: "+data.read_issues.length+" registro(s) temporariamente indisponível(is). A tela não presume resultados.");
 }
 function renderHistory(){if(!data.history.length){const c=card("Sem rodadas registradas");addNote(c,"Os relatórios aparecem quando o treinamento salva metadados.");body.append(c);return;}
  for(const r of data.history){const [d,c]=detail(r.title+" · "+text(r.status),(r.updated?"Atualizado: "+r.updated+" · ":"")+r.scope+". "+count(r.counts));if(r.current)addNote(c,"Etapa atual: "+r.current);
    const rows=r.stages.map(x=>[x.stage||x.name||x.role||"Etapa",x.model,fmtStatus(x.status),x.file,x.finish_reason,x.generation_seconds!==null?num(x.generation_seconds)+" s":"—",num(x.tokens.total_tokens),x.passed!==null?x.passed+"/"+x.total:x.error||"—"]);
    if(rows.length)c.append(table(["Etapa","Modelo","Estado","Artefato","Término","Tempo","Tokens","Teste / erro"],rows));
    if(r.truncated_records)addNote(c,"Este registro excedeu o limite visual de 250 etapas.");body.append(d);
  }
 }
 function renderFeedback(){const err=card("Falhas realmente registradas");const rows=[];for(const r of data.history)for(const x of r.stages)if(x.status==="failed"||x.error||x.finish_reason==="length")rows.push([r.title,x.stage||x.name||x.role,x.model,fmtStatus(x.status),x.error||"Saída atingiu limite de tokens; revisão necessária.",x.tip]);
  if(rows.length)err.append(table(["Rodada","Etapa","Modelo","Estado","Observação","Orientação"],rows));else addNote(err,"Nenhuma falha registrada nos metadados disponíveis.");body.append(err);
  for(const l of data.lessons){const [d,c]=detail(l.case||l.challenge||l.id,text(l.status)+(l.updated?" · "+l.updated:""));
    if(!l.detail_available)addNote(c,l.note);else{
      for(const [title,value] of [["Observado",l.observed],["Esperado",l.expected],["Feedback",l.feedback],["Resolução observada",l.resolution],["Regra registrada",l.rule],["Evidência",l.evidence]])if(value){const item=n("div","fd-training-item");item.append(n("strong","",title),n("p","fd-training-note",value));c.append(item)}
      if(l.findings?.length)c.append(table(["Modelo","Artefato","Falha observada","Esperado","Teste proposto"],l.findings.map(f=>[f.model,f.file,f.observed,f.expected,f.test])));
      if(l.guided_rows?.length)c.append(table(["Etapa","Modelo","Estado","Erro","Orientação","Tempo"],l.guided_rows.map(f=>[f.stage,f.model,fmtStatus(f.status),f.error,f.tip,num(f.generation_seconds)+" s"])));
      if(l.holdout?.length){const items=n("div","fd-training-list");items.append(n("strong","","Casos reservados / proposta de validação"));for(const v of l.holdout)items.append(n("p","fd-training-note",v));c.append(items)}
    }body.append(d);
  }
 }
 function renderEvolution(){
  const base=data.baseline;if(base){const c=card("Classificador incremental — baseline sintético");addNote(c,base.scope);addNote(c,"Amostras: "+num(base.dataset_rows)+" | treino: "+num(base.train)+" | teste reservado: "+num(base.test)+" | classificador salvo: "+(base.classifier_saved?"sim":"não detectado"));
    const rows=[];for(const [name,m] of [["Regras de referência",base.baseline],["Naive Bayes incremental",base.incremental_nb]])if(m)rows.push([name,num(m.cases),num(m.correct),num(m.abstained),Number.isFinite(m.accuracy)?(100*m.accuracy).toLocaleString("pt-BR",{maximumFractionDigits:2})+"%":"—"]);
    if(rows.length)c.append(table(["Método","Casos","Acertos","Abstenções","Acurácia registrada"],rows));for(const l of base.limits)addNote(c,l);body.append(c);}
  for(const e of data.evolution){const c=card(e.title);const grid=n("div","fd-training-grid");for(const [k,v] of [["Antes",e.before],["Depois",e.after]]){const item=n("div","fd-training-item");item.append(n("strong","",k),n("p","fd-training-note",count(v)));grid.append(item)}c.append(grid);
    if(e.pairs.length)c.append(table(["Etapa comparável","Antes","Depois","Falha antes / depois"],e.pairs.map(r=>[r.label,fmtStatus(r.before),fmtStatus(r.after),(r.before_error||"—")+" → "+(r.after_error||"—")])));
    addNote(c,e.limitation);body.append(c);}
 }
 function renderEvidence(){const c=card("Builds e testes independentes registrados");addNote(c,data.scope.evidence_note);
  const rows=[];for(const r of data.history)for(const e of r.validation||[])rows.push([e.model,e.exe,fmtStatus(e.build),e.tests,e.gui,e.source_modified===false?"não":e.source_modified===true?"sim":"—",e.exe_present?(e.exe_size_matches?"tamanho confere":"tamanho divergente/não registrado"):"não encontrado"]);
  if(rows.length)c.append(table(["Modelo","Executável","Build","Testes","GUI","Fonte modificada","Presença local"],rows));else addNote(c,"Nenhum build/teste encontrado.");
  body.append(c);for(const r of data.history){if(!r.validation.length)continue;const [d,inner]=detail(r.title+" — hashes anotados","Hashes registrados no relatório de validação. Não recalculados pela tela.");for(const e of r.validation){const item=n("div","fd-training-item");item.append(n("strong","",text(e.model)),n("p","fd-training-note","Fonte: "+text(e.source)+"\nSHA-256 fonte: "+text(e.source_sha256)+"\nEXE: "+text(e.exe)+"\nSHA-256 EXE: "+text(e.exe_sha256)));inner.append(item)}body.append(d)}
 }
 function renderModels(){const proof=card("Fine-tuning LoRA real | artefatos validados");addNote(proof,"Pesos do adaptador, SHA-256, logs e matrizes LoRA B conferidos. O modelo-base fica intacto. Aprovação de qualidade e uso no motor local são separados.");
  const rows=(data.fine_tuning||[]).map(x=>[x.name,x.base_model,fmtStatus(x.verified?"verified":"pending"),num(x.steps),num(x.trainable_parameters),num(x.b_nonzero),x.evaluation,x.decision]);if(rows.length)proof.append(table(["Adaptador","Modelo base","Evidência","Passos registrados","Parâmetros","Valores B não zero","Avaliação independente","Decisão"],rows));else addNote(proof,"Sem artefato validado.");
  for(const x of data.fine_tuning||[]){const [d,inner]=detail(x.name+" | "+(x.verified?"SHA-256 conferido":"Não comprovado"),x.artifact);if(x.verified){addNote(inner,"SHA-256 ZIP: "+x.sha256);addNote(inner,"SHA-256 pesos: "+x.tensor_sha256);addNote(inner,"Revisão: "+x.revision+" | rank "+x.rank+" | "+num(x.b_matrices)+" matrizes B | "+num(x.logged_losses)+" perdas registradas | "+(x.proof_label||"log por passo"));addNote(inner,"Artefato preservado; não promovido ao motor local.");}else addNote(inner,x.error);proof.append(d);}body.append(proof);
  const c=card("Pesos locais e estado verificado");addNote(c,"Estado de instalação registrado, não avaliação de habilidade ou prova de treinamento dos pesos.");
   if(data.models.length)c.append(table(["Modelo","Estado","Tamanho registrado","SHA registrado","Fine-tuning comprovado"],data.models.map(m=>[m.id,fmtStatus(m.state),Number.isFinite(m.bytes)?(m.bytes/1e9).toFixed(2)+" GB":"—",m.sha_recorded?"sim":"não",m.weight_fine_tuning_verified?"comprovado":"não comprovado neste checkpoint"])));
   else addNote(c,"Nenhum status local de modelo encontrado.");body.append(c);}
 function renderBody(){for(const [k,b] of Object.entries(buttons))b.classList.toggle("active",k===current);body.replaceChildren();if(!data)return;({history:renderHistory,feedback:renderFeedback,evolution:renderEvolution,evidence:renderEvidence,models:renderModels})[current]();}
 async function poll(){if(pane.hidden||pending)return;pending=true;refresh.disabled=true;
   try{const r=await fetch("/api/training/dashboard");const j=await r.json();if(!r.ok)throw Error(j.error||r.statusText);
    const next=JSON.stringify([j.history,j.lessons,j.models,j.baseline,j.evolution,j.read_issues,j.fine_tuning]);
    const prev=data?JSON.stringify([data.history,data.lessons,data.models,data.baseline,data.evolution,data.read_issues,data.fine_tuning]):null;
    data=j;live.textContent="Consulta: "+j.checked_at+" · "+num(j.summary.stage_records)+" etapas registradas · sem executar modelos.";
    if(next!==prev){const expanded=[...body.querySelectorAll("details")].map(x=>x.open);renderOverview();renderBody();[...body.querySelectorAll("details")].forEach((e,i)=>{if(expanded[i])e.open=true});}
   }catch(e){live.textContent="Histórico temporariamente indisponível: "+e.message;}
   finally{pending=false;refresh.disabled=false;}
 }
 function show(){
   const cr=document.getElementById("fd-creation-open");if(document.body.classList.contains("fd-creation-active")&&cr)cr.click();
   pane.hidden=false;document.body.classList.add("fd-training-active");switcher.classList.add("active");switcher.setAttribute("aria-expanded","true");poll();clearInterval(timer);timer=setInterval(poll,10000);
 }
 function hide(){pane.hidden=true;document.body.classList.remove("fd-training-active");switcher.classList.remove("active");switcher.setAttribute("aria-expanded","false");clearInterval(timer);}
 switcher.onclick=()=>pane.hidden?show():hide();refresh.onclick=poll;back.onclick=hide;
 nav?.addEventListener("click",e=>{const b=e.target.closest(".fd-tab");if(b&&b!==switcher&&!pane.hidden)hide()},true);
 window.addEventListener("desktop-target",()=>{if(!pane.hidden)hide()});
 document.getElementById("fd-creation-open")?.addEventListener("click",()=>{if(!pane.hidden)hide()},true);
})();


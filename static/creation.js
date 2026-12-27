(() => {
  const main=document.querySelector(".main"),top=document.querySelector(".topbar");
  if(!main||!top||document.getElementById("fd-creation"))return;
  const n=(tag,cls,text)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text)e.textContent=text;return e;};
  const button=(text,cls="btn ghost")=>{const b=n("button",cls,text);b.type="button";return b;};
  const card=(title)=>{const c=n("section","panel fd-create-card");c.append(n("h3","",title));return c;};
  const field=(label,elem)=>{const e=n("label","",label);e.append(elem);return e;};
  const menu=button("Criação");menu.id="fd-creation-open";menu.setAttribute("aria-controls","fd-creation");top.append(menu);
  const nav=document.querySelector(".fd-tabs");
  const navButton=button("Criação","fd-tab");navButton.setAttribute("aria-controls","fd-creation");nav?.append(navButton);
  const pane=n("section","fd-create-section");pane.id="fd-creation";pane.hidden=true;main.append(pane);
  const header=n("div","fd-create-head"), title=n("div"), back=button("Voltar à recuperação");
  title.append(n("h1","","Laboratório de Criação"),n("p","fd-create-note","Crie código original com IA local, acompanhe as etapas e salve os rascunhos para revisão."));
  header.append(title,back);pane.append(header);
  const grid=n("div","fd-create-grid"), left=card("1. Novo projeto"),right=card("2. Código e evidências");
  grid.append(left,right);pane.append(grid);
  const name=n("input");name.placeholder="Ex.: Calculadora";name.maxLength=80;
  const prompt=n("textarea");prompt.placeholder="Descreva o programa, funcionalidades e requisitos.";prompt.maxLength=2400;
  const lang=n("select");for(const [v,t] of [["python","Python"],["html","HTML autônomo"],["javascript","JavaScript"],["typescript","TypeScript"],["rust","Rust"],["csharp","C#"]]){const o=n("option","",t);o.value=v;lang.append(o)}
  const mode=n("select");for(const [v,t] of [["individual","Modelo individual"],["team","Equipe Five Days"]]){const o=n("option","",t);o.value=v;mode.append(o)}
  const model=n("select");const fields=n("div","fd-create-fieldrow");fields.append(field("Linguagem",lang),field("Modo",mode));
  const refs=n("input");refs.type="checkbox";refs.checked=true;const refsLabel=field("Usar biblioteca local de referências (sem internet)",refs);
  const consent=n("input");consent.type="checkbox";const consentLabel=field("Confirmo: gerar código original localmente; não executar o código.",consent);
  consentLabel.style.display="flex";consentLabel.style.alignItems="center";consent.style.width="auto";
  const actions=n("div","fd-create-actions"),start=button("Gerar candidato","btn primary"),cancel=button("Parar após etapa");
  actions.append(start,cancel);
  const note=n("p","fd-create-note","Somente o seu prompt é entregue ao modelo local. Não acessa alvos, não transmite arquivos e não executa, compila ou instala o código.");
  const status=n("p","fd-create-note fd-create-status","Aguardando ação.");
  left.append(field("Nome do projeto",name),field("Prompt do projeto (12–2.400 caracteres)",prompt),fields,field("Modelo verificado",model),refsLabel,consentLabel,actions,note,status);
  const stages=n("div","fd-create-stages"),summary=n("div","fd-create-summary","Nenhum resultado selecionado.");
  const code=n("pre","fd-create-code","O código aparecerá aqui.");code.tabIndex=0;
  const out=n("p","fd-create-note"),open=button("Abrir pasta salva", "btn ghost");open.disabled=true;
  right.append(stages,summary,code,out,open);
  const below=n("div","fd-create-grid"),historyCard=card("Histórico local"),benchCard=card("Benchmark de calculadora — evidências observadas");
  const hlist=n("div","fd-create-history"),blist=n("div","fd-create-bench"),bst=n("p","fd-create-note","Sem evidência registrada.");
  historyCard.append(n("p","fd-create-note","Cada geração fica numa pasta nova, com respostas, código e relatório. Nenhuma substituição."),hlist);
  benchCard.append(bst,blist); const leftColumn=n("div","fd-create-column"),rightColumn=n("div","fd-create-column"); leftColumn.append(left,historyCard);rightColumn.append(right,benchCard);grid.append(leftColumn,rightColumn);
  let data=null,selectedRun=null,activeStage=-1,viewRun=null,poll=null,loading=false;
  async function req(path="",body){
    const r=await fetch("/api/creation"+path,{method:body?"POST":"GET",headers:{"Content-Type":"application/json"},body:body?JSON.stringify(body):undefined});
    const j=await r.json();if(!r.ok)throw Error(j.error||r.statusText);return j;
  }
  function enable(){
    const running=data?.run?.status==="running",busy=!!data?.busy;
    model.disabled=mode.value==="team"||running;mode.disabled=running;
    start.disabled=loading||running||busy||!consent.checked||!name.value.trim()||prompt.value.trim().length<12||(mode.value==="team"?!data?.team_ready:!model.value);
    cancel.disabled=!running;open.disabled=!viewRun?.id;
  }
  function draw(r){
    viewRun=r;if(!r?.id){stages.replaceChildren();summary.textContent="Nenhum resultado selecionado.";code.textContent="O código aparecerá aqui.";out.textContent="";enable();return;}
    stages.replaceChildren();const all=r.stages||[];
    if(activeStage<0||activeStage>=all.length)activeStage=all.length-1;
    all.forEach((s,i)=>{const b=button((i+1)+". "+s.role);b.classList.toggle("active",i===activeStage);b.onclick=()=>{activeStage=i;draw(r)};stages.append(b)});
    const s=all[activeStage],v=s?.review;
    const stat="Status: "+r.status+" — "+(r.phase||"");
    summary.textContent=stat+(s?"\nModelo: "+s.model+"\nGeração: "+s.generation_seconds+" s\nAnálise: "+v.static_check+"\nCompilação: "+v.compile+" | Testes: "+v.tests+" | Interface: "+v.gui+"\n"+(v.errors.length?"Pendências: "+v.errors.join("; ")+"\n":"")+(v.notes.length?"Observações: "+v.notes.join("; ")+"\n":"")+"Funcionamento: não comprovado.":"\nAguardando resposta.");
    code.textContent=s?.code||s?.answer||"Aguardando a geração desta etapa.";
    out.textContent="Pasta: "+r.output+(s?.source?"\nArquivo: "+s.source:"");
    enable();
  }
  function renderBench(b){
    bst.textContent="Estado: "+b.status+(b.current?" · "+b.current:"")+". Compilação e testes são evidências distintas de verificação manual da interface.";
    blist.replaceChildren();for(const row of b.results||[]){
      const box=n("div","fd-create-bench-row"),h=n("strong","",String(row.model||"Modelo"));box.append(h,n("div","","Build: "+(row.build||"não registrado")+" | Testes: "+(row.tests||"não registrado")),n("div","","GUI: "+(row.gui||"não registrada")+" | Código modificado: "+(row.source_modified===false?"não":row.source_modified===true?"sim":"não registrado")));blist.append(box);
    }
    if(b.rust){
      const r=b.rust, box=n("div","fd-create-bench-row");
      box.append(n("strong","","Rust / Tauri — geração de fontes"),n("div","","Estado: "+r.status+(r.current?" · "+r.current:"")),n("div","","Etapas com fontes/parecer: "+r.completed_stages),n("p","fd-create-note",r.note));
      for(const stage of r.stages||[]){box.append(n("div","fd-create-note",(stage.stage||"Etapa")+" · "+(stage.model||"modelo não registrado")+" · "+(stage.status||"não registrado")))}
      blist.append(box);
    }
  }
  async function refresh(){
    if(pane.hidden)return;
    try{
      const d=await req();data=d;
      const old=model.value;const ids=d.models.map(x=>x.id).join("|");
      if(model.dataset.ids!==ids){model.dataset.ids=ids;model.replaceChildren();for(const m of d.models){const op=n("option","",m.label);op.value=m.id;model.append(op)}if(d.models.some(m=>m.id===old))model.value=old;}
      const r=d.run;status.textContent=r?.id?(r.phase||r.status)+(r.stage?" · "+r.stage+"/"+r.total:"")+(r.active_model?" · "+r.active_model:""):d.busy?"Motor local ocupado; aguarde.":"Aguardando ação.";
      if(d.benchmark.busy)status.textContent+=" Benchmark em andamento.";
      if(r?.id&&(!selectedRun||selectedRun===r.id)){if(viewRun?.id!==r.id||viewRun?.stages?.length!==r.stages?.length)activeStage=-1;draw(r)} 
      hlist.replaceChildren();for(const h of d.history||[]){const b=button(h.name+" · "+h.created+" · "+h.status);b.onclick=async()=>{try{selectedRun=h.id;activeStage=-1;draw(await req("/"+encodeURIComponent(h.id)))}catch(e){status.textContent=e.message}};hlist.append(b)}
      renderBench(d.benchmark);enable();
    }catch(e){status.textContent=e.message;}
  }
  function show(){
    pane.hidden=false;document.body.classList.add("fd-creation-active");menu.classList.add("active");navButton.classList.add("active");
    selectedRun=null;activeStage=-1;refresh();clearInterval(poll);poll=setInterval(refresh,2500);
  }
  function hide(){
    pane.hidden=true;document.body.classList.remove("fd-creation-active");menu.classList.remove("active");navButton.classList.remove("active");clearInterval(poll);
  }
  menu.onclick=()=>pane.hidden?show():hide();navButton.onclick=show;back.onclick=hide;
  window.addEventListener("desktop-target",()=>{if(!pane.hidden)hide()});
  for(const input of [name,prompt,mode,model,consent])input.addEventListener("input",enable);
  start.onclick=async()=>{
    loading=true;enable();
    try{selectedRun=null;activeStage=-1;const r=await req("/start",{confirmed:consent.checked,name:name.value,prompt:prompt.value,language:lang.value,mode:mode.value,model:model.value,use_references:refs.checked});draw(r);status.textContent=r.phase;await refresh();}
    catch(e){status.textContent=e.message;}finally{loading=false;enable();}
  };
  cancel.onclick=async()=>{try{const r=await req("/cancel",{});status.textContent=r.message;}catch(e){status.textContent=e.message}};
  open.onclick=async()=>{try{await req("/"+encodeURIComponent(viewRun.id)+"/open",{});}catch(e){status.textContent=e.message}};
  enable();
})();


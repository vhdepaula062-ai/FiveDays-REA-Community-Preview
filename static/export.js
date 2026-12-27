(() => {
  const el=id=>document.getElementById(id);
  const pane=el("fd-export"), controls=pane?.querySelector(".adaptive-controls");
  if(!pane||!controls)return;
  const card=controls.closest(".fd-card");
  if(card){
    const heading=card.querySelector("h3");if(heading)heading.textContent="Exportar resultados";
    const note=card.querySelector(".fd-note");if(note)note.textContent="Escolha o conteúdo e o local de saída. Os originais ficam intactos.";
    const oldRow=card.querySelector(".fd-action-row");if(oldRow)oldRow.style.display="none";
  }
  const status=el("adaptive-status"), ai=el("adaptive-ai"), start=el("adaptive-start");
  const aiLabel=ai.closest("label");
  controls.replaceChildren();
  function node(tag,cls,txt){const e=document.createElement(tag);if(cls)e.className=cls;if(txt)e.textContent=txt;return e;}
  function btn(txt,cls="btn ghost"){const b=node("button",cls,txt);b.type="button";return b;}
  let current=null, busy=false, generation=0, last=null;
  const intro=node("h4","","1. O que deseja exportar?");
  const chooser=node("select","engine-select");
  chooser.setAttribute("aria-label","Tipo de exportação");
  for(const [v,t] of [["files","Arquivos recuperados + ZIP"],["reports","Relatórios e especificação + ZIP"]]){
    const op=node("option","",t);op.value=v;chooser.append(op);
  }
  chooser.style.width="100%";chooser.style.maxWidth="420px";
  const explain=node("p","desktop-muted");
  const verified=node("div","desktop-muted","Projeto reconstruído e validado: ainda não disponível. Relatórios, pareceres e cópias não comprovam funcionamento; a implementação precisa de testes independentes.");
  const next=node("h4","","2. Onde deseja salvar?");
  const path=node("pre","desktop-summary","Selecione um alvo.");
  path.style.whiteSpace="pre-wrap";path.style.overflowWrap="anywhere";
  path.setAttribute("aria-label","Pasta de destino");
  const buttons=node("div","fd-action-row"), pick=btn("Escolher pasta…"), reset=btn("Usar pasta padrão");
  buttons.append(pick,reset);
  const footer=node("div","fd-action-row"), open=btn("Abrir pasta do resultado");
  start.textContent="Exportar arquivos + ZIP";
  footer.append(start,open);
  const reportCount=node("p","desktop-muted");
  status.textContent="Aguardando ação.";
  aiLabel.title="Cria somente um plano de trabalho, sem transmissão.";
  controls.append(intro,chooser,explain,verified,reportCount,next,path,buttons,aiLabel,footer,status);
  function sync(){
    const reports=chooser.value==="reports";
    explain.textContent=reports?"Somente documentos que o painel já gerou: especificação, validação declarada e pareceres disponíveis.":"Copia os arquivos acessíveis em uma pasta nova, calcula SHA-256, registra pendências e cria recuperacao.zip. O limite atual da cópia é 512 MiB; isso não reconstrói código ausente.";
    aiLabel.style.display=reports?"none":"";
    start.textContent=reports?"Exportar relatórios + ZIP":"Exportar arquivos + ZIP";
    start.disabled=busy||!current;pick.disabled=busy||!current;reset.disabled=busy||!current;chooser.disabled=busy;
    open.disabled=busy||!last;
  }
  chooser.addEventListener("change",sync);
  async function req(suffix="",data){
    const response=await fetch("/api/export/"+encodeURIComponent(current)+suffix,{method:data?"POST":"GET",headers:{"Content-Type":"application/json"},body:data?JSON.stringify(data):undefined});
    const j=await response.json();if(!response.ok)throw Error(j.error||response.statusText);return j;
  }
  function owned(){if(!current||!el("desktop-owner")?.checked)throw Error("Confirme autorização na aba Recuperação antes de exportar.");}
  async function update(target){
    current=target;last=null;status.textContent="Aguardando ação.";
    const g=++generation;sync();
    if(!target)return;
    try{const j=await req();if(g!==generation)return;
      path.textContent=j.destination; reportCount.textContent=j.report_count+" relatório(s) disponível(is).";
      last=j.last||null;sync();
    }catch(e){if(g===generation)status.textContent=e.message;}
  }
  async function changeFolder(resetChoice=false){
    const g=generation;
    try{owned(); busy=true;sync();const j=await req("/pick",{owner_confirmed:true,reset:resetChoice});if(g===generation){path.textContent=j.destination;status.textContent=j.cancelled?"Seleção cancelada; destino anterior preservado.":"Pasta de saída definida. Uma nova subpasta será criada ao exportar.";}}
    catch(e){if(g===generation)status.textContent=e.message;}
    finally{busy=false;sync();}
  }
  pick.onclick=()=>changeFolder(false);reset.onclick=()=>changeFolder(true);
  async function run(){
    if(busy)return;let g=generation;
    try{
      owned();busy=true;sync();
      status.textContent=chooser.value==="reports"?"Exportando documentos existentes…":"Copiando e verificando arquivos acessíveis…";
      const j=await req("",{owner_confirmed:true,mode:document.querySelector("input[name=desktop-mode]:checked").value,kind:chooser.value,ai_plan:chooser.value==="files"&&ai.checked});
      if(g!==generation)return;
      last=j;
      status.textContent="Resultado: "+j.status+"\nItens exportados: "+j.copied+"\nPendências: "+j.blocked+"\nPasta: "+j.output+"\nZIP: "+j.zip+"\nFuncionamento do projeto: não verificado.";
      if(j.ai_plan)status.textContent+="\nPlano de trabalho incluído; nenhuma transmissão.";
      if(typeof refreshDetail==="function")await refreshDetail();
    }catch(e){if(g===generation)status.textContent="Erro: "+e.message;}
    finally{busy=false;sync();}
  }
  start.onclick=run;window.addEventListener("adaptive-run",run);
  open.onclick=async()=>{try{await req("/open",{});}catch(e){status.textContent=e.message;}};
  window.addEventListener("desktop-target",e=>update(e.detail));
  const tab=document.querySelector("[aria-controls='fd-export']");
  tab?.addEventListener("click",()=>{if(current&&!busy)req().then(j=>{path.textContent=j.destination;reportCount.textContent=j.report_count+" relatório(s) disponível(is).";last=j.last||last;sync();}).catch(()=>{});});
  sync();if(typeof state!=="undefined"&&state.currentId)update(state.currentId);
})();


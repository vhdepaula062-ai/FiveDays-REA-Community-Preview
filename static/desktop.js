
(() => {
  const el=id=>document.getElementById(id);
  const features=["Inicialização e encerramento","Navegação e atalhos","Entradas e formulários","Operações principais","Leitura e gravação de dados","Importação e exportação","Configurações e dependências","Integrações autorizadas","Tratamento de erros","Desempenho e compatibilidade"];
  const choices=[["pending","Pendente"],["observed","Observado"],["rebuilt","Reconstruído"],["verified","Validado"],["blocked","Bloqueado"],["na","Não se aplica"]];
  let visibleId=null;
  const render=(rows=[])=>{
    el("desktop-matrix").replaceChildren();
    for(const feature of features){
      const item=rows.find(r=>r.feature===feature)||{};
      const row=document.createElement("div");row.className="desktop-row";
      const label=document.createElement("span");label.textContent=feature;
      const s=document.createElement("select");s.setAttribute("aria-label",feature+" status");
      for(const [value,text] of choices){const o=document.createElement("option");o.value=value;o.textContent=text;s.append(o);}
      s.value=item.status||"pending";
      const evidence=document.createElement("input");evidence.placeholder="Evidência / caso de teste";evidence.value=item.evidence||"";evidence.setAttribute("aria-label",feature+" evidência");
      row.dataset.feature=feature;row.append(label,s,evidence);el("desktop-matrix").append(row);
      s.addEventListener("change",coverage);evidence.addEventListener("input",coverage);
    }coverage();
  };
  const matrix=()=>Array.from(el("desktop-matrix").children).map(row=>({feature:row.dataset.feature,status:row.querySelector("select").value,evidence:row.querySelector("input").value.trim()}));
  function coverage(){const rows=matrix(), applicable=rows.filter(r=>r.status!=="na").length, checked=rows.filter(r=>r.status==="verified" && r.evidence).length;el("desktop-coverage").textContent=checked+"/"+applicable+" áreas com validação declarada e evidência"; }
  const mode=()=>document.querySelector("input[name='desktop-mode']:checked").value;
  const status=t=>el("diag-status").textContent=t;
  const request=async (path,data)=>{const response=await fetch(path,{method:data?"POST":"GET",headers:{"Content-Type":"application/json"},body:data?JSON.stringify(data):undefined});const value=await response.json();if(!response.ok)throw Error(value.error||response.statusText);return value;};
  function show(report){if(!report){el("desktop-summary").textContent="Nenhum diagnóstico executado.";return;}el("desktop-summary").textContent=report.summary + "\nModo recomendado: "+report.recommended+"\n"+report.next_steps.join("\n");}
  async function select(id){visibleId=id;el("desktop-owner").checked=false;status("Aguardando diagnóstico");render();show(null);if(!id)return;try{const data=await request("/api/desktop/"+encodeURIComponent(id));if(id!==visibleId)return;render(data.matrix||[]);if(data.mode)document.querySelector("input[name='desktop-mode'][value='"+data.mode+"']").checked=true;show(data.diagnostic);}catch(e){status(e.message);}}
  window.addEventListener("desktop-target",e=>select(e.detail));
  el("desktop-diagnose").addEventListener("click",async()=>{if(!el("desktop-owner").checked||!visibleId){status("Confirme a autorização");return;}status("Analisando metadados...");try{const r=await request("/api/desktop/"+encodeURIComponent(visibleId)+"/diagnose",{mode:mode(),owner_confirmed:true});show(r.diagnostic);status("Diagnóstico salvo");}catch(e){status(e.message);}});
  el("desktop-save").addEventListener("click",async()=>{if(!el("desktop-owner").checked||!visibleId){status("Confirme a autorização");return;}try{await request("/api/desktop/"+encodeURIComponent(visibleId),{mode:mode(),matrix:matrix(),owner_confirmed:true});status("Matriz e relatório salvos");coverage();}catch(e){status(e.message);}});
  render();if(typeof state!=="undefined"&&state.currentId)select(state.currentId);
})();

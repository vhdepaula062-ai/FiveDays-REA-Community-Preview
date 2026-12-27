
(()=>{
 const el=id=>document.getElementById(id);
 let busy=false; let generation=0;
 async function run(){
   if(busy)return;
   const id=state.currentId;
   if(!id||!el("desktop-owner").checked){el("adaptive-status").textContent="Selecione um projeto próprio e confirme autorização.";return;}
   busy=true; const g=++generation;
   el("adaptive-start").disabled=true;el("run-all").disabled=true;
   el("adaptive-status").textContent="Preservando arquivos acessíveis...";
   try{
     const mode=document.querySelector("input[name=desktop-mode]:checked").value;
     const response=await fetch("/api/adaptive/"+encodeURIComponent(id),{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({owner_confirmed:true,mode,ai_plan:el("adaptive-ai").checked})});
     const data=await response.json();if(!response.ok)throw Error(data.error||"Falha");
     if(g!==generation||state.currentId!==id)return;
     el("adaptive-status").textContent="Resultado: "+data.status+"\nArquivos verificados: "+data.copied+"\nPendências: "+data.blocked+"\nSaída: "+data.output+"\n"+(data.ai_plan?"Plano para LLM salvo; nenhuma transmissão.":"");
     await refreshDetail();
   }catch(e){el("adaptive-status").textContent="Erro: "+e.message;}
   finally{busy=false;el("adaptive-start").disabled=false;el("run-all").disabled=!state.detail;}
 }
 el("adaptive-start").addEventListener("click",run);
 window.addEventListener("adaptive-run",run);
 window.addEventListener("desktop-target",()=>{generation++;el("adaptive-status").textContent="Aguardando ação.";});
})();

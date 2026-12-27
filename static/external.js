(() => {
  const top=document.querySelector(".topbar");
  if(!top||document.getElementById("fd-external-open"))return;
  const n=(tag,cls,txt)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(txt)e.textContent=txt;return e};
  function btn(text,cls="btn ghost"){const b=n("button",cls,text);b.type="button";return b}
  const menu=btn("LLMs externas");menu.id="fd-external-open";top.append(menu);
  const dialog=n("dialog","fd-external-dialog");dialog.id="fd-external-dialog";document.body.append(dialog);
  const head=n("div","fd-external-head"),close=btn("Fechar");head.append(n("h2","","LLMs externas — opcionais"),close);dialog.append(head);
  dialog.append(n("p","fd-external-note","O motor local continua como padrão. Nenhuma chamada automática para serviços externos: esta aba prepara um envio manual, sem acesso a alvos, anexos, credenciais ou arquivos."));
  const scanNote=n("p","fd-external-note","Verificação dos discos locais em preparação.");dialog.append(scanNote);const list=n("div","fd-external-grid");dialog.append(list);
  const enabled=n("input");enabled.type="checkbox";const switchLabel=n("label","fd-external-check");switchLabel.append(enabled,document.createTextNode(" Habilitar preparação manual nesta sessão"));dialog.append(switchLabel);
  const form=n("section","fd-external-form");
  const choose=n("select"),prompt=n("textarea"),label=n("label","","Texto que você deseja copiar");
  prompt.placeholder="Digite somente um prompt que possa ser compartilhado. Não inclua tokens, senhas ou dados privados.";prompt.maxLength=6000;label.append(prompt);
  const target=n("label","","Ferramenta / destinatário");target.append(choose);
  const cost=n("p","fd-external-note");const consent=n("input");consent.type="checkbox";
  const consentLabel=n("label","fd-external-check");consentLabel.append(consent,document.createTextNode(" Revisei este texto e autorizo sua cópia para eventual envio manual ao destinatário indicado. Entendo que podem existir custos."));
  const actions=n("div","fd-external-actions"),copy=btn("Copiar prompt (não enviar)","btn primary"),open=btn("Abrir ferramenta local");
  actions.append(copy,open);const status=n("p","fd-external-note");
  form.append(target,label,cost,consentLabel,actions,status);dialog.append(form);
  const fallback=n("p","fd-external-note","");dialog.append(fallback);
  let providers=[],busy=false,loaded=false;
  async function req(path="",body){
    const r=await fetch("/api/external"+path,{method:body?"POST":"GET",headers:{"Content-Type":"application/json"},body:body?JSON.stringify(body):undefined});
    const j=await r.json();if(!r.ok)throw Error(j.error||r.statusText);return j;
  }
  const selected=()=>providers.find(p=>p.id===choose.value);
  function sync(){
    const p=selected();const allow=enabled.checked&&!busy;
    choose.disabled=!allow;prompt.disabled=!allow;consent.disabled=!allow;
    copy.disabled=!allow||!p||!p.detected||!consent.checked||!prompt.value.trim();
    open.disabled=!allow||!p?.detected;
    cost.textContent=p?"Destinatário depois de você colar/enviar: "+p.recipient+". "+p.cost+" A ferramenta será aberta de forma independente; ela pode ter configurações e ferramentas próprias.":"Nenhuma ferramenta selecionada.";
    fallback.textContent=p&&!p.detected?"Não foi identificada uma instalação correspondente. O painel não abrirá executáveis não reconhecidos.":"";
  }
  function render(d){
    const old=choose.value;providers=d.providers;list.replaceChildren();choose.replaceChildren();const scan=d.discovery;if(scan){scanNote.textContent="Busca local: "+(scan.state==="complete"?"concluída":scan.state==="partial"?"parcial":"em andamento")+" | Discos: "+(scan.drives.join(", ")||"detectando")+" | Pastas verificadas: "+scan.directories+" | Ignoradas/inacessíveis: "+scan.skipped;}
    for(const p of providers){
      const box=n("div","fd-external-card"),bad=n("span",p.detected?"fd-external-badge detected":"fd-external-badge",p.detected?"Detectada":"Não detectada");
      box.append(n("strong","",p.label),bad,n("p","fd-external-note",p.detected?p.source:"Nenhuma instalação reconhecida."));
      const info=n("p","fd-external-note","Envio automático indisponível; handoff manual.");box.append(info);list.append(box);
      const o=n("option","",p.label+(p.detected?" — manual":" — não detectada"));o.value=p.id;choose.append(o);
    }
    const first=providers.find(p=>p.detected);if(providers.some(p=>p.id===old))choose.value=old;else if(first)choose.value=first.id;
    loaded=true;sync();
  }
  menu.onclick=async()=>{
    if(dialog.open)return;
    enabled.checked=false;consent.checked=false;prompt.value="";status.textContent="Verificando instalações, sem fazer login ou iniciar ferramentas.";dialog.showModal();sync();
    try{render(await req());status.textContent="Selecione a ferramenta e habilite a preparação se desejar."}catch(e){status.textContent=e.message;}
  };
  close.onclick=()=>dialog.close();
  dialog.addEventListener("close",()=>{enabled.checked=false;consent.checked=false;prompt.value="";sync()});
  for(const el of [choose,prompt])el.addEventListener("input",()=>{consent.checked=false;sync()});
  enabled.addEventListener("change",()=>{consent.checked=false;sync()});consent.addEventListener("change",sync);
  copy.onclick=async()=>{
    if(copy.disabled)return;
    const p=selected(),text=prompt.value;
    consent.checked=false;sync();
    try{
      await navigator.clipboard.writeText(text);
      status.textContent="Texto copiado localmente. Nada foi enviado. Cole manualmente em "+p.label+" e envie somente se quiser.";
    }catch{
      prompt.focus();prompt.select();status.textContent="Não foi possível copiar automaticamente. Texto selecionado; use Ctrl+C e cole manualmente em "+p.label+". Nada foi enviado.";
    }
  };
  open.onclick=async()=>{
    if(open.disabled)return;
    const p=selected();
    if(!confirm("Abrir "+p.label+" em uma nova pasta vazia? A ferramenta pode usar sua própria conta e configurações. Nenhum texto será enviado pelo painel."))return;
    busy=true;sync();
    try{
      const j=await req("/open",{provider:p.id,confirmed:true});
      status.textContent=j.note+"\nPasta vazia preparada: "+j.workspace;
    }catch(e){status.textContent=e.message;}
    finally{busy=false;sync();}
  };
  // Discover installed tools at startup; no tool is launched or authenticated.
  // Refresh again whenever the optional dialog opens.
  async function pollDiscovery(){try{const d=await req();render(d);menu.title=providers.filter(p=>p.detected).length+" de "+providers.length+" ferramentas locais detectadas";if(d.discovery&&["pending","starting","scanning"].includes(d.discovery.state))setTimeout(pollDiscovery,4000);}catch{}} pollDiscovery();
  sync();
})();


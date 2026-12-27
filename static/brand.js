(() => {
  const top=document.querySelector(".topbar");
  if(!top||top.classList.contains("fd-rea-topbar"))return;
  document.title="FiveDays REA";
  top.classList.add("fd-rea-topbar");
  const brand=top.querySelector(".brand"), name=top.querySelector(".brand-name");
  if(name){
    name.replaceChildren(document.createTextNode("FiveDays "));
    const mark=document.createElement("span");mark.textContent="REA";name.append(mark);
  }
  brand?.classList.add("pywebview-drag-region");
  const drag=document.createElement("div");drag.className="fd-window-drag pywebview-drag-region";
  drag.title="Arraste para mover a janela; clique duas vezes para maximizar ou restaurar";
  drag.setAttribute("aria-hidden","true");
  brand?.after(drag);
  const icon=document.createElement("link");icon.rel="icon";icon.type="image/png";icon.href="/static/fivedays-hydra.png";document.head.append(icon);
  const controls=document.createElement("div");controls.className="fd-window-buttons";controls.setAttribute("aria-label","Controles da janela");
  const paths={
    min:'<path d="M3 8h10"/>',
    max:'<rect x="3.1" y="3.1" width="9.8" height="9.8" rx=".3"/>',
    restore:'<path d="M5.5 3H13v7.5M3 5.5h7.5V13H3z"/>',
    close:'<path d="M3.5 3.5l9 9m0-9l-9 9"/>'
  };
  function glyph(button,key){button.innerHTML='<svg viewBox="0 0 16 16" aria-hidden="true">'+paths[key]+'</svg>';}
  function button(title,key,cls=""){
    const b=document.createElement("button");b.type="button";b.className="fd-window-button "+cls;
    b.title=title;b.setAttribute("aria-label",title);b.disabled=true;glyph(b,key);controls.append(b);return b;
  }
  const min=button("Minimizar","min"),max=button("Maximizar","max"),close=button("Fechar","close","fd-close");
  // Catalog module appends its button to the header; keep chrome last even if it initializes later.
  top.append(controls);
  const moveControls=()=>{if(top.lastElementChild!==controls)top.append(controls)};
  const observer=new MutationObserver(moveControls);observer.observe(top,{childList:true});
  const backend=()=>window.pywebview?.api;
  let busy=false;
  function draw(state){
    const maximized=!!state?.maximized;
    glyph(max,maximized?"restore":"max");
    max.title=maximized?"Restaurar":"Maximizar";max.setAttribute("aria-label",max.title);
  }
  function enable(){
    const api=backend();if(!api?.window_state)return false;
    min.disabled=max.disabled=close.disabled=false;
    Promise.resolve(api.window_state()).then(draw).catch(()=>{});
    return true;
  }
  async function invoke(method){
    const api=backend();if(busy||!api?.[method])return;
    busy=true;
    try{const result=await api[method]();if(method==="window_toggle_maximize")draw(result);}
    catch(error){console.error("Controle da janela:",error);}
    finally{busy=false;}
  }
  min.onclick=()=>invoke("window_minimize");
  max.onclick=()=>invoke("window_toggle_maximize");
  close.onclick=()=>invoke("window_close");
  drag.addEventListener("dblclick",()=>invoke("window_toggle_maximize"));
  brand?.addEventListener("dblclick",()=>invoke("window_toggle_maximize"));
  window.addEventListener("pywebviewready",enable);
  window.addEventListener("focus",enable);
  let syncTimer=0;
  window.addEventListener("resize",()=>{clearTimeout(syncTimer);syncTimer=setTimeout(()=>{if(!busy)enable()},200)});
  enable();
})();


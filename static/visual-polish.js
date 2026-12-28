/* Presentation-only layout. Moves existing controls; never changes their IDs, handlers or API calls. */
(() => {
 const sidebar=document.querySelector(".sidebar"),nav=document.querySelector(".fd-tabs"),top=document.querySelector(".topbar");
 if(!sidebar||!nav||!top||document.body.classList.contains("fd-polished"))return;
 document.body.classList.add("fd-polished");
 const paths={
 recovery:"<path d='M3 11v-5h5M3 6l6 6a7 7 0 1 0 2-9'/>",
 ai:"<rect x='5' y='5' width='14' height='14' rx='3'/><path d='M9 9h6v6H9zM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3'/>",
 validation:"<path d='M12 22s7-3 7-10V5l-7-3-7 3v7c0 7 7 10 7 10Z'/><path d='m9 12 2 2 4-4'/>",
 export:"<path d='M12 3v12m-4-4 4 4 4-4M4 16v4h16v-4'/>",
 reports:"<path d='M6 3h8l4 4v14H6zM14 3v5h4M9 12h6m-6 4h6'/>",
 creation:"<path d='m8 6-5 6 5 6m8-12 5 6-5 6m-3-17-4 22'/>",
 catalog:"<path d='M4 5h7v7H4zm9 0h7v7h-7zm-9 9h7v7H4zm9 0h7v7h-7z'/>",
 library:"<path d='M4 4h7v16H4zM13 4h7v16h-7zM7 8h1m8 0h1M7 12h1m8 0h1'/>",
 external:"<path d='M14 3h7v7m0-7-9 9M10 5H4v15h15v-6'/>"
 };
 function icon(key){const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");svg.setAttribute("viewBox","0 0 24 24");svg.setAttribute("aria-hidden","true");svg.classList.add("fd-nav-icon");svg.innerHTML=paths[key]||paths.reports;return svg;}
 function heading(t){const h=document.createElement("div");h.className="fd-sidebar-label";h.textContent=t;return h;}
 function decorate(btn,key){if(!btn)return;btn.classList.add("fd-nav-item");btn.prepend(icon(key));}
 const workflow=document.createElement("section");workflow.className="fd-sidebar-section fd-workflow";workflow.append(heading("Fluxo de trabalho"),nav);sidebar.prepend(workflow);
 const projectHeading=sidebar.querySelector(".sidebar-head");if(projectHeading){const h=projectHeading.querySelector("h2");if(h)h.textContent="Projetos";projectHeading.classList.add("fd-projects-heading");}
 for(const b of nav.querySelectorAll(".fd-tab")){
  let key=(b.getAttribute("aria-controls")||"").replace(/^fd-/,"");decorate(b,key);
  if(key!=="creation"){b.addEventListener("click",()=>{const pane=document.getElementById("fd-creation"),menu=document.getElementById("fd-creation-open");if(pane&&!pane.hidden&&menu)menu.click();},true);}
 }
 const tools=document.createElement("section");tools.className="fd-sidebar-section fd-tools";tools.append(heading("Ferramentas"));
 const catalog=top.querySelector(".fd-catalog-open"),external=document.getElementById("fd-external-open"),library=[...top.querySelectorAll("button")].find(b=>b.textContent.trim()==="Biblioteca local"),create=document.getElementById("fd-creation-open");
 for(const [b,k] of [[catalog,"catalog"],[library,"library"],[external,"external"]])if(b){decorate(b,k);tools.append(b);}
 workflow.after(tools);
 // Creation retains its independent original navigation handler; hide only its redundant header shortcut.
 if(create&&nav.querySelector('[aria-controls="fd-creation"]')){create.classList.add("fd-redundant-shortcut");create.setAttribute("aria-hidden","true");create.tabIndex=-1;}
 const list=document.getElementById("target-list");if(list){const wrapper=document.createElement("div");wrapper.className="fd-target-list-wrap";list.before(wrapper);wrapper.append(list);}
 const extra=document.getElementById("clear-targets-sidebar");if(extra){extra.classList.add("fd-clear-projects");sidebar.append(extra);}
 // Present the duplicate header action as intentionally compact, not remove it.
 const header=document.getElementById("clear-targets");if(header)header.classList.add("fd-compact-clear");
 const main=document.querySelector(".main");if(main){main.classList.add("fd-main-polished");}
})();


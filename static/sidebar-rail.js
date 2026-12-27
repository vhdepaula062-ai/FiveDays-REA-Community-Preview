/* FiveDays R34: presentation-only collapsible sidebar. Preserves every existing element and handler. */
(()=>{
"use strict";
const side=document.querySelector(".sidebar"),layout=document.querySelector(".layout");
if(!side||!layout||document.getElementById("fd-sidebar-toggle"))return;
side.id=side.id||"fd-sidebar";
side.setAttribute("aria-label","Navegação do FiveDays");
const paths={
 panel:'<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16m7-11-3 3 3 3"/>',
 open:'<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16m4-11 3 3-3 3"/>',
 folder:'<path d="M3 6a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"/>',
 globe:'<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c5 5 5 13 0 18M12 3c-5 5-5 13 0 18"/>',
 plus:'<path d="M12 5v14M5 12h14"/>',
 trash:'<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5m4-5v5"/>'
};
function icon(name,cls="fd-rail-icon"){
 const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");
 svg.setAttribute("viewBox","0 0 24 24");
 svg.setAttribute("aria-hidden","true");svg.classList.add(cls);
 svg.innerHTML=paths[name];return svg;
}
function labelButton(b){
 if(!b||b.dataset.railLabelled)return;
 const label=b.textContent.trim();if(!label)return;
 b.dataset.railLabelled="true";
 b.setAttribute("aria-label",label);if(!b.title)b.title=label;
 for(const node of [...b.childNodes]){
  if(node.nodeType===Node.TEXT_NODE&&node.textContent.trim()){
   const span=document.createElement("span");span.className="fd-rail-text";node.replaceWith(span);span.append(node);
  }else if(node.nodeType===Node.ELEMENT_NODE&&node.tagName.toLowerCase()!=="svg"){node.classList.add("fd-rail-text");}
 }
}
const bar=document.createElement("div");bar.className="fd-rail-heading";
const caption=document.createElement("span");caption.className="fd-rail-caption";caption.textContent="Navegação";
const toggle=document.createElement("button");toggle.id="fd-sidebar-toggle";toggle.type="button";toggle.className="fd-rail-toggle";
toggle.setAttribute("aria-controls",side.id);bar.append(caption,toggle);side.prepend(bar);
const nav=side.querySelector(".fd-tabs");
function decorateNav(){for(const button of side.querySelectorAll(".fd-nav-item"))labelButton(button);}
decorateNav();
if(nav)new MutationObserver(decorateNav).observe(nav,{childList:true});
const add=document.getElementById("new-target-btn");
if(add){add.replaceChildren(icon("plus"));add.setAttribute("aria-label","Novo alvo");add.title="Novo alvo";add.classList.add("fd-rail-add");}
const clear=document.getElementById("clear-targets-sidebar");
if(clear){labelButton(clear);clear.prepend(icon("trash"));clear.classList.add("fd-rail-clear");}
const targets=document.getElementById("target-list");
function decorateTargets(){
 if(!targets)return;
 for(const target of targets.querySelectorAll(".target-item")){
  if(target.dataset.railProject)return;
  target.dataset.railProject="true";
  const name=target.querySelector(".name")?.textContent.trim()||"Projeto";
  const site=target.title==="site";
  target.setAttribute("aria-label",name);target.title=name;
  target.prepend(icon(site?"globe":"folder","fd-project-icon"));
 }
}
decorateTargets();if(targets)new MutationObserver(decorateTargets).observe(targets,{childList:true});
let folded=false;
try{folded=sessionStorage.getItem("fd-sidebar-folded")==="1"}catch{}
function setFolded(value){
 folded=!!value;
 document.body.classList.toggle("fd-sidebar-folded",folded);
 toggle.replaceChildren(icon(folded?"open":"panel"));
 toggle.title=folded?"Expandir menu":"Recolher menu";
 toggle.setAttribute("aria-label",toggle.title);
 toggle.setAttribute("aria-expanded",String(!folded));
 try{sessionStorage.setItem("fd-sidebar-folded",folded?"1":"0")}catch{}
}
toggle.addEventListener("click",()=>setFolded(!folded));
if(add)add.addEventListener("click",event=>{
 if(!folded)return;
 const form=document.getElementById("target-form"),already=form&&!form.classList.contains("hidden");
 setFolded(false);
 if(already){event.stopImmediatePropagation();document.getElementById("target-name")?.focus();}
},true);
setFolded(folded);
})();
/* Home view: local DOM presentation. No API calls, storage, or engine operations. */
(()=>{"use strict";
 const main=document.querySelector(".main"),nav=document.querySelector(".fd-tabs");
 if(!main||!nav||document.getElementById("fd-home"))return;
 const pane=document.createElement("section");pane.id="fd-home";pane.setAttribute("aria-labelledby","fd-home-title");pane.hidden=true;
 pane.innerHTML='<div class="fd-home-intro"><p class="fd-home-eyebrow">Bem-vindo à comunidade</p><h1 class="fd-home-title" id="fd-home-title">FiveDays <span>REA</span></h1><p class="fd-home-subtitle">Engine community</p><p class="fd-home-message">Reconstrução inteligente. Evolução contínua.</p></div>';

 const discord=document.createElement("a");
 discord.id="fd-home-discord";discord.className="fd-home-discord";
 discord.href="https://discord.gg/9hFHU5vDxD";discord.target="_blank";
 discord.rel="noopener noreferrer";discord.setAttribute("aria-label","Comunidade Discord BYET");
 discord.innerHTML='<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M20.317 4.369a19.79 19.79 0 0 0-4.885-1.515.074.074 0 0 0-.079.037c-.211.375-.445.864-.608 1.249a18.27 18.27 0 0 0-5.487 0 12.64 12.64 0 0 0-.617-1.249.077.077 0 0 0-.079-.037A19.736 19.736 0 0 0 3.677 4.369a.07.07 0 0 0-.032.027C.533 9.045-.32 13.579.099 18.057a.082.082 0 0 0 .031.057 19.9 19.9 0 0 0 5.993 3.03.078.078 0 0 0 .084-.028c.462-.63.874-1.295 1.226-1.994a.076.076 0 0 0-.042-.106 13.2 13.2 0 0 1-1.872-.892.077.077 0 0 1-.008-.128c.126-.094.252-.192.372-.291a.075.075 0 0 1 .078-.01c3.927 1.793 8.18 1.793 12.06 0a.075.075 0 0 1 .079.009c.12.099.246.198.373.292a.077.077 0 0 1-.006.128c-.598.349-1.22.645-1.873.891a.077.077 0 0 0-.041.107c.36.698.772 1.363 1.225 1.993a.076.076 0 0 0 .084.028 19.84 19.84 0 0 0 6.002-3.03.077.077 0 0 0 .031-.057c.5-5.177-.838-9.674-3.548-13.66a.061.061 0 0 0-.031-.027ZM8.02 15.331c-1.183 0-2.158-1.085-2.158-2.419 0-1.333.956-2.418 2.158-2.418 1.212 0 2.177 1.094 2.158 2.418 0 1.334-.956 2.419-2.158 2.419Zm7.974 0c-1.183 0-2.158-1.085-2.158-2.419 0-1.333.956-2.418 2.158-2.418 1.212 0 2.177 1.094 2.158 2.418 0 1.334-.946 2.419-2.158 2.419Z"/></svg>';
 pane.append(discord);
 main.prepend(pane);
 const button=document.createElement("button");button.id="fd-home-open";button.type="button";button.className="fd-tab fd-nav-item";button.setAttribute("aria-controls","fd-home");
 button.innerHTML='<svg class="fd-nav-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="m3 10 9-7 9 7v10H3zM9 20v-6h6v6"/></svg><span>Home</span>';
 nav.prepend(button);
 function show(){pane.hidden=false;document.body.classList.add("fd-home-active");button.classList.add("active");button.setAttribute("aria-current","page");main.scrollTop=0;}
 function leave(){if(pane.hidden)return;pane.hidden=true;document.body.classList.remove("fd-home-active");button.classList.remove("active");button.removeAttribute("aria-current");}
 // The underlying workspace and its tab selection are not modified.
 button.addEventListener("click",()=>{const c=document.getElementById("fd-creation-open");if(document.body.classList.contains("fd-creation-active")&&c)c.click();show();});
 nav.addEventListener("click",e=>{const b=e.target.closest(".fd-tab");if(b&&b!==button)leave();},true);
 document.getElementById("target-list")?.addEventListener("click",e=>{if(e.target.closest(".target-item"))leave();},true);
 show();
})();

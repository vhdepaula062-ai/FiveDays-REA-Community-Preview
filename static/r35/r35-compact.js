'use strict';
const compactMenus=Array.from(document.querySelectorAll('.chat-action-menu'));
for(const menu of compactMenus){
  menu.addEventListener('toggle',()=>{if(menu.open)for(const other of compactMenus)if(other!==menu)other.open=false});
  menu.addEventListener('click',e=>{if(e.target.closest('button'))menu.open=false});
  menu.addEventListener('keydown',e=>{if(e.key==='Escape'){e.preventDefault();menu.open=false;menu.querySelector('summary').focus()}});
}
document.addEventListener('click',e=>{for(const menu of compactMenus)if(!menu.contains(e.target))menu.open=false});


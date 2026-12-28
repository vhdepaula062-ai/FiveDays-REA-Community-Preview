(() => {
const el=id=>document.getElementById(id);const ws=el('workspace'),plan=el('desktop-planning');if(!ws||!plan)return;
const nav=document.createElement('nav');nav.className='fd-tabs';nav.setAttribute('aria-label','Ãrea de trabalho');
const specs=[['recovery','Recuperação'],['ai','IA Local'],['agents','Agentes'],['validation','Validação'],['export','Exportação'],['reports','Relatórios']];const panes={},buttons={};
for(const [id,name] of specs){const b=document.createElement('button');b.className='fd-tab';b.type='button';b.textContent=name;b.setAttribute('aria-controls','fd-'+id);nav.append(b);const p=document.createElement('section');p.className='fd-page';p.id='fd-'+id;panes[id]=p;buttons[id]=b;b.addEventListener('click',()=>show(id));}
const head=ws.querySelector('.workspace-head');head.after(nav);for(const [id] of specs)ws.append(panes[id]);
function show(id){for(const [k] of specs){panes[k].hidden=k!==id;buttons[k].classList.toggle('active',k===id);buttons[k].setAttribute('aria-selected',String(k===id));}try{sessionStorage.setItem('fd-tab',id)}catch{}}
function card(title,subtitle){const p=document.createElement('section');p.className='panel fd-card';const h=document.createElement('h3');h.textContent=title;p.append(h);if(subtitle){const t=document.createElement('p');t.className='fd-note';t.textContent=subtitle;p.append(t)}return p;}
const diag=el('desktop-diagnose'),save=el('desktop-save'),ai=el('local-ai-run'),astatus=el('local-ai-ready'),aout=el('local-ai-output'),summary=el('desktop-summary');
const matrix=el('desktop-matrix'),cover=el('desktop-coverage'),validationTitle=matrix.previousElementSibling.previousElementSibling,validationNote=matrix.previousElementSibling;
const exportBox=plan.querySelector('.adaptive-controls'),lastNote=exportBox.nextElementSibling;
panes.recovery.append(plan);
const row=document.createElement('div');row.className='fd-action-row';row.append(diag);const tip=document.createElement('span');tip.className='fd-note';tip.textContent='InventÃ¡rio e arquitetura. Sem alterar a origem.';row.append(tip);plan.append(row,summary);
panes.ai.append(el('team-panel'));const aiCard=card('Parecer local','Use o diagnÃ³stico do alvo selecionado para consultar a IA local.');const aiRow=document.createElement('div');aiRow.className='fd-action-row';aiRow.append(ai,astatus);aiCard.append(aiRow,aout);panes.ai.append(aiCard);
const val=card('ValidaÃ§Ã£o funcional','Registre evidÃªncias por recurso. Os resultados devem ser comprovados.');const footer=document.createElement('div');footer.className='fd-validation-footer';footer.append(cover,save);val.append(matrix,footer);panes.validation.append(val);validationTitle.remove();validationNote.remove();
const xp=card('ExportaÃ§Ã£o e preservaÃ§Ã£o','Crie uma cÃ³pia verificada e preserve os arquivos originais.');const xrow=document.createElement('div');xrow.className='fd-action-row';xrow.append(el('run-all'));const at=el('run-all-ai').closest('label');xrow.append(at,el('run-all-engine'));xp.append(xrow,exportBox,lastNote);panes.export.append(xp);
for(const id of ['tool-strip','pipeline-groups'])panes.reports.append(el(id));const grid=ws.querySelector('.grid-2');if(grid)panes.reports.append(grid);panes.reports.append(el('preview-panel'));
for(const n of [...plan.querySelectorAll('.desktop-actions')])if(!n.children.length)n.remove();
const headerActions=head.querySelector('.ws-actions');headerActions.classList.add('fd-header-actions');
show('recovery');
})();



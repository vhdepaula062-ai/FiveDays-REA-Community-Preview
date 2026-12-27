'use strict';
let projectRecords=[],selectedProject='',editingProject='',projectsReady=false;
const projectDialog=document.getElementById('projectDialog');
const projectName=document.getElementById('projectName'),projectFile=document.getElementById('projectFile'),projectDesc=document.getElementById('projectDesc');
const projectKind=document.getElementById('projectKind'),projectFolder=document.getElementById('projectFolder'),projectLink=document.getElementById('projectLink');
function syncReference(){for(const [kind,id] of [['file','projectFileRow'],['folder','projectFolderRow'],['link','projectLinkRow']])document.getElementById(id).hidden=projectKind.value!==kind}
projectKind.onchange=syncReference;
document.getElementById('projectPickFolder').onclick=async()=>{try{const r=await pywebview.api.pick_project_folder();if(r.ok&&r.path){projectFolder.value=r.path;document.getElementById('projectDialogStatus').textContent='Pasta selecionada.'}else if(r.error){document.getElementById('projectDialogStatus').textContent=r.error}}catch{document.getElementById('projectDialogStatus').textContent='Seleção indisponível.'}};
function getSelectedProject(){return projectRecords.find(p=>p.id===selectedProject)}
function selectedMode(){return document.querySelector('input[name="recoveryMode"]:checked')?.value||'Restauração'}
function drawProjects(){
 const projectList=document.getElementById('projectList');projectList.replaceChildren();
 document.getElementById('projectEmpty').hidden=projectRecords.length>0;
 for(const p of projectRecords){let b=document.createElement('button');b.type='button';b.className='project-entry'+(p.id===selectedProject?' active':'');b.title=p.name;b.setAttribute('aria-label',p.name);let i=document.createElement('span');i.className='project-entry-icon';i.textContent='▱';let names=document.createElement('span');names.className='project-entry-label';let n=document.createElement('strong');n.textContent=p.name;let meta=document.createElement('small');meta.textContent=p.source||p.mode;names.append(n,meta);b.append(i,names);b.onclick=()=>{if(selectProject(p.id))page('recovery')};projectList.append(b)}
 for(const id of ['recoveryProject','chatProject']){const sel=document.getElementById(id);sel.replaceChildren();let empty=document.createElement('option');empty.value='';empty.textContent='Sem projeto selecionado';sel.append(empty);for(const p of projectRecords){let o=document.createElement('option');o.value=p.id;o.textContent=p.name;sel.append(o)}sel.value=selectedProject}
 const p=getSelectedProject();document.getElementById('activeProjectInfo').textContent=p?[p.name,(p.kind==='folder'?'Pasta: ':p.kind==='link'?'Link: ':'')+(p.source||'Sem referência'),p.mode].join(' · '):'Selecione um projeto ou cadastre um novo.';
}
function selectProject(id){
 if(id&&!projectRecords.some(p=>p.id===id))return false;
 const old=getSelectedProject();const notes=document.getElementById('recoveryText');
 if(old&&old.notes!==notes.value&&!confirm('Existem anotações não salvas. Trocar de projeto mesmo assim?')){drawProjects();return false}
 selectedProject=id;const p=getSelectedProject();notes.value=p?.notes||'';
 for(const r of document.querySelectorAll('input[name="recoveryMode"]'))r.checked=r.value===(p?.mode||'Restauração');
 drawProjects();return true
}
function openProjectDialog(edit=false){const p=edit?getSelectedProject():null;editingProject=p?.id||'';projectName.value=p?.name||'';projectFile.value='';projectKind.value=p?.kind||(p?.source?'file':'none');projectFolder.value=p?.kind==='folder'?p.ref||'':'';projectLink.value=p?.kind==='link'?p.ref||'':'';syncReference();projectDesc.value=p?.notes||'';document.getElementById('projectDialogStatus').textContent=p?.source?'Referência atual: '+p.source:'';projectDialog.showModal();projectName.focus()}
async function persistProjects(next,statusId){if(!projectsReady){document.getElementById(statusId).textContent='Cadastro indisponível, nenhuma alteração salva.';return false}try{const r=await pywebview.api.save_projects(next);if(!r.ok){document.getElementById(statusId).textContent=r.error;return false}projectRecords=next;return true}catch{document.getElementById(statusId).textContent='Não foi possível salvar.';return false}}
document.getElementById('projectAdd').onclick=document.getElementById('projectNew').onclick=()=>openProjectDialog(false);
document.getElementById('projectEdit').onclick=()=>{if(getSelectedProject())openProjectDialog(true);else openProjectDialog(false)};
document.getElementById('projectCancel').onclick=document.getElementById('projectClose').onclick=()=>projectDialog.close();
document.getElementById('projectConfirm').onclick=async()=>{const name=projectName.value.trim();if(!name){document.getElementById('projectDialogStatus').textContent='Informe o nome.';return}const before=projectRecords.find(r=>r.id===editingProject);const id=before?.id||crypto.randomUUID();const kind=projectKind.value;let source='',ref='';if(kind==='file'){source=projectFile.files?.[0]?.name||(before?.kind==='file'||!before?.kind?before?.source:'')||'';if(!source){document.getElementById('projectDialogStatus').textContent='Selecione um arquivo.';return}}else if(kind==='folder'){ref=projectFolder.value;if(!ref){document.getElementById('projectDialogStatus').textContent='Selecione uma pasta.';return}source=ref.split(/[\\/]/).filter(Boolean).pop()||'Pasta'}else if(kind==='link'){ref=projectLink.value.trim();try{const url=new URL(ref);if(!['https:','http:'].includes(url.protocol)||url.username||url.password)throw Error();source=url.hostname}catch{document.getElementById('projectDialogStatus').textContent='Informe um link HTTP ou HTTPS válido, sem credenciais.';return}}const next={id,name,source,kind,ref,notes:projectDesc.value,mode:before?.mode||selectedMode()};const rows=before?projectRecords.map(r=>r.id===id?next:r):[...projectRecords,next];if(await persistProjects(rows,'projectDialogStatus')){selectedProject=id;document.getElementById('recoveryText').value=next.notes;for(const r of document.querySelectorAll('input[name="recoveryMode"]'))r.checked=r.value===next.mode;drawProjects();projectDialog.close();page('recovery')}};
document.getElementById('projectSave').onclick=async()=>{const p=getSelectedProject();if(!p){openProjectDialog(false);return}const next={...p,notes:document.getElementById('recoveryText').value,mode:selectedMode()};if(await persistProjects(projectRecords.map(r=>r.id===p.id?next:r),'projectSaveStatus')){document.getElementById('projectSaveStatus').textContent='Projeto salvo.';drawProjects()}};
document.getElementById('recoveryProject').onchange=e=>selectProject(e.target.value);
document.getElementById('chatProject').onchange=e=>selectProject(e.target.value);
window.addEventListener('pywebviewready',async()=>{try{const r=await pywebview.api.projects();if(!r.ok)throw new Error(r.error);projectRecords=r.records||[];projectsReady=true;drawProjects()}catch{document.getElementById('projectStatus').textContent='Cadastro indisponível.'}});


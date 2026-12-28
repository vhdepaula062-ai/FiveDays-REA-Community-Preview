'use strict';
const webDialog=document.getElementById('webDialog'),pcDialog=document.getElementById('pcDialog');
const webQuery=document.getElementById('webQuery'),webLink=document.getElementById('webLink');
function updateWebLink(){const q=webQuery.value.trim();if(q)webLink.href='https://www.google.com/search?q='+encodeURIComponent(q);else webLink.removeAttribute('href')}
document.getElementById('webOpen').onclick=()=>{webDialog.showModal();webQuery.focus();updateWebLink()};
document.getElementById('pcOpen').onclick=()=>pcDialog.showModal();
document.getElementById('webClose').onclick=document.getElementById('webCancel').onclick=()=>webDialog.close();
document.getElementById('pcClose').onclick=document.getElementById('pcCancel').onclick=()=>pcDialog.close();
webQuery.addEventListener('input',updateWebLink);
webLink.addEventListener('click',e=>{if(!webQuery.value.trim())e.preventDefault()});
function attachManualSource(label,content){content=content.trim();if(!content||content.length>3000){status('chatStatus','Forneca entre 1 e 3000 caracteres.');return false}if(textAttachment&&!confirm('Substituir o anexo atual por esta fonte?'))return false;clearLocalAttachment();textAttachment={text:label+'\n'+content};const box=document.getElementById('attachedText');const name=document.createElement('span');name.textContent=label;const remove=document.createElement('button');remove.type='button';remove.textContent='Remover';remove.onclick=()=>{clearLocalAttachment();document.getElementById('sourceState').textContent='Pesquisa e arquivos sob sua escolha'};box.append(name,remove);box.hidden=false;document.getElementById('sourceState').textContent=label+' anexado';status('chatStatus','Fonte pronta; sera usada somente ao enviar.');return true}
document.getElementById('webAttach').onclick=()=>{if(attachManualSource('Fonte Web selecionada',document.getElementById('webEvidence').value)){document.getElementById('webEvidence').value='';webDialog.close()}};
document.getElementById('pcAttach').onclick=()=>{if(attachManualSource('Contexto local selecionado',document.getElementById('pcEvidence').value)){document.getElementById('pcEvidence').value='';pcDialog.close()}};
document.getElementById('pcFile').onclick=()=>{pcDialog.close();document.getElementById('textFile').click()};


"use strict";
class FiveDaysRound {
  constructor(){this.prompt=null;this.name='';this.results=new Map()}
  accepts(item,model){return Boolean(model)&&(!this.prompt||this.prompt===item.prompt)}
  record(item,model,text){if(!this.accepts(item,model)||typeof text!=='string'||!text.trim())return false;this.prompt=item.prompt;this.name=item.name;this.results.set(model,text);return true}
  summary(notes){return 'FiveDays - comparação manual\nProjeto: '+this.name+'\n\n'+Array.from(this.results,([model,text])=>model+'\n'+text).join('\n\n')+'\n\nAvaliação do usuário: '+notes+'\nResultados textuais independentes, não testados automaticamente.'}
}
if(typeof module!=='undefined'&&module.exports)module.exports=FiveDaysRound;
if(typeof document!=='undefined'){
  let round=new FiveDaysRound();
  const el=id=>document.getElementById(id);
  function paintTeam(){
    const open=el('createMode').value==='team';el('teamRound').hidden=!open;
    const root=el('teamResults');root.replaceChildren();
    for(const m of inventory){const row=document.createElement('button');row.type='button';row.className='library-item';row.textContent=m.name+' · '+(round.results.has(m.name)?'Rascunho recebido':'Pendente');row.onclick=()=>{el('createModel').value=m.name;if(round.results.has(m.name)){lastGenerated=round.results.get(m.name);el('createResult').textContent=lastGenerated;el('createSave').disabled=false}};root.append(row)}
    el('teamProgress').textContent=round.results.size+'/'+inventory.length+' modelos com rascunho nesta rodada. A avaliação é manual.';
    el('teamSave').disabled=!round.results.size;
  }
  window.teamAcceptRequest=(item,model,status)=>{if(!round.accepts(item,model)){status.textContent='O enunciado mudou. Inicie uma nova rodada para comparar com justiça.';return false}return true};
  window.teamRecord=(item,r)=>{round.record(item,r.model,r.text);paintTeam()};
  el('createMode').onchange=paintTeam;
  el('teamPrepare').onclick=()=>{if(busy)return;const model=el('createModel').value;if(!model)return;el('modelSelect').value=model;page('chat');status('chatStatus','Modelo selecionado. Clique em Carregar e volte ao Laboratório.')};
  el('teamReset').onclick=()=>{if(busy)return;if(round.results.size&&!confirm('Iniciar outra rodada? Salve a comparação atual antes de limpar.'))return;round=new FiveDaysRound();el('teamNotes').value='';paintTeam()};
  el('teamSave').onclick=()=>save(round.summary(el('teamNotes').value),'createStatus');
  function enterMode(mode){if(busy)return;fillCreateModels();el('createMode').value=mode;page('creation');paintTeam()}
  el('modeIndividual').onclick=()=>enterMode('individual');
  el('modeTeam').onclick=()=>enterMode('team');
  document.addEventListener('click',e=>{if(e.target.closest('[data-page="creation"]'))paintTeam()});
  window.addEventListener('pywebviewready',()=>setTimeout(paintTeam,900));
}

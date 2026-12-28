'use strict';
let ramStats=null,appliedBudget=8;
const ramRange=document.getElementById('ramBudget');
function renderRam(){document.getElementById('ramBudgetValue').textContent=ramRange.value+' GiB';if(!ramStats||!ramStats.ok)return;const total=ramStats.total,avail=ramStats.available;document.getElementById('ramInstalled').textContent=total.toFixed(1)+' GiB instalada';document.getElementById('ramUsed').textContent='Em uso '+ramStats.used.toFixed(1)+' GiB';document.getElementById('ramFree').textContent='Livre '+avail.toFixed(1)+' GiB';document.getElementById('ramEffective').textContent='Efetivo estimado '+Math.min(appliedBudget,avail).toFixed(1)+' GiB';document.getElementById('ramProgress').value=ramStats.percent;const note=appliedBudget>avail?'O foco desejado supera a RAM livre atual; o carregamento poderá ficar lento.':'Foco de '+appliedBudget+' GiB para avaliação de capacidade; sem reserva física.';document.getElementById('ramWarning').textContent=note}
async function updateRam(){try{ramStats=await pywebview.api.memory_info();if(!ramStats.ok)throw Error();const max=Math.max(1,Math.floor(ramStats.total));ramRange.max=String(max);if(+ramRange.value>max)ramRange.value=String(max);if(appliedBudget>max)appliedBudget=max;renderRam()}catch{document.getElementById('ramWarning').textContent='Memória disponível não detectada. Consulte o Windows.'}}
async function modelRamWarning(name){await updateRam();if(!ramStats?.ok)return 'Memória disponível não detectada.';const m=inventory.find(x=>x.name===name);if(!m)return '';const estimate=m.size*1.2+0.5;const effective=Math.min(appliedBudget,ramStats.available);if(estimate>effective)return 'Atenção: '+name+' pode requerer cerca de '+estimate.toFixed(1)+' GiB (estimativa); orçamento efetivo '+effective.toFixed(1)+' GiB. Você pode continuar ou cancelar.';return 'Estimativa de capacidade: '+estimate.toFixed(1)+' GiB, orçamento efetivo '+effective.toFixed(1)+' GiB. O consumo real pode variar.'}
ramRange.oninput=renderRam;
document.getElementById('ramApply').onclick=async()=>{appliedBudget=+ramRange.value;await updateRam();document.getElementById('ramWarning').textContent='Foco de '+appliedBudget+' GiB aplicado aos avisos de carga. '+(ramStats?.ok&&appliedBudget>ramStats.available?'A RAM livre atual é menor que o foco.':'')};
document.getElementById('ramRefresh').onclick=updateRam;
async function bootRam(){
  // works both in native pywebview and in HTTP shim mode
  try{ await updateRam(); }catch{}
  try{ setInterval(updateRam, 5000); }catch{}
}
window.addEventListener('pywebviewready',bootRam);
if(document.readyState==='loading') document.addEventListener('DOMContentLoaded', bootRam); else bootRam();
document.addEventListener('click',e=>{if(e.target.closest('button[data-page="models"]'))updateRam()});


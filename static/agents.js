(() => {
  const $ = (s, root=document) => root.querySelector(s);
  const host = document.getElementById('fd-agents') || document.getElementById('workspace') || document.querySelector('main .wrap') || document.querySelector('main') || document.body;
  if (!host) return;

  function el(tag, attrs={}, ...kids){
    const n = document.createElement(tag);
    for (const [k,v] of Object.entries(attrs||{})){
      if (k === 'class') n.className = v;
      else if (k === 'text') n.textContent = v;
      else if (k.startsWith('on') && typeof v === 'function') n.addEventListener(k.slice(2), v);
      else n.setAttribute(k, v);
    }
    for (const k of kids){ if (k==null) continue; n.append(k.nodeType? k : document.createTextNode(String(k))); }
    return n;
  }

  async function jget(url){
    const r = await fetch(url, {headers:{'Accept':'application/json'}});
    return await r.json();
  }
  async function jpost(url, body){
    const r = await fetch(url, {method:'POST', headers:{'Content-Type':'application/json','Accept':'application/json'}, body: JSON.stringify(body||{})});
    return await r.json();
  }

  const state = { agents: [], models: [], selectedAgent: null, settings: null, history: [] };

  // Panel
  const panel = el('section', {class:'panel fd-card agents-panel', id:'agents-panel'});
  const head = el('div', {class:'panel-head'},
    el('div', {}, el('h3',{text:'Agentes (OpenCode Infinite)'}), el('p',{class:'fd-note', text:'Crie agentes de conversa textual usando os modelos do seu OpenCode Infinite local. Sem ferramentas/shell/MCP/arquivos/navegador.'})),
    el('span', {class:'chip', id:'agents-status', text:'não carregado'})
  );
  panel.append(head);

  const layout = el('div', {class:'agents-layout'});
  const left = el('div', {class:'agents-left'});
  const right = el('div', {class:'agents-right'});

  const agentList = el('div', {class:'agents-list', id:'agents-list'});
  left.append(el('div', {class:'fd-action-row'},
    el('button', {class:'btn ghost', id:'agents-refresh', text:'Atualizar modelos', onclick: loadModels}),
    el('button', {class:'btn primary', id:'agents-new', text:'Novo agente', onclick: () => editAgent(null)})
  ), agentList);

  const form = el('div', {class:'agents-form'});
  const fName = el('input', {id:'ag-name', placeholder:'Nome do agente', maxlength:'80'});
  const fDesc = el('input', {id:'ag-desc', placeholder:'Descrição (opcional)', maxlength:'280'});
  const fModel = el('select', {id:'ag-model'});
  const fTemp = el('input', {id:'ag-temp', type:'number', min:'0', max:'2', step:'0.1', value:'0.2'});
  const fPrompt = el('textarea', {id:'ag-prompt', rows:'6', placeholder:'Instruções do agente (system prompt). Ex: você é um assistente...' });
  const fId = el('input', {id:'ag-id', type:'hidden'});
  const saveBtn = el('button', {class:'btn primary', text:'Salvar agente', onclick: saveAgent});
  const delBtn = el('button', {class:'btn ghost danger', text:'Excluir', onclick: deleteAgent});
  const modelHint = el('div', {class:'fd-note', id:'ag-model-hint', text:'Modelo padrão: DeepSeek V4.1 Flash (OpenCode Infinite).'});
  form.append(
    el('h4',{text:'Configurar agente'}),
    el('label',{}, 'Nome', fName),
    el('label',{}, 'Descrição', fDesc),
    el('label',{}, 'Modelo (catálogo OpenCode Infinite)', fModel),
    modelHint,
    el('label',{}, 'Temperatura', fTemp),
    el('label',{}, 'Instruções', fPrompt),
    el('div',{class:'fd-action-row'}, saveBtn, delBtn),
    el('p',{class:'fd-note', text:'Segurança: modo somente texto. Sem shell, sem MCP, sem arquivos, sem navegador, sem automação.'})
  );

  const chatBox = el('div', {class:'agents-chat'});
  const chatLog = el('div', {class:'agents-log', id:'agents-log'});
  const chatInput = el('textarea', {id:'ag-msg', rows:'3', placeholder:'Mensagem para o agente selecionado (somente texto)...'});
  const sendBtn = el('button', {class:'btn primary', id:'ag-send', text:'Enviar', onclick: sendMsg});
  chatBox.append(el('h4',{text:'Conversa (texto)'}), chatLog, chatInput, el('div',{class:'fd-action-row'}, sendBtn, el('span',{class:'fd-note', id:'ag-chat-status', text:'Selecione ou crie um agente.'})));

  const settingsBox = el('div', {class:'agents-settings'});
  const sUrl = el('input', {id:'ag-baseurl', placeholder:'http://127.0.0.1:4096/v1'});
  const sKey = el('input', {id:'ag-apikey', placeholder:'(opcional) chave local do endpoint', type:'password'});
  const sSave = el('button', {class:'btn ghost', text:'Salvar conexão local', onclick: saveSettings});
  settingsBox.append(el('details',{}, el('summary',{text:'Conexão OpenCode / endpoint local (avançado)'}),
    el('p',{class:'fd-note', text:'Por padrão o FiveDays usa o OpenCode Infinite local. Se você usa um endpoint OpenAI-compatible local (ex.: llama-server do OpenCode), informe a URL (somente 127.0.0.1) e a chave local (não é exibida/publicada).'}),
    el('label',{}, 'Base URL (loopback)', sUrl),
    el('label',{}, 'API key local (opcional)', sKey),
    el('div',{class:'fd-action-row'}, sSave, el('span',{class:'fd-note', id:'ag-settings-status'}))
  ));

  right.append(form, chatBox, settingsBox);
  layout.append(left, right);
  panel.append(layout);

  // mount into dedicated R39 agents page/slot
  function mount(){
    const slot = document.getElementById('fd-agents') || document.getElementById('fd-ai') || host;
    if (!slot) return;
    slot.innerHTML = '';
    slot.append(panel);
  }

  function setStatus(t){ const s = $('#agents-status'); if(s) s.textContent = t; }

  function renderAgents(){
    agentList.innerHTML = '';
    if (!state.agents.length){
      agentList.append(el('p',{class:'fd-note', text:'Nenhum agente ainda. Clique em "Novo agente".'}));
      return;
    }
    for (const a of state.agents){
      const item = el('div', {class:'agent-item' + (state.selectedAgent && state.selectedAgent.id===a.id ? ' active':'')});
      item.append(el('div',{class:'agent-name', text:a.name}), el('div',{class:'fd-note', text: (a.model_alias||a.model_id)}));
      item.addEventListener('click', ()=> selectAgent(a.id));
      agentList.append(item);
    }
  }

  function fillModelSelect(){
    const prev = fModel.value;
    fModel.innerHTML = '';
    const opt0 = el('option', {value: state.settings?.default_model_id || 'opencode/deepseek-v4.1-flash-free', text: (state.settings?.default_model_alias || 'DeepSeek V4.1 Flash (OpenCode Infinite)') + ' (padrão)'});
    fModel.append(opt0);
    const seen = new Set([opt0.value]);
    for (const m of state.models){
      if (!m || !m.id || seen.has(m.id)) continue;
      seen.add(m.id);
      const label = (m.name || m.id) + (m.is_max_hint ? ' [max]' : (m.recommended ? ' [recomendado]' : ''));
      fModel.append(el('option', {value: m.id, text: label}));
    }
    if ([...fModel.options].some(o=>o.value===prev)) fModel.value = prev;
  }

  function editAgent(a){
    state.selectedAgent = a;
    fId.value = a?.id || '';
    fName.value = a?.name || '';
    fDesc.value = a?.description || '';
    fPrompt.value = a?.system_prompt || '';
    fTemp.value = (a?.temperature ?? 0.2);
    fillModelSelect();
    if (a?.model_id) {
      // ensure option exists
      if (![...fModel.options].some(o=>o.value===a.model_id)) fModel.append(el('option',{value:a.model_id, text:a.model_alias || a.model_id}));
      fModel.value = a.model_id;
    }
    $('#ag-chat-status').textContent = a ? ('Agente: ' + a.name + ' • modelo: ' + (a.model_alias||a.model_id)) : 'Novo agente (não salvo).';
    renderAgents();
  }

  function selectAgent(id){
    const a = state.agents.find(x=>x.id===id);
    if (a) { editAgent(a); state.history = []; chatLog.innerHTML=''; }
  }

  async function loadAgents(){
    try{
      const r = await jget('/api/agents/list');
      if (r && r.ok){
        state.agents = r.agents || [];
        state.settings = r.settings || state.settings;
        if (state.settings){
          sUrl.value = state.settings.open_code_base_url || '';
        }
        renderAgents();
        if (!state.selectedAgent && state.agents.length) selectAgent(state.agents[0].id);
        setStatus('pronto');
      } else {
        setStatus('erro');
      }
    }catch(e){ setStatus('erro'); }
  }

  async function loadModels(){
    setStatus('lendo modelos do OpenCode...');
    try{
      const r = await jget('/api/agents/models');
      state.models = (r && r.models) || [];
      if (r && r.resolved_default){
        modelHint.textContent = 'Modelo padrão detectado: ' + (r.resolved_default.alias || r.resolved_default.id) + ' (' + r.resolved_default.id + ')';
      }
      fillModelSelect();
      const det = r && r.detected;
      if (r && r.ok) setStatus('modelos OpenCode: ' + state.models.length);
      else setStatus(det && det.installed ? 'OpenCode detectado (catálogo indisponível)' : 'OpenCode não detectado');
      if (r && r.error && !r.ok) modelHint.textContent = (modelHint.textContent || '') + ' — ' + r.error;
    }catch(e){
      setStatus('falha ao listar modelos');
    }
  }

  async function saveAgent(){
    const body = {
      id: fId.value || undefined,
      name: fName.value.trim(),
      description: fDesc.value.trim(),
      model_id: fModel.value,
      model_alias: (fModel.options[fModel.selectedIndex]?.text || fModel.value),
      system_prompt: fPrompt.value,
      temperature: parseFloat(fTemp.value || '0.2')
    };
    if (!body.name){ alert('Nome do agente é obrigatório.'); return; }
    const r = await jpost('/api/agents/save', body);
    if (r && r.ok){
      await loadAgents();
      selectAgent(r.agent.id);
      $('#ag-chat-status').textContent = 'Agente salvo: ' + r.agent.name;
    } else {
      alert((r && r.error) || 'Falha ao salvar agente.');
    }
  }

  async function deleteAgent(){
    const id = fId.value;
    if (!id){ editAgent(null); return; }
    if (!confirm('Excluir este agente?')) return;
    const r = await jpost('/api/agents/delete', {id});
    if (r && r.ok){
      state.selectedAgent = null; state.history = []; chatLog.innerHTML='';
      await loadAgents();
      editAgent(null);
    } else {
      alert((r && r.error) || 'Falha ao excluir.');
    }
  }

  async function saveSettings(){
    const body = { open_code_base_url: sUrl.value.trim(), open_code_api_key: sKey.value ? sKey.value : '__KEEP__' };
    const r = await jpost('/api/agents/settings', body);
    const ss = $('#ag-settings-status');
    if (r && r.ok){ ss.textContent = 'Conexão salva (local).'; sKey.value=''; state.settings = r.settings; await loadModels(); }
    else { ss.textContent = (r && r.error) || 'Falha ao salvar.'; }
  }

  function appendMsg(role, text){
    const d = el('div', {class:'ag-msg ' + role});
    d.append(el('div',{class:'ag-role', text: role === 'user' ? 'Você' : 'Agente'}));
    d.append(el('div',{class:'ag-text', text}));
    chatLog.append(d);
    chatLog.scrollTop = chatLog.scrollHeight;
  }

  async function sendMsg(){
    const id = fId.value;
    const msg = chatInput.value.trim();
    if (!id){ alert('Selecione ou salve um agente antes.'); return; }
    if (!msg) return;
    chatInput.value = '';
    appendMsg('user', msg);
    $('#ag-chat-status').textContent = 'Consultando modelo local...';
    const r = await jpost('/api/agents/chat', {agent_id: id, message: msg, history: state.history.slice(-20)});
    if (r && r.ok){
      const answer = r.content || '(sem resposta)';
      appendMsg('assistant', answer);
      state.history.push({role:'user', content: msg});
      state.history.push({role:'assistant', content: answer});
      $('#ag-chat-status').textContent = 'Resposta recebida (' + (r.model || '') + ')';
    } else {
      appendMsg('assistant', 'Erro: ' + ((r && r.error) || 'falha na consulta local.'));
      $('#ag-chat-status').textContent = 'Erro.';
    }
  }

  // boot
  mount();
  loadAgents().then(loadModels);
})();


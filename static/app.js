const STEP_CODE_RECON = { kind: "code_recon", title: "Code recon", desc: "webcrack + wakaru (desofusca/desminifica), source maps (sourcesContent), asar e scripts inline." };
const STEP_LICENSE = { kind: "license_scan", title: "Varredura de licença", desc: "Endpoints, comandos, storage, cripto e strings: gera license-map.md com plano de servidor/ativação." };
const STEP_GITHUB = {
  kind: "github_recover", title: "GitHub recover",
  desc: "API + forks + tarball; se 404, busca forks e cai no Software Heritage. Restauração oficial em até 90 dias.",
  inputs: [{ key: "token", label: "Token GitHub (opcional)", type: "password", placeholder: "ou use GITHUB_TOKEN no ambiente" }],
};
const STEP_SWH = { kind: "swh_recover", title: "Software Heritage", desc: "Origem, visitas, snapshot e cozimento do vault (flat/git-bare) com extração." };
const STEP_DISK = {
  kind: "disk_recon", title: "Disk recon",
  desc: "Varre git (reflog + commits inalcançáveis), histórico de VS Code/Cursor/Windsurf, lixeira, backups, navegador e projetos.",
  inputs: [{ key: "roots", label: "Pastas extras (opcional, separadas por ;)", type: "text", placeholder: "ex.: H:\\projetos; D:\\site" }],
};
const STEP_AI = {
  kind: "ai_analyze", title: "Interpretar com IA",
  desc: "Um agente LLM lê todas as evidências (web, código, licença, disco) e escreve o plano de reconstrução em ai-analysis.md.",
  engine: true,
};
const STEP_ARTIFACT_FETCH = {
  kind: "artifact_fetch", title: "Baixar projeto remoto (link)",
  desc: "Baixa portable/instalador/zip de links diretos, GitHub Releases, Google Drive, Dropbox, OneDrive, MediaFire ou SourceForge para downloaded/. Use quando o projeto ainda não está nesta máquina.",
  inputs: [
    { key: "max_mb", label: "Limite MB (opcional)", type: "number", placeholder: "1024" },
    { key: "max_files", label: "Máx. arquivos (opcional)", type: "number", placeholder: "2" },
  ],
};
const STEP_PACKAGE_EXPORT = {
  kind: "package_export", title: "Exportar projeto concluído",
  desc: "Monta export/ pronta para abrir: site/ (cópia navegável), src/ (código desofuscado), extracted/, original/, reports/ (evidências), RECONSTRUCAO.md, export.json e export-projeto.zip.",
};

const GROUP_CODE = {
  id: "code",
  title: "Código, licença e origens",
  desc: "Reconstrói fontes, mapeia ativação/licença e busca o repositório perdido.",
  steps: [STEP_CODE_RECON, STEP_LICENSE, STEP_GITHUB, STEP_SWH],
};

const GROUP_RESCUE = {
  id: "rescue",
  title: "Resgate e captura",
  desc: "Fontes públicas, página viva e infraestrutura de deploy.",
  steps: [
    { kind: "web_rescue", title: "Resgate web completo", desc: "Wayback CDX + Common Crawl (WARC) + urlscan + crt.sh + SingleFile + Monolith + espelho de assets." },
    { kind: "capture_page", title: "Captura da página viva", desc: "SingleFile e Monolith salvam HTML autocontido com CSS, JS e imagens embutidos." },
    { kind: "mirror_site", title: "Espelhar site", desc: "Baixa HTML, CSS, JS, imagens e fontes para uma cópia navegável local." },
    {
      kind: "deploy_pull", title: "Deploy pull",
      desc: "Detecta Vercel/Netlify/Cloudflare/Firebase/Railway/Render e puxa source/arquivos com token opcional.",
      inputs: [
        { key: "netlify_token", label: "Token Netlify (opcional)", type: "password", placeholder: "ou NETLIFY_AUTH_TOKEN" },
        { key: "vercel_token", label: "Token Vercel (opcional)", type: "password", placeholder: "ou VERCEL_TOKEN" },
      ],
    },
    STEP_DISK,
  ],
};

const GROUP_CLASSIC = {
  id: "classic",
  title: "Pipeline RAE + REA",
  desc: "Fluxo clássico: baixar página e chunks, extrair dados e mapear o tráfego real.",
  steps: [
    { kind: "fetch_page", title: "Baixar página", desc: "GET do alvo e salvamento do HTML server-rendered." },
    { kind: "fetch_chunks", title: "Baixar chunks", desc: "Encontra os scripts JS da página e baixa todos localmente." },
    { kind: "extract", title: "Extrair dados", desc: "Endpoints de API, hosts, rotas internas e chaves i18n." },
    { kind: "rae", title: "Capturar com RAE", desc: "Navegador headless mapeia o tráfego real e gera o catálogo/API client." },
    { kind: "rea", title: "Analisar com REA", desc: "Análise estática do bundle JavaScript com evidências." },
    { kind: "report", title: "Relatório clássico", desc: "Consolida tudo em report.md dentro do alvo." },
  ],
};

const GROUP_AI = { id: "ai", title: "Inteligência e plano", desc: "O agente lê todas as evidências e escreve o plano de reconstrução.", steps: [STEP_AI] };

const GROUP_EXPORT = {
  id: "export",
  title: "Projeto remoto e exportação",
  desc: "Para projetos que ainda precisam ser baixados (portable vendida, instalador, zip em link) e para montar o projeto concluído.",
  steps: [STEP_ARTIFACT_FETCH, STEP_PACKAGE_EXPORT],
};

const GROUP_ARTIFACT_TRIAGE = {
  id: "triage",
  title: "Triagem, extração e captura",
  desc: "Identifica o formato, desempacota e captura o app rodando ao vivo.",
  steps: [
    { kind: "triage", title: "Triagem universal", desc: "Detecta PE/.NET, Electron/asar, Tauri, PyInstaller, zip/7z, APK/JAR, WASM e recomenda o caminho." },
    { kind: "extract_artifact", title: "Extrair conteúdo", desc: "REA extract-artifact desempacota instaladores, PyInstaller, archives, APK e Electron em extracted-*." },
    { kind: "analyze_app", title: "Analisar app JS", desc: "REA analyze-javascript-application no conteúdo extraído (bundles, chunks, Electron)." },
    { kind: "inventory", title: "Inventariar (REA)", desc: "REA analyze: formato, componentes e arquivos do artefato." },
    {
      kind: "live_rescue", title: "Captura ao vivo (CDP)",
      desc: "Abre o executável com WebView2/Electron em porta de depuração: DOM, scripts, assets, storage, cookies e screenshot.",
      inputs: [{ key: "args", label: "Argumentos extras do app (opcional)", type: "text", placeholder: "ex.: --dev" }],
    },
    STEP_DISK,
  ],
};

const GROUP_ARTIFACT_REPORT = {
  id: "report-ai",
  title: "Relatório e IA",
  desc: "Consolida o inventário e gera o plano de reconstrução.",
  steps: [
    { kind: "report_artifact", title: "Gerar relatório", desc: "Consolida inventário, árvore extraída e análise em report.md." },
    STEP_AI,
  ],
};

const SITE_GROUPS = [GROUP_RESCUE, GROUP_CODE, GROUP_CLASSIC, GROUP_AI, GROUP_EXPORT];
const ARTIFACT_GROUPS = [GROUP_ARTIFACT_TRIAGE, GROUP_CODE, GROUP_ARTIFACT_REPORT, GROUP_EXPORT];
const RECOMMENDED = {
  site: ["web_rescue", "deploy_pull", "code_recon", "license_scan", "package_export"],
  artifact: ["triage", "extract_artifact", "code_recon", "license_scan", "package_export"],
};

const state = {
  targets: [],
  currentId: null,
  detail: null,
  job: null,
  logOffset: 0,
  pollTimer: null,
  health: null,
  sequence: [],
  sequenceTotal: 0,
  sequenceFailed: [],
  stepValues: {},
};

const $ = (id) => document.getElementById(id);

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const body = await response.json();
      detail = body.error || detail;
    } catch { /* corpo nao-JSON */ }
    throw new Error(detail);
  }
  return response.json();
}

function memKey(kind, key) {
  return `${state.currentId}:${kind}:${key}`;
}

// ---------- saude e ferramentas ----------
async function loadHealth() {
  const dot = $("health-dot");
  const text = $("health-text");
  try {
    const health = await api("/api/health");
    state.health = health;
    const missing = [];
    if (!health.rae) missing.push("RAE");
    if (!health.rea) missing.push("REA");
    if (!health.node) missing.push("Node");
    if (missing.length === 0) {
      dot.className = "dot ok";
      text.textContent = `ambiente pronto · RAE + REA + Node · arsenal ${health.arsenal || ""}`;
    } else {
      dot.className = "dot err";
      text.textContent = `faltando: ${missing.join(", ")}`;
    }
  } catch {
    state.health = null;
    dot.className = "dot err";
    text.textContent = "servidor offline";
  }
  renderToolStrip();
}

function renderToolStrip() {
  const strip = $("tool-strip");
  strip.innerHTML = "";
  const health = state.health;
  if (!health) return;
  const tools = health.tools || {};
  const engines = health.ai_engines || {};
  const ia = Object.entries(engines).filter(([, path]) => path).map(([name]) => name);
  const items = [
    ["RAE", Boolean(health.rae || tools.rae)],
    ["REA", Boolean(health.rea || tools.rea)],
    ["Node", Boolean(health.node || tools.node)],
    ["webcrack", Boolean(tools.webcrack)],
    ["wakaru", Boolean(tools.wakaru)],
    ["asar", Boolean(tools.asar)],
    ["SingleFile", Boolean(tools.singlefile)],
    ["Monolith", Boolean(tools.monolith)],
    ["7z", Boolean(tools["7z"])],
    ["JADX", Boolean(tools.jadx)],
    ["git", Boolean(tools.git)],
    ["Chrome+CDP", Boolean(tools.chrome && tools.cdp_capture)],
    ["Wayback/Hindsight", Boolean(tools.waybackpack || tools.hindsight)],
    ["Docker/Browsertrix", Boolean(tools.docker)],
    [`IA: ${ia.length ? ia.join("/") : "nenhuma"}`, ia.length > 0],
  ];
  for (const [label, ok] of items) {
    const span = document.createElement("span");
    span.className = `chip tool-chip ${ok ? "ok" : "off"}`;
    span.textContent = label;
    span.title = ok ? "camada disponível" : "ausente (camada opcional ou instalar)";
    strip.appendChild(span);
  }
  populateRunEngines();
}

function populateRunEngines() {
  const select = $("run-all-engine");
  if (!select) return;
  const engines = (state.health && state.health.ai_engines) || {};
  const usable = ["codex", "claude", "opencode"].filter((name) => engines[name]);
  const previous = select.value || "auto";
  select.innerHTML = "";
  const auto = document.createElement("option");
  auto.value = "auto";
  auto.textContent = usable.length ? `IA automática (${usable.join("/")})` : "IA automática (nenhuma CLI no PATH)";
  select.appendChild(auto);
  for (const name of usable) {
    const option = document.createElement("option");
    option.value = name;
    option.textContent = `IA: ${name}`;
    select.appendChild(option);
  }
  select.value = [...select.options].some((option) => option.value === previous) ? previous : "auto";
}

// ---------- alvos ----------
async function loadTargets() {
  state.targets = await api("/api/targets");
  renderTargets();
}

function renderTargets() {
  const list = $("target-list");
  list.innerHTML = "";
  $("targets-empty").classList.toggle("hidden", state.targets.length > 0);
  for (const target of state.targets) {
    const li = document.createElement("li");
    li.className = "target-item" + (target.id === state.currentId ? " active" : "");
    li.innerHTML = `<span class="name"></span><span class="url"></span>`;
    li.querySelector(".name").textContent = target.name;
    li.querySelector(".url").textContent = target.kind === "artifact" ? (target.path || target.url) : target.url;
    li.title = target.kind === "artifact" ? "artefato" : "site";
    li.tabIndex = 0;
    li.setAttribute("role", "button");
    const open = () => selectTarget(target.id).catch(showError);
    li.addEventListener("click", open);
    li.addEventListener("keydown", event => {
      if (event.key === "Enter" || event.key === " ") { event.preventDefault(); open(); }
    });
    list.appendChild(li);
  }
}

async function createTarget(event) {
  event.preventDefault();
  const name = $("target-name").value.trim();
  const url = $("target-url").value.trim();
  const goal = $("target-goal").value.trim();
  if (!name || !url) return;
  try {
    const target = await api("/api/targets", {
      method: "POST",
      body: JSON.stringify({ name, url, goal, kind: $("target-kind").value }),
    });
    $("target-form").classList.add("hidden");
    $("target-form").reset();
    await loadTargets();
    await selectTarget(target.id);
  } catch (error) {
    $("health-text").textContent = `erro ao criar alvo: ${error.message}`;
  }
}

function showError(error) {
  $("health-text").textContent = "Erro: " + (error.message || error);
}
async function selectTarget(id) {
  if (state.job && state.job.status === "running") return;
  state.detail = null;
  state.currentId = id;
  const selected = state.targets.find(t=>t.id===id);
  $("ws-name").textContent = selected?.name || "-";
  window.dispatchEvent(new CustomEvent("desktop-target", {detail:id}));
  state.job = null;
  state.sequence = [];
  state.sequenceTotal = 0;
  state.sequenceFailed = [];
  clearTimeout(state.pollTimer);
  $("job-chip").textContent = "nenhum job";
  $("job-chip").className = "chip mono";
  $("console").textContent = "aguardando um job…";
  $("ws-chip").textContent = "ocioso";
  $("ws-chip").className = "chip";
  renderTargets();
  $("hero").classList.add("hidden");
  $("workspace").classList.remove("hidden");
  updateSequenceButton();
  await refreshDetail();
}

async function refreshDetail() {
  if (!state.currentId) return;
  const requestedId = state.currentId;
  const detail = await api(`/api/targets/${requestedId}`);
  if (state.currentId !== requestedId || detail?.target?.id !== requestedId) return;
  state.detail = detail;
  const target = detail.target;
  $("ws-name").textContent = target.name;
  $("ws-kind").textContent = target.kind === "artifact" ? "artefato" : "site";
  if (target.kind === "artifact") {
    $("ws-url").textContent = target.path || target.url;
    $("ws-url").removeAttribute("href");
  } else {
    $("ws-url").textContent = target.url;
    $("ws-url").removeAttribute("href");
  }
  renderGroups();
  renderFiles();
  updateSequenceButton();
}

// ---------- pipeline em grupos ----------
function currentGroups() {
  return state.detail && state.detail.target.kind === "artifact" ? ARTIFACT_GROUPS : SITE_GROUPS;
}

function renderGroups() {
  const container = $("pipeline-groups");
  container.innerHTML = "";
  if (!state.detail) return;
  const running = Boolean(state.job && state.job.status === "running");
  for (const group of currentGroups()) {
    if (!group.steps.some(x=>false)) continue;
    const section = document.createElement("section");
    section.className = "stage-group";
    section.innerHTML = `
      <div class="stage-head">
        <h3 class="stage-title"></h3>
        <p class="stage-desc"></p>
      </div>
      <div class="stage-grid"></div>`;
    section.querySelector(".stage-title").textContent = group.title;
    section.querySelector(".stage-desc").textContent = group.desc;
    const grid = section.querySelector(".stage-grid");
    for (const step of group.steps.filter(x => [].includes(x.kind))) {
      grid.appendChild(buildStepCard(step, running));
    }
    container.appendChild(section);
  }
}

function buildStepCard(step, running) {
  const card = document.createElement("div");
  const busy = running && state.job.kind === step.kind;
  card.className = "step" + (busy ? " busy" : "");
  card.innerHTML = `
    <div class="step-top">
      <span class="step-title"></span>
      <span class="step-kind"></span>
    </div>
    <p class="step-desc"></p>
    <div class="step-options"></div>
    <button class="run"></button>`;
  card.querySelector(".step-title").textContent = step.title;
  card.querySelector(".step-kind").textContent = step.kind;
  card.querySelector(".step-desc").textContent = step.desc;
  const optionsBox = card.querySelector(".step-options");
  const inputs = step.inputs || [];
  for (const inputDef of inputs) {
    const label = document.createElement("label");
    label.className = "opt";
    const caption = document.createElement("span");
    caption.textContent = inputDef.label;
    const field = document.createElement("input");
    field.type = inputDef.type || "text";
    field.dataset.opt = inputDef.key;
    field.placeholder = inputDef.placeholder || "";
    field.autocomplete = "off";
    field.value = state.stepValues[memKey(step.kind, inputDef.key)] || "";
    field.addEventListener("input", () => { state.stepValues[memKey(step.kind, inputDef.key)] = field.value; });
    label.append(caption, field);
    optionsBox.appendChild(label);
  }
  if (step.engine) {
    const select = document.createElement("select");
    select.className = "engine-select";
    const engines = ["codex", "claude", "opencode"];
    const available = (state.health && state.health.ai_engines) || {};
    const usable = engines.filter((name) => available[name]);
    const choices = usable.length ? usable : engines;
    for (const engine of choices) {
      const option = document.createElement("option");
      option.value = engine;
      option.textContent = usable.length ? `IA: ${engine}` : `IA: ${engine} (CLI ausente)`;
      select.appendChild(option);
    }
    const saved = state.stepValues[memKey(step.kind, "__engine")];
    if (saved && choices.includes(saved)) select.value = saved;
    select.addEventListener("change", () => { state.stepValues[memKey(step.kind, "__engine")] = select.value; });
    optionsBox.appendChild(select);
  }
  const button = card.querySelector(".run");
  button.textContent = busy ? "Rodando…" : "Executar";
  button.disabled = running;
  button.addEventListener("click", () => {
    const options = {};
    card.querySelectorAll("[data-opt]").forEach((field) => {
      const value = field.value.trim();
      if (value) options[field.dataset.opt] = value;
    });
    const engineSelect = card.querySelector(".engine-select");
    const engine = engineSelect ? engineSelect.value : undefined;
    state.sequence = [];
    state.sequenceTotal = 0;
    state.sequenceFailed = [];
    updateSequenceButton();
    startJob(step.kind, engine, options);
  });
  return card;
}

// ---------- jobs, console e sequência ----------
function setJobChip(text, status) {
  $("job-chip").textContent = text;
  $("job-chip").className = `chip mono ${status || ""}`.trim();
}

async function startJob(kind, engine, options) {
  if (state.job && state.job.status === "running") return;
  if (!document.getElementById("desktop-owner")?.checked) { showError(new Error("Confirme a autorização do projeto antes de iniciar.")); return; }
  const payload = { kind, owner_confirmed: true };
  if (engine) payload.engine = engine;
  if (options && Object.keys(options).length) payload.options = options;
  let job;
  try {
    job = await api(`/api/targets/${state.currentId}/jobs`, { method: "POST", body: JSON.stringify(payload) });
  } catch (error) {
    setJobChip(`erro: ${error.message}`, "error");
    state.sequence = [];
    state.sequenceTotal = 0;
    state.sequenceFailed = [];
    updateSequenceButton();
    return;
  }
  state.job = job;
  state.logOffset = 0;
  $("console").textContent = "";
  setJobChip(`${job.kind} · iniciando`, "running");
  $("ws-chip").textContent = "rodando";
  $("ws-chip").className = "chip running";
  renderGroups();
  updateSequenceButton();
  pollJob();
}

async function pollJob() {
  clearTimeout(state.pollTimer);
  if (!state.job) return;
  try {
    const log = await api(`/api/jobs/${state.job.id}/log?offset=${state.logOffset}`);
    if (log.data) {
      const consoleEl = $("console");
      consoleEl.textContent += log.data;
      consoleEl.scrollTop = consoleEl.scrollHeight;
    }
    state.logOffset = log.offset;
    setJobChip(`${state.job.kind} · ${log.status}`, log.status === "running" ? "running" : log.status === "ok" ? "ok" : "error");
    if (log.done) {
      const previousKind = state.job.kind;
      state.job.status = log.status;
      const ok = log.status === "ok";
      const isExport = previousKind === "full_recover" || previousKind === "package_export";
      if (previousKind === "full_recover") {
        $("ws-chip").textContent = ok ? "projeto exportado" : "recuperação falhou (veja o console)";
      } else if (isExport && ok) {
        $("ws-chip").textContent = "projeto exportado";
        // Auto-preview do RECONSTRUCAO.md
        previewFile("export/RECONSTRUCAO.md").catch(() => {});
      } else {
        $("ws-chip").textContent = ok ? "último job ok" : "último job falhou";
      }
      $("ws-chip").className = `chip ${ok ? "ok" : "error"}`;
      await refreshDetail();
      if (ok && isExport) {
        previewFile("RESUMO-RECUPERACAO.md").catch(() => {});
      }
      await advanceSequence(ok, previousKind);
      return;
    }
    state.pollTimer = setTimeout(pollJob, 800);
  } catch (error) {
    setJobChip(`erro: ${error.message}`, "error");
  }
}

function updateSequenceButton() {
  const running = Boolean(state.job && state.job.status === "running");
  const runAll = $("run-all");
  if (runAll) {
    runAll.disabled = running || !state.detail;
    runAll.textContent = "Recuperar e exportar com relatório";
  }
  const button = $("run-sequence");
  if (!button) return;
  button.disabled = running || !state.detail;
  if (running && state.sequenceTotal > 0) {
    const done = state.sequenceTotal - state.sequence.length;
    button.textContent = `Sequência ${Math.max(1, done)}/${state.sequenceTotal}`;
  } else {
    button.textContent = "Passo a passo";
  }
}

async function runFullRecover() {
  if (!state.detail || (state.job && state.job.status === "running")) return;
  state.sequence = [];
  state.sequenceTotal = 0;
  state.sequenceFailed = [];
  updateSequenceButton();
  const options = {};
  const aiBox = $("run-all-ai");
  if (aiBox && aiBox.checked) {
    options.ai_plan = true;
    const engineSelect = $("run-all-engine");
    options.engine = (engineSelect && engineSelect.value) || "auto";
  }
  await startJob("full_recover", undefined, options);
}

async function runSequence() {
  if (!state.detail || (state.job && state.job.status === "running")) return;
  const order = (RECOMMENDED[state.detail.target.kind] || []).slice();
  if (!order.length) return;
  state.sequence = order.slice(1);
  state.sequenceTotal = order.length;
  state.sequenceFailed = [];
  updateSequenceButton();
  await startJob(order[0]);
}

async function advanceSequence(previousOk, previousKind) {
  if (state.sequenceTotal > 0 && !previousOk && previousKind) {
    state.sequenceFailed.push(previousKind);
  }
  if (!state.sequence.length) {
    if (state.sequenceTotal > 0) {
      state.sequenceTotal = 0;
      updateSequenceButton();
      if (state.sequenceFailed.length) {
        $("ws-chip").textContent = `sequência concluída com falhas: ${state.sequenceFailed.join(", ")}`;
        $("ws-chip").className = "chip error";
      } else {
        $("ws-chip").textContent = "sequência concluída";
        $("ws-chip").className = "chip ok";
      }
    }
    return;
  }
  const next = state.sequence.shift();
  updateSequenceButton();
  await startJob(next);
}

// ---------- limpar alvos ----------
async function clearAllTargets() {
  if (state.job && state.job.status === "running") return;
  if (!state.targets.length) return;
  if (!confirm("Remover os alvos da lista? Os arquivos recuperados e os projetos originais serão preservados. Uma cópia da lista será salva.")) return;
  try {
    await api("/api/targets/clear", {method:"POST", body:JSON.stringify({confirm:true, ids:state.targets.map(t=>t.id)})});
    clearTimeout(state.pollTimer);
    state.currentId = null; state.detail = null; state.job = null;
    window.dispatchEvent(new CustomEvent("desktop-target",{detail:null}));
    await loadTargets();
    $("workspace").classList.add("hidden");
    $("hero").classList.remove("hidden");
    $("preview-panel").classList.add("hidden");
  } catch (error) { showError(error); }
}

// ---------- arquivos e preview ----------
function renderFiles() {
  const list = $("file-list");
  list.innerHTML = "";
  const files = state.detail && Array.isArray(state.detail.files) ? state.detail.files : [];
  const total = state.detail && typeof state.detail.file_count === "number" ? state.detail.file_count : files.length;
  $("files-count").textContent = total > files.length ? `${files.length} de ${total}` : String(total);
  for (const path of files) {
    const li = document.createElement("li");
    li.innerHTML = `<span></span>`;
    li.firstChild.textContent = path;
    li.addEventListener("click", () => previewFile(path));
    list.appendChild(li);
  }
}

async function previewFile(path) {
  if (!state.currentId) return;
  const response = await fetch(`/api/targets/${state.currentId}/file?path=${encodeURIComponent(path)}`);
  const text = await response.text();
  $("preview-title").textContent = path;
  $("preview").textContent = text || "(arquivo vazio)";
  $("preview-panel").classList.remove("hidden");
  $("preview-panel").scrollIntoView({ behavior: "smooth", block: "nearest" });
}

// ---------- controle do PC ----------
async function refreshScreen() {
  const info = await api("/api/computer/screen");
  $("pc-img").src = `/api/computer/screen.png?t=${Date.now()}`;
  $("pc-window").textContent = `janela: ${info.window || "-"}`;
  $("pc-hint").textContent = `cursor em ${info.cursor.x},${info.cursor.y} · tela ${info.width}x${info.height}`;
}

async function computerAction(action) {
  const payload = { action };
  if (["move", "click", "double", "right"].includes(action)) {
    payload.x = Number($("pc-x").value || 0);
    payload.y = Number($("pc-y").value || 0);
  }
  if (action === "type") payload.text = $("pc-text").value;
  if (action === "hotkey") payload.keys = $("pc-keys").value;
  try {
    const result = await api("/api/computer", { method: "POST", body: JSON.stringify(payload) });
    $("pc-hint").textContent = `${action} ok · cursor ${result.cursor.x},${result.cursor.y}`;
  } catch (error) {
    $("pc-hint").textContent = `falhou: ${error.message}`;
  }
  refreshScreen().catch(() => {});
}

// ---------- bind e init ----------
function updateKindFields() {
  const kind = $("target-kind").value;
  const label = $("target-url-label");
  const captions = {
    auto: "URL, domínio ou caminho ",
    site: "URL ",
    artifact: "Caminho local ",
  };
  label.childNodes[0].nodeValue = captions[kind] || "URL ";
  const placeholders = {
    auto: "https://exemplo.com ou C:\\pasta\\app.exe",
    site: "https://exemplo.com",
    artifact: "C:\\pasta\\arquivo.zip",
  };
  $("target-url").placeholder = placeholders[kind] || "";
}

function bind() {
  $("new-target-btn").addEventListener("click", () => {
    $("target-form").classList.toggle("hidden");
    $("target-name").focus();
  });
  $("cancel-target").addEventListener("click", () => $("target-form").classList.add("hidden"));
  $("target-form").addEventListener("submit", createTarget);
  $("target-kind").addEventListener("change", updateKindFields);
  updateKindFields();
  $("close-preview").addEventListener("click", () => $("preview-panel").classList.add("hidden"));
  $("run-all").addEventListener("click", () => { window.dispatchEvent(new CustomEvent("adaptive-run")); });
  $("run-all-ai").disabled = true;
  $("run-all-ai").title = "Use a análise em ambiente separado com consentimento específico.";
  $("run-all-ai").addEventListener("change", () => {
    $("run-all-engine").classList.toggle("hidden", !$("run-all-ai").checked);
  });
  $("clear-targets").addEventListener("click", () => { clearAllTargets(); });
  $("clear-targets-sidebar").addEventListener("click", () => { clearAllTargets(); });
  $("pc-refresh")?.addEventListener("click", () => refreshScreen().catch((error) => {
    $("pc-hint").textContent = `falhou: ${error.message}`;
  }));
  document.querySelectorAll("[data-pc]").forEach((button) => {
    button.addEventListener("click", () => computerAction(button.dataset.pc));
  });
}

(async function init() {
  bind();
  try {
    await loadHealth();
    await loadTargets();
    if (state.targets.length > 0) await selectTarget(state.targets[0].id);
  } catch (error) { showError(error); }
})();
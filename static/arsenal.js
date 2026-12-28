/* FiveDays REA R36 - Security Arsenal panel: deterministic local tools + ASVS mapping. */
(() => {
  "use strict";
  const main = document.querySelector(".main"), top = document.querySelector(".topbar");
  if (!main || !top || document.getElementById("fd-arsenal")) return;
  const n = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
  const button = (text, cls = "btn ghost") => { const b = n("button", cls, text); b.type = "button"; return b; };
  const card = (title, cls = "panel fd-arsenal-card") => { const c = n("section", cls); c.append(n("h3", "", title)); return c; };
  const checkLabel = (text) => { const l = n("label", "fd-arsenal-check"), i = n("input"); i.type = "checkbox"; l.append(i, n("span", "", text)); return [l, i]; };

  const menu = button("Segurança"); menu.id = "fd-arsenal-open"; menu.setAttribute("aria-controls", "fd-arsenal"); top.append(menu);
  const nav = document.querySelector(".fd-tabs");
  const navButton = button("Segurança", "fd-tab"); navButton.setAttribute("aria-controls", "fd-arsenal"); nav?.append(navButton);
  const pane = n("section", "fd-arsenal-section"); pane.id = "fd-arsenal"; pane.hidden = true; main.append(pane);

  const header = n("div", "fd-arsenal-head"), titleBox = n("div"), back = button("Voltar à recuperação");
  titleBox.append(n("h1", "", "Arsenal de Segurança"), n("p", "fd-arsenal-note", "Semgrep CE, Gitleaks, Dependabot/OSV, Pytest e OWASP ASVS 5.0.0 executados pelo servidor local. Modelos de chat recebem apenas evidências redigidas e limitadas — nunca segredos nem linhas completas de código."));
  header.append(titleBox, back); pane.append(header);

  const grid = n("div", "fd-arsenal-grid");
  const left = card("1. Alvo e ferramentas"), right = card("2. Resultados");
  grid.append(left, right); pane.append(grid);

  const targetInfo = n("p", "fd-arsenal-note", "Nenhum alvo selecionado.");
  const toolStatusBox = n("div", "fd-arsenal-chips", "Conferindo ferramentas...");
  const [ownerLabel, ownerBox] = checkLabel("Confirmo: este projeto é de minha autoria ou tenho autorização para analisá-lo.");
  const toolList = n("div", "fd-arsenal-evidence");
  const toolBoxes = {};
  const TOOL_TEXT = {
    semgrep: "Semgrep CE — análise estática (regras originais FiveDays, licença MIT)",
    gitleaks: "Gitleaks — detecção de segredos (saída redigida)",
    dependabot: "Dependabot Core / OSV — dependências vulneráveis",
    pytest: "Pytest — executar testes do alvo (executa código do projeto)",
    asvs: "OWASP ASVS 5.0.0 — checklist e mapeamento de evidências (CC BY-SA 4.0)",
  };
  for (const id of ["semgrep", "gitleaks", "dependabot", "pytest", "asvs"]) {
    const [lab, box] = checkLabel(TOOL_TEXT[id]);
    box.dataset.tool = id;
    box.checked = id !== "pytest";
    toolBoxes[id] = box;
    toolList.append(lab);
  }
  const [pytestConsentLabel, pytestConsent] = checkLabel("Autorizo executar o Pytest no alvo (o código do projeto será executado em subprocesso, com limite de 120 s e confirmação explícita).");
  pytestConsentLabel.classList.add("fd-arsenal-note");
  const actions = n("div", "fd-arsenal-actions"), runBtn = button("Executar arsenal", "btn primary"), refreshBtn = button("Atualizar ferramentas");
  runBtn.disabled = true; actions.append(runBtn, refreshBtn);
  const status = n("p", "fd-arsenal-note fd-arsenal-status", "Aguardando ação.");
  const note = n("p", "fd-arsenal-note", "Escopo: leitura local do alvo autorizado. Semgrep, Gitleaks e a auditoria de dependências não executam o código do alvo. Nada é enviado a modelos sem sua ação; o relatório fica salvo apenas neste computador.");
  left.append(targetInfo, toolStatusBox, ownerLabel, toolList, pytestConsentLabel, actions, status, note);

  const resultBox = n("div", "fd-arsenal-result fd-arsenal-muted", "Nenhuma execução ainda. Escolha as ferramentas e execute no alvo autorizado.");
  const resultActions = n("div", "fd-arsenal-actions");
  const downloadBtn = button("Baixar relatório .md"), evidenceBtn = button("Preparar evidências para as IAs conectadas", "btn primary");
  downloadBtn.disabled = true; evidenceBtn.disabled = true;
  resultActions.append(downloadBtn, evidenceBtn);
  const evidenceStatus = n("p", "fd-arsenal-note fd-arsenal-evidence-status", "");
  right.append(resultBox, resultActions, evidenceStatus);

  const browser = card("Checklist OWASP ASVS 5.0.0 (consulta local)", "panel fd-arsenal-browser");
  const browserAttribution = n("p", "fd-arsenal-note", "Dados de requisitos não modificados do OWASP ASVS 5.0.0 (CC BY-SA 4.0, OWASP Foundation). Mapeamento e status são gerados pelo FiveDays REA e não constituem certificação OWASP.");
  const searchRow = n("div", "fd-arsenal-search");
  const levelSel = n("select"); for (const [v, t] of [["", "Todos os níveis"], ["1", "Nível 1"], ["2", "Nível 2"], ["3", "Nível 3"]]) { const o = n("option", "", t); o.value = v; levelSel.append(o); }
  const chapterSel = n("select"); { const o = n("option", "", "Todos os capítulos"); o.value = ""; chapterSel.append(o); }
  const queryInput = n("input"); queryInput.placeholder = "Buscar requisito (ex.: injeção, segredo, dependência)"; queryInput.maxLength = 80;
  const searchBtn = button("Buscar", "btn ghost");
  const f1 = n("label", "", "Nível"); f1.append(levelSel); const f2 = n("label", "", "Capítulo"); f2.append(chapterSel); const f3 = n("label", "", "Texto"); f3.append(queryInput);
  searchRow.append(f1, f2, f3, searchBtn);
  const browserStatus = n("p", "fd-arsenal-note", "");
  const browserList = n("div", "fd-arsenal-list");
  browser.append(browserAttribution, searchRow, browserStatus, browserList); pane.append(browser);

  let statusData = null, lastReport = null, busy = false, catalogLoaded = false, lastTargetId = null, statusLoading = false;
  const TOOL_LABEL = { semgrep: "Semgrep CE", gitleaks: "Gitleaks", dependabot: "Dependabot Core / OSV", pytest: "Pytest", asvs: "OWASP ASVS 5.0.0" };

  function currentTarget() {
    try { if (typeof state !== "undefined" && Array.isArray(state.targets) && state.currentId) return state.targets.find(t => t.id === state.currentId) || null; } catch { }
    return null;
  }
  function targetSource(t) { return t ? String(t.path || t.url || "") : ""; }
  function isLocalTarget(t) { const src = targetSource(t); return !!src && !/^https?:\/\//i.test(src); }

  function updateTarget() {
    const t = currentTarget();
    if (!t) { targetInfo.textContent = "Nenhum alvo selecionado. Cadastre ou selecione uma pasta de projeto local na barra lateral."; }
    else if (!isLocalTarget(t)) { targetInfo.textContent = "Alvo selecionado: " + t.name + " (" + targetSource(t) + "). O Arsenal analisa apenas pastas locais; alvos de site não são suportados aqui."; }
    else { targetInfo.textContent = "Alvo selecionado: " + t.name + " — " + targetSource(t) + ". Confirme a autoria/autorização abaixo."; }
    if (t && t.id !== lastTargetId) { lastTargetId = t.id; clearResult(); }
    syncControls();
  }
  function clearResult() {
    lastReport = null; downloadBtn.disabled = true; evidenceBtn.disabled = true;
    resultBox.className = "fd-arsenal-result fd-arsenal-muted"; resultBox.textContent = "Nenhuma execução ainda para este alvo.";
    evidenceStatus.textContent = "";
    if (window.fdArsenalEvidenceToken) { window.fdArsenalEvidenceToken = null; window.dispatchEvent(new CustomEvent("arsenal-evidence", { detail: { present: false } })); }
  }
  function selectedTools() { return Object.keys(toolBoxes).filter(id => toolBoxes[id].checked); }
  function syncControls() {
    const t = currentTarget();
    const pytest = toolBoxes.pytest.checked;
    pytestConsent.disabled = !pytest || busy;
    runBtn.disabled = busy || !ownerBox.checked || !isLocalTarget(t) || !selectedTools().length || (pytest && !pytestConsent.checked);
  }
  async function req(path, body) {
    const r = await fetch("/api/arsenal" + path, { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined });
    const j = await r.json(); if (!r.ok) throw Error(j.error || r.statusText); return j;
  }

  function renderStatus(d) {
    statusData = d; toolStatusBox.replaceChildren();
    for (const tool of d.tools || []) {
      const chip = n("span", "fd-arsenal-chip " + (tool.available ? (tool.id === "dependabot" && tool.engine === "osv-native" ? "warn" : "ok") : "off"));
      let text = tool.label + (tool.version ? " " + tool.version : "");
      if (tool.id === "dependabot") text += tool.engine === "dependabot-core" ? " · Docker" : " · OSV nativo";
      if (tool.id === "semgrep" && tool.rules) text += " · " + tool.rules + " regras";
      if (tool.id === "asvs" && tool.requirements) text += " · " + tool.requirements + " requisitos";
      if (!tool.available) text += " · ausente";
      chip.textContent = text; chip.title = tool.detail || ""; toolStatusBox.append(chip);
    }
    if (!toolStatusBox.children.length) toolStatusBox.textContent = "Nenhuma ferramenta respondeu.";
  }
  async function loadStatus() {
    if (statusLoading) return;
    statusLoading = true;
    toolStatusBox.textContent = "Conferindo ferramentas...";
    try { renderStatus(await req("/status")); }
    catch (e) { toolStatusBox.textContent = "Falha ao conferir ferramentas: " + e.message; }
    finally { statusLoading = false; syncControls(); }
  }

  function findingRow(f) {
    const row = n("div", "fd-arsenal-finding");
    const head = n("div");
    head.append(n("span", "fd-arsenal-badge " + String(f.severity || "WARNING").toUpperCase(), String(f.severity || "").toUpperCase() || "INFO"), n("strong", "", f.rule || "regra"), n("span", "fd-arsenal-mono", " " + (f.file || "") + (f.line ? ":" + f.line : "")));
    row.append(head, n("div", "", f.message || ""));
    const extra = [];
    if (f.asvs && f.asvs.length) extra.push("ASVS: " + f.asvs.join(", "));
    if (f.package) extra.push("pacote: " + f.package + (f.installed_version ? " " + f.installed_version : ""));
    if (f.fixed_versions && f.fixed_versions.length) extra.push("corrigido em: " + f.fixed_versions.join(", "));
    if (f.aliases && f.aliases.length) extra.push("aliases: " + f.aliases.join(", "));
    if (extra.length) row.append(n("div", "fd-arsenal-mono", extra.join(" · ")));
    return row;
  }

  function renderToolResult(tool, res) {
    const box = n("section", "fd-arsenal-result");
    const heading = n("h4"); heading.textContent = TOOL_LABEL[tool] || tool;
    box.append(heading);
    const meta = [];
    meta.push("status: " + (res.status || "?"));
    if (res.engine) meta.push("motor: " + res.engine);
    if (res.version) meta.push("versão: " + res.version);
    if (tool === "dependabot" && res.engine === "osv-native") meta.push("observação: auditoria OSV.dev nativa (Dependabot Core requer Docker)");
    if (res.error) meta.push("erro: " + res.error);
    if (res.total !== undefined) meta.push("achados: " + res.total + (res.truncated ? " (lista limitada a " + (res.displayed || (res.findings || []).length) + ")" : ""));
    if (tool === "semgrep" && res.rules) meta.push("regras: " + res.rules);
    box.append(n("div", "fd-arsenal-muted", meta.join(" · ")));
    if (res.summary) { const s = res.summary; box.append(n("div", "", "Testes: " + s.tests + " · passaram: " + s.passed + " · falharam: " + s.failed + " · erros: " + s.errors + " · ignorados: " + s.skipped)); }
    if (res.inventory && tool === "dependabot") box.append(n("div", "fd-arsenal-muted", "Componentes identificados: " + res.inventory.count + " · manifestos: " + ((res.inventory.manifests || []).join(", ") || "nenhum")));
    if (res.note) box.append(n("div", "fd-arsenal-muted", res.note));
    for (const w of (res.warnings || [])) box.append(n("div", "fd-arsenal-muted", "Aviso: " + w));
    const list = res.findings || [];
    const max = 40;
    if (list.length) {
      const wrap = n("div");
      for (const f of list.slice(0, max)) wrap.append(findingRow(f));
      box.append(wrap);
      if (list.length > max) box.append(n("div", "fd-arsenal-muted", "Mostrando " + max + " de " + list.length + " achados. Baixe o relatório .md para a lista completa (até 200 por ferramenta)."));
    } else if (res.status === "ok") {
      box.append(n("div", "fd-arsenal-muted", "Nenhum achado retornado por esta ferramenta."));
    }
    return box;
  }

  function renderAsvs(a) {
    const box = n("section", "fd-arsenal-result");
    box.append(n("h4", "", "OWASP ASVS 5.0.0 — cobertura parcial"));
    if (a.note) box.append(n("div", "fd-arsenal-muted", a.note));
    const c = a.counts || {};
    box.append(n("div", "", "Total: " + a.total_requirements + " requisitos · alerta: " + (c.alerta || 0) + " · evidência parcial: " + (c.evidencia_parcial || 0) + " · não verificado: " + (c.nao_verificado || 0)));
    const table = n("table", "fd-arsenal-table"), thead = n("thead"), hr = n("tr");
    for (const h of ["Nível", "Requisitos", "Alerta", "Evidência parcial", "Não verificado"]) hr.append(n("th", "", h));
    thead.append(hr); table.append(thead);
    const tbody = n("tbody");
    for (const key of ["L1", "L2", "L3"]) {
      const row = (a.levels || {})[key] || {}, tr = n("tr");
      for (const v of [key, row.total || 0, row.alerta || 0, row.evidencia_parcial || 0, row.nao_verificado || 0]) tr.append(n("td", "", String(v)));
      tbody.append(tr);
    }
    table.append(tbody); box.append(table);
    if (a.alerts && a.alerts.length) {
      box.append(n("h4", "", "Requisitos com alerta"));
      for (const al of a.alerts) {
        const item = n("div", "fd-arsenal-asvs-item");
        item.append(n("div", "", "[" + al.req_id + " · L" + al.level + "] " + al.chapter_name + " — " + al.description));
        const locs = (al.findings || []).map(f => f.tool + " " + f.rule + " " + (f.file || "") + (f.line ? ":" + f.line : "")).slice(0, 6);
        if (locs.length) item.append(n("div", "fd-arsenal-mono", locs.join(" · ")));
        box.append(item);
      }
      if (a.alerts_truncated) box.append(n("div", "fd-arsenal-muted", "Exibindo 25 primeiros requisitos com alerta; o checklist completo está no relatório .md."));
    }
    if (a.test_evidence) box.append(n("div", "fd-arsenal-muted", "Pytest (evidência complementar): " + a.test_evidence.note + " Status: " + (a.test_evidence.status || "não executado") + "."));
    if (a.attribution) box.append(n("div", "fd-arsenal-muted", a.attribution));
    return box;
  }

  function renderReport(r) {
    lastReport = r; resultBox.className = "", resultBox.replaceChildren();
    const head = n("h4", "", "Resultado — " + ((r.target || {}).name || "alvo"));
    resultBox.append(head, n("div", "fd-arsenal-muted", "Gerado em " + (r.generated_at || "") + " · execução local autorizada · duração " + (r.seconds || 0) + " s"));
    for (const tool of r.tools_requested || []) {
      if (tool === "asvs") continue;
      resultBox.append(renderToolResult(tool, (r.results || {})[tool] || {}));
    }
    if (r.asvs) resultBox.append(renderAsvs(r.asvs));
    if (r.limits && r.limits.length) {
      const box = n("section", "fd-arsenal-result"); box.append(n("h4", "", "Limites e observações"));
      const ul = n("ul"); for (const l of r.limits) ul.append(n("li", "", l)); box.append(ul); resultBox.append(box);
    }
    downloadBtn.disabled = !r.id;
    evidenceBtn.disabled = !r.evidence_token;
    evidenceStatus.textContent = r.evidence_token ? "Evidências prontas para as IAs conectadas (uso único, validade de 10 minutos, sem segredos)." : "Sem token de evidência para esta execução.";
    if (r.evidence) { window.fdArsenalLastEvidence = r.evidence; }
  }

  async function execute() {
    const t = currentTarget();
    if (!t || !isLocalTarget(t)) { status.textContent = "Selecione um alvo de pasta local e confirme a autoria."; return; }
    if (!ownerBox.checked) { status.textContent = "Confirme autoria ou autorização do alvo."; return; }
    const tools = selectedTools(); if (!tools.length) { status.textContent = "Escolha ao menos uma ferramenta."; return; }
    const pyt = tools.includes("pytest");
    if (pyt && !pytestConsent.checked) { status.textContent = "Pytest executa código do alvo: marque a autorização explícita do Pytest."; return; }
    if (pyt && !confirm("Executar o Pytest no alvo selecionado? Os testes do projeto serão executados em subprocesso e podem executar código do alvo.")) return;
    busy = true; syncControls(); refreshBtn.disabled = true; runBtn.disabled = true;
    status.textContent = "Executando " + tools.length + " ferramenta(s) no alvo autorizado... Semgrep, Gitleaks, Dependabot/OSV e ASVS podem levar alguns segundos.";
    try {
      const r = await req("/run", { target_id: t.id, owner_confirmed: true, tools, run_tests: pyt && pytestConsent.checked });
      renderReport(r);
      status.textContent = "Execução concluída em " + r.seconds + " s. Revise os achados; achado de scanner não é prova de explorabilidade."
      if (window.fdArsenalEvidenceToken) { window.fdArsenalEvidenceToken = null; }
      window.dispatchEvent(new CustomEvent("arsenal-evidence", { detail: { present: false } }));
    } catch (e) { status.textContent = e.message; }
    finally { busy = false; refreshBtn.disabled = false; syncControls(); }
  }

  async function downloadMarkdown() {
    if (!lastReport?.id) return;
    try {
      const r = await fetch("/api/arsenal/report/" + encodeURIComponent(lastReport.id) + "?format=md");
      if (!r.ok) throw Error("Relatório indisponível.");
      const blob = await r.blob(), a = document.createElement("a");
      a.href = URL.createObjectURL(blob); a.download = "fivedays-arsenal-" + lastReport.id + ".md"; document.body.append(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 4000);
    } catch (e) { status.textContent = e.message; }
  }

  function sendEvidence() {
    if (!lastReport?.evidence_token) return;
    window.fdArsenalEvidenceToken = lastReport.evidence_token;
    window.dispatchEvent(new CustomEvent("arsenal-evidence", { detail: { present: true, target: (lastReport.target || {}).name || "alvo" } }));
    evidenceStatus.textContent = "Evidências marcadas para a próxima consulta em Engine Talking → IAs conectadas (uso único, 10 minutos). Abra a aba, selecione os participantes e envie sua pergunta.";
  }

  async function searchAsvs() {
    browserStatus.textContent = "Consultando checklist ASVS...";
    try {
      const params = new URLSearchParams();
      if (levelSel.value) params.set("level", levelSel.value);
      if (chapterSel.value) params.set("chapter", chapterSel.value);
      if (queryInput.value.trim()) params.set("q", queryInput.value.trim());
      const qs = params.toString();
      const d = await req("/catalog" + (qs ? "?" + qs : ""));
      if (!catalogLoaded) {
        catalogLoaded = true;
        for (const ch of d.chapters || []) { const o = n("option", "", ch.chapter_id + " " + ch.chapter_name); o.value = ch.chapter_id; chapterSel.append(o); }
      }
      browserList.replaceChildren();
      const rows = d.requirements || [];
      for (const req of rows.slice(0, 40)) {
        const item = n("div", "fd-arsenal-asvs-item");
        item.append(n("div", "", "[" + req.req_id + " · L" + req.level + "] " + req.chapter_name + " / " + req.section_name), n("div", "", req.description));
        browserList.append(item);
      }
      browserStatus.textContent = rows.length ? ("Mostrando " + Math.min(40, rows.length) + " de " + d.returned + " requisito(s) filtrado(s) de " + d.total_requirements + ". " + d.attribution) : "Nenhum requisito encontrado para o filtro. " + d.attribution;
    } catch (e) { browserStatus.textContent = e.message; }
  }

  function show() {
    pane.hidden = false; document.body.classList.add("fd-arsenal-active");
    document.body.classList.remove("fd-creation-active");
    const creation = document.getElementById("fd-creation"); if (creation) creation.hidden = true;
    menu.classList.add("active"); navButton.classList.add("active");
    updateTarget(); loadStatus(); if (!catalogLoaded || browserStatus.textContent === "Consultando checklist ASVS...") { searchAsvs(); }
  }
  function hide() {
    pane.hidden = true; document.body.classList.remove("fd-arsenal-active");
    menu.classList.remove("active"); navButton.classList.remove("active");
  }

  menu.onclick = () => pane.hidden ? show() : hide();
  navButton.onclick = show;
  back.onclick = hide;
  nav?.addEventListener("click", e => { const b = e.target.closest?.(".fd-tab"); if (b && b !== navButton && !pane.hidden) hide(); });
  document.addEventListener("click", e => { if (e.target.closest?.("#fd-creation-open") && !pane.hidden) hide(); });
  window.addEventListener("desktop-target", () => { if (!pane.hidden) updateTarget(); else lastTargetId = currentTarget()?.id || null; });
  for (const box of Object.values(toolBoxes)) box.addEventListener("change", syncControls);
  ownerBox.addEventListener("change", syncControls); pytestConsent.addEventListener("change", syncControls);
  refreshBtn.onclick = () => { loadStatus(); };
  runBtn.onclick = execute; downloadBtn.onclick = downloadMarkdown; evidenceBtn.onclick = sendEvidence;
  searchBtn.onclick = searchAsvs;
  queryInput.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); searchAsvs(); } });
  updateTarget();
})();

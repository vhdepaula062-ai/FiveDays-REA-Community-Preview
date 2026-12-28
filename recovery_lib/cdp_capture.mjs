#!/usr/bin/env node
// Node 22+ | rdp_capture.mjs | captura app Electron/WebView2/Tauri via CDP: HTML, scripts, assets, storage, screenshot
// Uso: node cdp_capture.mjs --exe app.exe --out pasta --port 9333 --wait 20 [--args "--foo"] [--delay 1500] [--reuse-profile]
import { spawn, spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

function parseArgs(argv) {
  const args = { port: 9333, wait: 20, delay: 1800, args: "", reuseProfile: false };
  for (let i = 0; i < argv.length; i++) {
    const key = argv[i];
    if (key === "--exe") args.exe = argv[++i];
    else if (key === "--out") args.out = argv[++i];
    else if (key === "--port") args.port = Number(argv[++i]);
    else if (key === "--wait") args.wait = Number(argv[++i]);
    else if (key === "--delay") args.delay = Number(argv[++i]);
    else if (key === "--args") args.args = argv[++i] || "";
    else if (key === "--reuse-profile") args.reuseProfile = true;
  }
  return args;
}

const log = (msg) => console.log(`[cdp] ${msg}`);
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function splitArgs(text) {
  const parts = String(text || "").match(/"[^"]*"|'[^']*'|\S+/g) || [];
  return parts.map((p) => p.replace(/^["']|["']$/g, ""));
}

class CDP {
  constructor(url) {
    this.nextId = 1;
    this.pending = new Map();
    this.ws = new WebSocket(url);
    this.ready = new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error("websocket CDP nao conectou em 8s")), 8000);
      this.ws.addEventListener("open", () => { clearTimeout(timer); resolve(); });
      this.ws.addEventListener("error", () => { clearTimeout(timer); reject(new Error("erro no websocket CDP")); });
    });
    this.ws.addEventListener("message", (event) => {
      let msg;
      try { msg = JSON.parse(typeof event.data === "string" ? event.data : String(event.data)); } catch { return; }
      if (!msg.id || !this.pending.has(msg.id)) return;
      const entry = this.pending.get(msg.id);
      this.pending.delete(msg.id);
      if (msg.error) entry.reject(new Error(msg.error.message || JSON.stringify(msg.error)));
      else entry.resolve(msg.result || {});
    });
  }
  send(method, params = {}) {
    const id = this.nextId++;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        if (this.pending.has(id)) { this.pending.delete(id); reject(new Error(`timeout CDP: ${method}`)); }
      }, 25000);
      this.pending.set(id, {
        resolve: (v) => { clearTimeout(timer); resolve(v); },
        reject: (e) => { clearTimeout(timer); reject(e); },
      });
      try { this.ws.send(JSON.stringify({ id, method, params })); }
      catch (err) { clearTimeout(timer); this.pending.delete(id); reject(err); }
    });
  }
  close() { try { this.ws.close(); } catch { /* ignora */ } }
}

async function fetchJson(url, timeoutMs = 1500) {
  try {
    const res = await fetch(url, { signal: AbortSignal.timeout(timeoutMs) });
    if (!res.ok) return null;
    return await res.json();
  } catch { return null; }
}

async function waitForTarget(port, waitSeconds) {
  const deadline = Date.now() + waitSeconds * 1000;
  let lastList = [];
  while (Date.now() < deadline) {
    const list = await fetchJson(`http://127.0.0.1:${port}/json/list`);
    if (Array.isArray(list) && list.length) {
      lastList = list;
      const pages = list.filter((t) => t.webSocketDebuggerUrl && (t.type === "page" || t.type === "webview" || !t.type));
      const useful = pages.filter((t) => !String(t.url || "").startsWith("devtools://"));
      if (useful.length) {
        // prefere a pagina com URL http(s) ou a ultima criada (janela principal)
        const httpPages = useful.filter((t) => /^https?:/i.test(String(t.url || "")));
        return { target: (httpPages.length ? httpPages : useful).at(-1), list };
      }
    }
    await sleep(400);
  }
  return { target: null, list: lastList };
}

function safeName(url, fallback) {
  try {
    const parsed = new URL(url);
    let name = path.posix.basename(parsed.pathname) || fallback;
    name = decodeURIComponent(name).replace(/[^A-Za-z0-9._-]+/g, "_").slice(0, 100);
    return name || fallback;
  } catch { return fallback; }
}

function extFromType(contentType) {
  const type = String(contentType || "").toLowerCase();
  if (type.includes("javascript")) return ".js";
  if (type.includes("css")) return ".css";
  if (type.includes("html")) return ".html";
  if (type.includes("json")) return ".json";
  if (type.includes("svg")) return ".svg";
  if (type.includes("png")) return ".png";
  if (type.includes("jpeg") || type.includes("jpg")) return ".jpg";
  if (type.includes("webp")) return ".webp";
  if (type.includes("gif")) return ".gif";
  if (type.includes("woff2")) return ".woff2";
  if (type.includes("woff")) return ".woff";
  if (type.includes("font")) return ".ttf";
  return "";
}

const SNAPSHOT_EXPR = String.raw`(() => {
  const pick = (sel) => Array.from(document.querySelectorAll(sel)).map((el) => el.src || el.href).filter(Boolean);
  const styles = [];
  for (const sheet of Array.from(document.styleSheets)) {
    let css = null;
    try { css = Array.from(sheet.cssRules).map((rule) => rule.cssText).join("\n"); } catch (err) { css = null; }
    styles.push({ href: sheet.href || null, css: css });
  }
  const dumpStorage = (store) => {
    const out = {};
    try { for (let i = 0; i < store.length; i++) { const key = store.key(i); out[key] = store.getItem(key); } } catch (err) {}
    return out;
  };
  const resources = performance.getEntriesByType("resource").map((entry) => entry.name);
  const html = "<!doctype html>\n" + document.documentElement.outerHTML;
  return JSON.stringify({
    href: location.href,
    title: document.title,
    html: html,
    scripts: pick("script[src]"),
    links: pick("link[href]"),
    media: pick("img[src], source[src], video[src], audio[src], video[poster]"),
    resources: resources,
    styles: styles,
    localStorage: dumpStorage(window.localStorage),
    sessionStorage: dumpStorage(window.sessionStorage),
    bodyText: ((document.body && document.body.innerText) || "").slice(0, 20000)
  });
})()`;

async function main() {
  const args = parseArgs(process.argv.slice(2));
  if (!args.exe || !args.out) {
    console.error("uso: node cdp_capture.mjs --exe <app.exe> --out <pasta> [--port 9333] [--wait 20]");
    process.exit(2);
  }
  const exe = path.resolve(args.exe);
  const outDir = path.resolve(args.out);
  fs.mkdirSync(outDir, { recursive: true });
  const port = args.port;
  const infoPath = path.join(outDir, "capture.json");
  const meta = { ok: false, exe, port, at: new Date().toISOString(), title: null, url: null, html: null,
                 html_bytes: 0, scripts: 0, assets: [], cookies: 0, errors: [] };
  let child = null;
  let cdp = null;
  try {
    if (!fs.existsSync(exe)) throw new Error(`executavel nao existe: ${exe}`);
    const extra = splitArgs(args.args);
    const env = { ...process.env };
    const webviewArgs = `--remote-debugging-port=${port} --remote-allow-origins=*`;
    env.WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS = `${webviewArgs} ${env.WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS || ""}`.trim();
    if (!args.reuseProfile) env.WEBVIEW2_USER_DATA_FOLDER = path.join(outDir, ".webview2-profile");
    const argv = [`--remote-debugging-port=${port}`, "--remote-allow-origins=*", ...extra];
    log(`iniciando ${path.basename(exe)} (porta CDP ${port}${args.reuseProfile ? ", perfil existente" : ", perfil isolado"})`);
    child = spawn(exe, argv, { cwd: path.dirname(exe), env, stdio: "ignore", windowsHide: false });
    child.on("error", (err) => meta.errors.push(`spawn: ${err.message}`));
    child.on("exit", (code) => { if (code !== null && code !== 0) meta.errors.push(`app saiu com codigo ${code}`); });

    const { target, list } = await waitForTarget(port, args.wait);
    meta.targets = (list || []).map((t) => ({ type: t.type, url: t.url, title: t.title }));
    if (!target) throw new Error(`nenhum alvo CDP na porta ${port} em ${args.wait}s`);
    log(`alvo CDP: ${target.type} ${String(target.url).slice(0, 120)}`);
    await sleep(args.delay);
    cdp = new CDP(target.webSocketDebuggerUrl);
    await cdp.ready;
    const evaluate = async (expression) => {
      const res = await cdp.send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
      if (res.exceptionDetails) throw new Error(res.exceptionDetails.text || "excecao no page context");
      return res.result ? res.result.value : undefined;
    };

    // espera o DOM existir (apps SPA as vezes demoram para montar)
    for (let i = 0; i < 10; i++) {
      const ready = await evaluate("document.documentElement ? document.documentElement.outerHTML.length : 0").catch(() => 0);
      if (ready > 40) break;
      await sleep(500);
    }
    const raw = await evaluate(SNAPSHOT_EXPR);
    const snap = JSON.parse(raw);
    fs.writeFileSync(path.join(outDir, "index.html"), snap.html, "utf8");
    fs.writeFileSync(path.join(outDir, "storage.json"), JSON.stringify({
      url: snap.href, localStorage: snap.localStorage, sessionStorage: snap.sessionStorage,
    }, null, 2), "utf8");
    const inlineCss = snap.styles.filter((s) => !s.href && s.css).map((s) => s.css).join("\n\n");
    if (inlineCss) fs.writeFileSync(path.join(outDir, "styles-inline.css"), inlineCss, "utf8");

    // cookies via CDP
    let cookies = [];
    try {
      await cdp.send("Network.enable");
      const result = await cdp.send("Network.getAllCookies");
      cookies = result.cookies || [];
    } catch (err) { meta.errors.push(`cookies: ${err.message}`); }
    fs.writeFileSync(path.join(outDir, "cookies.json"), JSON.stringify(cookies, null, 2), "utf8");
    const cookieHeader = cookies.map((c) => `${c.name}=${c.value}`).join("; ");

    // screenshot
    try {
      await cdp.send("Page.enable");
      const shot = await cdp.send("Page.captureScreenshot", { format: "png" });
      if (shot && shot.data) {
        fs.writeFileSync(path.join(outDir, "screenshot.png"), Buffer.from(shot.data, "base64"));
        meta.screenshot = "screenshot.png";
      }
    } catch (err) { meta.errors.push(`screenshot: ${err.message}`); }

    // assets (scripts, css, imagens, recursos de performance e url() dentro de CSS)
    const urls = new Set();
    for (const u of [...snap.scripts, ...snap.links, ...snap.media, ...snap.resources]) {
      const value = String(u || "");
      if (/^[a-z][a-z0-9+.-]*:\/\//i.test(value) && !/^(data|blob|devtools|about):/i.test(value)) urls.add(value);
    }
    for (const sheet of snap.styles) {
      if (!sheet.css) continue;
      const base = sheet.href || snap.href;
      for (const match of String(sheet.css).matchAll(/url\(\s*["']?([^"')]+)["']?\s*\)/gi)) {
        try {
          const resolved = new URL(match[1], base).href;
          if (/^[a-z][a-z0-9+.-]*:\/\//i.test(resolved) && !/^(data|blob|devtools|about):/i.test(resolved)) urls.add(resolved);
        } catch { /* url invalida */ }
      }
    }
    // frame da pagina: Page.getResourceContent le recursos de protocolos internos (tauri.localhost, app://, file://)
    let frameId = null;
    try {
      await cdp.send("Page.enable");
      const tree = await cdp.send("Page.getFrameTree");
      frameId = tree && tree.frameTree && tree.frameTree.frame ? tree.frameTree.frame.id : null;
    } catch (err) { meta.errors.push(`frame tree: ${err.message}`); }

    const typeFromExt = (value) => {
      let ext = "";
      try { ext = path.extname(new URL(value).pathname).toLowerCase(); } catch { ext = ""; }
      const table = { ".js": "application/javascript", ".mjs": "application/javascript", ".cjs": "application/javascript",
        ".css": "text/css", ".html": "text/html", ".htm": "text/html", ".json": "application/json", ".svg": "image/svg+xml",
        ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif",
        ".ico": "image/x-icon", ".woff2": "font/woff2", ".woff": "font/woff", ".ttf": "font/ttf", ".otf": "font/otf" };
      return table[ext] || "application/octet-stream";
    };

    async function viaCdp(url) {
      if (!frameId) return null;
      try {
        const r = await cdp.send("Page.getResourceContent", { frameId, url });
        if (!r || r.content == null || r.content === "") return null;
        const buffer = r.base64Encoded ? Buffer.from(r.content, "base64") : Buffer.from(r.content, "utf8");
        return buffer.length ? { buffer, contentType: typeFromExt(url), status: 200 } : null;
      } catch { return null; }
    }

    async function viaNode(url) {
      try {
        const res = await fetch(url, {
          headers: { referer: snap.href, "user-agent": "Mozilla/5.0 recovery-arsenal/1.1", ...(cookieHeader ? { cookie: cookieHeader } : {}) },
          signal: AbortSignal.timeout(12000), redirect: "follow",
        });
        if (!res.ok) return null;
        const buffer = Buffer.from(await res.arrayBuffer());
        return buffer.length ? { buffer, contentType: res.headers.get("content-type") || "", status: res.status } : null;
      } catch { return null; }
    }

    async function viaPage(url) {
      try {
        const literal = JSON.stringify(url);
        const expr = `(async () => { try { const r = await fetch(${literal}, { credentials: "include" }); if (!r.ok) return null; const b = new Uint8Array(await r.arrayBuffer()); if (!b.length || b.length > 30 * 1024 * 1024) return null; let s = ""; const chunk = 0x8000; for (let i = 0; i < b.length; i += chunk) s += String.fromCharCode.apply(null, b.subarray(i, i + chunk)); return JSON.stringify({ b64: btoa(s), ct: r.headers.get("content-type") || "", status: r.status }); } catch (e) { return null; } })()`;
        const raw = await evaluate(expr);
        if (!raw) return null;
        const data = JSON.parse(raw);
        const buffer = Buffer.from(data.b64 || "", "base64");
        return buffer.length ? { buffer, contentType: data.ct || "", status: data.status || 200 } : null;
      } catch { return null; }
    }

    const assetDir = path.join(outDir, "assets");
    fs.mkdirSync(assetDir, { recursive: true });
    let totalBytes = 0;
    const usedNames = new Set();
    for (const url of Array.from(urls).slice(0, 200)) {
      if (totalBytes > 80 * 1024 * 1024) break;
      try {
        let got = await viaCdp(url);
        let via = "cdp";
        if (!got) { got = await viaNode(url); via = "http"; }
        if (!got) { got = await viaPage(url); via = "page"; }
        if (!got) { meta.errors.push(`asset ${url.slice(0, 80)}: indisponivel`); continue; }
        const buffer = got.buffer;
        if (!buffer.length || buffer.length > 30 * 1024 * 1024 || totalBytes + buffer.length > 90 * 1024 * 1024) continue;
        const contentType = got.contentType || "";
        let name = safeName(url, "asset");
        if (!path.extname(name)) name += extFromType(contentType) || ".bin";
        let finalName = name;
        let counter = 1;
        while (usedNames.has(finalName)) finalName = `${path.parse(name).name}-${++counter}${path.extname(name)}`;
        usedNames.add(finalName);
        fs.writeFileSync(path.join(assetDir, finalName), buffer);
        totalBytes += buffer.length;
        meta.assets.push({ url, file: `assets/${finalName}`, bytes: buffer.length, status: got.status || 200, contentType, via });
      } catch (err) { meta.errors.push(`asset ${url.slice(0, 80)}: ${err.message}`); }
    }

    meta.ok = Boolean(snap.html);
    meta.title = snap.title;
    meta.url = snap.href;
    meta.html = "index.html";
    meta.html_bytes = Buffer.byteLength(snap.html);
    meta.scripts = snap.scripts.length;
    meta.resource_count = snap.resources.length;
    meta.local_storage = Object.keys(snap.localStorage || {}).length;
    meta.session_storage = Object.keys(snap.sessionStorage || {}).length;
    meta.cookies = cookies.length;
    meta.body_text = (snap.bodyText || "").slice(0, 4000);
    log(`capturado: "${snap.title}" html=${meta.html_bytes}B scripts=${meta.scripts} assets=${meta.assets.length} storage=${meta.local_storage}/${meta.session_storage}`);
  } catch (err) {
    meta.errors.push(String(err && err.message ? err.message : err));
    log(`falhou: ${meta.errors.at(-1)}`);
  } finally {
    if (cdp) cdp.close();
    if (child && child.pid) {
      try {
        if (process.platform === "win32") spawnSync("taskkill", ["/PID", String(child.pid), "/T", "/F"], { stdio: "ignore" });
        else child.kill("SIGKILL");
      } catch { /* ignora */ }
    }
    if (!args.reuseProfile && !process.env.RECOVERY_KEEP_PROFILE) {
      try {
        await sleep(500);
        fs.rmSync(path.join(outDir, ".webview2-profile"), { recursive: true, force: true, maxRetries: 3, retryDelay: 300 });
      } catch { /* perfil ainda bloqueado pelo WebView2; ignora */ }
    }
    fs.writeFileSync(infoPath, JSON.stringify(meta, null, 2), "utf8");
  }
  process.exit(meta.ok ? 0 : 1);
}

main();

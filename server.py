# Python 3.13 | server.py | Site Recovery Studio: orquestra RAE + REA para recuperar a estrutura de sites
import argparse
import ctypes
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import uuid
import webbrowser
from ctypes import wintypes
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
import uvicorn
from PIL import ImageGrab
from starlette.applications import Starlette
from starlette.responses import FileResponse, JSONResponse, PlainTextResponse
from starlette.routing import Route
from starlette.staticfiles import StaticFiles

from recovery_lib import Log as ArsenalLog
from recovery_lib import VERSION as ARSENAL_VERSION
R39_VERSION = "0.2.5-r39-p0day"
R39_NOTES = "R39: Agentes (OpenCode Infinite, texto) + motor Pentest Autônomo (R37) integrado."
from recovery_lib import resolve_target_kind, run_action, tool_inventory

if getattr(sys, "frozen", False):
    BASE = Path(sys.executable).resolve().parent
    RESOURCE = Path(getattr(sys, "_MEIPASS", BASE))
else:
    BASE = Path(__file__).resolve().parent
    RESOURCE = BASE
DATA = BASE / "data"
TARGETS_DIR = DATA / "targets"
INDEX_FILE = DATA / "targets.json"
STATIC = RESOURCE / "static"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36"

for folder in (DATA, TARGETS_DIR):
    folder.mkdir(parents=True, exist_ok=True)

LOCK = threading.Lock()
JOBS: dict[str, dict] = {}


def load_targets() -> list[dict]:
    if INDEX_FILE.exists():
        return json.loads(INDEX_FILE.read_text(encoding="utf-8-sig"))
    return []


def save_targets(items: list[dict]) -> None:
    INDEX_FILE.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def find_target(target_id: str) -> dict | None:
    return next((t for t in load_targets() if t["id"] == target_id), None)


def target_dir(target: dict) -> Path:
    path = TARGETS_DIR / target["id"]
    path.mkdir(parents=True, exist_ok=True)
    return path


def slugify(text: str) -> str:
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text[:40] or "alvo"


def find_rae_exe() -> str | None:
    candidate = Path(os.environ.get("USERPROFILE", "")) / ".local" / "bin" / "reverse-api-engineer.exe"
    if candidate.exists():
        return str(candidate)
    found = shutil.which("reverse-api-engineer")
    return found


def find_rea_script() -> str | None:
    base = Path("H:/npm-cache/_npx")
    if base.exists():
        for candidate in base.glob("*/node_modules/rea-agents/scripts/rea.mjs"):
            return str(candidate)
    return None


def find_node() -> str | None:
    return shutil.which("node")


class Logger:
    def __init__(self, path: Path):
        self.handle = path.open("w", encoding="utf-8", errors="replace")

    def write(self, line: str) -> None:
        with LOCK:
            self.handle.write(line.rstrip("\n") + "\n")
            self.handle.flush()

    def close(self) -> None:
        with LOCK:
            self.handle.close()


def stream_process(cmd: list[str], cwd: Path, log: Logger) -> int:
    log.write("$ " + " ".join(cmd))
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    process = subprocess.Popen(cmd, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               text=True, encoding="utf-8", errors="replace", bufsize=1, env=env)
    assert process.stdout is not None
    for line in process.stdout:
        log.write(line)
    return process.wait()


def run_capture(cmd: list[str], cwd: Path, log: Logger) -> tuple[int, str]:
    log.write("$ " + " ".join(cmd))
    process = subprocess.Popen(cmd, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               text=True, encoding="utf-8", errors="replace", bufsize=1)
    assert process.stdout is not None
    collected = []
    for line in process.stdout:
        log.write(line)
        collected.append(line)
    return process.wait(), "".join(collected)


def run_capture_stdin(cmd: list[str], cwd: Path, log: Logger, stdin_text: str) -> tuple[int, str]:
    log.write("$ " + " ".join(cmd) + "  (prompt via stdin)")
    process = subprocess.Popen(cmd, cwd=str(cwd), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                               errors="replace", bufsize=1)
    assert process.stdout is not None and process.stdin is not None

    def feed() -> None:
        try:
            process.stdin.write(stdin_text)
            process.stdin.close()
        except OSError:
            pass

    feeder = threading.Thread(target=feed, daemon=True)
    feeder.start()
    collected = []
    for line in process.stdout:
        log.write(line)
        collected.append(line)
    feeder.join(timeout=5)
    return process.wait(), "".join(collected)


# ---------- computer control (mouse / keyboard / screen) ----------

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:  # noqa: BLE001 - DPI awareness e best-effort
    pass

USER32 = ctypes.windll.user32 if os.name == "nt" else None
MOUSE_BUTTONS = {"left": (0x0002, 0x0004), "right": (0x0008, 0x0010)}
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
MOUSEEVENTF_WHEEL = 0x0800
VK = {
    "enter": 0x0D, "tab": 0x09, "esc": 0x1B, "escape": 0x1B, "space": 0x20,
    "backspace": 0x08, "delete": 0x2E, "insert": 0x2D,
    "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "ctrl": 0x11, "control": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B, "cmd": 0x5B,
}
VK.update({f"f{i}": 0x6F + i for i in range(1, 13)})


def vk_for(name: str) -> int:
    key = name.strip().lower()
    if key in VK:
        return VK[key]
    if len(key) == 1:
        return ord(key.upper())
    raise ValueError(f"tecla desconhecida: {name}")


def move_mouse(x: int, y: int) -> None:
    USER32.SetCursorPos(int(x), int(y))


def mouse_click(button: str = "left", double: bool = False) -> None:
    down, up = MOUSE_BUTTONS.get(button, MOUSE_BUTTONS["left"])
    for _ in range(2 if double else 1):
        USER32.mouse_event(down, 0, 0, 0, 0)
        USER32.mouse_event(up, 0, 0, 0, 0)


def press_key(name: str) -> None:
    vk = vk_for(name)
    USER32.keybd_event(vk, 0, 0, 0)
    USER32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)


def hotkey(combo: str) -> None:
    vks = [vk_for(part) for part in re.split(r"\s*\+\s*", combo) if part]
    if not vks:
        raise ValueError("combinaÃ§Ã£o vazia")
    for vk in vks:
        USER32.keybd_event(vk, 0, 0, 0)
    for vk in reversed(vks):
        USER32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)


def type_text(text: str) -> None:
    for char in text:
        code = ord(char)
        USER32.keybd_event(0, code, KEYEVENTF_UNICODE, 0)
        USER32.keybd_event(0, code, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0)


def scroll_wheel(amount: int) -> None:
    USER32.mouse_event(MOUSEEVENTF_WHEEL, 0, 0, int(amount), 0)


def active_window() -> str:
    buffer = ctypes.create_unicode_buffer(512)
    USER32.GetWindowTextW(USER32.GetForegroundWindow(), buffer, 512)
    return buffer.value


def cursor_position() -> dict:
    point = wintypes.POINT()
    USER32.GetCursorPos(ctypes.byref(point))
    return {"x": point.x, "y": point.y}


def take_screenshot() -> dict:
    folder = DATA / "screenshots"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "screen.png"
    try:
        image = ImageGrab.grab(all_screens=True)
    except TypeError:
        image = ImageGrab.grab()
    image.save(path)
    origin = {"x": USER32.GetSystemMetrics(76), "y": USER32.GetSystemMetrics(77)}
    return {"width": image.width, "height": image.height, "origin": origin, "cursor": cursor_position(),
            "window": active_window(), "path": str(path), "at": time.time()}


# ---------- pipeline actions ----------

def action_fetch_page(target: dict, log: Logger) -> int:
    folder = target_dir(target)
    log.write(f"GET {target['url']}")
    response = requests.get(target["url"], headers={"User-Agent": UA, "Accept-Language": "pt-BR,pt;q=0.9"},
                            timeout=(10, 60))
    log.write(f"HTTP {response.status_code} - {len(response.content)} bytes")
    (folder / "page.html").write_text(response.text, encoding="utf-8")
    return 0 if response.ok else 1


def script_sources(html: str, base: str) -> list[str]:
    urls = []
    for match in re.finditer(r'<script[^>]+src="([^"]+)"', html):
        urls.append(urljoin(base, match.group(1)))
    return list(dict.fromkeys(urls))


def action_fetch_chunks(target: dict, log: Logger) -> int:
    folder = target_dir(target)
    html_path = folder / "page.html"
    if not html_path.exists():
        log.write("page.html ausente; rodando 'Baixar pagina' automaticamente")
        code = action_fetch_page(target, log)
        if code != 0:
            return code
    html = html_path.read_text(encoding="utf-8", errors="replace")
    sources = script_sources(html, target["url"])
    scripts = [s for s in sources if ".js" in urlparse(s).path]
    log.write(f"{len(scripts)} scripts JS encontrados")
    chunks = folder / "chunks"
    chunks.mkdir(exist_ok=True)
    failures = 0
    for src in scripts:
        name = Path(urlparse(src).path).name
        try:
            response = requests.get(src, headers={"User-Agent": UA}, timeout=(10, 60))
            if response.ok:
                (chunks / name).write_text(response.text, encoding="utf-8")
                log.write(f"ok {name} ({len(response.content)} bytes)")
            else:
                failures += 1
                log.write(f"falhou {name}: HTTP {response.status_code}")
        except requests.RequestException as exc:
            failures += 1
            log.write(f"falhou {name}: {exc}")
    total = len(list(chunks.glob("*.js")))
    log.write(f"chunks locais: {total} ({failures} falhas)")
    return 0 if total else 1


def action_extract(target: dict, log: Logger) -> int:
    folder = target_dir(target)
    chunks = folder / "chunks"
    html = (folder / "page.html").read_text(encoding="utf-8", errors="replace") if (folder / "page.html").exists() else ""
    js = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in chunks.glob("*.js"))

    api = sorted(set(re.findall(r'["\'](/v[1-9]/[A-Za-z0-9_\-/]+)["\']', js)))
    (folder / "api-paths.txt").write_text("\n".join(api), encoding="utf-8")
    log.write(f"api-paths.txt: {len(api)} endpoints")

    hosts = sorted(set(re.findall(r'https?://([a-zA-Z0-9.-]+\.[a-zA-Z]{2,})', js)))
    (folder / "hosts.txt").write_text("\n".join(hosts), encoding="utf-8")
    log.write(f"hosts.txt: {len(hosts)} dominios")

    routes = sorted(set(re.findall(r'href="(/[^"]*)"', html)))
    routes = [r for r in routes if not r.startswith("/_next")]
    (folder / "routes.txt").write_text("\n".join(routes), encoding="utf-8")
    log.write(f"routes.txt: {len(routes)} rotas")

    keys = sorted(set(re.findall(r'\\?"([a-zA-Z][a-zA-Z0-9]{2,40})\\?":\\?"', html)))
    (folder / "i18n-keys.txt").write_text("\n".join(keys), encoding="utf-8")
    log.write(f"i18n-keys.txt: {len(keys)} chaves")
    return 0


def action_rae(target: dict, log: Logger) -> int:
    exe = find_rae_exe()
    if not exe:
        log.write("CLI do RAE nao encontrado")
        return 1
    goal = target.get("goal") or "map every network request the page makes and generate a client for the public API"
    cmd = [exe, "agent", "-p", goal, "-u", target["url"], "--headless", "--json"]
    code = stream_process(cmd, target_dir(target), log)
    log.write(f"RAE terminou com codigo {code}")
    return code


def action_rea(target: dict, log: Logger) -> int:
    node, script = find_node(), find_rea_script()
    if not node or not script:
        log.write("node ou rea.mjs nao encontrados")
        return 1
    chunks = target_dir(target) / "chunks"
    if not chunks.exists() or not any(chunks.iterdir()):
        log.write("sem chunks para analisar: rode 'Baixar chunks' primeiro")
        return 1
    cmd = [node, script, "analyze-javascript-application", str(chunks), "--json"]
    return stream_process(cmd, target_dir(target), log)


def rea_cli() -> list[str] | None:
    node, script = find_node(), find_rea_script()
    return [node, script] if node and script else None


def target_exists(target: dict) -> Path | None:
    path = Path(target.get("path") or target.get("url") or "")
    return path if path.exists() else None


def analysis_path(target: dict, log: Logger) -> Path | None:
    path = Path(target.get("path") or target.get("url") or "")
    if path.is_dir():
        return path
    dirs = sorted(p for p in target_dir(target).glob("extracted-*") if p.is_dir())
    if path.is_file() and dirs:
        log.write(f"alvo e arquivo compactado; usando a extracao mais recente: {dirs[-1].name}")
        return dirs[-1]
    return path if path.exists() else None


def action_inventory(target: dict, log: Logger) -> int:
    cli = rea_cli()
    path = analysis_path(target, log)
    if not cli:
        log.write("node ou rea.mjs nao encontrados")
        return 1
    if not path:
        log.write("caminho do artefato nao existe")
        return 1
    code, output = run_capture([*cli, "analyze", str(path), "--json"], target_dir(target), log)
    (target_dir(target) / "inventory.json").write_text(output, encoding="utf-8")
    log.write(f"inventory.json salvo ({len(output)} caracteres)")
    return code


def action_extract(target: dict, log: Logger) -> int:
    cli = rea_cli()
    path = target_exists(target)
    if not cli:
        log.write("node ou rea.mjs nao encontrados")
        return 1
    if not path:
        log.write("caminho do artefato nao existe")
        return 1
    out_dir = target_dir(target) / f"extracted-{time.strftime('%Y%m%d-%H%M%S')}"
    code = stream_process([*cli, "extract-artifact", str(path), "--output-root", str(out_dir)], target_dir(target), log)
    if out_dir.exists():
        files = [p for p in out_dir.rglob("*") if p.is_file()]
        log.write(f"extraidos {len(files)} arquivos em {out_dir.name}")
    return code


def action_analyze_app(target: dict, log: Logger) -> int:
    cli = rea_cli()
    path = analysis_path(target, log)
    if not cli:
        log.write("node ou rea.mjs nao encontrados")
        return 1
    if not path:
        log.write("caminho do artefato nao existe")
        return 1
    code, output = run_capture([*cli, "analyze-javascript-application", str(path), "--json"], target_dir(target), log)
    (target_dir(target) / "js-application.json").write_text(output, encoding="utf-8")
    log.write(f"js-application.json salvo ({len(output)} caracteres)")
    return code


def action_report_artifact(target: dict, log: Logger) -> int:
    folder = target_dir(target)

    def read(name: str) -> str:
        path = folder / name
        return path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""

    inventory = read("inventory.json")
    js = read("js-application.json")
    extracted = sorted(p for d in folder.glob("extracted-*") if d.is_dir() for p in d.rglob("*") if p.is_file())
    lines = [
        f"# Relatorio de artefato - {target['name']}",
        "",
        f"- Caminho: {target.get('path') or target.get('url')}",
        f"- Data: {time.strftime('%Y-%m-%d %H:%M')}",
        f"- Arquivos extraidos: {len(extracted)}",
        f"- Inventario: {'sim' if inventory else 'nao'} ({len(inventory)} caracteres)",
        f"- Analise JS: {'sim' if js else 'nao'} ({len(js)} caracteres)",
        "",
        "## Inventario (REA analyze)",
        "```json",
        inventory[:6000],
        "```",
        "",
        "## Arquivos extraidos",
        *[f"- {p.relative_to(folder)}" for p in extracted[:400]],
        "",
    ]
    if js:
        lines += ["## Analise da aplicacao JavaScript", "```json", js[:6000], "```", ""]
    report = "\n".join(lines)
    (folder / "report.md").write_text(report, encoding="utf-8")
    log.write(f"report.md escrito ({len(report)} caracteres)")
    return 0


AI_CONTEXT_FILES = [
    ("Triagem universal", "triage/triage.md", 6000),
    ("Resgate web (Wayback, Common Crawl, urlscan, crt.sh, SingleFile, Monolith)", "web-rescue/web-rescue.md", 8000),
    ("Deploy pull (Vercel/Netlify/Cloudflare/Firebase)", "deploy-pull/deploy-pull.md", 5000),
    ("Recuperacao GitHub", "github-recover/github-recovery.md", 6000),
    ("Software Heritage", "swh-recover/swh-recovery.md", 5000),
    ("Captura ao vivo (CDP/WebView2)", "live-rescue/live-rescue.md", 6000),
    ("Mapa de licenca / ativacao", "license-scan/license-map.md", 14000),
    ("Code recon (webcrack, wakaru, source maps, asar)", "code-recon/code-recon.md", 5000),
    ("Disk recon (git, editores, lixeira, navegador, backups)", "disk-recon/disk-recon.md", 9000),
    ("Espelho do site (manifesto)", "mirror/mirror.json", 3000),
    ("Captura de pagina", "capture-page/capture-page.json", 2000),
    ("Relatorio legado", "report.md", 9000),
    ("Inventario REA", "inventory.json", 8000),
    ("Analise JS REA", "js-application.json", 5000),
]


def read_text_limited(path: Path, limit: int) -> str:
    if not path.is_file():
        return ""
    try:
        return path.read_text(encoding="utf-8", errors="replace")[:limit]
    except OSError:
        return ""


def action_ai(target: dict, log: Logger, engine: str = "codex") -> int:
    folder = target_dir(target)
    extracted = sorted(p for d in folder.glob("extracted-*") if d.is_dir() for p in d.rglob("*") if p.is_file())
    arsenal_extracted: list[Path] = []
    arsenal_root = folder / "extract-artifact"
    if arsenal_root.is_dir():
        arsenal_extracted = sorted(p for d in arsenal_root.glob("extracted-*") if d.is_dir()
                                   for p in d.rglob("*") if p.is_file())
    lines_out = [
        f"Alvo: {target['name']} ({target_kind(target)})",
        f"Endereco/caminho: {target_source(target)}",
        f"Objetivo declarado: {target.get('goal') or 'recuperar e reconstruir o projeto'}",
    ]
    for title, rel, limit in AI_CONTEXT_FILES:
        body = read_text_limited(folder / rel, limit)
        if body.strip():
            lines_out += ["", f"## {title} ({rel})", body]
    api_paths = read_text_limited(folder / "api-paths.txt", 4000)
    if api_paths.strip():
        lines_out += ["", "## Endpoints de API (pipeline classica)", api_paths]
    listing = ([str(p.relative_to(folder)).replace("\\", "/") for p in extracted[:300]] +
               [str(p.relative_to(folder)).replace("\\", "/") for p in arsenal_extracted[:300]])
    if listing:
        lines_out += ["", "## Arquivos extraidos", "\n".join(listing)]
    live_assets: list[str] = []
    capture_file = folder / "live-rescue" / "capture.json"
    if capture_file.is_file():
        try:
            cap = json.loads(capture_file.read_text(encoding="utf-8", errors="replace"))
            live_assets = [str(a.get("file")) for a in (cap.get("assets") or [])][:120]
        except (OSError, ValueError):
            pass
    if live_assets:
        lines_out += ["", "## Assets capturados ao vivo", "\n".join(live_assets)]
    prompt = (
        "Voce e um engenheiro senior de recuperacao de software. Leia as evidencias abaixo, produzidas pelo "
        "Recovery Arsenal (RAE + REA + fontes publicas + disco local) sobre um projeto perdido do dono, e "
        "produza em portugues um plano completo de recuperacao/reconstrucao em markdown:\n"
        "1. O que este projeto e e como funciona (arquitetura, telas, modulos, dependencias, hospedagem).\n"
        "2. O que foi recuperado 1:1 (arquivos, HTML, JS, source maps, snapshots, commits), o que e parcial e o que "
        "precisa ser reimplementado/retreinado.\n"
        "3. Se houver licenca, ativacao ou pagamento: modelo detectado (servidor, chave offline, HWID, assinatura), "
        "o que reconstruir no servidor proprio e o que ajustar no cliente.\n"
        "4. Ordem de reconstrucao priorizada, com os arquivos/pastas-chave de cada etapa.\n"
        "5. Riscos, armadilhas e lacunas observadas.\n"
        "Nao modifique nenhum arquivo. Apenas analise e responda.\n\n" + "\n".join(lines_out)
    )
    engines = {
        "codex": ["codex", "exec", "--skip-git-repo-check", "-s", "read-only", "-"],
        "claude": ["claude", "-p"],
        "opencode": ["opencode", "run"],
    }
    if engine == "auto":
        engine = next((name for name, cmd in engines.items() if shutil.which(cmd[0])), "codex")
    cmd = engines.get(engine)
    if not cmd:
        log.write(f"engine desconhecida: {engine}")
        return 1
    resolved = shutil.which(cmd[0])
    if not resolved:
        log.write(f"CLI '{cmd[0]}' nao encontrada no PATH")
        return 1
    cmd = [resolved, *cmd[1:]]
    log.write(f"engine IA: {engine} ({resolved}); contexto com {len(lines_out)} linhas")
    code, output = run_capture_stdin(cmd, folder, log, prompt)
    (folder / "ai-analysis.md").write_text(output, encoding="utf-8")
    log.write(f"ai-analysis.md salvo ({len(output)} caracteres) com engine {engine}")
    return code


def action_report(target: dict, log: Logger) -> int:
    folder = target_dir(target)

    def read(name: str) -> str:
        path = folder / name
        return path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""

    api = read("api-paths.txt").splitlines()
    hosts = read("hosts.txt").splitlines()
    routes = read("routes.txt").splitlines()
    keys = read("i18n-keys.txt").splitlines()
    chunks = list((folder / "chunks").glob("*.js"))
    rae_json = folder / "rae-result.json"
    lines = [
        f"# Relatorio de recuperacao - {target['name']}",
        "",
        f"- URL: {target['url']}",
        f"- Data: {time.strftime('%Y-%m-%d %H:%M')}",
        f"- Chunks analisados: {len(chunks)}",
        f"- Endpoints unicos: {len(api)}",
        f"- Dominios referenciados: {len(hosts)}",
        f"- Rotas internas: {len(routes)}",
        f"- Chaves i18n: {len(keys)}",
        "",
        "## Rotas",
        *[f"- {r}" for r in routes],
        "",
        "## Hosts",
        *[f"- {h}" for h in hosts],
        "",
        "## Endpoints da API",
        *[f"- {a}" for a in api],
        "",
    ]
    if rae_json.exists():
        lines += ["## Resultado do RAE", "```json", rae_json.read_text(encoding="utf-8", errors="replace")[:4000], "```", ""]
    report = "\n".join(lines)
    (folder / "report.md").write_text(report, encoding="utf-8")
    log.write(f"report.md escrito ({len(report)} caracteres)")
    return 0


def target_source(target: dict) -> str:
    if target_kind(target) == "artifact":
        path = (target.get("path") or "").strip()
        url = (target.get("url") or "").strip()
        return path or url
    return (target.get("url") or target.get("path") or "").strip()


# ---------- Recovery Arsenal (camadas novas: web, codigo, licenca, disco, vivo) ----------

ARSENAL_DIRS = {
    "triage": "triage",
    "code_recon": "code-recon",
    "license_scan": "license-scan",
    "live_rescue": "live-rescue",
    "disk_recon": "disk-recon",
    "web_rescue": "web-rescue",
    "capture_page": "capture-page",
    "deploy_pull": "deploy-pull",
    "mirror_site": "mirror",
    "commoncrawl": "commoncrawl",
    "urlscan": "urlscan",
    "subdomains": "subdomains",
    "github_recover": "github-recover",
    "swh_recover": "swh-recover",
    "artifact_fetch": "downloaded",
    "package_export": "export",
}
ARSENAL_KINDS = set(ARSENAL_DIRS)


LOCAL_ANALYSIS_KINDS = {"code_recon", "license_scan"}
BINARY_ARTIFACT_SUFFIXES = {".exe", ".zip", ".7z", ".rar", ".asar", ".apk", ".jar", ".whl", ".nupkg",
                             ".tar", ".gz", ".tgz", ".msi", ".dll", ".bin", ".pyc"}
DOWNLOAD_SUFFIXES = {".exe", ".msi", ".msix", ".dmg", ".pkg", ".zip", ".7z", ".rar", ".tar", ".gz", ".tgz",
                     ".bz2", ".xz", ".iso", ".img", ".apk", ".xapk", ".aab", ".ipa", ".jar", ".war", ".ear",
                     ".asar", ".nupkg", ".whl", ".deb", ".rpm", ".appimage", ".cab", ".vsix", ".crx", ".xpi",
                     ".bin", ".run"}
BINARY_ARTIFACT_SUFFIXES |= DOWNLOAD_SUFFIXES


def _has_files(folder: Path) -> bool:
    if not folder.is_dir():
        return False
    try:
        return any(folder.iterdir())
    except OSError:
        return False


def _latest_extracted(folder: Path) -> Path | None:
    dirs = []
    for candidate in [*folder.glob("extracted-*"), *folder.glob("*/extracted-*")]:
        if candidate.is_dir() and _has_files(candidate):
            dirs.append(candidate)
    if not dirs:
        return None
    dirs.sort(key=lambda p: p.stat().st_mtime)
    return dirs[-1]


def _latest_site_copy(folder: Path) -> Path | None:
    for candidate in (folder / "deploy-pull" / "mirror", folder / "mirror", folder / "web-rescue" / "mirror",
                      folder / "live-rescue", folder / "capture-page", folder / "web-rescue" / "singlefile",
                      folder / "web-rescue"):
        if _has_files(candidate):
            return candidate
    return None


def _downloaded_artifact(folder: Path) -> Path | None:
    dl = folder / "downloaded"
    if not dl.is_dir():
        return None
    candidates = []
    try:
        for item in dl.iterdir():
            if item.is_file() and item.suffix.lower() in DOWNLOAD_SUFFIXES and item.stat().st_size > 0:
                candidates.append(item)
    except OSError:
        return None
    if not candidates:
        return None
    candidates.sort(key=lambda p: -p.stat().st_size)
    return candidates[0]


def _has_js(folder: Path) -> bool:
    if not folder.is_dir():
        return False
    for index, item in enumerate(folder.rglob("*")):
        if index > 5000:
            break
        try:
            if item.is_file() and item.suffix.lower() in (".js", ".mjs", ".cjs", ".asar") and item.stat().st_size > 200:
                return True
        except OSError:
            continue
    return False


def _local_candidates(folder: Path) -> list[Path]:
    candidates = []
    latest = _latest_extracted(folder)
    if latest:
        candidates.append(latest)
    live = folder / "live-rescue"
    if _has_files(live):
        candidates.append(live)
    return candidates


def _pick_artifact_copy(folder: Path, log: Logger) -> Path | None:
    candidates = _local_candidates(folder)
    if not candidates:
        return None
    chosen = next((c for c in candidates if _has_js(c)), candidates[0])
    log.write(f"usando copia local: {chosen.relative_to(folder)} ({'js detectado' if _has_js(chosen) else 'js ausente'})")
    return chosen


def _arsenal_source(target: dict, kind: str, folder: Path, log: Logger) -> str | None:
    """Escolhe a origem local certa para cada camada (artefato baixado, extracao, espelho do site)."""
    src = target_source(target)
    downloaded = _downloaded_artifact(folder)
    artifact_mode = target_kind(target) == "artifact" or downloaded is not None
    if kind in {"triage", "extract_artifact", "live_rescue"}:
        if downloaded is not None:
            log.write(f"usando artefato baixado: {downloaded.name}")
            return str(downloaded)
        if target_kind(target) == "artifact":
            return src
        if kind == "triage":
            log.write("triagem universal exige arquivo/pasta local; use um alvo de artefato ou baixe pelo link")
        elif kind == "extract_artifact":
            log.write("extracao exige artefato local ou baixado (rode 'Baixar artefato' antes)")
        else:
            log.write("captura ao vivo exige executavel local ou baixado")
        return None
    if kind in {"artifact_fetch", "package_export"}:
        return src
    if kind not in LOCAL_ANALYSIS_KINDS:
        return src
    if artifact_mode:
        artifact_src = str(downloaded) if downloaded is not None else src
        path = Path(artifact_src)
        if path.is_dir():
            return artifact_src
        chosen = _pick_artifact_copy(folder, log)
        if chosen:
            return str(chosen)
        if path.is_file() and path.suffix.lower() in BINARY_ARTIFACT_SUFFIXES:
            log.write("nenhuma copia local ainda; extraindo o artefato primeiro...")
            sink = ArsenalLog(lambda line: log.write(line))
            res = run_action("extract_artifact", artifact_src, folder / "extract-artifact", sink, {})
            chosen = _pick_artifact_copy(folder, log)
            if chosen:
                log.write(f"extraido ({res.get('summary', '')})")
                return str(chosen)
            log.write("extracao nao gerou pasta analisavel; analisando o arquivo original")
        return artifact_src
    local = _latest_site_copy(folder)
    if local:
        log.write(f"usando copia local do site: {local.relative_to(folder)}")
        return str(local)
    log.write("sem copia local do site; rode antes Resgate web, Espelhar site ou Captura da pagina")
    return None


def _arsenal_action(kind: str):
    def runner(target: dict, log: Logger, options: dict | None = None) -> int:
        opts = dict(options or {})
        folder = target_dir(target)
        src = _arsenal_source(target, kind, folder, log)
        if not src:
            log.write(f"sem origem para {kind}")
            return 1
        out_dir = folder / ARSENAL_DIRS[kind]
        if kind == "package_export":
            opts.setdefault("target_kind", target_kind(target))
            if target.get("name"):
                opts.setdefault("label", str(target["name"]))
        sink = ArsenalLog(lambda line: log.write(line))
        if opts:
            log.write("opcoes: " + ", ".join(sorted(opts.keys())))
        summary = run_action(kind, src, out_dir, sink, opts)
        log.write(f"saida: {out_dir.relative_to(folder)}")
        return 0 if summary.get("ok") else 1

    runner.__name__ = f"action_{kind}"
    return runner


def action_extract_arsenal(target: dict, log: Logger, options: dict | None = None) -> int:
    folder = target_dir(target)
    src = _arsenal_source(target, "extract_artifact", folder, log)
    if not src:
        log.write("sem origem para extract_artifact")
        return 1
    out_dir = folder / "extract-artifact"
    sink = ArsenalLog(lambda line: log.write(line))
    summary = run_action("extract_artifact", src, out_dir, sink, dict(options or {}))
    log.write(f"saida: {out_dir.relative_to(folder)}")
    return 0 if summary.get("ok") else 1


FULL_RECOVER_SITE_STEPS = ["web_rescue", "deploy_pull", "code_recon", "license_scan"]
FULL_RECOVER_ARTIFACT_STEPS = ["triage", "extract_artifact", "code_recon", "license_scan", "live_rescue"]


def _truthy(value) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    return str(value or "").strip().lower() in ("1", "true", "sim", "yes", "on", "ligado")


def _run_full_step(target: dict, step: str, log: Logger, layer_opts: dict) -> int:
    log.write(f"\n===== ETAPA {step} =====")
    try:
        if step in ARSENAL_DIRS:
            return _arsenal_action(step)(target, log, layer_opts)
        return ACTIONS[step](target, log, layer_opts)
    except Exception as exc:  # noqa: BLE001 - etapa falha e o fluxo continua
        log.write(f"ERRO em {step}: {exc}")
        return 1


def _classify_target_error(exc: Exception, step: str, source) -> str:
    """Classeifica se o erro Ã© do tipo de alvo (link vs arquivo) ou algo mais."""
    msg = str(exc)
    lower = msg.lower()
    # Se o erro menciona que o link nÃ£o entregou artefato, mas o source Ã© zip/exe, Ã© esperado
    if any(kw in lower for kw in ["nao consegui extrair", "nao baixavel", "nao entregou artefato",
                                   "private ou hospedagem nao suportada", "devolveu html"]):
        if any(suf in lower for suf in [".exe", ".zip", ".7z", ".rar", ".apk", ".jar"]):
            return "tipo-arquivo"  # esperado para zip/exe quando se espera link
    # Erros de arquivo/caminho ausente
    if "nao encontrado" in lower or "nao existe" in lower or "nao foi possivel" in lower:
        return "caminho-invalido"
    # Erros de extraÃ§Ã£o/licenÃ§a/obfuscaÃ§Ã£o
    if any(kw in lower for kw in ["senha", "protegido", "crypto", "obfuscaÃ§Ã£o", "deobfuscation failed"]):
        return "obfuscaÃ§Ã£o-ou-senha"
    return "erro-desconhecido"


def action_full_recover(target: dict, log: Logger, options: dict | None = None) -> int:
    opts = dict(options or {})
    engine = str(opts.get("engine") or "").strip()
    if not engine and _truthy(opts.get("ai_plan") or opts.get("ai")):
        engine = "auto"
    layer_opts = {k: v for k, v in opts.items() if k not in ("engine", "ai_plan", "ai")}
    folder = target_dir(target)
    source = target_source(target)
    kind = target_kind(target)
    log.write(f"RECUPERACAO COMPLETA: {target.get('name')} ({kind})")
    log.write(f"origem: {source}")
    if target.get("goal"):
        log.write(f"objetivo: {target.get('goal')}")
    results: list[tuple[str, int]] = []

    skipped = []
    remote = bool(re.match(r"^https?://", source or "", re.I))
    local = bool(source) and not remote
    source_type = "local" if local else "site"
    steps = []
    if local:
        skipped.append(("artifact_fetch", "origem local: download nÃ£o se aplica"))
        local_path = Path(source)
        if local_path.exists():
            source_type = "pasta local" if local_path.is_dir() else ("arquivo local " + local_path.suffix.lower())
            target = dict(target, kind="artifact", path=source)
            steps = list(FULL_RECOVER_ARTIFACT_STEPS)
        else:
            results.append(("origem_local", 1))
            log.write("Caminho local nÃ£o encontrado; preservando resultados existentes.")
    elif remote:
        parsed = urlparse(source)
        direct = Path(parsed.path).suffix.lower() in DOWNLOAD_SUFFIXES
        github = (parsed.hostname or "").lower() == "github.com"
        source_type = "link de arquivo" if direct else ("repositÃ³rio GitHub" if github else "site/link")
        log.write("Origem identificada: " + source_type)
        if not github or direct or "/releases/" in parsed.path:
            fetch_rc = _run_full_step(target, "artifact_fetch", log, layer_opts)
            downloaded = _downloaded_artifact(folder)
            if downloaded is not None and fetch_rc == 0:
                results.append(("artifact_fetch", 0))
                source_type = "arquivo remoto " + downloaded.suffix.lower()
                steps = list(FULL_RECOVER_ARTIFACT_STEPS)
            elif direct:
                results.append(("artifact_fetch", 1))
                log.write("Arquivo remoto indisponÃ­vel; nÃ£o executar etapas de site.")
            else:
                skipped.append(("artifact_fetch", "nenhum arquivo confirmado: anÃ¡lise de site segue"))
                steps = list(FULL_RECOVER_SITE_STEPS)
        else:
            skipped.append(("artifact_fetch", "repositÃ³rio GitHub: fluxo de site/repositÃ³rio"))
            steps = list(FULL_RECOVER_SITE_STEPS)
    else:
        results.append(("origem", 1))
    if "live_rescue" in steps:
        steps.remove("live_rescue")
        skipped.append(("live_rescue", "execuÃ§Ã£o de aplicativo nÃ£o iniciada automaticamente"))
    log.write("Tipo de origem: " + source_type)

    # ---- ETAPAS seguintes ----
    for step in steps:
        results.append((step, _run_full_step(target, step, log, layer_opts)))

    # ---- ETAPA opcional: AI plan ----
    if engine:
        log.write(f"\n===== ETAPA ai_analyze ({engine}) =====")
        try:
            rc = action_ai(target, log, engine)
        except Exception as exc:  # noqa: BLE001
            log.write(f"ERRO em ai_analyze: {exc}")
            rc = 1
        results.append(("ai_analyze", rc))

    # ---- ETAPA final: package_export ----
    log.write("\n===== ETAPA package_export =====")
    try:
        export_rc = _arsenal_action("package_export")(target, log, layer_opts)
    except Exception as exc:  # noqa: BLE001
        log.write(f"ERRO em package_export: {exc}")
        export_rc = 1
    results.append(("package_export", export_rc))

    # ---- RelatÃ³rio final: apenas resultados reais ----
    ok_steps = [step for step, rc in results if rc == 0]
    failed = [step for step, rc in results if rc != 0]
    outcome = "parcial" if failed else "etapas executadas"
    if export_rc:
        outcome = "exportaÃ§Ã£o falhou"
    summary = {"tipo": source_type, "resultado": outcome,
               "etapas_concluidas": ok_steps, "etapas_com_falha": failed,
               "etapas_nao_aplicadas": [{"etapa": s, "motivo": r} for s, r in skipped],
               "exportacao_gerada": export_rc == 0}
    lines = ["# Resumo da recuperaÃ§Ã£o", "", "Tipo: " + source_type,
             "Resultado: " + outcome, "",
             "## Etapas concluÃ­das"] + ["- " + s for s in ok_steps]
    lines += ["", "## Etapas nÃ£o recuperadas / falhas"] + (["- " + s for s in failed] or ["- Nenhuma falha de etapa registrada."])
    lines += ["", "## Etapas nÃ£o aplicadas"] + (["- " + s + ": " + r for s, r in skipped] or ["- Nenhuma."])
    lines += ["", "## LimitaÃ§Ãµes",
              "- A conclusÃ£o de uma etapa nÃ£o comprova recuperaÃ§Ã£o integral do cÃ³digo ou das funcionalidades.",
              "- Arquivos protegidos por senha precisam da senha legÃ­tima. ConteÃºdo nÃ£o acessÃ­vel permanece nÃ£o recuperado.",
              "- Consulte os relatÃ³rios individuais e RECONSTRUCAO.md para evidÃªncias e alternativas; nenhuma equivalÃªncia Ã© presumida."]
    (folder / "RESUMO-RECUPERACAO.md").write_text("\n".join(lines), encoding="utf-8")
    (folder / "resumo-recuperacao.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    log.write(f"RESUMO: {len(ok_steps)}/{len(results)} etapas concluÃ­das; {len(failed)} falhas; {len(skipped)} nÃ£o aplicadas.")
    log.write("Leia RESUMO-RECUPERACAO.md.")
    if export_rc == 0:
        log.write(f"Projeto exportado em {folder / 'export'}; resultado: {outcome}.")
    return 0 if export_rc == 0 and not failed else 1


ACTIONS = {
    "fetch_page": action_fetch_page,
    "fetch_chunks": action_fetch_chunks,
    "extract": action_extract,
    "rae": action_rae,
    "rea": action_rea,
    "report": action_report,
    "inventory": action_inventory,
    "extract_artifact": action_extract,
    "analyze_app": action_analyze_app,
    "report_artifact": action_report_artifact,
}
for _arsenal_kind in ARSENAL_DIRS:
    ACTIONS.setdefault(_arsenal_kind, _arsenal_action(_arsenal_kind))
ACTIONS["extract_artifact"] = action_extract_arsenal
ACTIONS["full_recover"] = action_full_recover

LEGACY_SITE_KINDS = {"fetch_page", "fetch_chunks", "extract", "rae", "rea", "report", "ai_analyze"}
LEGACY_ARTIFACT_KINDS = {"inventory", "extract_artifact", "analyze_app", "report_artifact", "ai_analyze"}
SITE_ARSENAL_KINDS = {"web_rescue", "capture_page", "deploy_pull", "mirror_site", "commoncrawl", "urlscan",
                      "subdomains", "github_recover", "swh_recover", "code_recon", "triage", "license_scan",
                      "disk_recon", "artifact_fetch", "extract_artifact", "live_rescue", "package_export",
                      "full_recover"}
ARTIFACT_ARSENAL_KINDS = {"triage", "code_recon", "license_scan", "live_rescue", "disk_recon",
                          "github_recover", "swh_recover", "artifact_fetch", "package_export", "full_recover"}
SITE_KINDS = LEGACY_SITE_KINDS | SITE_ARSENAL_KINDS
ARTIFACT_KINDS = LEGACY_ARTIFACT_KINDS | ARTIFACT_ARSENAL_KINDS


def target_kind(target: dict) -> str:
    return target.get("kind", "site")


def sanitize_options(options: dict) -> dict:
    clean = {}
    for key, value in (options or {}).items():
        if not (isinstance(value, (str, int, float, bool)) or value is None):
            continue
        if any(word in str(key).lower() for word in ("token", "secret", "password", "api_key", "apikey")):
            clean[key] = "***" if value else ""
        else:
            clean[key] = value
    return clean


def start_job(target: dict, kind: str, options: dict | None = None) -> dict:
    options = options or {}
    job_id = uuid.uuid4().hex[:10]
    folder = target_dir(target)
    logs = folder / "jobs"
    logs.mkdir(exist_ok=True)
    log_path = logs / f"{job_id}-{kind}.log"
    job = {"id": job_id, "target_id": target["id"], "kind": kind, "status": "running",
           "started": time.time(), "finished": None, "options": sanitize_options(options),
           "log": str(log_path.relative_to(folder))}
    JOBS[job_id] = job

    def worker() -> None:
        log = Logger(log_path)
        try:
            if kind == "ai_analyze":
                code = action_ai(target, log, str(options.get("engine", "codex")))
            elif kind in ARSENAL_KINDS or kind in {"full_recover", "extract_artifact"}:
                code = ACTIONS[kind](target, log, options)
            else:
                code = ACTIONS[kind](target, log)
            job["returncode"] = code
            job["status"] = "ok" if code == 0 else "error"
        except Exception as exc:  # noqa: BLE001 - a falha vira estado do job
            log.write(f"ERRO: {exc}")
            job["status"] = "error"
            job["returncode"] = 1
        finally:
            log.close()
            job["finished"] = time.time()

    threading.Thread(target=worker, daemon=True).start()
    return job


# ---------- HTTP API ----------

async def api_health(request):
    tools = tool_inventory()
    engines = {name: shutil.which(name) for name in ("codex", "claude", "opencode")}
    return JSONResponse({"ok": True, "rae": find_rae_exe(), "rea": find_rea_script(),
                         "node": find_node(), "platform": os.name, "arsenal": ARSENAL_VERSION,
                         "tools": tools, "ai_engines": engines})


async def api_targets(request):
    if request.method == "POST":
        body = await request.json()
        name, url = (body.get("name") or "").strip(), (body.get("url") or body.get("path") or "").strip()
        kind = (body.get("kind") or "auto").strip()
        if kind not in ("site", "artifact", "auto"):
            return JSONResponse({"error": "kind deve ser site, artifact ou auto"}, status_code=400)
        if not name or not url:
            return JSONResponse({"error": "name e url/caminho sao obrigatorios"}, status_code=400)
        if kind == "auto":
            kind = resolve_target_kind(url)
        target_id = slugify(name) + "-" + uuid.uuid4().hex[:6]
        if kind == "site":
            if not re.match(r"^https?://", url, re.I):
                url = "https://" + url
            target = {"id": target_id, "name": name, "kind": "site", "url": url, "path": "",
                      "goal": body.get("goal") or "", "created": time.time()}
        else:
            if re.match(r"^https?://", url, re.I):
                target = {"id": target_id, "name": name, "kind": "artifact", "url": url, "path": "",
                          "goal": body.get("goal") or "", "created": time.time()}
            else:
                target = {"id": target_id, "name": name, "kind": "artifact", "url": "",
                          "path": url.strip('"').strip("'"), "goal": body.get("goal") or "", "created": time.time()}
        targets = load_targets()
        targets.append(target)
        save_targets(targets)
        target_dir(target)
        return JSONResponse(target, status_code=201)
    return JSONResponse(load_targets())


async def api_clear_targets(request):
    body = await request.json()
    if not isinstance(body, dict) or body.get("confirm") is not True or not isinstance(body.get("ids"), list):
        return JSONResponse({"error": "confirmaÃ§Ã£o explÃ­cita necessÃ¡ria"}, status_code=400)
    with LOCK:
        items = load_targets()
        if any(j.get("status") == "running" for j in JOBS.values()):
            return JSONResponse({"error": "Aguarde a recuperaÃ§Ã£o em andamento"}, status_code=409)
        if set(body["ids"]) != {t["id"] for t in items}:
            return JSONResponse({"error": "Lista mudou; recarregue o painel"}, status_code=409)
        if items:
            backup = DATA / ("targets-archived-" + uuid.uuid4().hex + ".json")
            shutil.copy2(INDEX_FILE, backup)
            tmp = DATA / ("targets-update-" + uuid.uuid4().hex + ".json")
            tmp.write_text("[]", encoding="utf-8")
            os.replace(tmp, INDEX_FILE)
    return JSONResponse({"ok": True, "removed": len(items), "files_preserved": True})


async def api_target(request):
    target = find_target(request.path_params["target_id"])
    if not target:
        return JSONResponse({"error": "alvo nao encontrado"}, status_code=404)
    folder = target_dir(target)
    all_files = sorted(str(p.relative_to(folder)).replace("\\", "/") for p in folder.rglob("*") if p.is_file())
    jobs = sorted((j for j in JOBS.values() if j["target_id"] == target["id"]), key=lambda j: -j["started"])
    return JSONResponse({"target": target, "files": all_files[:4000], "file_count": len(all_files), "jobs": jobs})


async def api_start_job(request):
    target = find_target(request.path_params["target_id"])
    if not target:
        return JSONResponse({"error": "alvo nao encontrado"}, status_code=404)
    body = await request.json()
    kind = body.get("kind")
    allowed = ARTIFACT_KINDS if target_kind(target) == "artifact" else SITE_KINDS
    if kind not in allowed:
        return JSONResponse({"error": f"kind invalido para este alvo: {kind}"}, status_code=400)
    options = dict(body.get("options") or {}) if isinstance(body.get("options"), dict) else {}
    if body.get("engine"):
        options["engine"] = body["engine"]
    job = start_job(target, kind, options)
    return JSONResponse(job, status_code=202)


async def api_job(request):
    job = JOBS.get(request.path_params["job_id"])
    if not job:
        return JSONResponse({"error": "job nao encontrado"}, status_code=404)
    return JSONResponse(job)


async def api_job_log(request):
    job = JOBS.get(request.path_params["job_id"])
    if not job:
        return JSONResponse({"error": "job nao encontrado"}, status_code=404)
    path = Path(job["log"])
    if not path.is_absolute():
        target = find_target(job["target_id"])
        path = target_dir(target) / path
    try:
        offset = int(request.query_params.get("offset", "0"))
    except ValueError:
        offset = 0
    data = ""
    if path.exists():
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            handle.seek(offset)
            data = handle.read()
            offset = handle.tell()
    return JSONResponse({"data": data, "offset": offset, "status": job["status"], "done": job["finished"] is not None,
                         "returncode": job.get("returncode")})


async def api_file(request):
    target = find_target(request.path_params["target_id"])
    if not target:
        return JSONResponse({"error": "alvo nao encontrado"}, status_code=404)
    folder = target_dir(target).resolve()
    relative = request.query_params.get("path", "")
    path = (folder / relative).resolve()
    if not str(path).startswith(str(folder)) or not path.is_file():
        return JSONResponse({"error": "arquivo invalido"}, status_code=400)
    limit = int(request.query_params.get("limit", "200000"))
    text = path.read_text(encoding="utf-8", errors="replace")[:limit]
    return PlainTextResponse(text)


async def api_computer(request):
    if os.name != "nt":
        return JSONResponse({"error": "controle do PC disponivel apenas no Windows"}, status_code=400)
    body = await request.json()
    action = body.get("action")
    try:
        if action == "move":
            move_mouse(body.get("x", 0), body.get("y", 0))
        elif action in ("click", "double", "right"):
            if body.get("x") is not None and body.get("y") is not None:
                move_mouse(body["x"], body["y"])
            mouse_click("right" if action == "right" else "left", double=(action == "double"))
        elif action == "type":
            type_text(str(body.get("text", "")))
        elif action == "key":
            press_key(str(body.get("key", "enter")))
        elif action == "hotkey":
            hotkey(str(body.get("keys", "")))
        elif action == "scroll":
            scroll_wheel(body.get("amount", -120))
        else:
            return JSONResponse({"error": f"acao invalida: {action}"}, status_code=400)
    except (ValueError, OSError) as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    return JSONResponse({"ok": True, "action": action, "cursor": cursor_position(), "window": active_window()})


async def api_screen(request):
    if os.name != "nt":
        return JSONResponse({"error": "captura de tela disponivel apenas no Windows"}, status_code=400)
    return JSONResponse(take_screenshot())


async def api_screen_png(request):
    path = DATA / "screenshots" / "screen.png"
    if not path.exists():
        take_screenshot()
    return FileResponse(path)


async def index(request):
    r35 = STATIC / "r35" / "index.html"
    if r35.is_file():
        return FileResponse(r35)
    return FileResponse(STATIC / "index.html")

def index_legacy(request):
    return FileResponse(STATIC / "index.html")


def create_app() -> Starlette:
    routes = [
        Route("/", index),
        Route("/legacy", index_legacy),
        Route("/api/health", api_health),
        Route("/api/targets", api_targets, methods=["GET", "POST"]),
        Route("/api/targets/clear", api_clear_targets, methods=["POST"]),
        Route("/api/targets/{target_id}", api_target),
        Route("/api/targets/{target_id}/jobs", api_start_job, methods=["POST"]),
        Route("/api/jobs/{job_id}", api_job),
        Route("/api/jobs/{job_id}/log", api_job_log),
        Route("/api/targets/{target_id}/file", api_file),
        Route("/api/computer", api_computer, methods=["POST"]),
        Route("/api/computer/screen", api_screen),
        Route("/api/computer/screen.png", api_screen_png),
    ]
    app = Starlette(routes=routes)
    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app


def find_free_port(host: str, start: int, attempts: int = 20) -> int:
    for port in range(start, start + attempts):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            try:
                probe.bind((host, port))
                return port
            except OSError:
                continue
    raise SystemExit(f"nenhuma porta livre entre {start} e {start + attempts - 1}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Site Recovery Studio")
    parser.add_argument("--port", type=int, default=8770)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--no-open", action="store_true", help="nao abrir o navegador automaticamente")
    args = parser.parse_args()
    port = find_free_port(args.host, args.port)
    url = f"http://{args.host}:{port}"
    print(f"Site Recovery Studio em {url}")
    print("Feche esta janela para encerrar o painel.")
    if not args.no_open:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    uvicorn.run(create_app(), host=args.host, port=port, log_level="warning")


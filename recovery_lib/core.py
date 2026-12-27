# Python 3.13 | recovery_lib/core.py | utilitarios compartilhados do Recovery Arsenal
from __future__ import annotations

import hashlib
import html as html_lib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

import requests

VERSION = "1.2.0"
TOOLS_ROOT = Path(os.environ.get("RECOVERY_TOOLS", r"H:\recovery-tools"))
NODE24 = Path(r"C:\Users\knzao\AppData\Local\Programs\CodexBuildTools\node\node-v24.22.0-win-x64\node.exe")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36")
API_UA = "recovery-arsenal/1.1 (+site-recovery-studio)"
BROWSER_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]

SESSION = requests.Session()
SESSION.headers.update({"User-Agent": UA, "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8"})
API_SESSION = requests.Session()
API_SESSION.headers.update({"User-Agent": API_UA, "Accept": "application/json"})


# ------------------------------------------------------------------ log / texto
class Log:
    """Envelope de log: aceita funcao do painel ou coletor interno, sempre com \n."""

    def __init__(self, sink=None):
        self.lines: list[str] = []
        self._sink = sink

    def __call__(self, message: str) -> None:
        text = str(message).rstrip("\n")
        self.lines.append(text)
        if self._sink is not None:
            try:
                self._sink(text + "\n")
            except Exception:  # noqa: BLE001 - log nunca derruba a recuperacao
                pass

    def block(self, title: str, body: str, limit: int = 3000) -> None:
        self(title)
        if body:
            for line in body[:limit].splitlines()[-40:]:
                self("  " + line)


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S")


def human_bytes(n: float) -> str:
    n = float(n or 0)
    if n < 1024:
        return f"{int(n)} B"
    for unit in ("KB", "MB", "GB", "TB"):
        n /= 1024
        if n < 1024 or unit == "TB":
            return f"{n:.1f} {unit}"
    return f"{n:.1f} TB"


def slugify(text: str, limit: int = 80) -> str:
    value = re.sub(r"[^A-Za-z0-9._-]+", "-", str(text)).strip("-._").lower()
    return (value or "item")[:limit]


def safe_relpath(value: str) -> Path:
    """Converte um caminho/URL em caminho relativo seguro (sem .. ou absolutos)."""
    parts = []
    for raw in re.split(r"[\\/]+", value):
        part = re.sub(r'[<>:"|?*\x00-\x1f]', "_", raw).strip().rstrip(".")
        if not part or part in (".", ".."):
            continue
        parts.append(part[:120])
    return Path(*parts) if parts else Path("index")


def sha256_file(path: Path, chunk: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(chunk), b""):
            digest.update(block)
    return digest.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", errors="replace")


def read_text(path: Path, limit: int = 2_000_000) -> str:
    try:
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            return handle.read(limit)
    except OSError:
        return ""


def stamp() -> str:
    return time.strftime("%Y%m%d-%H%M%S")


# ------------------------------------------------------------------ ferramentas
def _existing(paths) -> str | None:
    for candidate in paths:
        if not candidate:
            continue
        path = Path(candidate)
        if path.exists():
            return str(path)
    return None


def node_path(prefer_24: bool = True) -> str | None:
    candidates = []
    if prefer_24:
        candidates.append(str(NODE24))
        home = Path(os.environ.get("USERPROFILE", "C:/Users/Default"))
        candidates += [str(p) for p in sorted(
            (home / "AppData/Local/Programs/CodexBuildTools/node").glob("*/node.exe"),
            reverse=True)]
    candidates.append(shutil.which("node"))
    # Node 26+ para recursos que exigem versao nova (rea, single-file)
    candidates.append(r"C:\Program Files\nodejs\node.exe")
    return _existing(candidates)


def node_any_path() -> str | None:
    return _existing([r"C:\Program Files\nodejs\node.exe", str(NODE24), shutil.which("node")])


def browser_path() -> str | None:
    return _existing(BROWSER_CANDIDATES)


def node_bin(name: str) -> Path | None:
    base = TOOLS_ROOT / "node_modules"
    mapping = {
        "webcrack": [base / "webcrack/dist/cli.js"],
        "wakaru": [base / "@wakaru/cli/bin/wakaru"],
        "asar": [base / "@electron/asar/bin/asar.js", base / "@electron/asar/bin/asar.mjs",
                 base / "@electron/asar/bin/asar"],
        "singlefile": [base / "single-file-cli/single-file-node.js"],
    }
    for path in mapping.get(name, []):
        if path.exists():
            return path
    return None


def find_rea_script() -> str | None:
    env = os.environ.get("REA_SCRIPT")
    if env and Path(env).exists():
        return env
    candidates = [shutil.which("rea")]
    npx = Path("H:/npm-cache/_npx")
    if npx.exists():
        candidates += [str(p) for p in sorted(npx.glob("*/node_modules/rea-agents/scripts/rea.mjs"))]
    candidates.append(str(Path.home() / "AppData/Roaming/npm/node_modules/rea-agents/scripts/rea.mjs"))
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return candidate
    return None


def find_rae_exe() -> str | None:
    candidates = [shutil.which("reverse-api-engineer"),
                  str(Path.home() / ".local/bin/reverse-api-engineer.exe")]
    return _existing(candidates)


def find_jadx() -> str | None:
    for pattern in (r"H:\rea-tools\jadx*.jar", r"H:\recovery-tools\jadx*.jar"):
        hits = sorted(Path(pattern.split("*")[0]).parent.glob(Path(pattern).name))
        if hits:
            return str(hits[-1])
    return None


def find_7z() -> str | None:
    return _existing([r"C:\Program Files\7-Zip\7z.exe", r"C:\Program Files (x86)\7-Zip\7z.exe",
                      shutil.which("7z")])


def find_java() -> str | None:
    return _existing([shutil.which("java"), r"C:\Program Files\Java\jdk-25\bin\java.exe"])


def find_monolith() -> str | None:
    return _existing([TOOLS_ROOT / "bin/monolith.exe", shutil.which("monolith")])


def find_python_tools() -> tuple[str | None, str | None]:
    """Retorna (executavel python, pasta pylibs) para waybackpack/hindsight."""
    pylibs = TOOLS_ROOT / "pylibs"
    if not pylibs.exists():
        return None, None
    pythons = [
        r"H:\BYET-Modificador-de-Voz-Tempo-Real-Pro (1)\reverse-api-engineer\.venv\Scripts\python.exe",
        Path(sys.executable) if not getattr(sys, "frozen", False) else None,
        shutil.which("python"),
    ]
    exe = _existing([p for p in pythons if p])
    return exe, str(pylibs)


def docker_available() -> bool:
    docker = shutil.which("docker")
    if not docker:
        return False
    try:
        result = subprocess.run([docker, "info"], capture_output=True, text=True, timeout=12)
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False

# Dedicated WSL health is inventory metadata only. Keep docker_available()
# above unchanged: callers such as Browsertrix must not interpret this probe
# as authorization or as availability of the host Docker CLI.
FIVEDAYS_WSL_EXE = Path(r"C:\Windows\System32\wsl.exe")
FIVEDAYS_DOCKER_DISTRO = "FiveDays-Docker"
FIVEDAYS_DOCKER_ROOT = Path(r"H:\FiveDays-Docker\distribution")
_DOCKER_VERSION = re.compile(r"^v?\d+\.\d+\.\d+(?:[-+][A-Za-z0-9._-]+)?$")


def _wsl_probe_text(value) -> str:
    if isinstance(value, str):
        return value.replace("\x00", "").strip()
    data = bytes(value or b"")
    # WSL list output is usually UTF-16LE; in-distro commands usually UTF-8.
    encoding = "utf-16le" if b"\x00" in data[:256] else "utf-8-sig"
    return data.decode(encoding, errors="replace").strip("\ufeff\r\n \t")


def docker_dedicated_probe() -> dict:
    """Read-only local WSL health. Never starts containers, mounts, or analysis."""
    out = {"backend": "wsl-dedicated", "distribution": FIVEDAYS_DOCKER_DISTRO,
           "available": False, "status": "not-probed", "engine_version": None,
           "compose_available": False, "compose_version": None,
           "compose_status": "not-probed", "checked_at": now_iso(),
           "scope": "health-only", "execution_enabled": False}
    if os.name != "nt" or not FIVEDAYS_WSL_EXE.is_file():
        out["status"] = "wsl-unavailable"
        return out
    if not FIVEDAYS_DOCKER_ROOT.is_dir():
        out["status"] = "dedicated-location-missing"
        return out
    wsl = str(FIVEDAYS_WSL_EXE)
    try:
        listing = subprocess.run([wsl, "--list", "--running", "--quiet"],
                                 capture_output=True, timeout=6, shell=False)
        if listing.returncode != 0:
            out["status"] = "running-list-unavailable"
            return out
        running = {line.strip().lstrip("*").strip()
                   for line in _wsl_probe_text(listing.stdout).splitlines()}
        # Do not implicitly start a stopped distribution just to populate UI.
        if FIVEDAYS_DOCKER_DISTRO not in running:
            out["status"] = "not-running"
            return out
        prefix = [wsl, "-d", FIVEDAYS_DOCKER_DISTRO, "--cd", "/", "-u", "root", "--exec", "docker"]
        engine = subprocess.run(prefix + ["info", "--format", "{{.ServerVersion}}"],
                                capture_output=True, timeout=12, shell=False)
        if engine.returncode != 0:
            out["status"] = "engine-unavailable"
            return out
        version = _wsl_probe_text(engine.stdout)
        if not _DOCKER_VERSION.fullmatch(version):
            out["status"] = "engine-version-unverified"
            return out
        out.update(available=True, status="healthy", engine_version=version)
        try:
            compose = subprocess.run(prefix + ["compose", "version", "--short"],
                                     capture_output=True, timeout=8, shell=False)
            cv = _wsl_probe_text(compose.stdout)
            if compose.returncode == 0 and _DOCKER_VERSION.fullmatch(cv):
                out.update(compose_available=True, compose_version=cv, compose_status="available")
            else:
                out["compose_status"] = "unavailable"
        except (OSError, subprocess.SubprocessError):
            out["compose_status"] = "probe-failed"
    except (OSError, subprocess.SubprocessError):
        out["status"] = "probe-failed"
    return out


def tool_inventory() -> dict:
    """Mapa de ferramentas encontradas na maquina (usado pelo painel e pelos relatorios)."""
    node24 = node_path(True)
    nodeany = node_any_path()
    py_exe, pylibs = find_python_tools()
    cdp = _existing([TOOLS_ROOT / "cdp_capture.mjs", Path(__file__).resolve().parent / "cdp_capture.mjs"])
    items = {
        "node": nodeany, "node24": node24,
        "webcrack": str(node_bin("webcrack") or "") or None,
        "wakaru": str(node_bin("wakaru") or "") or None,
        "asar": str(node_bin("asar") or "") or None,
        "singlefile": str(node_bin("singlefile") or "") or None,
        "monolith": find_monolith(), "7z": find_7z(), "jadx": find_jadx(), "java": find_java(),
        "rea": find_rea_script(), "rae": find_rae_exe(), "git": shutil.which("git"),
        "chrome": browser_path(), "cdp_capture": cdp,
        "python_tools": py_exe if pylibs else None,
        "pylibs": pylibs,
        "waybackpack": (str(Path(pylibs) / "waybackpack") if pylibs and (Path(pylibs) / "waybackpack").exists() else None),
        "hindsight": (str(Path(pylibs) / "bin" / "hindsight.exe") if pylibs and (Path(pylibs) / "bin" / "hindsight.exe").exists()
                      else (str(Path(pylibs) / "hindsight") if pylibs and (Path(pylibs) / "hindsight").exists() else None)),
        "docker": shutil.which("docker") if docker_available() else None,
        "docker_dedicated": docker_dedicated_probe(),
    }
    return items


# ------------------------------------------------------------------ HTTP / subprocess
def http_get(url: str, timeout=(10, 45), session: requests.Session | None = None, **kwargs):
    http = session or SESSION
    kwargs.setdefault("allow_redirects", True)
    return http.get(url, timeout=timeout, **kwargs)


def http_json(url: str, timeout=(10, 45), headers: dict | None = None, session=None):
    http = session or API_SESSION
    response = http.get(url, timeout=timeout, headers=headers or {})
    data = None
    try:
        data = response.json()
    except ValueError:
        data = None
    return response, data


def run_cmd(cmd: list[str], log, cwd: Path | None = None, timeout: int = 300,
            env: dict | None = None, stdin_text: str | None = None) -> tuple[int, str]:
    """Executa um comando externo sem shell, capturando stdout+stderr."""
    log("$ " + " ".join(str(c) for c in cmd))
    merged = os.environ.copy()
    merged["PYTHONIOENCODING"] = "utf-8"
    if env:
        merged.update(env)
    try:
        result = subprocess.run(
            [str(c) for c in cmd], cwd=str(cwd) if cwd else None, env=merged,
            input=stdin_text, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=timeout, shell=False)
        output = (result.stdout or "") + (result.stderr or "")
        return result.returncode, output
    except subprocess.TimeoutExpired as exc:
        out = ""
        if exc.stdout:
            out += exc.stdout if isinstance(exc.stdout, str) else exc.stdout.decode("utf-8", "replace")
        if exc.stderr:
            out += exc.stderr if isinstance(exc.stderr, str) else exc.stderr.decode("utf-8", "replace")
        log(f"tempo limite de {timeout}s excedido")
        return 124, out
    except OSError as exc:
        log(f"falha ao executar: {exc}")
        return 127, str(exc)


def node_run(script: Path | None, args: list[str], log, timeout: int = 300,
             prefer_24: bool = True, env: dict | None = None) -> tuple[int, str]:
    node = node_path(prefer_24) or node_any_path()
    if not node or not script or not Path(script).exists():
        return 127, f"node/script ausente: {script}"
    return run_cmd([node, str(script), *args], log, timeout=timeout, env=env)


# ------------------------------------------------------------------ links e strings
def normalize_url(value: str) -> str:
    value = (value or "").strip()
    if not re.match(r"^[a-z][a-z0-9+.-]*://", value, re.I):
        value = "https://" + value
    return value


def parse_github(url: str) -> tuple[str, str] | None:
    match = re.search(r"github\.com[/:]([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?(?:[/?#]|$)", url or "")
    if not match:
        return None
    return match.group(1), match.group(2)


def url_host(url: str) -> str:
    netloc = urllib.parse.urlparse(normalize_url(url)).netloc.lower()
    return netloc[4:] if netloc.startswith("www.") else netloc


def printable_strings(data: bytes, min_len: int = 6, include_utf16: bool = True) -> list[str]:
    """Extrai strings ASCII e UTF-16LE de um blob binario."""
    results: list[str] = []
    for match in re.finditer(rb"[\x20-\x7e]{%d,}" % min_len, data):
        results.append(match.group().decode("ascii", "replace"))
    if include_utf16:
        for match in re.finditer(rb"(?:[\x20-\x7e]\x00){%d,}" % min_len, data):
            results.append(match.group().decode("utf-16le", "replace"))
    return results


def extract_links_from_html(page: str, base_url: str) -> tuple[list[str], list[str]]:
    """Retorna (paginas, assets) resolvidos contra base_url."""
    pages: list[str] = []
    assets: list[str] = []
    attr_re = re.compile(r'(?:href|src|poster|data-src|action)\s*=\s*["\']([^"\'#]+)["\']', re.I)
    srcset_re = re.compile(r'srcset\s*=\s*["\']([^"\']+)["\']', re.I)
    css_url_re = re.compile(r'url\(\s*["\']?([^"\')]+)["\']?\s*\)', re.I)

    def add(target: str, kind: str | None = None) -> None:
        target = html_lib.unescape(target.strip())
        if not target or target.startswith(("data:", "javascript:", "mailto:", "tel:", "#", "blob:")):
            return
        absolute = urllib.parse.urljoin(base_url, target)
        if not absolute.startswith(("http://", "https://")):
            return
        absolute, _ = urllib.parse.urldefrag(absolute)
        path = urllib.parse.urlparse(absolute).path.lower()
        is_page = kind == "page" or path.endswith((".html", ".htm", "/")) or "." not in Path(path).name
        if kind is None:
            is_page = path.endswith(("/", ".html", ".htm")) or "." not in Path(path).name
        (pages if is_page else assets).append(absolute)

    for match in attr_re.finditer(page):
        add(match.group(1))
    # links dentro de <script type="module"> ou JSON inline (src/js) tambem contam como asset
    for match in re.finditer(r'["\']((?:https?:)?//[^"\'\s<>]+|/[^"\'\s<>]+\.(?:js|mjs|css|png|jpe?g|svg|webp|woff2?|json|wasm|map))["\']', page):
        add(match.group(1), "asset")
    for match in srcset_re.finditer(page):
        for part in match.group(1).split(","):
            url = part.strip().split(" ")[0]
            if url:
                add(url, "asset")
    for match in css_url_re.finditer(page):
        add(match.group(1), "asset")
    return list(dict.fromkeys(pages)), list(dict.fromkeys(assets))


def mirror_filename(url: str) -> Path:
    parsed = urllib.parse.urlparse(url)
    host = parsed.netloc.replace(":", "_") or "host"
    path = parsed.path or "/"
    if path.endswith("/"):
        path += "index.html"
    rel = safe_relpath(urllib.parse.unquote(path).lstrip("/"))
    if not rel.suffix:
        rel = rel / "index.html"
    if parsed.query:
        suffix = hashlib.sha1(parsed.query.encode("utf-8")).hexdigest()[:8]
        rel = rel.with_name(f"{rel.stem}__q{suffix}{rel.suffix}")
    return Path("mirror") / safe_relpath(host) / rel

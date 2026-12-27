"""Exportacao do projeto recuperado: monta a pasta export/ com tudo o que foi recuperado.

Gera site/ (copia navegavel do site ou app), src/ (codigo desofuscado), extracted/
(conteudo extraido de instaladores/pacotes), original/ (binario baixado/fornecido),
reports/ (evidencias e mapas) + RECONSTRUCAO.md + export.json e, opcionalmente,
export-projeto.zip ao lado da pasta export/.
"""
from __future__ import annotations

import json
import re
import shutil
import urllib.parse
from pathlib import Path

from .core import VERSION, Log, human_bytes, now_iso, write_json, write_text

EXPORT_SKIP_NAMES = {".webview2-profile", ".git", "__pycache__"}
LAYER_DIRS = {
    "triage": "triage",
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
    "extract_artifact": "extract-artifact",
    "code_recon": "code-recon",
    "license_scan": "license-scan",
    "live_rescue": "live-rescue",
    "disk_recon": "disk-recon",
}
LAYER_TITLES = {
    "triage": "Triagem universal",
    "web_rescue": "Resgate web (Wayback, Common Crawl, urlscan, crt.sh, SingleFile, Monolith, espelho)",
    "capture_page": "Captura da pagina viva",
    "deploy_pull": "Deploy pull (Vercel, Netlify, Cloudflare, Firebase...)",
    "mirror_site": "Espelho do site",
    "commoncrawl": "Common Crawl",
    "urlscan": "urlscan.io",
    "subdomains": "Subdominios (crt.sh e fontes passivas)",
    "github_recover": "Recuperacao GitHub (API, forks, tarball)",
    "swh_recover": "Software Heritage",
    "artifact_fetch": "Download do artefato (link / portable)",
    "extract_artifact": "Extracao do artefato",
    "code_recon": "Code recon (webcrack, wakaru, source maps, asar)",
    "license_scan": "Mapa de licenca / ativacao",
    "live_rescue": "Captura ao vivo (CDP / WebView2)",
    "disk_recon": "Disk recon (git, editores, lixeira, backups, navegador)",
}
REPORT_SOURCES = [
    ("triage/triage.md", "triage/triage.md"),
    ("triage/triage.json", "triage/triage.json"),
    ("web-rescue/web-rescue.md", "web-rescue/web-rescue.md"),
    ("web-rescue/web-rescue.json", "web-rescue/web-rescue.json"),
    ("deploy-pull/deploy-pull.md", "deploy-pull/deploy-pull.md"),
    ("deploy-pull/deploy-pull.json", "deploy-pull/deploy-pull.json"),
    ("github-recover/github-recovery.md", "github-recover/github-recovery.md"),
    ("github-recover/github-recovery.json", "github-recover/github-recovery.json"),
    ("swh-recover/swh-recovery.md", "swh-recover/swh-recovery.md"),
    ("swh-recover/swh-recovery.json", "swh-recover/swh-recovery.json"),
    ("live-rescue/live-rescue.md", "live-rescue/live-rescue.md"),
    ("live-rescue/capture.json", "live-rescue/capture.json"),
    ("live-rescue/cookies.json", "live-rescue/cookies.json"),
    ("live-rescue/storage.json", "live-rescue/storage.json"),
    ("license-scan/license-map.md", "license-scan/license-map.md"),
    ("license-scan/license-map.json", "license-scan/license-map.json"),
    ("code-recon/code-recon.md", "code-recon/code-recon.md"),
    ("code-recon/code-recon.json", "code-recon/code-recon.json"),
    ("disk-recon/disk-recon.md", "disk-recon/disk-recon.md"),
    ("disk-recon/disk-recon.json", "disk-recon/disk-recon.json"),
    ("downloaded/artifact-fetch.md", "downloaded/artifact-fetch.md"),
    ("downloaded/artifact-fetch.json", "downloaded/artifact-fetch.json"),
    ("extract-artifact/extract-rea.json", "extract-artifact/extract-rea.json"),
    ("subdomains/subdomains.json", "subdomains/subdomains.json"),
    ("subdomains/subdomains.txt", "subdomains/subdomains.txt"),
    ("web-rescue/crt/subdomains.txt", "web-rescue/crt-subdomains.txt"),
    ("web-rescue/mirror/mirror.json", "web-rescue/mirror.json"),
    ("deploy-pull/mirror/mirror.json", "deploy-pull/mirror.json"),
    ("mirror/mirror.json", "mirror/mirror.json"),
    ("capture-page/capture-page.json", "capture-page/capture-page.json"),
    ("commoncrawl/commoncrawl.json", "commoncrawl/commoncrawl.json"),
    ("urlscan/urlscan.json", "urlscan/urlscan.json"),
    ("report.md", "report.md"),
    ("ai-analysis.md", "ai-analysis.md"),
    ("inventory.json", "inventory.json"),
    ("js-application.json", "js-application.json"),
    ("api-paths.txt", "api-paths.txt"),
    ("hosts.txt", "hosts.txt"),
    ("routes.txt", "routes.txt"),
    ("i18n-keys.txt", "i18n-keys.txt"),
]
MIRROR_RELS = ("deploy-pull/mirror", "mirror", "web-rescue/mirror", "deploy-pull/mirror-run",
               "web-rescue/mirror-run")
SNAPSHOT_RELS = (
    ("web-rescue/singlefile/index.html", "singlefile.html"),
    ("web-rescue/monolith/index.html", "monolith.html"),
    ("capture-page/index.html", "capture-page.html"),
)


def _opt_bool(options: dict, key: str, default: bool = True) -> bool:
    value = options.get(key, default)
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    return str(value).strip().lower() not in ("0", "false", "nao", "no", "off", "desligado")


def _opt_int(options: dict, key: str, default: int) -> int:
    try:
        return max(0, int(float(str(options.get(key, default)).replace(",", "."))))
    except (TypeError, ValueError):
        return default


def _tree_stats(folder: Path) -> tuple[int, int]:
    if not folder.is_dir():
        return 0, 0
    files = 0
    total = 0
    for item in folder.rglob("*"):
        try:
            if item.is_file():
                files += 1
                total += item.stat().st_size
        except OSError:
            continue
    return files, total


def _copy_file(src: Path, dst: Path) -> tuple[int, int]:
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        return 1, src.stat().st_size
    except OSError:
        return 0, 0


def _copy_tree(src: Path, dst: Path, max_bytes: int, log: Log, label: str,
               skip_names: set[str] | None = None) -> tuple[int, int, int]:
    skip = EXPORT_SKIP_NAMES | (skip_names or set())
    dst.mkdir(parents=True, exist_ok=True)
    files = 0
    total = 0
    skipped = 0
    try:
        candidates = sorted(p for p in src.rglob("*") if p.is_file())
    except OSError as exc:
        log(f"  {label}: nao consegui listar {src}: {exc}")
        return 0, 0, 0
    for path in candidates:
        try:
            rel = path.relative_to(src)
        except ValueError:
            continue
        if any(part in skip for part in rel.parts):
            continue
        try:
            size = path.stat().st_size
        except OSError:
            skipped += 1
            continue
        if total + size > max_bytes:
            skipped += 1
            continue
        target = dst / rel
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
        except OSError:
            skipped += 1
            continue
        files += 1
        total += size
    if skipped:
        log(f"  {label}: {skipped} arquivo(s) ignorado(s) (limite de {human_bytes(max_bytes)} ou erro de leitura)")
    return files, total, skipped


def _latest_extracted(target_dir: Path) -> Path | None:
    found: list[Path] = []
    for pattern in ("extract-artifact/extracted-*", "extracted-*"):
        for candidate in target_dir.glob(pattern):
            if candidate.is_dir():
                files, _ = _tree_stats(candidate)
                if files:
                    found.append(candidate)
    if not found:
        return None
    found.sort(key=lambda p: p.stat().st_mtime)
    return found[-1]


def _downloaded_files(target_dir: Path, suffixes: set[str] | None = None) -> list[Path]:
    folder = target_dir / "downloaded"
    if not folder.is_dir():
        return []
    items = []
    for item in sorted(folder.iterdir()):
        if not item.is_file():
            continue
        if item.name in ("artifact-fetch.json", "artifact-fetch.md", "arsenal-result.json"):
            continue
        if suffixes and item.suffix.lower() not in suffixes:
            continue
        items.append(item)
    return items


def _find_index_root(folder: Path, max_depth: int = 4) -> Path | None:
    if not folder.is_dir():
        return None
    best: Path | None = None
    best_depth = 99
    try:
        indexes = sorted(folder.rglob("index.html"))
    except OSError:
        return None
    for index in indexes:
        try:
            rel = index.relative_to(folder)
        except ValueError:
            continue
        depth = len(rel.parts) - 1
        if depth <= max_depth and depth < best_depth:
            best, best_depth = index.parent, depth
    return best


def _has_script(folder: Path) -> bool:
    try:
        return any(folder.rglob("*.js")) or any(folder.rglob("*.mjs"))
    except OSError:
        return False


def _looks_like_host_dir(path: Path) -> bool:
    name = path.name.lower()
    return "." in name or name.endswith("_port") or name in ("localhost",)


def _site_tree_root(folder: Path) -> Path | None:
    """Acha a raiz navegavel do site num espelho (host/, mirror/host/, ou pasta com index.html)."""
    if not folder.is_dir():
        return None
    current = folder
    for _ in range(4):
        if (current / "index.html").is_file():
            return current
        try:
            entries = sorted(p for p in current.iterdir() if p.is_dir())
        except OSError:
            return None
        if not entries:
            return None
        if len(entries) == 1 and entries[0].name.lower() in ("mirror", "www", "site", "html") \
                and not _looks_like_host_dir(entries[0]):
            current = entries[0]
            continue
        host_dirs = [p for p in entries if _looks_like_host_dir(p)]
        if host_dirs:
            def score(path: Path) -> tuple[int, int, int]:
                files = [f for f in path.rglob("*") if f.is_file()]
                htmls = [f for f in files if f.suffix.lower() in (".html", ".htm")]
                return (len(htmls) > 0, len(htmls), len(files))

            host_dirs.sort(key=score, reverse=True)
            return host_dirs[0]
        break
    return _find_index_root(current, max_depth=6)


def _pick_site(target_dir: Path, kind: str) -> dict | None:
    live = target_dir / "live-rescue"
    live_ok = (live / "index.html").is_file() and (live / "capture.json").is_file()

    mirrors: list[dict] = []
    for rel in MIRROR_RELS:
        root = _site_tree_root(target_dir / rel)
        if root:
            mirrors.append({"mode": "tree", "path": root, "label": rel})

    snapshots: list[dict] = []
    for rel, label in SNAPSHOT_RELS:
        path = target_dir / rel
        try:
            if path.is_file() and path.stat().st_size > 500:
                snapshots.append({"mode": "html", "path": path, "label": rel})
        except OSError:
            continue

    extracted_root: Path | None = None
    extracted = _latest_extracted(target_dir)
    if extracted:
        root = _find_index_root(extracted, max_depth=4)
        if root and _has_script(root):
            extracted_root = root

    live_choice = {"mode": "live", "path": live, "label": "live-rescue"}
    extracted_choice = {"mode": "tree", "path": extracted_root, "label": "extraido"} if extracted_root else None
    if kind == "artifact":
        order = [live_choice if live_ok else None, extracted_choice, mirrors[0] if mirrors else None,
                 snapshots[0] if snapshots else None]
    else:
        order = [mirrors[0] if mirrors else None, snapshots[0] if snapshots else None,
                 live_choice if live_ok else None, extracted_choice]
    return next((choice for choice in order if choice), None)


def _rewrite_live_html(html: str) -> tuple[str, int]:
    changes = 0
    new_html, count = re.subn(r"<base\b[^>]*>", "", html, flags=re.I)
    changes += count
    html = new_html

    def origin_repl(_match: re.Match) -> str:
        nonlocal changes
        changes += 1
        return "assets/"

    html = re.sub(r"(?:https?:)?//(?:tauri\.localhost|app\.localhost|localhost(?::\d+)?)(?::\d+)?/assets/",
                  origin_repl, html, flags=re.I)
    html, count = re.subn(r"([\"'])/assets/", r"\1assets/", html)
    changes += count
    html, count = re.subn(r"(url\(\s*[\"']?)/assets/", r"\1assets/", html, flags=re.I)
    changes += count
    return html, changes


def _rewrite_css_assets(assets_dir: Path, log: Log) -> int:
    changes = 0
    if not assets_dir.is_dir():
        return 0
    for css in assets_dir.rglob("*.css"):
        try:
            text = css.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        new_text, count = re.subn(r"(url\(\s*[\"']?)/assets/", r"\1./", text, flags=re.I)
        if count:
            try:
                css.write_text(new_text, encoding="utf-8")
                changes += count
            except OSError:
                pass
    if changes:
        log(f"  CSS: {changes} url(/assets/) ajustadas para caminho local")
    return changes


def _build_site(choice: dict, staging: Path, log: Log, max_bytes: int) -> dict:
    site_dir = staging / "site"
    site_dir.mkdir(parents=True, exist_ok=True)
    stats = {"files": 0, "bytes": 0, "label": "", "kind": choice["mode"]}
    mode = choice["mode"]
    if mode == "live":
        live = choice["path"]
        try:
            html = (live / "index.html").read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            log(f"  site: falha lendo index.html da captura ao vivo: {exc}")
            return stats
        rewritten, changes = _rewrite_live_html(html)
        (site_dir / "index.html").write_text(rewritten, encoding="utf-8")
        stats["files"] = 1
        stats["bytes"] = len(rewritten.encode("utf-8"))
        if (live / "assets").is_dir():
            files, total, _ = _copy_tree(live / "assets", site_dir / "assets", max(0, max_bytes - stats["bytes"]),
                                         log, "site/assets")
            stats["files"] += files
            stats["bytes"] += total
            _rewrite_css_assets(site_dir / "assets", log)
        for extra in ("screenshot.png", "cookies.json", "storage.json"):
            source = live / extra
            if source.is_file() and stats["bytes"] + source.stat().st_size <= max_bytes:
                files, total = _copy_file(source, site_dir / extra)
                stats["files"] += files
                stats["bytes"] += total
        stats["label"] = f"captura ao vivo ({choice['label']})"
        log(f"site montado da captura ao vivo: {stats['files']} arquivos ({human_bytes(stats['bytes'])}), "
            f"{changes} referencias ajustadas")
        return stats
    if mode == "tree":
        source = choice["path"]
        files, total, _ = _copy_tree(source, site_dir, max_bytes, log, "site")
        stats["files"], stats["bytes"] = files, total
        stats["label"] = f"espelho/copia local ({choice['label']})"
        log(f"site montado de {choice['label']}: {files} arquivos ({human_bytes(total)})")
        return stats
    source = choice["path"]
    try:
        if source.stat().st_size <= max_bytes:
            files, total = _copy_file(source, site_dir / "index.html")
            stats["files"], stats["bytes"] = files, total
            stats["label"] = f"pagina autocontida ({choice['label']})"
            log(f"site montado de {choice['label']}: 1 arquivo ({human_bytes(total)})")
    except OSError as exc:
        log(f"  site: falha copiando {source}: {exc}")
    return stats


def _build_src(target_dir: Path, staging: Path, log: Log, max_bytes: int) -> dict:
    code_dir = target_dir / "code-recon"
    stats = {"files": 0, "bytes": 0}
    if not code_dir.is_dir():
        return stats
    src_dir = staging / "src"
    metadata = {"arsenal-result.json", "code-recon.json", "code-recon.md"}
    for child in sorted(code_dir.iterdir()):
        try:
            if child.is_file() and (child.name in metadata or child.suffix.lower() in (".json", ".md")):
                continue
        except OSError:
            continue
        remaining = max_bytes - stats["bytes"]
        if remaining <= 0:
            break
        if child.is_dir():
            files, total, _ = _copy_tree(child, src_dir / child.name, remaining, log, f"src/{child.name}")
        elif child.is_file():
            try:
                size = child.stat().st_size
            except OSError:
                continue
            if size > remaining:
                continue
            files, total = _copy_file(child, src_dir / child.name)
        else:
            continue
        stats["files"] += files
        stats["bytes"] += total
    if stats["files"]:
        log(f"codigo reconstruido copiado para src/: {stats['files']} arquivos ({human_bytes(stats['bytes'])})")
    return stats


def _build_extracted(target_dir: Path, source: str, kind: str, staging: Path, log: Log,
                     max_bytes: int) -> dict:
    stats = {"files": 0, "bytes": 0, "label": ""}
    latest = _latest_extracted(target_dir)
    if latest:
        files, total, _ = _copy_tree(latest, staging / "extracted", max_bytes, log, "extracted")
        stats.update({"files": files, "bytes": total, "label": latest.name})
        log(f"extraido copiado para extracted/: {files} arquivos ({human_bytes(total)}) de {latest.name}")
        return stats
    path = Path(source or "")
    if kind == "artifact" and path.is_dir() and path.exists():
        files, total, _ = _copy_tree(path, staging / "extracted", max_bytes, log, "extracted")
        stats.update({"files": files, "bytes": total, "label": f"pasta {path.name}"})
        if files:
            log(f"pasta de origem copiada para extracted/: {files} arquivos ({human_bytes(total)})")
    return stats


def _build_original(target_dir: Path, source: str, kind: str, staging: Path, log: Log,
                    max_bytes: int) -> dict:
    stats = {"files": 0, "bytes": 0, "names": []}
    candidates: list[Path] = list(_downloaded_files(target_dir))
    if kind == "artifact":
        path = Path(source or "")
        if path.is_file() and path.exists():
            candidates.append(path)
    seen: set[str] = set()
    for item in candidates:
        try:
            key = str(item.resolve()).lower()
            size = item.stat().st_size
        except OSError:
            continue
        if key in seen:
            continue
        seen.add(key)
        if stats["bytes"] + size > max_bytes:
            log(f"  original: {item.name} ignorado (limite de {human_bytes(max_bytes)} para originais)")
            continue
        files, total = _copy_file(item, staging / "original" / item.name)
        if files:
            stats["files"] += files
            stats["bytes"] += total
            stats["names"].append(item.name)
    if stats["files"]:
        log(f"binarios originais preservados em original/: {', '.join(stats['names'])}")
    return stats


def _build_reports(target_dir: Path, staging: Path, log: Log) -> dict:
    stats = {"files": 0, "bytes": 0}
    reports_dir = staging / "reports"
    copied: set[str] = set()
    for src_rel, dst_rel in REPORT_SOURCES:
        if dst_rel in copied:
            continue
        source = target_dir / src_rel
        if source.is_file():
            files, total = _copy_file(source, reports_dir / dst_rel)
            if files:
                copied.add(dst_rel)
                stats["files"] += files
                stats["bytes"] += total
    if stats["files"]:
        log(f"relatorios e evidencias copiados para reports/: {stats['files']} arquivos")
    return stats


def _layer_status(target_dir: Path, target_source: str) -> list[dict]:
    statuses: list[dict] = []
    for kind, folder_name in LAYER_DIRS.items():
        layer_dir = target_dir / folder_name
        result_file = layer_dir / "arsenal-result.json"
        entry = {"kind": kind, "title": LAYER_TITLES.get(kind, kind), "status": "nao executada", "ok": False,
                 "summary": "", "files": 0, "bytes": 0}
        if result_file.is_file():
            try:
                payload = json.loads(result_file.read_text(encoding="utf-8", errors="replace"))
            except (OSError, ValueError):
                payload = {}
            entry["ok"] = bool(payload.get("ok"))
            entry["summary"] = str(payload.get("summary") or "")
            entry["status"] = "ok" if entry["ok"] else "falhou"
        if layer_dir.is_dir():
            files, total = _tree_stats(layer_dir)
            entry["files"], entry["bytes"] = files, total
            if entry["status"] == "nao executada" and any(
                    p.name not in ("arsenal-result.json",) for p in layer_dir.iterdir()):
                entry["status"] = "presente"
        if kind == "artifact_fetch":
            downloaded = _downloaded_files(target_dir)
            if downloaded:
                entry["ok"] = entry["ok"] or failed_artifact_fetch_ok(target_dir)
        statuses.append(entry)
    ai_file = target_dir / "ai-analysis.md"
    if ai_file.is_file():
        files, total = _tree_stats(target_dir)
        ai_size = ai_file.stat().st_size
        statuses.append({"kind": "ai_analyze", "title": "Interpretacao com IA", "status": "ok", "ok": True,
                         "summary": f"ai-analysis.md ({human_bytes(ai_size)})", "files": 1, "bytes": ai_size})
    else:
        statuses.append({"kind": "ai_analyze", "title": "Interpretacao com IA", "status": "nao executada",
                         "ok": False, "summary": "", "files": 0, "bytes": 0})
    _ = target_source
    return statuses


def failed_artifact_fetch_ok(target_dir: Path) -> bool:
    """Se ha arquivos em downloaded/ o download valeu, mesmo que o resumo tenha sido sobrescrito."""
    downloaded = _downloaded_files(target_dir)
    return bool(downloaded)


def _read_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        return {}


def _folder_rows(folders: dict[str, dict]) -> list[str]:
    descriptions = {
        "site": "Copia navegavel do site/app (HTML, CSS, JS, imagens capturadas ou espelhadas)",
        "site-extra": "Paginas autocontidas extras (SingleFile / Monolith / captura)",
        "src": "Codigo reconstruido/desofuscado (webcrack, wakaru, source maps, asar)",
        "extracted": "Conteudo extraido do instalador/pacote/app",
        "original": "Binario original baixado ou fornecido",
        "reports": "Relatorios, evidencias, mapas de licenca e plano de IA",
    }
    lines = ["| Pasta | Arquivos | Tamanho | O que e |", "|---|---:|---:|---|"]
    for name in ("site", "site-extra", "src", "extracted", "original", "reports"):
        info = folders.get(name) or {"files": 0, "bytes": 0}
        if info.get("files"):
            lines.append(f"| `{name}/` | {info['files']} | {human_bytes(info['bytes'])} | {descriptions[name]} |")
    if len(lines) == 2:
        lines.append("| (vazio) | 0 | 0 B | Nenhum arquivo foi recuperado ainda |")
    return lines


def _build_readme(staging: Path, target_dir: Path, source: str, kind: str, options: dict,
                  folders: dict[str, dict], site_info: dict, original_names: list[str],
                  statuses: list[dict], zip_planned: bool, zip_name: str) -> str:
    label = options.get("label") or (urllib.parse.urlparse(source).netloc if re.match(r"^https?://", source or "") else Path(source or "").name)
    label = str(label or target_dir.name)
    source_display = source or "(pasta do alvo)"
    lines: list[str] = [
        f"# Projeto recuperado - {label}",
        "",
        f"- Origem: `{source_display}`",
        f"- Tipo de alvo: {'site/link' if kind == 'site' else 'artefato local'}",
        f"- Exportado em: {now_iso()}",
        f"- Ferramenta: Site Recovery Studio - Recovery Arsenal {VERSION}",
        f"- Pasta exportada: `export/`" + (f" (ZIP: `{zip_name}` ao lado)" if zip_planned else ""),
        "",
        "## Como usar",
        "",
    ]
    if folders.get("site", {}).get("files"):
        lines += [
            "1. Abra `site/index.html` para ver a copia recuperada da interface/site.",
            "2. Se o app usa modulos ES ou caminhos absolutos, sirva por HTTP local:",
            "",
            "   ```bash",
            "   cd export/site",
            "   python -m http.server 8080",
            "   # abra http://localhost:8080 no navegador",
            "   ```",
            "",
        ]
        if site_info.get("mode") == "live":
            lines += [
                "   A captura veio de um app Tauri/Electron (WebView2): o HTML e os assets foram",
                "   ajustados para caminhos locais, mas chamadas ao backend (`ipc.localhost`,",
                "   `__TAURI_INVOKE`, APIs nativas) nao existem no navegador. O codigo em `src/` e o",
                "   plano em `reports/ai-analysis.md` / `reports/license-scan/license-map.md` indicam",
                "   o que reconstruir no servidor/app proprio.",
                "",
            ]
    else:
        lines += [
            "1. Nenhuma copia navegavel do site/app foi encontrada nesta exportacao.",
            "2. Rode antes as camadas de captura (Resgate web, Espelhar site, Deploy pull, Captura ao vivo)",
            "   ou o botao unico 'Recuperar tudo e exportar' e exporte de novo.",
            "",
        ]
    if folders.get("extracted", {}).get("files"):
        lines += [
            "### Aplicativo / pacote",
            "",
            f"- `extracted/` contem a arvore extraida do pacote/instalador ({folders['extracted']['files']} arquivos).",
            "- Para Electron/WebView2, procure bundles JS em `extracted/` e o codigo desofuscado em `src/`.",
            "- No Windows, executaveis extraidos podem ser abertos diretamente; dependencias nativas",
            "  (WebView2, .NET, runtime) precisam estar instaladas na maquina.",
            "",
        ]
    if original_names:
        lines += ["### Original preservado", "",
                  "- `original/`: " + ", ".join(f"`{name}`" for name in original_names), ""]
    lines += ["## Conteudo exportado", ""] + _folder_rows(folders) + [""]

    lines += ["## O que foi recuperado 1:1 e o que falta", ""]
    if folders.get("site", {}).get("files"):
        lines.append(f"- Interface/site: {folders['site']['files']} arquivos ({human_bytes(folders['site']['bytes'])}) em `site/` - pronto para abrir.")
    if folders.get("src", {}).get("files"):
        lines.append(f"- Codigo desofuscado: {folders['src']['files']} arquivos ({human_bytes(folders['src']['bytes'])}) em `src/` - legivel/editavel.")
    if folders.get("extracted", {}).get("files"):
        lines.append(f"- Conteudo do pacote: {folders['extracted']['files']} arquivos ({human_bytes(folders['extracted']['bytes'])}) em `extracted/`.")
    if not any(folders.get(name, {}).get("files") for name in ("site", "src", "extracted")):
        lines.append("- Nada foi recuperado ainda: rode a recuperacao completa antes de exportar.")
    gaps: list[str] = []
    if not folders.get("site", {}).get("files"):
        gaps.append("copia navegavel do site/app (rode Resgate web / Espelhar site / Deploy pull / Captura ao vivo)")
    if not folders.get("src", {}).get("files"):
        gaps.append("codigo desofuscado (rode Code recon; requer webcrack/wakaru e um bundle JS)")
    if not (target_dir / "license-scan" / "license-map.md").is_file():
        gaps.append("mapa de licenca/ativacao (rode Varredura de licenca)")
    if not (target_dir / "ai-analysis.md").is_file():
        gaps.append("plano de reconstrucao com IA (rode Interpretar com IA ou marque 'Plano com IA' ao recuperar tudo)")
    if gaps:
        lines += ["", "Lacunas identificadas:", *[f"- {gap}" for gap in gaps]]

    license_json = _read_json(target_dir / "license-scan" / "license-map.json")
    if license_json:
        gate = license_json.get("gate_model") or "nao identificado"
        stats = license_json.get("summary") or {}
        lines += ["", "## Licenca e ativacao", "",
                  f"- Modelo detectado: **{gate}**",
                  f"- Evidencias: endpoints={stats.get('endpoints', 0)}, comandos={stats.get('commands', 0)}, "
                  f"storage={stats.get('storage', 0)}, cripto={stats.get('crypto', 0)}, "
                  f"hits fortes={stats.get('strong_hits', 0)}, pagamento={stats.get('payment_hits', 0)}",
                  "- Detalhes e plano de reconstrucao do servidor proprio: `reports/license-scan/license-map.md`", ""]

    lines += ["## Status das camadas", "", "| Camada | Status | Resumo |", "|---|---|---|"]
    for entry in statuses:
        status = entry["status"]
        summary = (entry.get("summary") or "").replace("|", "/").replace("\n", " ")[:160]
        lines.append(f"| {entry['title']} | {status} | {summary or '-'} |")
    lines.append("")

    ai_text = ""
    ai_file = target_dir / "ai-analysis.md"
    if ai_file.is_file():
        try:
            ai_text = ai_file.read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            ai_text = ""
    if ai_text:
        lines += ["## Plano de reconstrucao gerado por IA", "", ai_text[:12000]]
        if len(ai_text) > 12000:
            lines += ["", "_Texto completo em `reports/ai-analysis.md`._"]
        lines.append("")

    lines += [
        "## Proximos passos sugeridos",
        "",
        "1. Abra `site/` e teste a interface; anote o que depende de backend/API.",
        "2. Use `src/` (webcrack/wakaru) como base do codigo-fonte reconstruido.",
        "3. Leia `reports/license-scan/license-map.md` para decidir entre reimplementar o servidor de",
        "   licenca ou gerar uma build propria sem travas (quando o app e seu).",
        "4. Rode 'Interpretar com IA' com todas as evidencias para um plano detalhado de reescrita.",
        "5. O que nao e recuperavel 1:1 (backend, banco, chaves privadas, servidor original) precisa",
        "   ser reimplementado; esta pasta reune tudo o que foi possivel extrair e documentar.",
        "",
        "## Arquivos de controle",
        "",
        "- `export.json` - manifesto legivel por maquina (pastas, camadas, tamanhos).",
        "- `reports/` - todos os relatorios e evidencias usados nesta montagem.",
        "",
    ]
    return "\n".join(lines)


def op_package_export(source: str, out_dir: Path, log: Log, options: dict | None = None) -> dict:
    options = options or {}
    out_dir = Path(out_dir)
    target_dir = out_dir.parent
    source = (source or "").strip()
    kind = str(options.get("target_kind") or ("site" if re.match(r"^https?://", source, re.I) else "artifact"))

    max_site = _opt_int(options, "max_site_mb", 220) * 1024 * 1024
    max_src = _opt_int(options, "max_src_mb", 150) * 1024 * 1024
    max_extracted = _opt_int(options, "max_extracted_mb", 220) * 1024 * 1024
    max_original = _opt_int(options, "max_original_mb", 80) * 1024 * 1024
    max_zip = _opt_int(options, "max_zip_mb", 350) * 1024 * 1024
    want_zip = _opt_bool(options, "zip", True)

    staging = target_dir / f".{out_dir.name}-building"
    if staging.exists():
        shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True, exist_ok=True)
    log(f"EXPORTAR PROJETO: montando pasta de exportacao para {source or target_dir.name}")

    folders: dict[str, dict] = {}
    choice = _pick_site(target_dir, kind)
    site_info: dict = {"mode": "", "label": ""}
    folders["site"] = {"files": 0, "bytes": 0}
    if choice:
        site_info = {"mode": choice["mode"], "label": choice["label"]}
        folders["site"] = _build_site(choice, staging, log, max_site)
        if not folders["site"]["files"]:
            site_info = {"mode": "", "label": ""}
    else:
        log("site: nenhuma copia local do site/app encontrada (site/ ficara ausente)")

    # paginas autocontidas extras (uteis como snapshot offline quando o site principal veio de espelho)
    extra_files = 0
    extra_bytes = 0
    extra_budget = 90 * 1024 * 1024
    site_label = choice.get("label") if choice else ""
    for rel, name in SNAPSHOT_RELS:
        if rel == site_label:
            continue
        path = target_dir / rel
        try:
            if not path.is_file() or path.stat().st_size < 500:
                continue
            size = path.stat().st_size
        except OSError:
            continue
        if size > 45 * 1024 * 1024 or extra_bytes + size > extra_budget:
            continue
        files, total = _copy_file(path, staging / "site-extra" / name)
        extra_files += files
        extra_bytes += total
    folders["site-extra"] = {"files": extra_files, "bytes": extra_bytes}
    if extra_files:
        log(f"snapshots extras (site-extra/): {extra_files} arquivos ({human_bytes(extra_bytes)})")

    folders["src"] = _build_src(target_dir, staging, log, max_src)
    folders["extracted"] = _build_extracted(target_dir, source, kind, staging, log, max_extracted)
    folders["original"] = _build_original(target_dir, source, kind, staging, log, max_original)
    folders["reports"] = _build_reports(target_dir, staging, log)

    total_files = sum(info["files"] for info in folders.values())
    total_bytes = sum(info["bytes"] for info in folders.values())
    if total_files == 0:
        shutil.rmtree(staging, ignore_errors=True)
        log("nada para exportar: nenhum arquivo recuperado nas camadas")
        log("RESULTADO: falhou - nada para exportar (rode as camadas de recuperacao antes)")
        return {"ok": False, "title": "Exportar projeto", "summary": "nada para exportar",
                "stats": {"files": 0, "bytes": 0}, "folders": folders}

    statuses = _layer_status(target_dir, source)
    zip_planned = want_zip and total_bytes <= max_zip
    zip_name = "export-projeto.zip" if zip_planned else ""
    readme = _build_readme(staging, target_dir, source, kind, options, folders, site_info,
                           folders["original"].get("names", []), statuses, zip_planned, zip_name)
    write_text(staging / "RECONSTRUCAO.md", readme)

    manifest = {
        "tool": "Site Recovery Studio - Recovery Arsenal",
        "version": VERSION,
        "created": now_iso(),
        "source": source,
        "target_kind": kind,
        "folders": folders,
        "total_files": total_files,
        "total_bytes": total_bytes,
        "site": site_info,
        "zip": zip_name,
        "layers": statuses,
    }
    write_json(staging / "export.json", manifest)

    if out_dir.exists():
        shutil.rmtree(out_dir, ignore_errors=True)
    staging.rename(out_dir)

    zip_path: Path | None = None
    if zip_planned:
        try:
            zip_path = target_dir / zip_name
            if zip_path.exists():
                zip_path.unlink()
            archive_base = str(target_dir / "export-projeto")
            created = shutil.make_archive(archive_base, "zip", root_dir=str(out_dir))
            zip_path = Path(created)
            log(f"ZIP criado: {zip_path} ({human_bytes(zip_path.stat().st_size)})")
        except OSError as exc:
            log(f"nao consegui criar o ZIP ({exc}); a pasta export/ esta pronta")
            zip_path = None
    elif want_zip:
        log(f"ZIP ignorado: exportacao com {human_bytes(total_bytes)} > limite de {human_bytes(max_zip)} (ajuste max_zip_mb)")

    parts = [f"{name}={folders[name]['files']}" for name in ("site", "site-extra", "src", "extracted", "original", "reports")
             if folders[name]["files"]]
    summary = f"exportado: {total_files} arquivos ({human_bytes(total_bytes)}) em export/ [{', '.join(parts)}]"
    if zip_path:
        summary += " + export-projeto.zip"
    log(f"pasta exportada: {out_dir}")
    log(f"RESULTADO: ok - {summary}")
    return {
        "ok": True,
        "title": "Exportar projeto concluido",
        "summary": summary,
        "stats": {"files": total_files, "bytes": total_bytes,
                  **{f"{name}_files": folders[name]["files"] for name in folders},
                  "zipped": bool(zip_path)},
        "folders": folders,
        "zip": str(zip_path) if zip_path else "",
        "outputs": [str(out_dir / "RECONSTRUCAO.md"), str(out_dir / "export.json")],
    }

# Python 3.13 | recovery_lib/code.py | triagem universal, code recon (webcrack/wakaru/asar/source maps), licenca e captura ao vivo
from __future__ import annotations

import base64
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import time
import urllib.parse
import zipfile
from pathlib import Path

from .core import (
    TOOLS_ROOT, Log, browser_path, find_7z, find_jadx, find_java, node_bin, node_path, node_run,
    now_iso, printable_strings, read_text, run_cmd, safe_relpath, sha256_file, slugify, stamp,
    write_json, write_text,
)

SKIP_DIRS = {"node_modules", ".git", ".venv", "venv", "__pycache__", ".svn", ".hg", ".idea", ".next", ".turbo"}
TEXT_EXTENSIONS = {
    ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".py", ".cs", ".java", ".kt",
    ".go", ".rs", ".json", ".html", ".htm", ".php", ".rb", ".swift", ".dart", ".txt", ".md", ".toml",
    ".yaml", ".yml", ".xml", ".gradle", ".plist", ".sh", ".ps1", ".bat", ".cmd", ".lua", ".sql",
    ".env", ".ini", ".cfg", ".conf", ".css", ".scss", ".map",
}
CODE_EXTENSIONS = {
    ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".py", ".cs", ".java", ".kt",
    ".go", ".rs", ".swift", ".dart", ".php", ".rb", ".lua", ".html", ".htm", ".json", ".yaml", ".yml",
    ".toml", ".env", ".xml", ".gradle", ".sql",
}


def _ok(summary: dict, log: Log) -> dict:
    log(f"RESULTADO: {'ok' if summary.get('ok') else 'falhou'} - {summary.get('summary', '')}")
    if summary.get("stats"):
        log("metricas: " + ", ".join(f"{k}={v}" for k, v in summary["stats"].items()))
    return summary


def iter_files(source: Path, max_files: int = 6000):
    if source.is_file():
        yield source
        return
    count = 0
    for dirpath, dirnames, filenames in os.walk(source):
        dirnames[:] = [d for d in dirnames if d.lower() not in SKIP_DIRS]
        for name in filenames:
            count += 1
            if count > max_files:
                return
            yield Path(dirpath) / name


# ================================================================== TRIAGEM UNIVERSAL
MAGIC = [
    (b"MZ", "pe"), (b"\x7fELF", "elf"), (b"\xca\xfe\xba\xbe", "macho/fat"), (b"\xcf\xfa\xed\xfe", "macho"),
    (b"PK\x03\x04", "zip"), (b"7z\xbc\xaf\x27\x1c", "7z"), (b"Rar!\x1a\x07", "rar"), (b"1f\x8b".decode("unicode_escape").encode("latin1"), "gzip"),
    (b"SQLite format 3", "sqlite"), (b"\xd0\xcf\x11\xe0", "ole/msi"), (b"MSCF", "cab"), (b"\x00asm", "wasm"),
    (b"BZh", "bzip2"), (b"\xfd7zXZ\x00", "xz"), (b"MEI\x0c\x0b\x0a\x0b\x0e", "pyinstaller"),
]


def _sniff_file(path: Path) -> dict:
    info = {"format": "binary", "markers": [], "size": path.stat().st_size, "extension": path.suffix.lower()}
    try:
        with path.open("rb") as handle:
            head = handle.read(64)
    except OSError:
        return info
    for magic, label in MAGIC:
        if head.startswith(magic):
            info["format"] = label
            break
    if info["extension"] in (".exe", ".dll", ".sys", ".scr", ".node") or summary_head(head) == "MZ":
        info["format"] = "pe"
    if info["format"] == "pe" and info["size"] < 400 * 1024 * 1024:
        try:
            with path.open("rb") as handle:
                blob = handle.read(min(info["size"], 64 * 1024 * 1024))
            text = blob.decode("latin1", "ignore")
            checks = {
                "electron": "electron", "app.asar": "app.asar", "tauri": "tauri", "tauri.localhost": "tauri.localhost",
                "__TAURI_INVOKE": "__TAURI_INVOKE", "pyinstaller": "MEI\x0c\x0b\x0a\x0b\x0e",
                "python": "python3", "node_sea": "NODE_SEA_BLOB", "bun": "BUN_BE_BUN", "dotnet": "mscoree.dll",
                "go": "Go build ID", "rust": "rustc", "upx": "UPX!", "nsis": "Nullsoft", "inno": "Inno Setup",
                "webview2": "WebView2Loader", "sqlite": "SQLite format 3", "7z_sfx": "7z\xbc\xaf\x27\x1c",
            }
            for label, needle in checks.items():
                if needle in text or needle.encode("utf-8", "ignore") in blob[:200000]:
                    info["markers"].append(label)
            if info["markers"]:
                info["framework_guess"] = info["markers"][0]
        except OSError:
            pass
    if info["format"] == "zip" and info["extension"] in (".apk", ".xapk", ".aab"):
        info["format"] = "apk"
    if info["format"] == "zip":
        try:
            with zipfile.ZipFile(path) as archive:
                names = set(archive.namelist())
            if "AndroidManifest.xml" in names:
                info["format"] = "apk"
            elif any(n.endswith(".class") for n in names):
                info["format"] = "jar"
            elif "app.asar" in names or any(n.startswith("resources/") for n in names):
                info["format"] = "zip (electron?)"
        except zipfile.BadZipFile:
            pass
    if info["extension"] in (".py", ".js", ".ts", ".tsx", ".jsx", ".mjs", ".cjs", ".json", ".html", ".css", ".md", ".txt", ".yml", ".yaml"):
        if info["format"] in ("binary",):
            info["format"] = info["extension"].lstrip(".") + " (texto)"
    return info


def summary_head(head: bytes) -> str:
    return head[:2].decode("latin1", "ignore") if head[:2] == b"MZ" else ""


def _folder_profile(root: Path) -> dict:
    profile = {"format": "folder", "project_types": [], "files": 0, "bytes": 0, "extensions": {}}
    markers = {
        "electron-app": ["package.json"], "tauri-app": ["src-tauri/tauri.conf.json", "src-tauri/Cargo.toml"],
        "nextjs": ["next.config.js", "next.config.mjs", "next.config.ts"], "vite": ["vite.config.js", "vite.config.ts"],
        "react": ["package.json"], "python": ["pyproject.toml", "requirements.txt", "setup.py"],
        "dotnet": [], "android": ["AndroidManifest.xml", "build.gradle", "build.gradle.kts"],
        "node": ["package.json"], "docker": ["Dockerfile", "docker-compose.yml"],
    }
    for kind, names in markers.items():
        for name in names:
            if (root / name).exists():
                profile["project_types"].append(kind)
                break
    if profile["project_types"]:
        try:
            pkg = json.loads((root / "package.json").read_text(encoding="utf-8", errors="replace"))
            deps = {**(pkg.get("dependencies") or {}), **(pkg.get("devDependencies") or {})}
            for dep, label in (("electron", "electron-app"), ("@tauri-apps/api", "tauri-app"),
                               ("next", "nextjs"), ("vite", "vite"), ("react", "react"), ("vue", "vue"),
                               ("express", "express"), ("fastify", "fastify")):
                if dep in deps and label not in profile["project_types"]:
                    profile["project_types"].append(label)
            profile["package_name"] = pkg.get("name")
            profile["package_version"] = pkg.get("version")
        except (OSError, ValueError):
            pass
    for path in iter_files(root, max_files=20000):
        try:
            size = path.stat().st_size
        except OSError:
            continue
        profile["files"] += 1
        profile["bytes"] += size
        ext = path.suffix.lower() or "(sem extensao)"
        profile["extensions"][ext] = profile["extensions"].get(ext, 0) + 1
    profile["extensions"] = dict(sorted(profile["extensions"].items(), key=lambda kv: -kv[1])[:15])
    return profile


def op_triage(source: str, out_dir: Path, log: Log, options: dict | None = None) -> dict:
    options = options or {}
    path = Path(source)
    out_dir.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        log(f"caminho inexistente: {path}")
        return _ok({"ok": False, "summary": "caminho inexistente", "stats": {}}, log)
    log(f"TRIAGEM UNIVERSAL: {path}")
    result: dict = {"source": str(path), "at": now_iso()}
    if path.is_dir():
        profile = _folder_profile(path)
        result.update(profile)
        result["detected"] = profile["project_types"] or ["pasta generica"]
        log(f"pasta: {profile['files']} arquivos ({profile['bytes']} bytes), tipos={result['detected']}")
        log("extensoes: " + ", ".join(f"{k}={v}" for k, v in list(profile["extensions"].items())[:10]))
        subs = sorted(p.name for p in path.iterdir() if p.is_dir() and p.name.lower() not in SKIP_DIRS)[:30]
        result["subfolders"] = subs
        if subs:
            log("subpastas: " + ", ".join(subs))
        recommendations = _recommendations(result["detected"])
    else:
        info = _sniff_file(path)
        info["detected"] = [info["format"]] + info.get("markers", [])
        try:
            info["sha256"] = sha256_file(path) if path.stat().st_size <= 800 * 1024 * 1024 else None
        except OSError:
            info["sha256"] = None
        result.update(info)
        log(f"arquivo: formato={info['format']} tamanho={info['size']} marcadores={info.get('markers') or 'nenhum'}")
        if info.get("sha256"):
            log(f"sha256={info['sha256']}")
        recommendations = _recommendations(info["detected"])
    result["recommendations"] = recommendations
    write_json(out_dir / "triage.json", result)
    lines = [f"# Triagem universal - {path.name}", "", f"- Caminho: `{path}`", f"- Data: {now_iso()}",
             f"- Detectado: {', '.join(str(x) for x in result.get('detected', []))}"]
    if path.is_file():
        lines += [f"- Formato: {result.get('format')}", f"- Tamanho: {result.get('size')} bytes",
                  f"- SHA-256: `{result.get('sha256')}`"]
    else:
        lines += [f"- Arquivos: {result.get('files')}", f"- Tamanho: {result.get('bytes')} bytes",
                  f"- Extensoes: {result.get('extensions')}"]
    lines += ["", "## Proximos passos recomendados", *[f"- {r}" for r in recommendations], ""]
    write_text(out_dir / "triage.md", "\n".join(lines))
    return _ok({"ok": True, "title": f"Triagem - {path.name}",
                "summary": f"{path.name}: {', '.join(str(x) for x in result.get('detected', [])[:5])}",
                "stats": {"detected": len(result.get("detected", []))}}, log)


def _recommendations(detected: list[str]) -> list[str]:
    joined = " ".join(str(d) for d in detected).lower()
    steps: list[str] = []
    if any(k in joined for k in ("electron", "asar")):
        steps.append("Electron: rode 'Extrair conteudo' e 'Code recon' (o asar vira app/ com todo o JS/CSS/HTML).")
    if "tauri" in joined:
        steps.append("Tauri: rode 'Captura ao vivo' (CDP na WebView2) para extrair o frontend real e depois 'Code recon'.")
    if "pyinstaller" in joined or "python" in joined:
        steps.append("Python/PyInstaller: 'Extrair conteudo' desempacota o PYZ e devolve os .py; em seguida 'Varredura de licenca'.")
    if any(k in joined for k in ("zip", "7z", "rar", "apk", "jar", "gzip")):
        steps.append("Arquivo compactado: 'Extrair conteudo' usa REA + 7z; para APK/JAR use o JADX integrado.")
    if any(k in joined for k in ("dotnet", "pe")):
        steps.append("Binario PE: 'Inventariar' + 'Auditoria de release' no REA e 'Captura ao vivo' se for app desktop.")
    if not steps:
        steps.append("Rode 'Inventariar', 'Extrair conteudo', 'Code recon' e 'Varredura de licenca'.")
    return steps


# ================================================================== CODE RECON (JS / ASAR / source maps)
SOURCE_MAP_RE = re.compile(r"(?://[#@]\s*sourceMappingURL=|/\*[#@]\s*sourceMappingURL=)([^\s*]+)")


def _extract_source_map(js_path: Path, out_dir: Path, log: Log, total: list[int]) -> int:
    text = read_text(js_path, limit=80_000_000)
    matches = SOURCE_MAP_RE.findall(text)
    if not matches:
        return 0
    url = matches[-1].strip()
    raw = None
    if url.startswith("data:"):
        try:
            head, payload = url.split(",", 1)
            raw = base64.b64decode(payload) if ";base64" in head else urllib.parse.unquote_to_bytes(payload)
        except (ValueError, base64.binascii.Error):
            raw = None
    else:
        candidate = (js_path.parent / urllib.parse.unquote(url.split("?")[0])).resolve()
        if candidate.exists() and candidate.is_file():
            raw = candidate.read_bytes()
    if not raw:
        return 0
    try:
        data = json.loads(raw.decode("utf-8", "replace"))
    except ValueError:
        return 0
    sources = data.get("sources") or []
    contents = data.get("sourcesContent") or []
    count = 0
    root = out_dir / "sourcemaps" / slugify(js_path.name)
    index = []
    for i, content in enumerate(contents):
        if not isinstance(content, str) or not content:
            continue
        src = str(sources[i]) if i < len(sources) else f"source-{i}.txt"
        src = re.sub(r"^(webpack|webpack-internal|turbopack|vite|rollup)://+", "", src)
        src = re.sub(r"^\.?/+", "", src)
        rel = safe_relpath(src)
        if not rel.suffix:
            rel = rel.with_suffix(".txt")
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", errors="replace")
        count += 1
        total[1] += len(content)
        index.append({"source": src, "file": str(target.relative_to(out_dir)).replace("\\", "/"), "bytes": len(content)})
    if count:
        write_json(root / "_index.json", {"js": str(js_path), "map_url": url[:200], "restored": count, "sources": index})
        log(f"  source map {js_path.name}: {count} fontes originais restauradas")
    return count


def op_code_recon(source: str, out_dir: Path, log: Log, options: dict | None = None) -> dict:
    options = options or {}
    out_dir.mkdir(parents=True, exist_ok=True)
    path = Path(source)
    if not path.exists():
        log(f"caminho inexistente: {path}")
        return _ok({"ok": False, "summary": "caminho inexistente", "stats": {}}, log)
    log(f"CODE RECON: {path}")
    files = list(iter_files(path, max_files=8000))
    js_all = [p for p in files if p.suffix.lower() in (".js", ".mjs", ".cjs") and 200 < p.stat().st_size < 60 * 1024 * 1024]
    js_all.sort(key=lambda p: -p.stat().st_size)
    chosen = js_all[: int(options.get("max_files", 4))]
    asars = [p for p in files if p.suffix.lower() == ".asar"][:4]
    maps = [p for p in files if p.suffix.lower() == ".map" and p.stat().st_size < 30 * 1024 * 1024][:20]
    log(f"arquivos: {len(files)} | JS candidatos: {len(js_all)} | escolhidos: {[p.name for p in chosen]} | asar: {len(asars)} | maps: {len(maps)}")
    stats = {"sourcemaps": 0, "sourcemap_files": 0, "asar": 0, "asar_files": 0, "webcrack": 0, "wakaru": 0, "inline_js": 0}
    produced: list[str] = []

    # 0) source maps avulsos (.map)
    for map_file in maps:
        try:
            data = json.loads(map_file.read_text(encoding="utf-8", errors="replace"))
        except (OSError, ValueError):
            continue
        root = out_dir / "sourcemaps" / slugify(map_file.stem)
        for i, content in enumerate(data.get("sourcesContent") or []):
            if isinstance(content, str) and content:
                src = re.sub(r"^(webpack|webpack-internal|turbopack|vite|rollup)://+", "", str((data.get("sources") or [])[i] if i < len(data.get("sources") or []) else f"source-{i}.txt"))
                target = root / safe_relpath(src)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8", errors="replace")
                stats["sourcemap_files"] += 1

    # 1) source maps embutidos nos JS
    total = [0, 0]
    for js in js_all[:20]:
        stats["sourcemaps"] += _extract_source_map(js, out_dir, log, total)
    stats["sourcemap_bytes"] = total[1]
    if stats["sourcemaps"] or stats["sourcemap_files"]:
        produced.append("sourcemaps")

    # 2) inline scripts de HTML
    for html in [p for p in files if p.suffix.lower() in (".html", ".htm")][:40]:
        text = read_text(html, limit=8_000_000)
        for i, body in enumerate(re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", text, re.S | re.I)):
            if len(body) > 1500:
                target = out_dir / "inline-js" / f"{slugify(html.stem)}-{i}.js"
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(body, encoding="utf-8", errors="replace")
                stats["inline_js"] += 1
    if stats["inline_js"]:
        produced.append("inline-js")

    # 3) ASAR (Electron)
    asar_bin = node_bin("asar")
    for asar in asars:
        dest = out_dir / "asar" / slugify(asar.stem)
        log(f"ASAR: {asar.name} -> {dest.name}")
        if asar_bin:
            code, output = node_run(asar_bin, ["extract", str(asar), str(dest)], log, timeout=240)
            count = sum(1 for p in dest.rglob("*") if p.is_file()) if dest.exists() else 0
            log(f"  asar extract rc={code}, {count} arquivos")
            if count:
                stats["asar"] += 1
                stats["asar_files"] += count
                produced.append("asar")
                # roda source map extraction tambem no conteudo extraido
                for js in sorted(dest.rglob("*.js"), key=lambda p: -p.stat().st_size)[:12]:
                    stats["sourcemaps"] += _extract_source_map(js, out_dir, log, total)
            else:
                log(output[-400:])
        else:
            log("  @electron/asar nao instalado")

    # 4) webcrack + wakaru nos principais bundles
    webcrack_cli, wakaru_cli = node_bin("webcrack"), node_bin("wakaru")
    for js in chosen:
        stem = slugify(js.stem, 50)
        if webcrack_cli:
            dest = out_dir / "webcrack" / stem
            log(f"webcrack: {js.name} ({js.stat().st_size} bytes)")
            code, output = node_run(webcrack_cli, [str(js), "-o", str(dest), "-f"], log, timeout=300)
            if code == 0 and dest.exists():
                count = sum(1 for p in dest.rglob("*") if p.is_file())
                stats["webcrack"] += count
                log(f"  webcrack rc=0, {count} arquivos")
                if count:
                    produced.append("webcrack")
            else:
                log(f"  webcrack falhou rc={code}: {output[-300:]}")
        if wakaru_cli:
            dest = out_dir / "wakaru" / stem
            log(f"wakaru: {js.name}")
            code, output = node_run(wakaru_cli, [str(js), "-u", "-o", str(dest)], log, timeout=240)
            count = sum(1 for p in dest.rglob("*") if p.is_file()) if dest.exists() else 0
            if count:
                stats["wakaru"] += count
                produced.append("wakaru")
                log(f"  wakaru rc={code}, {count} modulos")
            else:
                log(f"  wakaru rc={code}: {output[-300:]}")
                # fallback: decompilacao para arquivo unico
                fallback = out_dir / "wakaru" / f"{stem}.decompiled.js"
                fallback.parent.mkdir(parents=True, exist_ok=True)
                code, output = node_run(wakaru_cli, [str(js), "-o", str(fallback)], log, timeout=240)
                if fallback.exists() and fallback.stat().st_size > 100:
                    stats["wakaru"] += 1
                    produced.append("wakaru")

    summary = {"ok": bool(produced), "at": now_iso(), "source": str(path), "stats": stats,
               "produced": sorted(set(produced))}
    write_json(out_dir / "code-recon.json", summary)
    lines = [
        f"# Code recon - {path.name}", "", f"- Origem: `{path}`", f"- Data: {now_iso()}",
        f"- Source maps: {stats['sourcemaps']} fontes restauradas ({stats['sourcemap_files']} de .map avulsos)",
        f"- ASAR: {stats['asar']} pacotes, {stats['asar_files']} arquivos",
        f"- webcrack: {stats['webcrack']} arquivos", f"- wakaru: {stats['wakaru']} arquivos",
        f"- Scripts inline: {stats['inline_js']}", "",
        "## Saidas", "- `sourcemaps/` codigo original via sourcesContent",
        "- `asar/` app Electron desempacotado", "- `webcrack/` bundle desofuscado e desminificado",
        "- `wakaru/` modulos separados por escopo", "- `inline-js/` scripts embutidos em HTML", "",
    ]
    write_text(out_dir / "code-recon.md", "\n".join(lines))
    return _ok({"ok": bool(produced), "title": f"Code recon - {path.name}",
                "summary": "gerou " + (", ".join(sorted(set(produced))) or "nada"),
                "stats": stats}, log)


# ================================================================== VARREDURA DE LICENCA / CHAVE
KEYWORDS_STRONG = [
    "license", "licença", "licenca", "licenc", "activation", "ativação", "ativacao", "activate", "serial",
    "product key", "productkey", "cd key", "cdkey", "keygen", "trial", "expiration", "expira", "hwid",
    "machine_id", "machineid", "device_id", "deviceid", "hardware_id", "hardwareid", "fingerprint", "seat",
    "seats", "assentos", "entitlement", "entitlements", "assinatura", "subscription", "chave de ativação",
    "chave de ativacao", "license key", "activation code", "código de ativação", "codigo de ativacao",
]
KEYWORDS_PAY = [
    "stripe", "lemon", "lemonsqueezy", "gumroad", "mercadopago", "mercado_pago", "pix", "abacatepay",
    "kiwify", "hotmart", "checkout", "payment", "pagamento", "webhook", "billing", "invoice",
]
KEYWORDS_AUTH = ["jwt", "bearer", "refresh_token", "access_token", "auth", "login", "session", "verify", "signature"]
ALL_KEYWORDS = KEYWORDS_STRONG + KEYWORDS_PAY + KEYWORDS_AUTH
KEYWORD_RE = re.compile("|".join(re.escape(k) for k in sorted(ALL_KEYWORDS, key=len, reverse=True)), re.I)
STRONG_RE = re.compile("|".join(re.escape(k) for k in KEYWORDS_STRONG), re.I)
PAY_RE = re.compile("|".join(re.escape(k) for k in KEYWORDS_PAY), re.I)
URL_RE = re.compile(r"https?://[^\s\"'`<>)}\]]+", re.I)
MARKER_URL_RE = re.compile(r"(licen|activat|ativa|/key|serial|trial|seat|device|hwid|entitle|subscri|checkout|pay|billing|webhook|stripe|lemon|pix|auth)", re.I)
RULES = [
    ("funcao", re.compile(r"\b(?:async\s+)?(?:function\s+|def\s+|class\s+|const\s+|let\s+|var\s+)([A-Za-z_$][\w$]*(?:licen[cs]e|licenca|activ|ativa|serial|cdkey|productkey|trial|expir|seat|entitle|hwid|device[_-]?id|subscription|checkout|webhook)[\w$]*)", re.I)),
    ("comando", re.compile(r"\binvoke\(\s*[\"']([^\"']+)['\"]", re.I)),
    ("comando", re.compile(r"@tauri-apps/api[^\n]{0,80}?[\"']([a-z0-9_]+(?:_[a-z0-9_]+)+)[\"']", re.I)),
    ("rota", re.compile(r"@(?:app|router|blueprint|api|bp)\.(?:get|post|put|delete|patch|route)\(\s*[\"']([^\"']+)['\"]", re.I)),
    ("rota", re.compile(r"(?:app|router)\.(?:get|post|put|delete|patch)\(\s*[\"']([^\"']+)['\"]", re.I)),
    ("storage", re.compile(r"(?:localStorage|sessionStorage)\.(?:getItem|setItem|removeItem)\(\s*[\"']([^\"']+)['\"]", re.I)),
    ("storage", re.compile(r"indexedDB\.open\(\s*[\"']([^\"']+)['\"]", re.I)),
    ("env", re.compile(r"\b((?:LICENSE|LICENCA|STRIPE|LEMON|LEMONSQUEEZY|GUMROAD|MERCADO|PIX|ABACATEPAY|KIWIFY|HOTMART|SUPABASE|FIREBASE|TELEGRAM|SMTP|JWT|ADMIN|SECRET|PRIVATE_KEY|SIGNING)[A-Z0-9_]{2,})\b")),
    ("cripto", re.compile(r"\b(crypto\.subtle|SubtleCrypto|createHmac|createVerify|createSign|RSASSA|Ed25519|AES-?(?:256|128)|bcrypt|argon2|scrypt|nacl\.sign)\b")),
    ("tabela", re.compile(r"CREATE\s+TABLE[^;\n]{0,120}?(licen[cs]e|activation|seat|device|subscription|payment)", re.I)),
]
CATEGORY_LABEL = {
    "endpoint": "Endpoints e URLs", "funcao": "Funcoes e classes", "comando": "Comandos/invokes",
    "rota": "Rotas de servidor", "storage": "Chaves de armazenamento local", "env": "Variaveis de ambiente",
    "cripto": "Criptografia/assinatura", "tabela": "Tabelas de banco", "binario": "Strings do binario",
    "palavra_chave": "Palavras-chave",
}


def _scan_text_file(path: Path, evidence: list[dict], seen: set[tuple], counters: dict) -> None:
    try:
        if path.stat().st_size > 3 * 1024 * 1024:
            return
        raw = path.read_bytes()
        if b"\x00" in raw[:2048]:
            return
        text = raw.decode("utf-8", "replace")
    except OSError:
        return
    lines = text.splitlines()
    file_hits = 0
    for lineno, line in enumerate(lines, 1):
        if file_hits >= 35 or len(evidence) >= 700:
            break
        stripped = line.strip()
        if not stripped:
            continue
        matched_line = False
        # palavras-chave fortes/pagamento
        km = KEYWORD_RE.search(line)
        if km:
            matched_line = True
            weight = 3 if STRONG_RE.search(line) else (2 if PAY_RE.search(line) else 1)
            key = (str(path), lineno, "palavra_chave", km.group(0).lower())
            if key not in seen:
                seen.add(key)
                evidence.append({"category": "palavra_chave", "file": str(path), "line": lineno,
                                 "match": km.group(0), "weight": weight,
                                 "snippet": stripped[:300]})
                counters["hits"] += 1
                file_hits += 1
        for category, regex in RULES:
            for match in regex.finditer(line):
                value = match.group(1) if match.groups() else match.group(0)
                if category == "endpoint" or category == "rota":
                    pass
                if category == "comando" and not MARKER_URL_RE.search(value) and "invoke" in match.group(0):
                    continue
                if category == "rota" and not MARKER_URL_RE.search(value):
                    continue
                if category == "env" and not MARKER_URL_RE.search(value):
                    continue
                weight = 3 if MARKER_URL_RE.search(value) else 2
                key = (str(path), lineno, category, value[:120])
                if key in seen:
                    continue
                seen.add(key)
                evidence.append({"category": category, "file": str(path), "line": lineno, "match": value[:240],
                                 "weight": weight, "snippet": stripped[:300]})
                counters["hits"] += 1
                file_hits += 1
                matched_line = True
        # URLs relevantes
        for match in URL_RE.finditer(line):
            url = match.group(0).rstrip(").,;")
            if not MARKER_URL_RE.search(url):
                continue
            key = (str(path), lineno, "endpoint", url[:160])
            if key in seen:
                continue
            seen.add(key)
            evidence.append({"category": "endpoint", "file": str(path), "line": lineno, "match": url[:240],
                             "weight": 3, "snippet": stripped[:300]})
            counters["hits"] += 1
            file_hits += 1
        if matched_line:
            counters["files"] += 1 if file_hits else 0


def _scan_binary_strings(blob: bytes, label: str, evidence: list[dict], seen: set[tuple]) -> int:
    hits = 0
    strings = printable_strings(blob, min_len=6)
    for value in strings:
        if hits >= 120:
            break
        if len(value) > 400:
            continue
        strong = STRONG_RE.search(value)
        pay = PAY_RE.search(value)
        command_like = re.search(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+){1,3}\b", value) and MARKER_URL_RE.search(value)
        if not (strong or pay or command_like):
            continue
        key = (label, 0, "binario", value[:120])
        if key in seen:
            continue
        seen.add(key)
        evidence.append({"category": "binario", "file": label, "line": 0, "match": value[:240],
                         "weight": 3 if strong else 2, "snippet": value[:300]})
        hits += 1
    return hits


def op_license_scan(source: str, out_dir: Path, log: Log, options: dict | None = None) -> dict:
    options = options or {}
    out_dir.mkdir(parents=True, exist_ok=True)
    path = Path(source)
    if not path.exists():
        log(f"caminho inexistente: {path}")
        return _ok({"ok": False, "summary": "caminho inexistente", "stats": {}}, log)
    log(f"VARREDURA DE LICENCA: {path}")
    evidence: list[dict] = []
    seen: set[tuple] = set()
    counters = {"hits": 0, "files": 0, "scanned": 0, "bytes": 0}
    blobs: list[tuple[str, bytes]] = []
    files = list(iter_files(path, max_files=8000))
    for file in files:
        if file.suffix.lower() == ".map" or file.name.startswith("."):
            continue
        if file.suffix.lower() in TEXT_EXTENSIONS or file.suffix == "":
            counters["scanned"] += 1
            try:
                counters["bytes"] += min(file.stat().st_size, 3 * 1024 * 1024)
            except OSError:
                pass
            _scan_text_file(file, evidence, seen, counters)
        elif file.suffix.lower() in (".exe", ".dll", ".so", ".dylib", ".node", ".bin", ".dat") and file.stat().st_size <= 160 * 1024 * 1024:
            if len(blobs) < 6:
                try:
                    blobs.append((str(file), file.read_bytes()))
                except OSError:
                    pass
        if len(evidence) >= 700:
            log("limite de evidencias atingido; encerrando varredura de texto")
            break
    for label, blob in blobs:
        hits = _scan_binary_strings(blob, label, evidence, seen)
        counters["hits"] += hits
        log(f"binario {Path(label).name}: {hits} strings relevantes")
    log(f"arquivos de texto varridos: {counters['scanned']}, evidencias: {counters['hits']}")

    # agrupa
    groups: dict[str, list[dict]] = {}
    for item in evidence:
        groups.setdefault(item["category"], []).append(item)
    for items in groups.values():
        items.sort(key=lambda i: (-i["weight"], i["file"], i["line"]))
    endpoints = sorted({e["match"] for e in groups.get("endpoint", []) if MARKER_URL_RE.search(e["match"])})
    commands = sorted({e["match"] for e in groups.get("comando", []) if MARKER_URL_RE.search(e["match"])})
    routes = sorted({e["match"] for e in groups.get("rota", [])})
    storage = sorted({e["match"] for e in groups.get("storage", [])})
    envs = sorted({e["match"] for e in groups.get("env", [])})
    crypto = sorted({e["match"] for e in groups.get("cripto", [])})
    functions = sorted({e["match"] for e in groups.get("funcao", [])})
    strong_hits = sum(1 for e in evidence if STRONG_RE.search(e["match"]))
    pay_hits = sum(1 for e in evidence if PAY_RE.search(e["match"]))
    has_online = bool(endpoints or commands or routes)
    has_device = any(re.search(r"hwid|machine|device|hardware|fingerprint", e["match"], re.I) for e in evidence)
    has_crypto = bool(crypto)
    has_payment = pay_hits > 0
    has_storage = any(re.search(r"licen|token|auth|device|hwid|user|plan|entitle|key", k, re.I) for k in storage)
    if strong_hits == 0 and not has_online and not has_payment:
        gate_model = "nenhuma logica de licenca detectada"
    elif has_payment and has_online:
        gate_model = "assinatura/pagamento online + ativacao"
    elif has_online and has_device:
        gate_model = "ativacao online + vinculo de dispositivo (hwid)"
    elif has_online:
        gate_model = "ativacao online"
    elif has_crypto:
        gate_model = "chave offline com verificacao criptografica local"
    elif has_storage:
        gate_model = "flag/estado local (storage)"
    else:
        gate_model = "indicadores de licenca sem transporte claro (investigar)"
    log(f"modelo de licenca detectado: {gate_model}")

    result = {"source": str(path), "at": now_iso(), "gate_model": gate_model, "stats": counters,
              "summary": {"endpoints": len(endpoints), "commands": len(commands), "routes": len(routes),
                          "storage": len(storage), "crypto": len(crypto), "functions": len(functions),
                          "strong_hits": strong_hits, "payment_hits": pay_hits},
              "endpoints": endpoints[:80], "commands": commands[:80], "routes": routes[:80],
              "storage": storage[:80], "env": envs[:60], "crypto": crypto[:40], "functions": functions[:80],
              "evidence": sorted(evidence, key=lambda i: -i["weight"])[:260]}
    write_json(out_dir / "license-map.json", result)

    plan = _license_plan(gate_model, endpoints, commands, routes, storage, envs, crypto, functions)
    lines = [
        f"# Mapa de licenca / ativacao - {path.name}", "",
        f"- Origem: `{path}`", f"- Data: {now_iso()}", f"- Modelo detectado: **{gate_model}**",
        f"- Evidencias: {counters['hits']} (fortes={strong_hits}, pagamento={pay_hits})",
        f"- Arquivos de texto varridos: {counters['scanned']}", "",
    ]
    for title, values in (("Endpoints", endpoints[:40]), ("Comandos / invokes", commands[:40]),
                          ("Rotas de servidor", routes[:40]), ("Chaves de armazenamento", storage[:40]),
                          ("Variaveis de ambiente", envs[:30]), ("Criptografia", crypto[:20]),
                          ("Funcoes", functions[:40])):
        if values:
            lines += [f"## {title}", *[f"- `{v}`" for v in values], ""]
    lines += ["## Evidencias por categoria", ""]
    for cat in ("endpoint", "comando", "rota", "storage", "cripto", "funcao", "tabela", "env", "binario", "palavra_chave"):
        items = groups.get(cat, [])[: (12 if cat != "palavra_chave" else 18)]
        if not items:
            continue
        lines += [f"### {CATEGORY_LABEL[cat]}", ""]
        for item in items:
            loc = f"{Path(item['file']).name}:{item['line']}" if item["line"] else Path(item["file"]).name
            lines += [f"- `{loc}` **{item['match'][:120]}**", f"  `{item['snippet'][:220]}`"]
        lines.append("")
    lines += plan
    write_text(out_dir / "license-map.md", "\n".join(lines))
    return _ok({"ok": True, "title": f"Licenca - {path.name}", "summary": gate_model,
                "stats": {"evidence": counters["hits"], "endpoints": len(endpoints), "commands": len(commands),
                          "storage": len(storage)}}, log)


def _license_plan(gate_model, endpoints, commands, routes, storage, envs, crypto, functions) -> list[str]:
    ep = ", ".join(f"`{e}`" for e in (endpoints[-4:] or routes[-4:] or ["<endpoint de licenca>"])[:4])
    cmd = ", ".join(f"`{c}`" for c in commands[:4]) or "os comandos IPC/rotas listados acima"
    st = ", ".join(f"`{s}`" for s in storage[:4]) or "as chaves de storage listadas acima"
    fn = ", ".join(f"`{f}`" for f in functions[:4]) or "as funcoes listadas acima"
    return [
        "## Plano de reconstrucao (app proprio do dj, com licenca)", "",
        "1. **Servidor de licenca**: reimplementar endpoints de emissao/validacao em um servico proprio;",
        f"   pontos detectados: {ep}.",
        "2. **Modelo de dados**: tabelas `licenses`, `activations`, `devices`, `orders`; chave = assinatura HMAC/Ed25519",
        "   emitida no servidor; guardar `license_key`, `plan`, `seats`, `expires_at`, `device_id`.",
        "3. **Cliente**: reproduzir o fluxo de entrada da chave, chamada de ativacao e persistencia local;",
        f"   comandos/IPC: {cmd}; storage: {st}.",
        "4. **Seats/dispositivo**: validar `device_id` (hwid) no servidor, permitir desativar dispositivo e",
        "   emitir nova chave; mensagens de erro claras (chave invalida, limite de assentos, expirada).",
        "5. **Teste offline**: assinar chaves de teste com a mesma chave privada e apontar o cliente para o",
        "   servidor local via variavel/host configuravel.", "",
        "## Bypass para build proprio (servidor original morto)", "",
        f"- **Mock de rede**: desviar as chamadas de licenca para um servidor local que responda `{{ok:true, plan:'pro', seats:99}}`;",
        f"  endpoints alvo: {ep}.",
        f"- **Semente local**: gravar o estado esperado em {st} (localStorage/IndexedDB/arquivo de config).",
        f"- **Patch de codigo**: em {fn}, procurar o `if`/`return` que bloqueia pelo resultado da validacao e inverter;",
        "  no bundle JS use `webcrack`/`wakaru` + source maps; em binario nativo use REA (`inspect`, strings, xrefs) para achar o salto.",
    ] + (["- **Cripto local**: ha verificacao criptografica no cliente; sem a chave privada original, o caminho e",
          "  patchar a checagem ou substituir a chave publica embutida pela sua (reassinando as chaves proprias)."]
         if crypto else []) + [""]


# ================================================================== CAPTURA AO VIVO (CDP/WebView2)
def op_live_rescue(source: str, out_dir: Path, log: Log, options: dict | None = None) -> dict:
    options = options or {}
    out_dir.mkdir(parents=True, exist_ok=True)
    exe = Path(source)
    if exe.is_dir():
        candidates = sorted(p for p in exe.glob("*.exe") if p.is_file())
        log(f"pasta recebida; executaveis candidatos: {[c.name for c in candidates][:8]}")
        exe = candidates[0] if candidates else exe
    if not exe.exists() or exe.suffix.lower() != ".exe":
        log(f"executavel invalido para captura ao vivo: {exe}")
        return _ok({"ok": False, "summary": "executavel invalido", "stats": {}}, log)
    script = TOOLS_ROOT / "cdp_capture.mjs"
    if not script.exists():
        script = Path(__file__).resolve().parent / "cdp_capture.mjs"
    node = node_path(False) or node_path(True)
    if not node or not script.exists():
        log(f"node ({node}) ou cdp_capture.mjs ({script}) ausente")
        return _ok({"ok": False, "summary": "CDP capturer ausente", "stats": {}}, log)
    port = int(options.get("port", 9333))
    args = [node, str(script), "--exe", str(exe), "--out", str(out_dir), "--port", str(port),
            "--wait", str(options.get("wait", 20))]
    if options.get("args"):
        args += ["--args", str(options["args"])]
    log(f"CAPTURA AO VIVO: {exe.name} na porta CDP {port}")
    code, output = run_cmd(args, log, timeout=int(options.get("timeout", 120)))
    info_path = out_dir / "capture.json"
    if not info_path.exists():
        log(f"captura nao gerou capture.json (rc={code})")
        return _ok({"ok": False, "summary": f"captura ao vivo falhou (rc={code})", "stats": {}}, log)
    try:
        info = json.loads(info_path.read_text(encoding="utf-8", errors="replace"))
    except ValueError:
        info = {}
    assets = info.get("assets") or []
    summary = {"ok": bool(info.get("html")), "at": now_iso(), "exe": str(exe), "title": info.get("title"),
               "url": info.get("url"), "html_bytes": info.get("html_bytes", 0), "assets": len(assets),
               "scripts": info.get("scripts", 0), "port": port}
    write_json(out_dir / "live-rescue.json", summary)
    lines = [
        f"# Captura ao vivo - {exe.name}", "", f"- Executavel: `{exe}`", f"- Data: {now_iso()}",
        f"- URL interna: {info.get('url')}", f"- Titulo: {info.get('title')}",
        f"- HTML: {info.get('html_bytes', 0)} bytes", f"- Assets: {len(assets)}", "",
        "## Assets capturados", *[f"- {a.get('file')} ({a.get('bytes', 0)} bytes) <- {a.get('url')}" for a in assets[:80]], "",
    ]
    write_text(out_dir / "live-rescue.md", "\n".join(lines))
    log(f"captura: titulo={info.get('title')!r} html={info.get('html_bytes', 0)}B assets={len(assets)}")
    return _ok({"ok": bool(info.get("html")), "title": f"Captura ao vivo - {exe.name}",
                "summary": f"{info.get('title') or exe.name}: HTML {info.get('html_bytes', 0)}B, {len(assets)} assets",
                "stats": {"html_bytes": info.get("html_bytes", 0), "assets": len(assets)}}, log)

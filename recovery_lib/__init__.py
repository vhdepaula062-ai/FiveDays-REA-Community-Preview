# Python 3.13 | recovery_lib/__init__.py | API publica do Recovery Arsenal (painel, RAE e REA)
from __future__ import annotations

import json
import re
import shutil
import zipfile
from pathlib import Path

from . import code, disk, export, fetch, web
from .core import (Log, TOOLS_ROOT, find_7z, find_monolith, find_python_tools, find_rea_script, human_bytes,
                   node_any_path, node_bin, node_path, now_iso, parse_github, safe_relpath, stamp, tool_inventory,
                   write_json, write_text)

VERSION = "1.2.0"
URL_RE = re.compile(r"^[a-z][a-z0-9+.-]*://", re.I)
DOMAIN_RE = re.compile(r"^[\w-]+(\.[\w-]+)+(:\d+)?(/.*)?$")
ARTIFACT_EXTS = {
    ".exe", ".msi", ".msix", ".dll", ".sys", ".scr", ".bat", ".cmd", ".ps1", ".zip", ".7z", ".rar",
    ".tar", ".gz", ".tgz", ".bz2", ".xz", ".iso", ".img", ".dmg", ".pkg", ".deb", ".rpm", ".apk", ".xapk",
    ".aab", ".ipa", ".jar", ".war", ".ear", ".asar", ".nupkg", ".whl", ".py", ".pyc", ".js", ".mjs", ".cjs",
    ".ts", ".json", ".wasm", ".bin", ".appimage", ".lnk", ".vsix", ".crx", ".xpi", ".cab", ".app",
}


# ------------------------------------------------------------------ resolucao de tipo (alvo universal)
def resolve_target_kind(value: str) -> str:
    """Distingue URL/site de artefato local (exe, zip, pasta) a partir do texto digitado."""
    value = (value or "").strip().strip('"').strip("'")
    if not value:
        return "artifact"
    if URL_RE.match(value):
        return "site"
    try:
        if Path(value).expanduser().exists():
            return "artifact"
    except OSError:
        pass
    if re.match(r"^[A-Za-z]:[\\/]", value) or value.startswith(("\\\\", "/", "./", ".\\", "..")):
        return "artifact"
    if "\\" not in value and "/" not in value and Path(value).suffix.lower() in ARTIFACT_EXTS:
        return "artifact"
    host = value.split("/", 1)[0]
    if "\\" not in value and DOMAIN_RE.match(host):
        return "site"
    return "artifact"


def is_url(value: str) -> bool:
    return bool(URL_RE.match((value or "").strip()))


# ------------------------------------------------------------------ extracao universal de artefato
def _free_dir(out_dir: Path, prefix: str = "extracted") -> Path:
    candidate = out_dir / f"{prefix}-{stamp()}"
    counter = 1
    while candidate.exists():
        candidate = out_dir / f"{prefix}-{stamp()}-{counter}"
        counter += 1
    return candidate


def _count_tree(folder: Path) -> tuple[int, int]:
    if not folder.is_dir():
        return 0, 0
    files = [p for p in folder.rglob("*") if p.is_file()]
    return len(files), sum(p.stat().st_size for p in files)


def _safe_zip_extract(path: Path, dest: Path) -> int:
    dest.mkdir(parents=True, exist_ok=True)
    count = 0
    with zipfile.ZipFile(path) as archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            clean = safe_relpath(info.filename)
            if ".." in clean.parts:
                continue
            target = dest / clean
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(info))
            count += 1
    return count


def _extract_artifact(source: str, out_dir: Path, log: Log, options: dict | None = None) -> dict:
    options = options or {}
    out_dir.mkdir(parents=True, exist_ok=True)
    path = Path(source or "")
    if not path.exists() or not path.is_file():
        log(f"extract_artifact espera um arquivo existente: {path}")
        return {"ok": False, "summary": "arquivo inexistente", "stats": {}}
    dest = _free_dir(out_dir)
    log(f"EXTRAIR CONTEUDO: {path.name} ({human_bytes(path.stat().st_size)}) -> {dest.name}")
    engine = None
    rea_script, node = find_rea_script(), node_any_path()
    if rea_script and node:
        args = [node, rea_script, "extract-artifact", str(path), "--output-root", str(dest), "--format", "json"]
        log("motor: REA extract-artifact (PE, PyInstaller, Electron, archives, APK...)")
        code_rc, output = code.run_cmd(args, log, timeout=int(options.get("extract_timeout", 600)))
        files, size = _count_tree(dest)
        if output and len(output) < 60_000_000:
            write_text(out_dir / "extract-rea.json", output)
        log(f"REA extract-artifact rc={code_rc}, {files} arquivos ({human_bytes(size)})")
        if code_rc == 0 and files:
            engine = "rea"
        else:
            log("REA nao extraiu nada; tentando motores locais (7z/asar/zip)...")
    else:
        log("REA CLI ausente nesta maquina; usando motores locais (7z/asar/zip)")

    if engine is None:
        asar_bin = node_bin("asar")
        head = b""
        try:
            with path.open("rb") as handle:
                head = handle.read(16)
        except OSError:
            pass
        if path.suffix.lower() == ".asar" and asar_bin and node:
            code_rc, _ = code.node_run(asar_bin, ["extract", str(path), str(dest)], log, timeout=300)
            if _count_tree(dest)[0]:
                engine = "asar"
        if engine is None and find_7z():
            seven = find_7z()
            log("motor: 7z")
            code_rc, _ = code.run_cmd([seven, "x", str(path), f"-o{dest}", "-y", "-bd"], log, timeout=420)
            if _count_tree(dest)[0]:
                engine = "7z"
        if engine is None and (path.suffix.lower() in (".zip", ".apk", ".jar", ".xpi", ".whl", ".nupkg") or head[:2] == b"PK"):
            try:
                count = _safe_zip_extract(path, dest)
                if count:
                    engine = "zip"
            except (zipfile.BadZipFile, OSError) as exc:
                log(f"zip falhou: {exc}")
        if engine is None and asar_bin and node and path.suffix.lower() == ".asar":
            code.node_run(asar_bin, ["extract", str(path), str(dest)], log, timeout=300)
            if _count_tree(dest)[0]:
                engine = "asar"

    files, size = _count_tree(dest)
    ok = engine is not None and files > 0
    if ok:
        log(f"extraidos {files} arquivos ({human_bytes(size)}) com {engine} em {dest.name}")
    else:
        log("nenhum motor conseguiu extrair este artefato")
    return {"ok": ok, "summary": f"{path.name}: {files} arquivos extraidos ({engine or 'falhou'})",
            "stats": {"files": files, "bytes": size}, "engine": engine,
            "outputs": [str(dest)]}


# ------------------------------------------------------------------ auto (pipeline universal)
def run_auto(source: str, out_dir: Path, log: Log, options: dict | None = None) -> dict:
    options = options or {}
    out_dir.mkdir(parents=True, exist_ok=True)
    steps: list[dict] = []

    def step(kind: str, src: str, opts: dict | None = None) -> dict:
        sub = out_dir / kind
        log(f"== auto: {kind} ==")
        summary = run_action(kind, src, sub, log, opts or options)
        steps.append({"kind": kind, "ok": bool(summary.get("ok")), "summary": summary.get("summary"),
                      "stats": summary.get("stats"), "source": src})
        return summary

    if is_url(source):
        parsed = parse_github(source)
        if parsed:
            step("github_recover", source)
            step("swh_recover", source)
        else:
            step("web_rescue", source)
            step("deploy_pull", source)
    elif Path(source).exists():
        info = step("triage", source)
        if Path(source).is_file():
            step("extract_artifact", source)
            extracted = sorted((out_dir / "extract_artifact").glob("extracted-*"))
            target = str(extracted[-1]) if extracted else source
        else:
            target = source
        step("code_recon", target)
        step("license_scan", target)
    else:
        log(f"origem invalida para auto: {source}")
    ok = any(s.get("ok") for s in steps) if steps else False
    summary = {"ok": ok, "title": "Recovery universal (auto)", "summary":
               ", ".join(f"{s['kind']}={'ok' if s['ok'] else 'falhou'}" for s in steps) or "nada executado",
               "stats": {"steps": len(steps), "ok_steps": sum(1 for s in steps if s["ok"])}, "steps": steps}
    write_json(out_dir / "auto-result.json", summary)
    return summary


# ------------------------------------------------------------------ dispatcher
ACTIONS = {
    "github_recover": web.op_github_recover,
    "swh_recover": web.op_swh_recover,
    "web_rescue": web.op_web_rescue,
    "capture_page": web.op_capture_page,
    "deploy_pull": web.op_deploy_pull,
    "mirror_site": web.op_mirror_site,
    "commoncrawl": web.op_commoncrawl,
    "urlscan": web.op_urlscan,
    "subdomains": web.op_subdomains,
    "code_recon": code.op_code_recon,
    "license_scan": code.op_license_scan,
    "triage": code.op_triage,
    "live_rescue": code.op_live_rescue,
    "disk_recon": disk.op_disk_recon,
    "extract_artifact": _extract_artifact,
    "artifact_fetch": fetch.op_artifact_fetch,
    "package_export": export.op_package_export,
}


def run_action(kind: str, source: str, out_dir: str | Path, log: Log | None = None,
               options: dict | None = None) -> dict:
    """Executa uma acao do arsenal, grava arsenal-result.json e devolve o resumo."""
    log = log or Log()
    options = options or {}
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    if kind == "auto":
        summary = run_auto(source, out_path, log, options)
    else:
        fn = ACTIONS.get(kind)
        if fn is None:
            raise ValueError(f"acao desconhecida: {kind}")
        try:
            summary = fn(source, out_path, log, options)
        except Exception as exc:  # noqa: BLE001 - a falha vira resumo e log
            log(f"ERRO em {kind}: {exc}")
            summary = {"ok": False, "summary": f"erro: {exc}", "stats": {}}
    summary = dict(summary or {})
    summary.setdefault("ok", False)
    summary["kind"] = kind
    summary["at"] = summary.get("at") or now_iso()
    write_json(out_path / "arsenal-result.json", summary)
    return summary


__all__ = [
    "ACTIONS", "Log", "VERSION", "code", "disk", "export", "fetch", "run_action", "run_auto", "resolve_target_kind", "is_url",
    "tool_inventory", "web", "find_7z", "find_monolith", "find_python_tools", "find_rea_script", "node_any_path",
    "node_bin", "node_path", "TOOLS_ROOT", "human_bytes", "safe_relpath", "write_json", "write_text",
]

# Python 3.13 | recovery_lib/web.py | resgate web: GitHub, Software Heritage, deploy pull, Wayback, Common Crawl, SingleFile
from __future__ import annotations

import base64
import gzip
import io
import json
import os
import re
import shutil
import tarfile
import time
import urllib.parse
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import requests

from .core import (
    API_SESSION, SESSION, UA, Log, browser_path, docker_available, extract_links_from_html,
    find_7z, find_monolith, find_python_tools, find_rea_script, http_get, http_json, human_bytes,
    mirror_filename, node_bin, node_path, normalize_url, now_iso, parse_github, printable_strings,
    read_text, run_cmd, safe_relpath, sha256_bytes, sha256_file, slugify, stamp, url_host, write_json,
    write_text,
)


def _ok(summary: dict, log: Log) -> dict:
    stats = summary.get("stats", {})
    log(f"RESULTADO: {'ok' if summary.get('ok') else 'falhou'} - {summary.get('summary', '')}")
    if stats:
        log("metricas: " + ", ".join(f"{k}={v}" for k, v in stats.items()))
    return summary


def _safe_extract_tar(data: bytes, dest: Path) -> int:
    dest.mkdir(parents=True, exist_ok=True)
    count = 0
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:*") as archive:
        for member in archive.getmembers():
            if not member.isfile():
                continue
            clean = safe_relpath(member.name)
            if ".." in clean.parts:
                continue
            target = dest / clean
            target.parent.mkdir(parents=True, exist_ok=True)
            source = archive.extractfile(member)
            if source is None:
                continue
            target.write_bytes(source.read())
            count += 1
    return count


def _safe_extract_zip(data: bytes, dest: Path) -> int:
    dest.mkdir(parents=True, exist_ok=True)
    count = 0
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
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


def _download_tarball(owner: str, repo: str, ref: str, out_dir: Path, label: str, log: Log) -> dict | None:
    url = f"https://codeload.github.com/{owner}/{repo}/tar.gz/{urllib.parse.quote(ref, safe='')}"
    log(f"baixando tarball {owner}/{repo}@{ref}")
    try:
        response = http_get(url, timeout=(15, 120), session=SESSION)
    except requests.RequestException as exc:
        log(f"falha no tarball: {exc}")
        return None
    if not response.ok or len(response.content) < 100:
        log(f"tarball HTTP {response.status_code}")
        return None
    dest = out_dir / label
    dest.mkdir(parents=True, exist_ok=True)
    archive_path = out_dir / f"{label}.tar.gz"
    archive_path.write_bytes(response.content)
    files = _safe_extract_tar(response.content, dest)
    log(f"tarball salvo: {human_bytes(len(response.content))}, {files} arquivos extraidos em {dest.name}")
    return {"ref": ref, "url": url, "bytes": len(response.content), "files": files, "dir": str(dest.name)}


# ------------------------------------------------------------------ GitHub
def op_github_recover(source: str, out_dir: Path, log: Log, options: dict | None = None) -> dict:
    options = options or {}
    parsed = parse_github(source)
    if not parsed:
        log("URL do GitHub invalida: informe https://github.com/dono/repo")
        return _ok({"ok": False, "summary": "URL do GitHub invalida", "stats": {}}, log)
    owner, repo = parsed
    token = options.get("token") or os.environ.get("GITHUB_TOKEN", "")
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    out_dir.mkdir(parents=True, exist_ok=True)
    result: dict = {"source": source, "owner": owner, "repo": repo, "token": bool(token),
                    "exists": False, "forks": [], "downloads": [], "notes": []}
    log(f"GitHub: {owner}/{repo} (token={'sim' if token else 'nao'})")

    status = 0
    meta = None
    try:
        response, meta = http_json(f"https://api.github.com/repos/{owner}/{repo}", session=API_SESSION, headers=headers)
        status = response.status_code
    except requests.RequestException as exc:
        log(f"API GitHub indisponivel: {exc}")

    if status == 200 and isinstance(meta, dict):
        result["exists"] = True
        result["meta"] = {k: meta.get(k) for k in (
            "full_name", "html_url", "description", "default_branch", "fork", "archived", "size",
            "forks_count", "stargazers_count", "pushed_at", "created_at", "updated_at", "clone_url", "homepage")}
        log(f"repositorio existe: branch={meta.get('default_branch')} forks={meta.get('forks_count')} "
            f"pushed={meta.get('pushed_at')}")
        branch = meta.get("default_branch") or "main"
        download = _download_tarball(owner, repo, branch, out_dir, f"{slugify(owner)}-{slugify(repo)}", log)
        if download:
            result["downloads"].append(download)
        # README e metadados para consulta rapida
        write_json(out_dir / "github-meta.json", result["meta"])
        if token and options.get("clone_mirror", True):
            code, output = run_cmd(["git", "clone", "--mirror", f"https://github.com/{owner}/{repo}.git",
                                    str(out_dir / "repo.git")], log, timeout=300)
            log(f"clone mirror rc={code}")
            result["clone_mirror"] = code == 0
            if code != 0:
                log(output[-500:])
    elif status == 404:
        log("repositorio retorna 404 (apagado, renomeado ou privado). Tentando forks e arquivos...")
        result["notes"].append("repositorio 404 no momento da consulta")
        forks = []
        for suffix in (f"forks?per_page=100&sort=newest",):
            try:
                fresp, fdata = http_json(f"https://api.github.com/repos/{owner}/{repo}/{suffix}",
                                         headers=headers, session=API_SESSION)
                log(f"GET forks -> HTTP {fresp.status_code}")
                if fresp.status_code == 200 and isinstance(fdata, list):
                    forks = fdata
            except requests.RequestException as exc:
                log(f"consulta de forks falhou: {exc}")
        forks = sorted(forks, key=lambda f: f.get("pushed_at") or "", reverse=True)
        log(f"forks encontrados: {len(forks)}")
        for fork in forks[: int(options.get("max_forks", 6))]:
            f_owner = (fork.get("owner") or {}).get("login")
            f_name = fork.get("name") or repo
            if not f_owner:
                continue
            entry = {"owner": f_owner, "repo": f_name, "html_url": fork.get("html_url"),
                     "pushed_at": fork.get("pushed_at"), "default_branch": fork.get("default_branch") or "main",
                     "size": fork.get("size")}
            added = False
            for candidate in (f"{f_owner}/{f_name}", f"{f_owner}/{repo}"):
                download = _download_tarball(candidate.split("/")[0], candidate.split("/")[1],
                                             entry["default_branch"], out_dir / "forks",
                                             f"{slugify(f_owner)}-{slugify(repo)}", log)
                if download:
                    entry["download"] = download
                    added = True
                    break
            result["forks"].append(entry)
            if added:
                result["downloads"].append(entry["download"])
        # busca por commits em repositorios irmaos, se a API permitir
        try:
            sresp, sdata = http_json(
                f"https://api.github.com/search/repositories?q={urllib.parse.quote(repo)}+in:name+fork:true&per_page=10",
                headers=headers, session=API_SESSION)
            if sresp.status_code == 200 and isinstance(sdata, dict):
                result["name_search"] = [{"full_name": i.get("full_name"), "pushed_at": i.get("pushed_at")}
                                         for i in sdata.get("items", [])[:10]]
                log(f"busca por nome: {len(result['name_search'])} repositorios parecidos")
        except requests.RequestException:
            pass
        result["notes"].append(
            "GitHub restaura repositorios apagados por ate 90 dias via suporte (conta dona ou org): "
            "https://support.github.com/contact?tags=restore-deleted-repository")
    else:
        log(f"API GitHub retornou HTTP {status}")
        result["notes"].append(f"API GitHub HTTP {status}")

    # Software Heritage sempre como segunda fonte, principalmente se 404 ou sem download
    if not result["downloads"]:
        log("sem download direto no GitHub; acionando Software Heritage...")
        swh_out = out_dir / "swh"
        swh = op_swh_recover(f"https://github.com/{owner}/{repo}", swh_out, log, {"timeout": options.get("swh_timeout", 150)})
        result["swh"] = {"ok": swh.get("ok"), "stats": swh.get("stats"), "dir": str(swh_out.relative_to(out_dir))}
    else:
        # ainda consulta metadados do SWH (rapido) para registrar snapshot
        try:
            resp = http_get("https://archive.softwareheritage.org/api/1/origin/search/"
                            + urllib.parse.quote(f"https://github.com/{owner}/{repo}", safe="") + "/?limit=3",
                            timeout=(10, 30), headers={"User-Agent": "recovery-arsenal/1.1", "Accept": "application/json"})
            if resp.ok:
                data = resp.json()
                result["swh_origins"] = [{"url": i.get("url"), "snapshot_id": i.get("snapshot_id"),
                                          "nb_visits": i.get("nb_visits")} for i in data[:3]]
                log(f"Software Heritage: {len(result['swh_origins'])} origem(ns) arquivada(s)")
        except (requests.RequestException, ValueError):
            pass

    write_json(out_dir / "github-recovery.json", result)
    lines = [
        f"# Recuperacao GitHub - {owner}/{repo}", "",
        f"- Data: {now_iso()}", f"- Existe agora: {'sim' if result['exists'] else 'nao'}",
        f"- Token GitHub: {'sim' if token else 'nao (limite anonimo de 60 req/h)'}",
        f"- Downloads: {len(result['downloads'])}", f"- Forks consultados: {len(result['forks'])}", "",
        "## Downloads", *[f"- {d.get('url')} ({d.get('files')} arquivos, {human_bytes(d.get('bytes', 0))})"
                           for d in result["downloads"]],
        "", "## Forks", *[f"- {f.get('owner')}/{f.get('repo')} push={f.get('pushed_at')} url={f.get('html_url')}"
                          for f in result["forks"]],
        "", "## Notas", *[f"- {n}" for n in result["notes"]],
        "", "## Restauracao oficial", "- Repositorios apagados podem ser restaurados pelo GitHub em ate 90 dias:",
        "  https://support.github.com/contact?tags=restore-deleted-repository", "",
    ]
    write_text(out_dir / "github-recovery.md", "\n".join(lines))
    summary = {"ok": bool(result["downloads"]) or result["exists"],
               "summary": f"{owner}/{repo}: existe={result['exists']}, downloads={len(result['downloads'])}, forks={len(result['forks'])}",
               "stats": {"downloads": len(result["downloads"]), "forks": len(result["forks"])},
               "outputs": [str(out_dir / "github-recovery.json")]}
    return _ok(summary, log)


# ------------------------------------------------------------------ Software Heritage
def _swh_origin_candidates(source: str) -> list[str]:
    parsed = parse_github(source)
    if parsed:
        owner, repo = parsed
        clean = f"https://github.com/{owner}/{repo}"
        return [clean, clean + "/", clean + ".git"]
    url = source.strip()
    if url.endswith(".git"):
        url = url[:-4]
    url = url.rstrip("/")
    return [url, url + "/", url + ".git"]


def op_swh_recover(source: str, out_dir: Path, log: Log, options: dict | None = None) -> dict:
    options = options or {}
    out_dir.mkdir(parents=True, exist_ok=True)
    token = options.get("token") or os.environ.get("SWH_TOKEN", "")
    api_headers = {"User-Agent": "recovery-arsenal/1.1", "Accept": "application/json"}
    if token:
        api_headers["Authorization"] = f"Bearer {token}"
    candidates = _swh_origin_candidates(source)
    log(f"Software Heritage: consultando {candidates[0]}")
    origin = None
    for candidate in candidates:
        url = "https://archive.softwareheritage.org/api/1/origin/search/" + urllib.parse.quote(candidate, safe="") + "/?limit=5"
        try:
            response = http_get(url, timeout=(10, 35), headers=api_headers)
            if response.status_code == 200:
                data = response.json()
                if isinstance(data, list) and data:
                    origin = next((i for i in data if i.get("has_visits")), data[0])
                    log(f"origem encontrada: {origin.get('url')} visitas={origin.get('nb_visits')}")
                    break
                log(f"sem ocorrencias para {candidate}")
            else:
                log(f"origin/search HTTP {response.status_code}")
        except (requests.RequestException, ValueError) as exc:
            log(f"origin/search falhou: {exc}")

    result: dict = {"source": source, "candidates": candidates, "found": False, "vault": None, "download": None}
    if not origin:
        log("nada arquivado no Software Heritage para esta origem")
        write_json(out_dir / "swh-recovery.json", result)
        return _ok({"ok": False, "summary": "origem ausente no Software Heritage", "stats": {}}, log)

    result["found"] = True
    origin_url = origin.get("url") or candidates[0]
    encoded = urllib.parse.quote(origin_url, safe="")
    result["origin"] = origin
    visits = []
    snapshot_id = origin.get("snapshot_id")
    try:
        vresp = http_get(f"https://archive.softwareheritage.org/api/1/origin/{encoded}/visits/?limit=30",
                         timeout=(10, 40), headers=api_headers)
        if vresp.status_code == 200:
            visits = vresp.json()
            log(f"visitas arquivadas: {len(visits)}")
            dated = [v for v in visits if v.get("visit") and v.get("date")]
            if dated:
                latest = max(dated, key=lambda v: str(v.get("date")))
                snapshot_id = latest.get("snapshot") or snapshot_id
                log(f"ultima visita: {latest.get('date')} snapshot={snapshot_id}")
    except (requests.RequestException, ValueError) as exc:
        log(f"visits falhou: {exc}")
    result["visits"] = [{"date": v.get("date"), "type": v.get("type"), "visit": v.get("visit"),
                         "snapshot": v.get("snapshot")} for v in visits[:30]]

    if not snapshot_id:
        write_json(out_dir / "swh-recovery.json", result)
        return _ok({"ok": True, "summary": "origem arquivada, porem sem snapshot", "stats": {"visits": len(visits)}}, log)

    snapshot_swhid = snapshot_id if snapshot_id.startswith("swh:") else f"swh:1:snp:{snapshot_id}"
    try:
        sresp = http_get(f"https://archive.softwareheritage.org/api/1/snapshot/{snapshot_id}/",
                         timeout=(10, 40), headers=api_headers)
        if sresp.status_code == 200:
            snap = sresp.json()
            write_json(out_dir / "snapshot.json", snap)
            branches = [k for k in (snap.get("branches") or {}).keys() if k]
            log(f"snapshot possui {len(branches)} referencias (ex.: {', '.join(branches[:4])})")
            result["branches"] = branches[:40]
    except (requests.RequestException, ValueError) as exc:
        log(f"snapshot falhou: {exc}")

    vault_swhid = snapshot_swhid
    vault_headers = dict(api_headers)
    if token:
        vault_headers["Authorization"] = f"Bearer {token}"

    def cook(kind: str, swhid: str, wait: int) -> dict | None:
        base = f"https://archive.softwareheritage.org/api/1/vault/{kind}/{swhid}/"
        try:
            post = requests.post(base, headers=vault_headers, timeout=(10, 40))
            log(f"vault {kind} cook -> HTTP {post.status_code}")
            if post.status_code not in (200, 201, 202):
                log((post.text or "")[:300])
                return None
            info = post.json()
            deadline = time.time() + wait
            while time.time() < deadline:
                status = info.get("status")
                if status == "done":
                    fetch_url = info.get("fetch_url") or (base + "raw/")
                    if fetch_url.startswith("/"):
                        fetch_url = "https://archive.softwareheritage.org" + fetch_url
                    log(f"vault {kind} pronto; baixando {fetch_url}")
                    dl = http_get(fetch_url, timeout=(15, 300), headers=vault_headers)
                    if dl.ok and len(dl.content) > 100:
                        return {"kind": kind, "swhid": swhid, "bytes": len(dl.content), "data": dl.content,
                                "fetch_url": fetch_url}
                    log(f"download do vault HTTP {dl.status_code}")
                    return None
                if status == "failed":
                    log(f"vault {kind} falhou: {info.get('progress_message')}")
                    return None
                log(f"vault {kind}: {status} - {info.get('progress_message') or 'aguardando'}")
                time.sleep(min(8, max(2, deadline - time.time())))
                poll = http_get(base, timeout=(10, 30), headers=vault_headers)
                if not poll.ok:
                    log(f"poll HTTP {poll.status_code}")
                    return None
                info = poll.json()
        except (requests.RequestException, ValueError) as exc:
            log(f"vault {kind} erro: {exc}")
            return None
        log(f"vault {kind}: tempo de espera esgotado (pedido continua registrado no SWH)")
        return None

    cooked = cook("flat", vault_swhid, int(options.get("timeout", 90)))
    if not cooked and token:
        cooked = cook("git-bare", vault_swhid, int(options.get("timeout", 90)))
    elif not cooked and not token:
        log("vault git-bare exige SWH_TOKEN; tentando flat apenas")

    if cooked:
        result["vault"] = {k: v for k, v in cooked.items() if k != "data"}
        data = cooked["data"]
        try:
            is_zip = data[:2] == b"PK"
            if is_zip:
                files = _safe_extract_zip(data, out_dir / "snapshot")
                suffix = "zip"
            else:
                files = _safe_extract_tar(data, out_dir / "snapshot")
                suffix = "tar.gz"
            archive_path = out_dir / f"swh-snapshot.{suffix}"
            archive_path.write_bytes(data)
            result["download"] = {"bytes": len(data), "files": files, "archive": archive_path.name}
            log(f"snapshot extraido: {files} arquivos ({human_bytes(len(data))})")
        except (tarfile.TarError, zipfile.BadZipFile, OSError) as exc:
            log(f"falha ao extrair snapshot: {exc}")
            (out_dir / "swh-snapshot.bin").write_bytes(data)

    write_json(out_dir / "swh-recovery.json", result)
    lines = [
        "# Software Heritage - recuperacao", "",
        f"- Origem: {origin_url}", f"- Encontrado: sim", f"- Snapshot: {vault_swhid}",
        f"- Visitas: {len(visits)}", f"- Vault: {(result.get('vault') or {}).get('status', 'nao concluido')}",
        f"- Download: {result.get('download') or 'nenhum'}", "",
        "## Ramos no snapshot", *[f"- {b}" for b in result.get("branches", [])[:40]], "",
    ]
    write_text(out_dir / "swh-recovery.md", "\n".join(lines))
    summary = {"ok": bool(result.get("download")) or result.get("found", False),
               "summary": f"SWH: arquivado={result['found']}, download={'sim' if result.get('download') else 'nao'}",
               "stats": {"visits": len(visits), "branches": len(result.get("branches", [])),
                         "files": (result.get("download") or {}).get("files", 0)}}
    return _ok(summary, log)


# ------------------------------------------------------------------ mirror / captura
def op_mirror_site(source: str, out_dir: Path, log: Log, options: dict | None = None) -> dict:
    options = options or {}
    base = normalize_url(source)
    host = url_host(base)
    max_pages = int(options.get("max_pages", 20))
    max_assets = int(options.get("max_assets", 220))
    max_bytes = int(options.get("max_bytes", 150 * 1024 * 1024))
    out_dir.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers.update({"User-Agent": UA, "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8"})
    base_host = urllib.parse.urlparse(base).netloc.lower()
    queue: list[tuple[str, str]] = [(base, "page")]
    seen: set[str] = set()
    manifest: list[dict] = []
    errors: list[str] = []
    total_bytes = 0
    pages = 0
    assets = 0
    log(f"espelhando {base} (paginas<={max_pages}, assets<={max_assets}, limite={human_bytes(max_bytes)})")

    while queue and total_bytes < max_bytes and (pages < max_pages or assets < max_assets):
        url, kind = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)
        if kind == "page" and pages >= max_pages:
            continue
        if kind == "asset" and assets >= max_assets:
            continue
        try:
            response = session.get(url, timeout=(10, 40), stream=True)
        except requests.RequestException as exc:
            errors.append(f"{url}: {exc}")
            continue
        content_type = response.headers.get("Content-Type", "")
        if response.status_code >= 400:
            errors.append(f"{url}: HTTP {response.status_code}")
            response.close()
            continue
        data = bytearray()
        for chunk in response.iter_content(64 * 1024):
            data.extend(chunk)
            if len(data) + total_bytes > max_bytes:
                break
        response.close()
        if len(data) + total_bytes > max_bytes:
            errors.append(f"{url}: limite de bytes atingido")
            continue
        content = bytes(data)
        rel = mirror_filename(url)
        if kind == "page":
            is_html = "html" in content_type.lower() or b"<html" in content[:2048].lower() or not Path(rel).suffix
            if is_html:
                rel = rel.with_suffix(".html") if rel.suffix in ("", ".php") else rel
        target = out_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        total_bytes += len(content)
        manifest.append({"url": url, "file": str(rel).replace("\\", "/"), "status": response.status_code,
                         "content_type": content_type, "bytes": len(content), "sha256": sha256_bytes(content)})
        if kind == "page":
            pages += 1
        else:
            assets += 1
        # analisa paginas e CSS atras de mais recursos
        text = None
        if "html" in content_type.lower() or b"<html" in content[:2048].lower() or url == base:
            text = content.decode("utf-8", "replace")
        elif "css" in content_type.lower() or url.lower().split("?")[0].endswith(".css"):
            text = content.decode("utf-8", "replace")
        if text is not None:
            new_pages, new_assets = extract_links_from_html(text, url)
            for link in new_pages:
                link_host = urllib.parse.urlparse(link).netloc.lower()
                if link_host in (base_host, base_host.replace("www.", "")) or link_host.endswith("." + base_host.replace("www.", "")):
                    if link not in seen and pages + len([q for q in queue if q[1] == "page"]) < max_pages:
                        queue.append((link, "page"))
            for link in new_assets:
                if link not in seen and assets + len([q for q in queue if q[1] == "asset"]) < max_assets:
                    # assets de terceiros entram se forem fonte/estilo/script ou imagem; limita a 40% do total
                    queue.append((link, "asset"))
        if len(manifest) % 25 == 0:
            log(f"  {len(manifest)} arquivos, {human_bytes(total_bytes)}...")

    write_json(out_dir / "mirror.json", {"base": base, "files": manifest, "errors": errors,
                                          "bytes": total_bytes, "pages": pages, "assets": assets})
    log(f"espelho: {pages} paginas, {assets} assets, {human_bytes(total_bytes)}, {len(errors)} erros")
    return {"ok": len(manifest) > 0, "summary": f"espelho {host}: {len(manifest)} arquivos ({human_bytes(total_bytes)})",
            "stats": {"pages": pages, "assets": assets, "files": len(manifest), "bytes": total_bytes, "errors": len(errors)},
            "outputs": [str(out_dir / "mirror.json")]}


def _op_singlefile(url: str, out_file: Path, log: Log, timeout: int = 200) -> bool:
    script = node_bin("singlefile")
    browser = browser_path()
    node = node_path(True)
    if not script or not node:
        log("SingleFile CLI nao instalado")
        return False
    if not browser:
        log("Chrome/Edge nao encontrado para o SingleFile")
        return False
    out_file.parent.mkdir(parents=True, exist_ok=True)
    code, output = run_cmd([node, str(script), "--browser-executable-path", browser,
                            "--browser-headless", "true", "--browser-load-max-time", "45000",
                            "--browser-capture-max-time", "45000", "--browser-wait-delay", "2000",
                            url, str(out_file)], log, timeout=timeout)
    ok = out_file.exists() and out_file.stat().st_size > 500
    log(f"SingleFile: {'ok' if ok else 'falhou'} ({human_bytes(out_file.stat().st_size) if out_file.exists() else '0 B'})")
    if not ok and output:
        log(output[-400:])
    return ok


def _op_monolith(url: str, out_file: Path, log: Log, timeout: int = 120) -> bool:
    mono = find_monolith()
    if not mono:
        log("Monolith nao instalado (H:\\recovery-tools\\bin\\monolith.exe)")
        return False
    out_file.parent.mkdir(parents=True, exist_ok=True)
    code, output = run_cmd([mono, "-I", "-E", "utf-8", "-e", url, "-o", str(out_file)], log, timeout=timeout)
    ok = out_file.exists() and out_file.stat().st_size > 500
    log(f"Monolith: {'ok' if ok else 'falhou'} ({human_bytes(out_file.stat().st_size) if out_file.exists() else '0 B'})")
    if not ok and output:
        log(output[-400:])
    return ok


def op_capture_page(source: str, out_dir: Path, log: Log, options: dict | None = None) -> dict:
    """Captura a pagina viva com SingleFile (HTML autocontido) e Monolith."""
    options = options or {}
    url = normalize_url(source)
    out_dir.mkdir(parents=True, exist_ok=True)
    results = {}
    log(f"captura de pagina viva: {url}")
    results["singlefile"] = _op_singlefile(url, out_dir / "singlefile" / "index.html", log)
    results["monolith"] = _op_monolith(url, out_dir / "monolith" / "index.html", log)
    write_json(out_dir / "capture-page.json", {"url": url, "at": now_iso(), **results})
    ok = any(results.values())
    return _ok({"ok": ok, "summary": f"captura: {', '.join(k for k, v in results.items() if v) or 'nada'}",
                "stats": {k: int(v) for k, v in results.items()}}, log)


# ------------------------------------------------------------------ Wayback / Common Crawl / urlscan / crt.sh
def _wayback_cdx(host: str, log: Log, limit: int = 300) -> list[dict]:
    rows: list[dict] = []
    params = {"url": f"{host}/*", "output": "json", "filter": "statuscode:200",
              "collapse": "urlkey", "limit": str(limit),
              "fl": "timestamp,original,mimetype,statuscode,digest,length"}
    try:
        response = http_get("https://web.archive.org/cdx/search/cdx", params=params, timeout=(15, 45),
                            headers={"User-Agent": "recovery-arsenal/1.1", "Accept": "application/json"})
        log(f"Wayback CDX -> HTTP {response.status_code} ({len(response.content)} bytes)")
        if response.ok and response.text.strip().startswith("["):
            data = response.json()
            if data and isinstance(data[0], list):
                header = data[0]
                for row in data[1:]:
                    rows.append(dict(zip(header, row)))
    except (requests.RequestException, ValueError) as exc:
        log(f"Wayback CDX falhou: {exc}")
    if not rows:
        # fallback: URL raiz exata
        params["url"] = host
        try:
            response = http_get("https://web.archive.org/cdx/search/cdx", params=params, timeout=(15, 45),
                                headers={"User-Agent": "recovery-arsenal/1.1"})
            if response.ok and response.text.strip().startswith("["):
                data = response.json()
                if data and isinstance(data[0], list):
                    header = data[0]
                    rows = [dict(zip(header, row)) for row in data[1:]]
        except (requests.RequestException, ValueError):
            pass
    return rows


def _wayback_run(host: str, url: str, out_dir: Path, log: Log, options: dict) -> dict:
    rows = _wayback_cdx(host, log, limit=int(options.get("limit", 300)))
    wb_dir = out_dir / "wayback"
    wb_dir.mkdir(parents=True, exist_ok=True)
    write_json(wb_dir / "cdx.json", rows)
    log(f"Wayback: {len(rows)} URLs unicas arquivadas")
    downloaded = 0
    total = 0
    max_downloads = int(options.get("download", 10))
    max_bytes = int(options.get("max_bytes", 60 * 1024 * 1024))
    picked = [r for r in rows if "text/html" in (r.get("mimetype") or "")][:max_downloads]
    for row in picked:
        original = row.get("original") or ""
        ts = row.get("timestamp") or ""
        if not original or not ts:
            continue
        snap_url = f"https://web.archive.org/web/{ts}id_/{original}"
        try:
            response = http_get(snap_url, timeout=(15, 45))
        except requests.RequestException as exc:
            log(f"  wayback falhou ({original}): {exc}")
            continue
        if not response.ok or len(response.content) < 100:
            continue
        rel = safe_relpath(urllib.parse.urlparse(original).path.strip("/") or "index.html")
        if not rel.suffix:
            rel = rel / "index.html"
        target = wb_dir / "pages" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(response.content)
        downloaded += 1
        total += len(response.content)
        if total >= max_bytes:
            break
    log(f"Wayback: {downloaded} paginas baixadas ({human_bytes(total)})")
    # tambem tenta a raiz do site em versao id_ (HTML sem barra do archive)
    return {"rows": len(rows), "downloaded": downloaded, "bytes": total}


def _commoncrawl_run(host: str, out_dir: Path, log: Log, options: dict) -> dict:
    cc_dir = out_dir / "commoncrawl"
    cc_dir.mkdir(parents=True, exist_ok=True)
    try:
        cresp, coll = http_get("https://index.commoncrawl.org/collinfo.json", timeout=(10, 40)).json(), None
    except (requests.RequestException, ValueError) as exc:
        log(f"Common Crawl indisponivel: {exc}")
        return {"indexes": 0, "records": 0, "downloaded": 0}
    try:
        coll = cresp if isinstance(cresp, list) else []
    except Exception:  # noqa: BLE001
        coll = []
    if not coll:
        log("Common Crawl: lista de indices vazia")
        return {"indexes": 0, "records": 0, "downloaded": 0}
    log(f"Common Crawl: {len(coll)} indices, ultimo={coll[0].get('id')}")
    downloaded = 0
    records_total = 0
    for index in coll[: int(options.get("indexes", 2))]:
        index_id = index.get("id")
        if not index_id:
            continue
        try:
            response = http_get(f"https://index.commoncrawl.org/{index_id}-index",
                                params={"url": f"{host}/*", "output": "json", "limit": "15"},
                                timeout=(15, 40))
            if not response.ok:
                log(f"  {index_id}: HTTP {response.status_code}")
                continue
            lines = [line for line in response.text.splitlines() if line.strip().startswith("{")]
            write_json(cc_dir / f"{index_id}-index.json", [json.loads(line) for line in lines])
            records_total += len(lines)
            log(f"  {index_id}: {len(lines)} registros")
            for line in lines[:2]:
                record = json.loads(line)
                filename = record.get("filename")
                offset = record.get("offset")
                length = record.get("length")
                if not filename or offset is None or length is None:
                    continue
                try:
                    start = int(offset)
                    end = start + int(length) - 1
                    warc = http_get(f"https://data.commoncrawl.org/{filename}",
                                    headers={"Range": f"bytes={start}-{end}", "User-Agent": "recovery-arsenal/1.1"},
                                    timeout=(20, 90))
                    if not warc.ok or len(warc.content) < 100:
                        continue
                    raw = warc.content
                    if raw[:2] == b"\x1f\x8b":
                        try:
                            raw = gzip.decompress(raw)
                        except OSError:
                            pass
                    # WARC headers -> HTTP headers -> corpo
                    if raw.startswith(b"WARC/"):
                        parts = raw.split(b"\r\n\r\n", 2)
                        http_blob = parts[1] if len(parts) > 1 else b""
                        body = parts[2] if len(parts) > 2 else b""
                        if http_blob.lower().startswith(b"http/") and b"content-encoding: gzip" in http_blob.lower():
                            try:
                                body = gzip.decompress(body)
                            except OSError:
                                pass
                    else:
                        body = raw
                    target = cc_dir / f"{index_id}-{record.get('timestamp', 'snap')}-{downloaded}.html"
                    target.write_bytes(body)
                    downloaded += 1
                    log(f"  WARC salvo: {target.name} ({human_bytes(len(body))})")
                except (requests.RequestException, ValueError, OSError) as exc:
                    log(f"  WARC falhou: {exc}")
        except (requests.RequestException, ValueError) as exc:
            log(f"  {index_id} falhou: {exc}")
    return {"indexes": min(len(coll), int(options.get("indexes", 2))), "records": records_total, "downloaded": downloaded}


def _urlscan_run(host: str, out_dir: Path, log: Log) -> dict:
    us_dir = out_dir / "urlscan"
    us_dir.mkdir(parents=True, exist_ok=True)
    try:
        response, data = http_json(f"https://urlscan.io/api/v1/search/?q=domain:{urllib.parse.quote(host)}&size=100")
        if not response.ok or not isinstance(data, dict):
            log(f"urlscan HTTP {response.status_code}")
            return {"results": 0, "saved": 0}
        results = data.get("results") or []
        write_json(us_dir / "search.json", results)
        log(f"urlscan: {len(results)} varreduras para {host}")
        saved = 0
        for item in results[:5]:
            uuid = item.get("_id") or (item.get("task") or {}).get("uuid")
            if not uuid:
                continue
            try:
                rresp, rdata = http_json(f"https://urlscan.io/api/v1/result/{uuid}/")
                if rresp.ok and isinstance(rdata, dict):
                    write_json(us_dir / f"result-{uuid}.json", rdata)
                    saved += 1
            except (requests.RequestException, ValueError):
                continue
        return {"results": len(results), "saved": saved}
    except (requests.RequestException, ValueError) as exc:
        log(f"urlscan falhou: {exc}")
        return {"results": 0, "saved": 0}


def _crt_run(host: str, out_dir: Path, log: Log) -> dict:
    crt_dir = out_dir / "crt"
    crt_dir.mkdir(parents=True, exist_ok=True)
    host_base = host.split(":")[0]
    names: set[str] = set()
    sources: dict[str, int] = {}
    # 1) crt.sh (Certificate Transparency) - instavel as vezes; duas tentativas
    for attempt in (1, 2):
        try:
            response = http_get(f"https://crt.sh/?q=%25.{urllib.parse.quote(host_base)}&output=json",
                                timeout=(15, 40), headers={"User-Agent": "recovery-arsenal/1.1", "Accept": "application/json"})
            if not response.ok:
                log(f"crt.sh HTTP {response.status_code} (tentativa {attempt}; instavel)")
                continue
            data = response.json()
            crt_names: set[str] = set()
            for row in (data if isinstance(data, list) else []):
                for name in str(row.get("name_value", "")).splitlines():
                    name = name.strip().lower().lstrip("*.")
                    if name and " " not in name:
                        crt_names.add(name)
            names |= crt_names
            sources["crt.sh"] = len(crt_names)
            write_json(crt_dir / "crt.json", data)
            log(f"crt.sh: {len(crt_names)} subdominios")
            break
        except (requests.RequestException, ValueError) as exc:
            log(f"crt.sh falhou (tentativa {attempt}): {exc}")
    # 2) AlienVault OTX passive DNS (sem chave)
    try:
        otx = http_get(f"https://otx.alienvault.com/api/v1/indicators/domain/{urllib.parse.quote(host_base)}/passive_dns",
                       timeout=(10, 30), headers={"User-Agent": "recovery-arsenal/1.1", "Accept": "application/json"})
        if otx.ok:
            payload = otx.json()
            otx_names = {str(item.get("hostname", "")).strip().lower().rstrip(".") for item in payload.get("passive_dns", [])
                         if item.get("hostname")}
            otx_names = {n for n in otx_names if n}
            names |= otx_names
            sources["otx"] = len(otx_names)
            write_json(crt_dir / "otx.json", payload)
            log(f"otx passive dns: {len(otx_names)} subdominios")
        else:
            log(f"otx passive dns HTTP {otx.status_code}")
    except (requests.RequestException, ValueError) as exc:
        log(f"otx passive dns falhou: {exc}")
    # 3) HackerTarget hostsearch (sem chave; limite diario gratuito)
    try:
        ht = http_get(f"https://api.hackertarget.com/hostsearch/?q={urllib.parse.quote(host_base)}", timeout=(10, 25))
        if ht.ok and "error" not in ht.text[:80].lower() and "," in ht.text:
            ht_names = {line.split(",", 1)[0].strip().lower() for line in ht.text.splitlines() if "," in line}
            ht_names = {n for n in ht_names if n}
            names |= ht_names
            sources["hackertarget"] = len(ht_names)
            write_text(crt_dir / "hackertarget.txt", ht.text)
            log(f"hackertarget: {len(ht_names)} subdominios")
        else:
            log(f"hackertarget: sem dados (HTTP {ht.status_code})")
    except requests.RequestException as exc:
        log(f"hackertarget falhou: {exc}")
    write_text(crt_dir / "subdomains.txt", "\n".join(sorted(names)) + ("\n" if names else ""))
    if names:
        log(f"subdominios totais: {len(names)} ({', '.join(f'{k}={v}' for k, v in sources.items())})")
    return {"names": len(names), "sources": sources}


def op_web_rescue(source: str, out_dir: Path, log: Log, options: dict | None = None) -> dict:
    options = options or {}
    url = normalize_url(source)
    host = url_host(url)
    out_dir.mkdir(parents=True, exist_ok=True)
    log(f"RESGATE WEB completo de {url}")
    stats: dict[str, int] = {}

    log("== 1/7 Wayback Machine ==")
    wb = _wayback_run(host, url, out_dir, log, options)
    stats.update({"wayback_urls": wb["rows"], "wayback_pages": wb["downloaded"]})

    log("== 2/7 Common Crawl ==")
    cc = _commoncrawl_run(host, out_dir, log, options)
    stats.update({"cc_records": cc["records"], "cc_pages": cc["downloaded"]})

    log("== 3/7 urlscan.io ==")
    us = _urlscan_run(host, out_dir, log)
    stats.update({"urlscan_results": us["results"]})

    log("== 4/7 crt.sh ==")
    crt = _crt_run(host, out_dir, log)
    stats["subdomains"] = crt["names"]

    log("== 5/7 SingleFile (pagina viva autocontida) ==")
    sf_ok = _op_singlefile(url, out_dir / "singlefile" / "index.html", log)
    stats["singlefile"] = int(sf_ok)

    log("== 6/7 Monolith ==")
    mono_ok = _op_monolith(url, out_dir / "monolith" / "index.html", log)
    stats["monolith"] = int(mono_ok)

    log("== 7/7 ArchiveBox + Browsertrix + espelho de assets ==")
    archive_ok = False
    archivebox = options.get("archivebox_bin") or shutil.which("archivebox")
    if archivebox and options.get("archivebox", True):
        ab_dir = out_dir / "archivebox"
        ab_dir.mkdir(parents=True, exist_ok=True)
        code, _ = run_cmd([archivebox, "init"], log, cwd=ab_dir, timeout=180)
        if code == 0:
            code, _ = run_cmd([archivebox, "add", url], log, cwd=ab_dir, timeout=420)
            archive_ok = code == 0
        stats["archivebox"] = int(archive_ok)
    else:
        log("ArchiveBox nao instalado; camada dispensada (demais camadas cobrem o HTML)")

    if options.get("browsertrix", True):
        if docker_available():
            br_dir = out_dir / "browsertrix"
            br_dir.mkdir(parents=True, exist_ok=True)
            code, _ = run_cmd(["docker", "run", "--rm", "-v", f"{br_dir}:/crawls",
                               "webrecorder/browsertrix-crawler", "crawl", "--url", url,
                               "--collection", "site", "--output", "/crawls"], log, timeout=600)
            stats["browsertrix"] = int(code == 0)
        else:
            log("Browsertrix: Docker daemon offline nesta maquina; camada registrada como indisponivel")
            stats["browsertrix"] = 0

    mirror = op_mirror_site(url, out_dir / "mirror-run", log, {"max_pages": 12, "max_assets": 160,
                                                               "max_bytes": 80 * 1024 * 1024})
    stats.update({"mirror_files": mirror["stats"].get("files", 0), "mirror_bytes": mirror["stats"].get("bytes", 0)})
    # move o espelho para pasta previsivel sem apagar saidas anteriores
    mirror_src = out_dir / "mirror-run" / "mirror"
    mirror_dst = out_dir / "mirror"
    if mirror_src.exists() and not mirror_dst.exists():
        try:
            mirror_src.rename(mirror_dst)
        except OSError:
            pass
    leftover = out_dir / "mirror-run"
    if leftover.is_dir():
        try:
            leftover.rmdir()  # so remove se ficou vazia
        except OSError:
            pass

    ok = bool(wb["downloaded"] + cc["downloaded"] + sf_ok + mono_ok + mirror["stats"].get("files", 0))
    summary = {"ok": ok, "title": f"Resgate web - {host}",
               "summary": f"wayback={wb['downloaded']}, commoncrawl={cc['downloaded']}, singlefile={int(sf_ok)}, "
                          f"monolith={int(mono_ok)}, mirror={mirror['stats'].get('files', 0)}",
               "stats": stats, "at": now_iso()}
    write_json(out_dir / "web-rescue.json", summary)
    lines = [
        f"# Resgate web - {host}", "", f"- URL: {url}", f"- Data: {now_iso()}",
        f"- Wayback: {wb['rows']} URLs no CDX, {wb['downloaded']} paginas baixadas",
        f"- Common Crawl: {cc['records']} registros, {cc['downloaded']} paginas WARC",
        f"- urlscan.io: {us['results']} varreduras ({us['saved']} resultados salvos)",
        f"- crt.sh: {crt['names']} subdominios", f"- SingleFile: {'ok' if sf_ok else 'falhou'}",
        f"- Monolith: {'ok' if mono_ok else 'falhou'}",
        f"- Espelho: {mirror['stats'].get('pages', 0)} paginas, {mirror['stats'].get('assets', 0)} assets, "
        f"{human_bytes(mirror['stats'].get('bytes', 0))}",
        f"- ArchiveBox: {'ok' if archive_ok else 'nao executado'}",
        f"- Browsertrix: {'ok' if stats.get('browsertrix') else 'nao executado (Docker offline)'}", "",
        "## Arquivos principais", "- `wayback/pages/` paginas arquivadas", "- `commoncrawl/` registros WARC",
        "- `singlefile/index.html` copia autocontida", "- `monolith/index.html` copia MHTML-like",
        "- `mirror/` espelho de HTML/CSS/JS/imagens", "- `crt/subdomains.txt`", "",
    ]
    write_text(out_dir / "web-rescue.md", "\n".join(lines))
    return _ok(summary, log)


def op_commoncrawl(source: str, out_dir: Path, log: Log, options: dict | None = None) -> dict:
    options = options or {}
    url = normalize_url(source)
    host = url_host(url)
    out_dir.mkdir(parents=True, exist_ok=True)
    stats = _commoncrawl_run(host, out_dir, log, options)
    write_json(out_dir / "commoncrawl.json", {"host": host, **stats, "at": now_iso()})
    return _ok({"ok": stats["downloaded"] > 0 or stats["records"] > 0,
                "summary": f"Common Crawl: {stats['records']} registros, {stats['downloaded']} paginas",
                "stats": stats}, log)


def op_urlscan(source: str, out_dir: Path, log: Log, options: dict | None = None) -> dict:
    url = normalize_url(source)
    host = url_host(url)
    out_dir.mkdir(parents=True, exist_ok=True)
    stats = _urlscan_run(host, out_dir, log)
    write_json(out_dir / "urlscan.json", {"host": host, **stats, "at": now_iso()})
    return _ok({"ok": stats["results"] > 0, "summary": f"urlscan: {stats['results']} varreduras",
                "stats": stats}, log)


def op_subdomains(source: str, out_dir: Path, log: Log, options: dict | None = None) -> dict:
    url = normalize_url(source)
    host = url_host(url)
    out_dir.mkdir(parents=True, exist_ok=True)
    stats = _crt_run(host, out_dir, log)
    total = stats.get("names", 0)
    detail = ", ".join(f"{k}={v}" for k, v in (stats.get("sources") or {}).items())
    write_json(out_dir / "subdomains.json", {"host": host, **stats, "at": now_iso()})
    return _ok({"ok": total > 0, "summary": f"{total} subdominios de {host}" + (f" ({detail})" if detail else " (nenhuma fonte respondeu)"),
                "stats": {"names": total}}, log)


# ------------------------------------------------------------------ Deploy pull (Vercel / Netlify / Cloudflare / Firebase / Railway / Render)
def _deploy_headers(url: str, log: Log) -> tuple[dict, str]:
    try:
        response = http_get(url, timeout=(10, 30), headers={"Cache-Control": "no-cache"})
        headers = {k.lower(): v for k, v in response.headers.items()}
        interesting = {k: headers[k] for k in headers if k in (
            "server", "x-nf-request-id", "x-nf-server", "x-vercel-id", "x-vercel-cache", "cf-ray",
            "x-powered-by", "x-render-origin-server", "x-railway-edge", "fly-request-id", "via",
            "x-served-by", "x-cache", "x-amz-cf-id", "x-firebase") or k.startswith(("x-vercel", "x-nf", "x-railway", "x-render"))}
        body = response.text[:2_000_000]
        log(f"GET {url} -> HTTP {response.status_code}; headers de hospedagem: {interesting or 'nenhum'}")
        return interesting, body
    except requests.RequestException as exc:
        log(f"GET {url} falhou: {exc}")
        return {}, ""


def _detect_platform(url: str, headers: dict, body: str, out_dir: Path, log: Log) -> str:
    server = (headers.get("server") or "").lower()
    if "netlify" in server or "x-nf-request-id" in headers:
        return "netlify"
    if "vercel" in server or "x-vercel-id" in headers:
        return "vercel"
    if "cloudflare" in server or "cf-ray" in headers:
        return "cloudflare"
    if "x-render-origin-server" in headers or "render" in server:
        return "render"
    if "x-railway" in " ".join(headers.keys()):
        return "railway"
    # firebase hosting costuma servir __/firebase/init.json
    host = url_host(url)
    try:
        probe = http_get(f"https://{host}/__/firebase/init.json", timeout=(8, 15))
        if probe.ok and probe.text.strip().startswith("{"):
            return "firebase"
    except requests.RequestException:
        pass
    return "unknown"


def _netlify_pull(url: str, out_dir: Path, headers: dict, token: str, log: Log) -> dict:
    host = url_host(url)
    api = "https://api.netlify.com/api/v1"
    auth = {"Authorization": f"Bearer {token}"} if token else {}
    result: dict = {"platform": "netlify", "site": None, "deploys": [], "files": 0, "bytes": 0}
    if not token:
        log("Netlify: sem NETLIFY_AUTH_TOKEN; nao da para listar arquivos originais do deploy")
        return result
    try:
        site_resp = API_SESSION.get(f"{api}/sites/{urllib.parse.quote(host)}", headers=auth, timeout=(10, 40))
        log(f"Netlify site lookup -> HTTP {site_resp.status_code}")
        if site_resp.status_code != 200:
            return result
        site = site_resp.json()
        result["site"] = {k: site.get(k) for k in ("id", "name", "url", "custom_domain", "ssl_url", "admin_url")}
        write_json(out_dir / "netlify-site.json", site)
        deploys_resp = API_SESSION.get(f"{api}/sites/{site.get('id')}/deploys?per_page=10", headers=auth, timeout=(10, 40))
        if deploys_resp.ok and isinstance(deploys_resp.json(), list):
            result["deploys"] = [{"id": d.get("id"), "state": d.get("state"), "deploy_url": d.get("deploy_url"),
                                  "created_at": d.get("created_at"), "branch": d.get("branch")}
                                 for d in deploys_resp.json()]
            write_json(out_dir / "netlify-deploys.json", result["deploys"])
            log(f"Netlify: {len(result['deploys'])} deploys listados")
        files_resp = API_SESSION.get(f"{api}/sites/{site.get('id')}/files", headers=auth, timeout=(15, 60))
        log(f"Netlify files -> HTTP {files_resp.status_code}")
        if files_resp.ok and isinstance(files_resp.json(), list):
            entries = files_resp.json()
            write_json(out_dir / "netlify-files.json", entries)
            dest = out_dir / "netlify-original"
            max_files = 1500
            for entry in entries[:max_files]:
                path = entry.get("path") or ""
                if not path or path.endswith("/"):
                    continue
                rel = safe_relpath(path.lstrip("/"))
                target = dest / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                raw = API_SESSION.get(f"{api}/sites/{site.get('id')}/files/{urllib.parse.quote(path.lstrip('/'), safe='/')}",
                                      headers={**auth, "Content-Type": "application/vnd.bitballoon.v1.raw"},
                                      timeout=(15, 90))
                if raw.ok and raw.content:
                    target.write_bytes(raw.content)
                    result["files"] += 1
                    result["bytes"] += len(raw.content)
                if result["bytes"] > 350 * 1024 * 1024:
                    break
            log(f"Netlify: {result['files']} arquivos originais baixados ({human_bytes(result['bytes'])})")
    except (requests.RequestException, ValueError) as exc:
        log(f"Netlify API falhou: {exc}")
    return result


def _vercel_pull(url: str, out_dir: Path, headers: dict, token: str, log: Log) -> dict:
    host = url_host(url)
    result: dict = {"platform": "vercel", "source": False, "files": 0, "bytes": 0}
    if not token:
        log("Vercel: sem VERCEL_TOKEN; source tree exige token (o mirror de build continua disponivel)")
        return result
    script = Path(r"H:\recovery-tools\vercel_source_downloader.py")
    if not script.exists():
        log("Vercel: vercel_source_downloader.py ausente em H:\\recovery-tools")
        return result
    py_exe, _ = find_python_tools()
    python = py_exe or shutil.which("python")
    if not python:
        log("Vercel: nenhum interpretador Python encontrado para o downloader")
        return result
    env = {"VERCEL_TOKEN": token}
    # tenta pelo dominio como pista de deploy e deixa o script resolver o restante
    file_id = re.sub(r"-\d+\.vercel\.app$", "", host)
    deploy = os.environ.get("VERCEL_DEPLOYMENT") or "latest"
    cmd = [python, str(script), token, "--deployment", deploy, "--output", str(out_dir / "vercel-source"),
           "--concurrency", "6"]
    if os.environ.get("VERCEL_PROJECT"):
        cmd += ["--project", os.environ["VERCEL_PROJECT"]]
    code, output = run_cmd(cmd, log, timeout=420, env=env, stdin_text="\n\n\n\n")
    result["returncode"] = code
    root = out_dir / "vercel-source"
    files = [p for p in root.rglob("*") if p.is_file()] if root.exists() else []
    result["files"] = len(files)
    result["bytes"] = sum(p.stat().st_size for p in files)
    result["source"] = bool(files)
    if output:
        tail = output.strip().splitlines()[-8:]
        for line in tail:
            log("  " + line[:200])
    log(f"Vercel source: {result['files']} arquivos ({human_bytes(result['bytes'])})")
    return result


def op_deploy_pull(source: str, out_dir: Path, log: Log, options: dict | None = None) -> dict:
    url = normalize_url(source)
    host = url_host(url)
    out_dir.mkdir(parents=True, exist_ok=True)
    log(f"DEPLOY PULL de {url}")
    headers, body = _deploy_headers(url, log)
    platform = _detect_platform(url, headers, body, out_dir, log)
    log(f"plataforma detectada: {platform}")
    token_netlify = options.get("netlify_token") or os.environ.get("NETLIFY_AUTH_TOKEN", "")
    token_vercel = options.get("vercel_token") or os.environ.get("VERCEL_TOKEN", "")
    result: dict = {"url": url, "host": host, "platform": platform, "headers": headers, "at": now_iso()}

    if platform == "netlify":
        result["netlify"] = _netlify_pull(url, out_dir, headers, token_netlify, log)
    elif platform == "vercel":
        result["vercel"] = _vercel_pull(url, out_dir, headers, token_vercel, log)
    elif platform == "cloudflare":
        log("Cloudflare Pages: API de deployments exige CLOUDFLARE_API_TOKEN; build publico sera espelhado")
        token_cf = os.environ.get("CLOUDFLARE_API_TOKEN", "")
        if token_cf and os.environ.get("CLOUDFLARE_ACCOUNT_ID"):
            try:
                acc = os.environ["CLOUDFLARE_ACCOUNT_ID"]
                project = host.split(".")[0]
                api = f"https://api.cloudflare.com/client/v4/accounts/{acc}/pages/projects/{project}/deployments"
                resp = API_SESSION.get(api, headers={"Authorization": f"Bearer {token_cf}"}, timeout=(10, 40))
                log(f"Cloudflare API -> HTTP {resp.status_code}")
                if resp.ok:
                    write_json(out_dir / "cloudflare-deployments.json", resp.json())
            except requests.RequestException as exc:
                log(f"Cloudflare API falhou: {exc}")
    elif platform == "firebase":
        for probe_name, probe_path in (("firebase-init.json", "/__/firebase/init.json"),
                                       ("firebase-init.js", "/__/firebase/init.js"),
                                       ("firebase-hosting.json", "/__/firebase/init.json?hosting=true")):
            try:
                probe = http_get(f"https://{host}{probe_path}", timeout=(8, 20))
                if probe.ok:
                    (out_dir / probe_name).write_bytes(probe.content)
                    log(f"Firebase: {probe_path} salvo ({len(probe.content)} bytes)")
            except requests.RequestException:
                pass
    elif platform in ("railway", "render"):
        log(f"{platform}: copia publica sera espelhada; origem do deploy nao exposta sem credencial")

    # tenta URLs antigas de preview/deploy do Vercel e Netlify quando o host e o padrao
    if platform == "vercel":
        result["vercel_preview_hint"] = f"https://{host}"
    # captura headers do deploy e caminhos de infraestrutura conhecidos
    meta_paths = ["/robots.txt", "/sitemap.xml", "/manifest.json", "/.well-known/security.txt",
                  "/_redirects", "/_headers", "/vercel.json", "/netlify.toml", "/build-manifest.json"]
    meta_dir = out_dir / "deploy-meta"
    meta_dir.mkdir(parents=True, exist_ok=True)
    for path in meta_paths:
        try:
            resp = http_get(f"https://{host}{path}", timeout=(6, 15))
            if resp.ok and len(resp.content) > 2 and "text/html" not in resp.headers.get("Content-Type", "").lower():
                (meta_dir / safe_relpath(path.lstrip("/"))).write_bytes(resp.content)
                log(f"meta: {path} salvo ({len(resp.content)} bytes)")
        except requests.RequestException:
            continue

    mirror = op_mirror_site(url, out_dir / "mirror-run", log, {"max_pages": 25, "max_assets": 250,
                                                               "max_bytes": 200 * 1024 * 1024})
    result["mirror"] = mirror["stats"]
    # copia/renomeia o espelho para pasta estavel sem sobrescrever execucoes antigas
    src_dir = out_dir / "mirror-run" / "mirror"
    dst_dir = out_dir / "mirror"
    if src_dir.exists() and not dst_dir.exists():
        try:
            src_dir.rename(dst_dir)
        except OSError:
            pass

    write_json(out_dir / "deploy-pull.json", result)
    extra = ""
    if platform == "netlify":
        extra = f"- Netlify arquivos originais: {(result.get('netlify') or {}).get('files', 0)}"
    elif platform == "vercel":
        extra = f"- Vercel source: {(result.get('vercel') or {}).get('files', 0)} arquivos"
    lines = [
        f"# Deploy pull - {host}", "", f"- URL: {url}", f"- Plataforma: {platform}", f"- Data: {now_iso()}",
        f"- Headers: `{json.dumps(headers, ensure_ascii=False)}`",
        f"- Mirror (build publico): {mirror['stats'].get('pages', 0)} paginas, "
        f"{mirror['stats'].get('assets', 0)} assets, {human_bytes(mirror['stats'].get('bytes', 0))}",
        extra,
        "", "## Observacoes",
        "- O ZIP/arquivos de deploy do Netlify/Vercel e o build do site; para o codigo-fonte completo use GitHub/SWH e o code_recon.",
        "- Sem token, o Studio ainda espelha todo o build publico e guarda os cabecalhos que identificam a plataforma.", "",
    ]
    write_text(out_dir / "deploy-pull.md", "\n".join(lines))
    ok = mirror["stats"].get("files", 0) > 0
    summary = {"ok": ok, "title": f"Deploy pull - {host}",
               "summary": f"{platform}: mirror={mirror['stats'].get('files', 0)} arquivos"
                          + (f", netlify={result['netlify'].get('files', 0)}" if platform == "netlify" else "")
                          + (f", vercel={result['vercel'].get('files', 0)}" if platform == "vercel" else ""),
               "stats": {"platform": platform, "mirror_files": mirror["stats"].get("files", 0),
                         "mirror_bytes": mirror["stats"].get("bytes", 0)}}
    return _ok(summary, log)

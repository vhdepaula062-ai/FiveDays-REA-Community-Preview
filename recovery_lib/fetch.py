"""Download de artefatos/portable builds a partir de links.

Suporta links diretos, paginas de download, GitHub Releases, Google Drive, Dropbox,
OneDrive/SharePoint, MediaFire, SourceForge e paginas com links de artefatos.
Mega e WeTransfer nao sao suportados diretamente (exigem JS/AES no cliente): o log
orienta baixar manualmente e usar o arquivo/pasta local.
"""
from __future__ import annotations

import hashlib
import html as html_lib
import os
import re
import time
import urllib.parse
from pathlib import Path

import requests

from .core import API_UA, Log, UA, human_bytes, now_iso, safe_relpath, write_json, write_text

DOWNLOAD_EXTS = {
    ".exe", ".msi", ".msix", ".dmg", ".pkg", ".zip", ".7z", ".rar", ".tar", ".gz", ".tgz",
    ".bz2", ".xz", ".iso", ".img", ".apk", ".xapk", ".aab", ".ipa", ".jar", ".war", ".ear",
    ".asar", ".nupkg", ".whl", ".deb", ".rpm", ".appimage", ".cab", ".vsix", ".crx", ".xpi",
    ".bin", ".run",
}
KNOWN_HOSTS = (
    "drive.google.com", "drive.usercontent.google.com", "docs.google.com", "dropbox.com",
    "dropboxusercontent.com", "1drv.ms", "onedrive.live.com", "sharepoint.com", "mediafire.com",
    "sourceforge.net", "github.com", "objects.githubusercontent.com", "gitlab.com", "bitbucket.org",
    "mega.nz", "mega.co.nz", "wetransfer.com", "we.tl",
)
PAGE_LINK_HOSTS = (
    "drive.google.com", "drive.usercontent.google.com", "docs.google.com", "dropbox.com",
    "dropboxusercontent.com", "1drv.ms", "onedrive.live.com", "sharepoint.com", "mediafire.com",
    "mega.nz", "mega.co.nz", "wetransfer.com", "sourceforge.net", "downloads.sourceforge.net",
)
CONTENT_TYPE_EXT = {
    "application/x-msdownload": ".exe", "application/x-msdos-program": ".exe", "application/vnd.microsoft.portable-executable": ".exe",
    "application/zip": ".zip", "application/x-zip-compressed": ".zip", "application/x-7z-compressed": ".7z",
    "application/x-rar-compressed": ".rar", "application/vnd.rar": ".rar", "application/x-msi": ".msi",
    "application/vnd.microsoft.portable-executable": ".exe", "application/x-apple-diskimage": ".dmg",
    "application/java-archive": ".jar", "application/vnd.android.package-archive": ".apk",
    "application/gzip": ".gz", "application/x-tar": ".tar",
}


def _fail(message: str, log: Log, state: str | None = None) -> dict:
    log(f"RESULTADO: falhou - {message}")
    return {"ok": False, "title": "Baixar artefato (link)", "summary": message,
            "stats": {"files": 0, "bytes": 0}, "state": state or "fail"}


def _ext_from_url(url: str) -> str:
    path = urllib.parse.urlparse(url).path.lower()
    for ext in sorted(DOWNLOAD_EXTS, key=len, reverse=True):
        if path.endswith(ext):
            return ext
    return ""


def _is_artifact_url(url: str) -> bool:
    parsed = urllib.parse.urlparse(url)
    if _ext_from_url(url):
        return True
    host = parsed.netloc.lower()
    path = parsed.path.lower()
    if "github.com" in host and "/releases/download/" in path:
        return True
    return False


def _is_known_host(url: str) -> bool:
    host = urllib.parse.urlparse(url).netloc.lower()
    return any(host == h or host.endswith("." + h) for h in KNOWN_HOSTS)


def _clean_filename(name: str) -> str:
    name = html_lib.unescape(name or "").strip().strip('"').strip("'")
    name = name.replace("\\", "/").split("/")[-1]
    name = re.sub(r"[\x00-\x1f<>:\"|?*]", "_", name).strip(". ")
    if not name:
        return ""
    try:
        rel = safe_relpath(name)
        cleaned = "_".join(rel.parts)
    except ValueError:
        cleaned = re.sub(r"[^\w.\- ()\[\]]+", "_", name)[:180]
    return cleaned[:180] or "artifact.bin"


def _filename_from_disposition(value: str) -> str:
    if not value:
        return ""
    match = re.search(r"filename\*\s*=\s*(?:UTF-8'')?([^;]+)", value, re.I)
    if match:
        return urllib.parse.unquote(match.group(1).strip().strip('"'))
    match = re.search(r'filename\s*=\s*"([^"]+)"', value, re.I)
    if match:
        return match.group(1)
    match = re.search(r"filename\s*=\s*([^;]+)", value, re.I)
    return match.group(1).strip().strip('"') if match else ""


def _free_target(out_dir: Path, name: str) -> Path:
    target = out_dir / name
    if not target.exists():
        return target
    stem, suffix = target.stem, target.suffix
    counter = 1
    while (out_dir / f"{stem}-{counter}{suffix}").exists():
        counter += 1
    return out_dir / f"{stem}-{counter}{suffix}"


def _is_html_bytes(data: bytes) -> bool:
    head = data[:1024].lstrip().lower()
    return head.startswith(b"<!doctype html") or head.startswith(b"<html") or b"<head>" in head[:400] or head.startswith(b"<meta") or head.startswith(b"<script")


def _download(session: requests.Session, url: str, out_dir: Path, log: Log, options: dict,
              headers: dict | None = None, referer: str | None = None) -> dict | None:
    """Baixa uma URL. Retorna registro do arquivo, {'_html': ...} se veio pagina HTML, ou None."""
    max_bytes = int(float(options.get("max_mb", 1024)) * 1024 * 1024)
    request_headers = {"Accept": "*/*"}
    if referer:
        request_headers["Referer"] = referer
    if headers:
        request_headers.update(headers)
    try:
        response = session.get(url, stream=True, allow_redirects=True, timeout=(15, 90), headers=request_headers)
    except requests.RequestException as exc:
        log(f"  falhou GET {url[:120]}: {exc}")
        return None
    try:
        if response.status_code >= 400:
            log(f"  HTTP {response.status_code} em {url[:120]}")
            return None
        final_url = response.url
        content_type = (response.headers.get("Content-Type") or "").lower()
        if "text/html" in content_type or "application/xhtml" in content_type:
            text = response.text[:2_000_000] if "text" in content_type else response.content[:2_000_000].decode("utf-8", "replace")
            return {"_html": True, "text": text, "url": final_url, "status": response.status_code}
        disposition = response.headers.get("Content-Disposition") or ""
        name = _clean_filename(_filename_from_disposition(disposition))
        if not name:
            path_name = urllib.parse.unquote(urllib.parse.urlparse(final_url).path.rstrip("/").split("/")[-1])
            name = _clean_filename(path_name)
        if not name or "." not in name:
            ext = CONTENT_TYPE_EXT.get(content_type.split(";")[0].strip(), "") or _ext_from_url(final_url) or _ext_from_url(url)
            name = (name or "artifact") + (ext or ".bin")
        target = _free_target(out_dir, name)
        part = target.with_name(target.name + ".part")
        digest = hashlib.sha256()
        total = 0
        started = time.time()
        last_log = started
        first = True
        with part.open("wb") as handle:
            for chunk in response.iter_content(256 * 1024):
                if not chunk:
                    continue
                if first:
                    first = False
                    if "text/" not in content_type and _is_html_bytes(chunk):
                        handle.close()
                        try:
                            rest = response.raw.read(1_500_000) or b""
                        except Exception:  # noqa: BLE001
                            rest = b""
                        try:
                            part.unlink()
                        except OSError:
                            pass
                        text = (chunk + rest).decode("utf-8", "replace")
                        return {"_html": True, "text": text[:2_000_000], "url": final_url, "status": response.status_code}
                total += len(chunk)
                if total > max_bytes:
                    handle.close()
                    try:
                        part.unlink()
                    except OSError:
                        pass
                    log(f"  {name}: limite de {human_bytes(max_bytes)} excedido; download cancelado")
                    return None
                handle.write(chunk)
                digest.update(chunk)
                now = time.time()
                if total >= 8 * 1024 * 1024 and now - last_log >= 3.0:
                    last_log = now
                    log(f"  baixando {target.name}: {human_bytes(total)}...")
        if total == 0:
            try:
                part.unlink()
            except OSError:
                pass
            log(f"  {url[:120]}: resposta vazia")
            return None
        if target.exists():
            target = _free_target(out_dir, target.name)
        part.replace(target)
        log(f"  salvo: {target.name} ({human_bytes(total)})")
        return {"url": url, "final_url": final_url, "file": target.name, "bytes": total,
                "sha256": digest.hexdigest(), "content_type": content_type, "status": response.status_code}
    except requests.RequestException as exc:
        log(f"  erro baixando {url[:120]}: {exc}")
        return None
    finally:
        response.close()


def _page_links(base_url: str, html: str) -> list[str]:
    found: list[str] = []

    def add(candidate: str) -> None:
        candidate = html_lib.unescape(candidate or "").strip()
        if not candidate or candidate.startswith(("javascript:", "mailto:", "data:", "#")):
            return
        full = urllib.parse.urljoin(base_url, candidate)
        parsed = urllib.parse.urlparse(full)
        if parsed.scheme not in ("http", "https"):
            return
        host = parsed.netloc.lower()
        known = any(host == h or host.endswith("." + h) for h in PAGE_LINK_HOSTS)
        if known and host.endswith("sourceforge.net") and not parsed.path.lower().endswith("/download"):
            known = False
        if _is_artifact_url(full) or known:
            if full not in found:
                found.append(full)

    for candidate in re.findall(r'href\s*=\s*["\']([^"\']+)["\']', html, re.I):
        add(candidate)
    for candidate in re.findall(r'content\s*=\s*["\'][^"\']*url=([^"\';]+)', html, re.I):
        add(candidate)
    for match in re.finditer(r'(https?://[^\s"\'<>]+)', html):
        candidate = match.group(1).rstrip(".,);")
        if _is_artifact_url(candidate):
            add(candidate)
    return found[:10]


def _drive_id(url: str) -> str:
    for pattern in (r"/file/d/([\w-]{10,})", r"/folders/([\w-]{10,})", r"[?&]id=([\w-]{10,})"):
        match = re.search(pattern, url)
        if match:
            return match.group(1)
    return ""


def _drive_confirm_url(html: str, base_url: str) -> str | None:
    form = re.search(r'<form[^>]+action=["\']([^"\']+)["\'][^>]*>(.*?)</form>', html, re.I | re.S)
    if not form:
        return None
    action = html_lib.unescape(form.group(1))
    params: dict[str, str] = {}
    for name, value in re.findall(r'<input[^>]+name=["\']([^"\']+)["\'][^>]*value=["\']([^"\']*)["\']', form.group(2), re.I):
        params[html_lib.unescape(name)] = html_lib.unescape(value)
    if not params:
        return None
    separator = "&" if "?" in action else "?"
    return urllib.parse.urljoin(base_url, action) + separator + urllib.parse.urlencode(params)


def _fetch_drive(session, url, out_dir, log, options, headers, results, visited, depth) -> None:
    gid = _drive_id(url)
    if not gid:
        log(f"  Google Drive: nao consegui extrair o id do arquivo de {url[:100]}")
        return
    candidates = [f"https://drive.usercontent.google.com/download?id={gid}&export=download&confirm=t",
                  f"https://drive.google.com/uc?export=download&confirm=t&id={gid}"]
    for candidate in candidates:
        log(f"  Google Drive id={gid}: tentando {urllib.parse.urlparse(candidate).netloc}")
        got = _download(session, candidate, out_dir, log, options, headers)
        if got is None:
            continue
        if got.get("_html"):
            confirm = _drive_confirm_url(got.get("text", ""), got.get("url", candidate))
            if confirm:
                log("  Google Drive: formulario de confirmacao encontrado; reenviando")
                got = _download(session, confirm, out_dir, log, options, headers)
        if got and not got.get("_html"):
            results.append(got)
            return
        if got and got.get("_html"):
            log("  Google Drive devolveu HTML (arquivo sem permissao publica, pasta ou confirmacao mudou)")
    log("  Google Drive: falhou (verifique se o link esta como 'qualquer pessoa com o link')")


def _download_rewrite(url: str, host: str) -> list[str]:
    parsed = urllib.parse.urlparse(url)
    query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
    if "dropbox.com" in host:
        query["dl"] = ["1"]
    elif "1drv.ms" in host or "onedrive.live.com" in host or "sharepoint.com" in host:
        query["download"] = ["1"]
    else:
        return [url]
    pairs: list[tuple[str, str]] = []
    for key, values in query.items():
        for value in values:
            pairs.append((key, value))
    return [urllib.parse.urlunparse(parsed._replace(query=urllib.parse.urlencode(pairs)))]


def _github_token(options: dict) -> dict:
    token = str(options.get("token") or options.get("github_token") or os.environ.get("GITHUB_TOKEN") or "").strip()
    if token:
        return {"Authorization": f"Bearer {token}", "X-GitHub-Api-Version": "2022-11-28"}
    return {"X-GitHub-Api-Version": "2022-11-28"}


def _fetch_github(session, url, out_dir, log, options, results, visited) -> bool:
    parsed = urllib.parse.urlparse(url)
    parts = [p for p in parsed.path.split("/") if p]
    if len(parts) < 2:
        return False
    owner, repo = parts[0], parts[1]
    headers = _github_token(options)
    asset_urls: list[str] = []
    if "/releases/download/" in parsed.path:
        asset_urls = [url]
    else:
        api = f"https://api.github.com/repos/{owner}/{repo}/releases"
        if len(parts) >= 4 and parts[2] == "releases" and parts[3] == "tag" and len(parts) >= 5:
            api = f"https://api.github.com/repos/{owner}/{repo}/releases/tags/{parts[4]}"
        else:
            api = f"https://api.github.com/repos/{owner}/{repo}/releases/latest"
        try:
            response = session.get(api, headers={**headers, "Accept": "application/vnd.github+json"}, timeout=(15, 40))
        except requests.RequestException as exc:
            log(f"  GitHub API falhou: {exc}")
            return False
        if response.status_code == 200:
            release = response.json()
            assets = release.get("assets") or []
            log(f"  GitHub release {release.get('tag_name', '?')}: {len(assets)} assets")
            asset_urls = [a.get("browser_download_url") for a in assets if a.get("browser_download_url")]
        elif response.status_code == 404:
            log(f"  GitHub: repositorio/release nao encontrado ({owner}/{repo})")
            return False
        else:
            log(f"  GitHub API HTTP {response.status_code}")
            return False
    if not asset_urls:
        log("  GitHub: release sem assets baixaveis")
        return False
    max_files = int(options.get("max_files", 2))
    for asset_url in asset_urls[:max_files]:
        got = _download(session, asset_url, out_dir, log, options, headers)
        if got and not got.get("_html"):
            results.append(got)
        elif got and got.get("_html"):
            log(f"  GitHub asset {asset_url.split('/')[-1]}: recebeu HTML (asset privado? informe token)")
    return bool(results)


def _fetch_url(session: requests.Session, url: str, out_dir: Path, log: Log, options: dict,
               results: list[dict], visited: set[str], depth: int, headers: dict | None = None) -> None:
    if len(results) >= int(options.get("max_files", 2)) or depth > 2:
        return
    url = html_lib.unescape(url.strip())
    if url in visited:
        return
    visited.add(url)
    parsed = urllib.parse.urlparse(url)
    host = parsed.netloc.lower()
    log(f"analisando link: {url[:160]}")
    if "mega.nz" in host or "mega.co.nz" in host:
        log("  Mega nao e suportado diretamente (a chave fica no fragmento e exige AES no cliente). Baixe manualmente e use o arquivo/pasta local.")
        return
    if "wetransfer.com" in host or "we.tl" in host:
        log("  WeTransfer exige sessao/JS: baixe manualmente e use o arquivo/pasta local.")
        return
    if "drive.google.com" in host or "drive.usercontent.google.com" in host or "docs.google.com" in host:
        _fetch_drive(session, url, out_dir, log, options, headers, results, visited, depth)
        return
    if host == "github.com" or host == "www.github.com":
        if _fetch_github(session, url, out_dir, log, options, results, visited):
            return
        if "/releases/download/" in parsed.path:
            return
    if "dropbox.com" in host or "1drv.ms" in host or "onedrive.live.com" in host or "sharepoint.com" in host:
        for candidate in _download_rewrite(url, host):
            got = _download(session, candidate, out_dir, log, options, headers)
            if got and not got.get("_html"):
                results.append(got)
                return
            if got and got.get("_html") and depth < 2:
                links = _page_links(got.get("url", candidate), got.get("text", ""))
                hrefs = [l for l in links if l != url and ("download" in l.lower() or _is_artifact_url(l))]
                for link in hrefs[:3]:
                    _fetch_url(session, link, out_dir, log, options, results, visited, depth + 1, headers)
                return
        log("  Dropbox/OneDrive: nao foi possivel baixar (verifique compartilhamento publico)")
        return
    if "mediafire.com" in host:
        try:
            page = session.get(url, timeout=(15, 40))
        except requests.RequestException as exc:
            log(f"  MediaFire falhou: {exc}")
            return
        match = re.search(r'href\s*=\s*["\'](https://download[^"\']*mediafire[^"\']*)["\']', page.text, re.I)
        if not match:
            match = re.search(r'href\s*=\s*["\'](https?://[^"\']*mediafire[^"\']*\.(?:zip|rar|7z|exe)[^"\']*)["\']', page.text, re.I)
        if match:
            direct = html_lib.unescape(match.group(1))
            log(f"  MediaFire: link direto encontrado")
            got = _download(session, direct, out_dir, log, options, headers, referer=page.url)
            if got and not got.get("_html"):
                results.append(got)
            return
        log("  MediaFire: botao de download nao encontrado na pagina")
        return
    # tentativa direta (links diretos, SourceForge, GitLab, S3, CDNs e paginas)
    got = _download(session, url, out_dir, log, options, headers)
    if got is None:
        return
    if not got.get("_html"):
        results.append(got)
        return
    if depth >= 2:
        return
    links = _page_links(got.get("url", url), got.get("text", ""))
    if not links:
        log("  pagina comum (HTML sem links de artefato)")
        return
    log(f"  pagina HTML: {len(links)} link(s) candidato(s)")
    for link in links:
        if len(results) >= int(options.get("max_files", 2)):
            break
        if link == url:
            continue
        _fetch_url(session, link, out_dir, log, options, results, visited, depth + 1, headers)


def op_artifact_fetch(source: str, out_dir: Path, log: Log, options: dict | None = None) -> dict:
    options = options or {}
    source = (source or "").strip()
    out_dir.mkdir(parents=True, exist_ok=True)
    if not re.match(r"^https?://", source, re.I):
        return _fail("a origem nao e uma URL http(s); use o arquivo/pasta local como alvo", log, "local")
    log(f"BAIXAR ARTEFATO: {source}")
    opts = {"max_mb": float(options.get("max_mb", 1536) or 1536),
            "max_files": max(1, int(options.get("max_files", 2) or 3))}
    session = requests.Session()
    session.headers.update({"User-Agent": UA, "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
                            "Accept": "*/*"})
    results: list[dict] = []
    visited: set[str] = set()
    try:
        _fetch_url(session, source, out_dir, log, opts, results, visited, 0)
    except Exception as exc:  # noqa: BLE001 - falha vira resumo
        log(f"erro no download: {exc}")
    # remove duplicados exatos (mesmo sha256)
    unique: list[dict] = []
    seen_hashes: set[str] = set()
    for record in results:
        if record["sha256"] in seen_hashes:
            try:
                (out_dir / record["file"]).unlink()
            except OSError:
                pass
            continue
        seen_hashes.add(record["sha256"])
        unique.append(record)
    ok = bool(unique)
    total = sum(r["bytes"] for r in unique)
    payload = {"ok": ok, "source": source, "downloads": unique, "at": now_iso()}
    write_json(out_dir / "artifact-fetch.json", payload)
    lines = [f"# Download de artefato - {source}", "", f"- Data: {now_iso()}",
             f"- Resultado: {'ok' if ok else 'nenhum artefato baixado'}", ""]
    if ok:
        lines += ["## Arquivos baixados", ""]
        for record in unique:
            host = urllib.parse.urlparse(record.get("final_url") or record.get("url", "")).netloc
            lines += [f"- `{record['file']}` - {human_bytes(record['bytes'])} - origem: {host}",
                      f"  - URL final: {record.get('final_url', '')}",
                      f"  - sha256: `{record['sha256']}`"]
    else:
        lines += ["Nenhum arquivo binario foi baixado. Motivos comuns: pagina comum sem link de artefato,",
                  "link privado/expirado, Mega/WeTransfer (baixe manualmente e use o arquivo/pasta local).", ""]
    write_text(out_dir / "artifact-fetch.md", "\n".join(lines))
    if ok:
        names = ", ".join(f"{r['file']} ({human_bytes(r['bytes'])})" for r in unique)
        summary = f"baixado: {names}"
        log(f"RESULTADO: ok - {summary}")
        return {"ok": True, "title": f"Baixar artefato - {urllib.parse.urlparse(source).netloc}",
                "summary": summary, "stats": {"files": len(unique), "bytes": total},
                "outputs": [str(out_dir / "artifact-fetch.json")]}
    message = "nenhum artefato baixavel encontrado (pagina comum, link privado ou hospedagem nao suportada)"
    log(f"RESULTADO: falhou - {message}")
    return {"ok": False, "title": f"Baixar artefato - {urllib.parse.urlparse(source).netloc}",
            "summary": message, "stats": {"files": 0, "bytes": 0}, "state": "offline",
            "outputs": [str(out_dir / "artifact-fetch.md")]}

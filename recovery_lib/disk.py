# Python 3.13 | recovery_lib/disk.py | recuperacao local: git, historico de editores, lixeira, navegador, recentes, backups
# Tudo aqui e somente leitura no disco do usuario: copias e provas vao para out_dir.
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import struct
import subprocess
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from .core import Log, human_bytes, now_iso, safe_relpath, slugify, write_json, write_text

SKIP_SCAN_DIRS = {
    "node_modules", ".venv", "venv", "env", "__pycache__", ".git", ".hg", ".svn", "dist", "build",
    ".next", ".nuxt", ".cache", ".parcel-cache", ".turbo", "AppData", "Windows", "Program Files",
    "Program Files (x86)", "$Recycle.Bin", "System Volume Information", "OneDriveTemp", "Temp",
}
MANIFESTS = ("package.json", "pyproject.toml", "requirements.txt", "Cargo.toml", "go.mod", "composer.json",
             "Gemfile", "pubspec.yaml", "pom.xml", "build.gradle", "build.gradle.kts", "Makefile")
BACKUP_RE = re.compile(r"(\.(bak|orig|old|save|autosave|backup|copy|tmp|swp|swo)$)|(~$)|(^#.*#$)", re.I)


def _ok(summary: dict, log: Log) -> dict:
    log(f"RESULTADO: {'ok' if summary.get('ok') else 'falhou'} - {summary.get('summary', '')}")
    if summary.get("stats"):
        log("metricas: " + ", ".join(f"{k}={v}" for k, v in summary["stats"].items()))
    return summary


# ------------------------------------------------------------------ git (somente leitura)
def _git_exe() -> str | None:
    for candidate in (shutil.which("git"), r"C:\Program Files\Git\cmd\git.exe",
                      r"C:\Program Files\Git\bin\git.exe"):
        if candidate and Path(candidate).exists():
            return candidate
    return None


def _git_env() -> dict:
    env = os.environ.copy()
    env["GIT_OPTIONAL_LOCKS"] = "0"
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["LC_ALL"] = "C"
    return env


def _git_text(args: list[str], timeout: int = 60) -> tuple[int, str]:
    exe = _git_exe()
    if not exe:
        return 127, ""
    try:
        result = subprocess.run([exe, *args], capture_output=True, text=True, encoding="utf-8",
                                errors="replace", timeout=timeout, env=_git_env())
        return result.returncode, (result.stdout or "") + (result.stderr or "")
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, str(exc)


def _git_bytes(args: list[str], timeout: int = 30, max_bytes: int = 2 * 1024 * 1024) -> bytes | None:
    exe = _git_exe()
    if not exe:
        return None
    try:
        result = subprocess.run([exe, *args], capture_output=True, timeout=timeout, env=_git_env())
    except (OSError, subprocess.SubprocessError):
        return None
    blob = result.stdout or b""
    if result.returncode != 0 or not blob or len(blob) > max_bytes:
        return None
    return blob


def _git_repo_info(repo: Path, out_dir: Path, log: Log, budget: dict, options: dict) -> dict:
    slug = slugify(repo.name) + "-" + hashlib.sha1(str(repo).encode("utf-8")).hexdigest()[:6]
    info: dict = {"path": str(repo), "slug": slug, "remotes": [], "branches": [], "reflog": [],
                  "stashes": [], "unreachable": [], "unreachable_commits": [], "extracted": [],
                  "extracted_bytes": 0}
    rc, out = _git_text(["-C", str(repo), "remote", "-v"], 20)
    info["remotes"] = [line.strip() for line in out.splitlines() if line.strip()][:6]
    rc, out = _git_text(["-C", str(repo), "branch", "-a", "--format=%(refname:short) %(objectname:short) %(committerdate:iso-strict) %(subject)"], 30)
    info["branches"] = [line for line in out.splitlines() if line.strip()][:40]
    rc, out = _git_text(["-C", str(repo), "log", "-g", "--all", "--date=iso-strict",
                         "--pretty=format:%H%x09%gd%x09%ad%x09%s", "-n", "40"], 45)
    info["reflog"] = [line for line in out.splitlines() if "\t" in line][:40]
    rc, out = _git_text(["-C", str(repo), "stash", "list", "--date=iso-strict",
                         "--pretty=format:%H%x09%gd%x09%ad%x09%s"], 30)
    info["stashes"] = [line for line in out.splitlines() if "\t" in line][:20]
    rc, out = _git_text(["-C", str(repo), "fsck", "--unreachable", "--no-reflogs", "--dangling"], 150)
    commit_shas: list[str] = []
    for line in out.splitlines():
        match = re.match(r"(?:unreachable|dangling)\s+(commit|tree|blob)\s+([0-9a-f]{7,40})", line.strip())
        if not match:
            continue
        kind, sha = match.group(1), match.group(2)
        info["unreachable"].append({"type": kind, "sha": sha})
        if kind == "commit":
            commit_shas.append(sha)
    commit_shas = list(dict.fromkeys(commit_shas))[:12]
    log(f"git {repo.name}: {len(info['branches'])} ramos, {len(info['reflog'])} reflog, "
        f"{len(commit_shas)} commits inalcancaveis, {len(info['stashes'])} stashes")
    repo_budget = int(options.get("repo_extract_mb", 25)) * 1024 * 1024
    limit_bytes = int(options.get("max_file_mb", 2)) * 1024 * 1024

    def dump(sha: str, label: str, file_list: list[str]) -> None:
        nonlocal repo_budget
        for rel in file_list[:24]:
            if repo_budget <= 0 or budget["left"] <= 0:
                return
            if any(part in ("node_modules", ".git", ".venv", "__pycache__") for part in Path(rel).parts):
                continue
            blob = _git_bytes(["-C", str(repo), "show", f"{sha}:{rel}"], 25,
                              max_bytes=min(limit_bytes, budget["left"], repo_budget))
            if not blob:
                continue
            target = out_dir / "git-recovered" / slug / label / safe_relpath(rel)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(blob)
            repo_budget -= len(blob)
            budget["left"] -= len(blob)
            budget["used"] += len(blob)
            info["extracted"].append({"file": str(target.relative_to(out_dir)).replace("\\", "/"),
                                      "from": f"{label}:{rel}", "bytes": len(blob)})
            info["extracted_bytes"] += len(blob)

    for sha in commit_shas[: int(options.get("max_commits", 8))]:
        rc, meta = _git_text(["-C", str(repo), "show", "-s", "--date=iso-strict",
                              "--format=%H%x09%ad%x09%an%x09%s", sha], 20)
        meta_line = next((line for line in meta.splitlines() if line.strip()), "")
        rc, files_out = _git_text(["-C", str(repo), "diff-tree", "--no-commit-id", "--name-only",
                                   "-r", "--root", sha], 30)
        files = [f for f in files_out.splitlines() if f.strip()][:40]
        info["unreachable_commits"].append({"sha": sha, "meta": meta_line, "files": files[:40]})
        dump(sha, sha[:10], files)
    for line in info["stashes"][:3]:
        sha = line.split("\t")[0]
        if len(sha) < 7:
            continue
        rc, files_out = _git_text(["-C", str(repo), "show", "--pretty=format:", "--name-only", sha], 30)
        files = [f for f in files_out.splitlines() if f.strip() and "\t" not in f][:30]
        dump(sha, "stash-" + sha[:10], files)
    if info["extracted"]:
        log(f"  git {repo.name}: {len(info['extracted'])} arquivos recuperados ({human_bytes(info['extracted_bytes'])})")
    dest = out_dir / "git-repos" / f"{slug}.json"
    write_json(dest, info)
    return info


def _scan_roots(roots: list[Path], out_dir: Path, log: Log, options: dict) -> dict:
    result: dict = {"projects": [], "repos": [], "backups": [], "backups_copied": [], "dirs_visited": 0}
    deadline = time.time() + float(options.get("walk_seconds", 25))
    max_dirs = int(options.get("max_dirs", 25000))
    skip = SKIP_SCAN_DIRS - {"dist", "build"}  # projetos podem ter build; so pula libs pesadas
    visited = 0
    seen_repos: set[str] = set()
    seen_projects: set[str] = set()
    backups: list[dict] = []
    for root in roots:
        if not root.exists():
            continue
        root = root.resolve()
        base_depth = len(root.parts)
        stack = [root]
        while stack and visited < max_dirs and time.time() < deadline:
            current = stack.pop()
            visited += 1
            try:
                entries = list(os.scandir(current))
            except OSError:
                continue
            names = {e.name for e in entries}
            # repositorio git
            if ".git" in names and str(current) not in seen_repos:
                seen_repos.add(str(current))
                result["repos"].append(str(current))
            # projeto (manifestos)
            manifests = [m for m in MANIFESTS if m in names] + [
                e.name for e in entries if e.is_file() and e.name.endswith((".sln", ".csproj"))][:6]
            if manifests and str(current) not in seen_projects:
                seen_projects.add(str(current))
                newest = 0.0
                for name in manifests[:6]:
                    try:
                        newest = max(newest, (current / name).stat().st_mtime)
                    except OSError:
                        pass
                result["projects"].append({"name": current.name, "path": str(current), "manifests": manifests[:8],
                                           "mtime": datetime.fromtimestamp(newest, tz=timezone.utc).isoformat()
                                           if newest else None})
            for entry in entries:
                try:
                    if not entry.is_dir(follow_symlinks=False):
                        continue
                except OSError:
                    continue
                name = entry.name
                if name in skip or name.startswith(".git"):
                    continue
                child = Path(entry.path)
                if len(child.parts) - base_depth >= int(options.get("depth", 5)):
                    continue
                stack.append(child)
            if len(backups) < 600:
                for entry in entries:
                    try:
                        if not entry.is_file(follow_symlinks=False):
                            continue
                    except OSError:
                        continue
                    if BACKUP_RE.search(entry.name):
                        try:
                            st = entry.stat()
                        except OSError:
                            continue
                        backups.append({"path": entry.path, "bytes": st.st_size,
                                        "mtime": datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat()})
    result["dirs_visited"] = visited
    result["projects"].sort(key=lambda p: p.get("mtime") or "", reverse=True)
    result["projects"] = result["projects"][:400]
    result["repos"] = result["repos"][:60]
    backups.sort(key=lambda b: b.get("mtime") or "", reverse=True)
    # copia backups pequenos (texto/config) para a saida
    copy_budget = int(options.get("backup_copy_mb", 8)) * 1024 * 1024
    copied = 0
    for item in backups[:200]:
        if copied >= 40 or copy_budget <= 0:
            break
        path = Path(item["path"])
        if item["bytes"] > 2 * 1024 * 1024 or item["bytes"] > copy_budget:
            continue
        try:
            head = path.read_bytes()[:2048]
        except OSError:
            continue
        if b"\x00" in head and not path.suffix.lower() in (".bak", ".old"):
            continue
        rel = f"{slugify(str(path.parent.name))}-{safe_relpath(path.name).as_posix()}"
        dest = out_dir / "backups" / rel
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, dest)
        except OSError:
            continue
        copy_budget -= item["bytes"]
        copied += 1
        result["backups_copied"].append({"source": item["path"], "copy": str(dest.relative_to(out_dir)).replace("\\", "/"),
                                          "bytes": item["bytes"], "mtime": item["mtime"]})
    result["backups"] = backups[:300]
    log(f"pastas varridas: {visited} | projetos: {len(result['projects'])} | repos git: {len(result['repos'])} | "
        f"backups: {len(backups)} ({copied} copiados)")
    return result


# ------------------------------------------------------------------ historico de editores
def _scan_editor_history(out_dir: Path, log: Log, budget: dict, options: dict) -> dict:
    appdata = Path(os.environ.get("APPDATA", ""))
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    editors = [
        ("vscode", appdata / "Code" / "User"), ("vscode-insiders", appdata / "Code - Insiders" / "User"),
        ("cursor", appdata / "Cursor" / "User"), ("windsurf", appdata / "Windsurf" / "User"),
        ("vscodium", appdata / "VSCodium" / "User"), ("trae", appdata / "Trae" / "User"),
        ("kiro", appdata / "Kiro" / "User"), ("posstron", appdata / "Postman" / "User"),
    ]
    result: dict = {"editors": [], "resources": [], "recovered_files": 0, "recovered_bytes": 0,
                    "jetbrains_local_history": []}
    max_resources = int(options.get("history_resources", 1200))
    for name, user_dir in editors:
        if not user_dir.is_dir():
            continue
        entry = {"editor": name, "user_dir": str(user_dir), "history_resources": 0, "history_versions": 0,
                 "workspaces": [], "copied": 0, "bytes": 0, "state_db": (user_dir / "globalStorage" / "state.vscdb").is_file()}
        hist = user_dir / "History"
        if hist.is_dir():
            for folder in sorted(hist.iterdir()):
                if len(result["resources"]) >= max_resources:
                    break
                entries_file = folder / "entries.json"
                if not entries_file.is_file():
                    continue
                try:
                    data = json.loads(entries_file.read_text(encoding="utf-8", errors="replace"))
                except (OSError, ValueError):
                    continue
                resource = str(data.get("resource") or "")
                entries = sorted(data.get("entries") or [], key=lambda e: -(int(e.get("timestamp") or 0) if str(e.get("timestamp") or "0").replace(".", "", 1).isdigit() else 0))
                entry["history_resources"] += 1
                entry["history_versions"] += len(entries)
                original_path = resource
                relpath = folder.name + "/arquivo"
                try:
                    parsed = urllib.parse.urlparse(resource)
                    if parsed.scheme == "file":
                        original_path = urllib.request.url2pathname(parsed.path) if os.name == "nt" else parsed.path
                        relpath = urllib.parse.unquote(parsed.path.lstrip("/")) or relpath
                except (ValueError, OSError):
                    pass
                versions = []
                for item in entries[:10]:
                    ident = str(item.get("id") or "")
                    if not ident:
                        continue
                    source_file = folder / ident
                    if not source_file.is_file():
                        continue
                    try:
                        size = source_file.stat().st_size
                    except OSError:
                        continue
                    if size > 4 * 1024 * 1024 or size > budget["left"]:
                        continue
                    ts = item.get("timestamp") or 0
                    try:
                        stamp = datetime.fromtimestamp(int(ts) / 1000).strftime("%Y%m%d-%H%M%S")
                    except (ValueError, OSError, OverflowError):
                        stamp = "v"
                    suffix = source_file.suffix or ".bin"
                    dest = out_dir / "editor-history" / name / safe_relpath(relpath) / f"{stamp}-{ident[:8]}{suffix}"
                    try:
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(source_file, dest)
                    except OSError:
                        continue
                    budget["left"] -= size
                    budget["used"] += size
                    entry["copied"] += 1
                    entry["bytes"] += size
                    versions.append({"file": str(dest.relative_to(out_dir)).replace("\\", "/"),
                                     "timestamp": ts, "size": size})
                if versions or entries:
                    result["resources"].append({"editor": name, "resource": resource, "original_path": original_path,
                                                "total_versions": len(entries), "versions": versions})
            result["recovered_files"] += entry["copied"]
            result["recovered_bytes"] += entry["bytes"]
        ws_root = user_dir / "workspaceStorage"
        if ws_root.is_dir():
            for ws in list(ws_root.iterdir())[:80]:
                wj = ws / "workspace.json"
                if not wj.is_file():
                    continue
                try:
                    w = json.loads(wj.read_text(encoding="utf-8", errors="replace"))
                except (OSError, ValueError):
                    continue
                uri = w.get("folder") or w.get("workspace") or ""
                if uri:
                    entry["workspaces"].append(uri)
        entry["workspaces"] = entry["workspaces"][:80]
        result["editors"].append(entry)
        log(f"editor {name}: {entry['history_resources']} arquivos com historico local, "
            f"{entry['history_versions']} versoes, {entry['copied']} copiadas, {len(entry['workspaces'])} workspaces")
        if entry["copied"]:
            write_json(out_dir / "editor-history" / name / "_index.json", entry)
    jb = local / "JetBrains"
    if jb.is_dir():
        for product in jb.iterdir():
            for lh in product.glob("LocalHistory"):
                if lh.is_dir():
                    result["jetbrains_local_history"].append(str(lh))
        if result["jetbrains_local_history"]:
            log(f"JetBrains LocalHistory presente em {len(result['jetbrains_local_history'])} produto(s) "
                "(abra pelo IDE: Local History > Show History)")
    return result


# ------------------------------------------------------------------ lixeira
def _scan_recycle_bin(out_dir: Path, log: Log, budget: dict, options: dict) -> dict:
    result: dict = {"entries": [], "found": 0, "copied": 0, "copied_bytes": 0, "skipped": 0, "root": r"C:\$Recycle.Bin"}
    root = Path("C:/$Recycle.Bin")
    if not root.is_dir():
        log("Lixeira: C:\\$Recycle.Bin inacessivel")
        return result
    limit_copy = int(options.get("recycle_copy_mb", 40)) * 1024 * 1024
    per_file = int(options.get("recycle_file_mb", 15)) * 1024 * 1024
    try:
        sids = [p for p in root.iterdir() if p.is_dir()]
    except OSError as exc:
        log(f"Lixeira: sem acesso a {root}: {exc}")
        return result
    for sid_dir in sids[:40]:
        try:
            items = list(sid_dir.iterdir())
        except OSError:
            result["skipped"] += 1
            continue
        for info_file in items:
            if not info_file.name.startswith("$I") or not info_file.is_file():
                continue
            result["found"] += 1
            try:
                data = info_file.read_bytes()[:4096]
            except OSError:
                result["skipped"] += 1
                continue
            if len(data) < 28:
                continue
            try:
                version = struct.unpack_from("<q", data, 0)[0]
                size = struct.unpack_from("<q", data, 8)[0]
                filetime = struct.unpack_from("<q", data, 16)[0]
            except struct.error:
                continue
            original = ""
            if version == 2:
                length = struct.unpack_from("<i", data, 24)[0]
                raw_name = data[28:28 + max(0, min(length, 2040)) * 2]
                original = raw_name.decode("utf-16le", "replace").rstrip("\x00")
            else:
                continue
            if not original:
                continue
            try:
                deleted = (datetime(1601, 1, 1, tzinfo=timezone.utc).timestamp() + filetime / 1e7)
                deleted_iso = datetime.fromtimestamp(deleted, tz=timezone.utc).isoformat()
            except (ValueError, OSError, OverflowError):
                deleted_iso = None
            item = {"original_path": original, "size": size, "deleted": deleted_iso, "sid": sid_dir.name,
                    "copy": None}
            content = sid_dir / ("$R" + info_file.name[2:])
            if content.is_file() and 0 < size <= per_file and size <= budget["left"] and limit_copy > 0:
                basename = Path(original.replace("\\", "/")).name or ("recuperado-" + info_file.name[2:])
                dest = out_dir / "recycle-bin" / sid_dir.name[:12] / f"{info_file.name[2:10]}-{safe_relpath(basename).name}"
                try:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(content, dest)
                    budget["left"] -= size
                    budget["used"] += size
                    limit_copy -= size
                    result["copied"] += 1
                    result["copied_bytes"] += size
                    item["copy"] = str(dest.relative_to(out_dir)).replace("\\", "/")
                except OSError:
                    result["skipped"] += 1
            result["entries"].append(item)
    result["entries"].sort(key=lambda e: e.get("deleted") or "", reverse=True)
    result["entries"] = result["entries"][:500]
    log(f"lixeira: {result['found']} itens encontrados, {result['copied']} arquivos copiados "
        f"({human_bytes(result['copied_bytes'])}), {result['skipped']} sem acesso")
    return result


# ------------------------------------------------------------------ navegador (historico)
def _webkit_to_iso(value) -> str | None:
    try:
        ts = float(value) / 1_000_000 - 11644473600
        if ts <= 0 or ts > time.time() + 86400:
            return None
        return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
    except (TypeError, ValueError, OSError, OverflowError):
        return None


def _unix_to_iso(value) -> str | None:
    try:
        ts = float(value) / 1_000_000
        if ts <= 0 or ts > time.time() + 86400:
            return None
        return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
    except (TypeError, ValueError, OSError, OverflowError):
        return None


def _query_sqlite_copy(src: Path, tmp_dir: Path, sql: str, params: tuple, timeout: float = 10.0) -> list[tuple]:
    tmp_dir.mkdir(parents=True, exist_ok=True)
    copy_path = tmp_dir / (src.parent.name + "-" + src.name + ".sqlite")
    try:
        shutil.copy2(src, copy_path)
        conn = sqlite3.connect(f"file:{copy_path}?mode=ro", uri=True, timeout=timeout)
        try:
            return conn.execute(sql, params).fetchall()
        finally:
            conn.close()
    except (OSError, sqlite3.Error):
        return []
    finally:
        try:
            copy_path.unlink(missing_ok=True)
        except OSError:
            pass


def _scan_browser_history(out_dir: Path, log: Log, options: dict) -> dict:
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    appdata = Path(os.environ.get("APPDATA", ""))
    limit = int(options.get("history_limit", 1200))
    result: dict = {"browsers": [], "links": []}
    links: dict[str, dict] = {}
    tmp_dir = out_dir / "_tmp_sqlite"
    candidates = [
        ("chrome", local / "Google/Chrome/User Data"), ("edge", local / "Microsoft/Edge/User Data"),
        ("brave", local / "BraveSoftware/Brave-Browser/User Data"), ("vivaldi", local / "Vivaldi/User Data"),
        ("chromium", local / "Chromium/User Data"), ("opera", appdata / "Opera Software/Opera Stable"),
        ("opera-gx", appdata / "Opera Software/Opera GX Stable"),
    ]
    try:
        for name, user_data in candidates:
            if not user_data.is_dir():
                continue
            profiles = [user_data] if name.startswith("opera") else [
                p for p in [user_data / "Default", *sorted(user_data.glob("Profile *"))] if p.is_dir()]
            for profile in profiles:
                history_file = profile / "History"
                if not history_file.is_file():
                    continue
                rows = _query_sqlite_copy(
                    history_file, tmp_dir,
                    "SELECT url, title, visit_count, last_visit_time FROM urls WHERE url LIKE 'http%' "
                    "ORDER BY last_visit_time DESC LIMIT ?", (limit,))
                items = []
                for url, title, visits, last in rows:
                    item = {"url": url, "title": title or "", "visits": visits or 0, "last_visit": _webkit_to_iso(last)}
                    items.append(item)
                    prev = links.get(url)
                    stamp = item["last_visit"] or ""
                    if not prev or stamp > (prev.get("last_visit") or ""):
                        links[url] = item
                if items:
                    result["browsers"].append({"browser": name, "profile": profile.name, "history": str(history_file),
                                               "count": len(items)})
                    write_json(out_dir / "browser-history" / f"{name}-{slugify(profile.name)}.json", items)
                    log(f"navegador {name}/{profile.name}: {len(items)} URLs")
        # Firefox
        ff_profiles = appdata / "Mozilla/Firefox/Profiles"
        if ff_profiles.is_dir():
            for profile in ff_profiles.iterdir():
                places = profile / "places.sqlite"
                if not places.is_file():
                    continue
                rows = _query_sqlite_copy(
                    places, tmp_dir,
                    "SELECT url, title, visit_count, last_visit_date FROM moz_places WHERE url LIKE 'http%' "
                    "ORDER BY last_visit_date DESC LIMIT ?", (limit,))
                items = [{"url": u, "title": t or "", "visits": v or 0, "last_visit": _unix_to_iso(d)}
                         for u, t, v, d in rows]
                for item in items:
                    if item["url"] not in links:
                        links[item["url"]] = item
                if items:
                    result["browsers"].append({"browser": "firefox", "profile": profile.name,
                                               "history": str(places), "count": len(items)})
                    write_json(out_dir / "browser-history" / f"firefox-{slugify(profile.name)}.json", items)
                    log(f"navegador firefox/{profile.name}: {len(items)} URLs")
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
    ordered = sorted(links.values(), key=lambda i: i.get("last_visit") or "", reverse=True)[:4000]
    result["links"] = ordered
    write_text(out_dir / "browser-history" / "links.txt", "\n".join(i["url"] for i in ordered) + ("\n" if ordered else ""))
    return result


# ------------------------------------------------------------------ recentes / atalhos .lnk
PATH_HINT_RE = re.compile(r"(?:[A-Za-z]:\\|\\\\)[^\x00<>:\"|?*\r\n]{2,240}")


def _scan_recent_shortcuts(out_dir: Path, log: Log) -> dict:
    appdata = Path(os.environ.get("APPDATA", ""))
    recent = appdata / "Microsoft/Windows/Recent"
    items: list[dict] = []
    if recent.is_dir():
        for lnk in sorted(recent.glob("*.lnk"))[:400]:
            try:
                data = lnk.read_bytes()[:131072]
                mtime = lnk.stat().st_mtime
            except OSError:
                continue
            guesses = []
            for text in (data.decode("latin1", "ignore"), data.decode("utf-16le", "ignore")):
                for match in PATH_HINT_RE.finditer(text):
                    value = match.group(0).strip()
                    if len(value) > 4 and value not in guesses and not value.startswith(("C:\\Windows\\", "C:\\ProgramData\\Microsoft")):
                        guesses.append(value)
                    if len(guesses) >= 4:
                        break
            if guesses:
                items.append({"lnk": lnk.name, "targets": guesses[:3],
                              "mtime": datetime.fromtimestamp(mtime, tz=timezone.utc).isoformat()})
    # pastas/arquivos abertos recentemente tambem aparecem nos jump lists
    auto = appdata / "Microsoft/Windows/Recent/AutomaticDestinations"
    jump = len(list(auto.glob("*.automaticDestinations-ms"))) if auto.is_dir() else 0
    items.sort(key=lambda i: i.get("mtime") or "", reverse=True)
    result = {"recent_dir": str(recent), "count": len(items), "items": items[:300], "jump_lists": jump}
    write_json(out_dir / "recent-shortcuts.json", result)
    log(f"recentes: {len(items)} atalhos .lnk com caminhos, {jump} jump lists")
    return result


# ------------------------------------------------------------------ sistema (shadow copies, caches)
def _scan_system(out_dir: Path, log: Log) -> dict:
    result: dict = {"shadow_copies": {"available": None, "preview": ""}, "caches": []}
    try:
        proc = subprocess.run(["vssadmin", "list", "shadows"], capture_output=True, timeout=25)
        text = (proc.stdout or b"").decode("utf-8", "replace") + (proc.stderr or b"").decode("utf-8", "replace")
        write_text(out_dir / "shadow-copies.txt", text)
        result["shadow_copies"]["available"] = proc.returncode == 0 and bool(text.strip())
        result["shadow_copies"]["preview"] = "\n".join(line for line in text.splitlines() if line.strip())[:1200]
        result["shadow_copies"]["returncode"] = proc.returncode
        log("shadow copies: " + ("listadas" if result["shadow_copies"]["available"] else
                                 "sem permissao/admin ou nenhuma copia"))
    except (OSError, subprocess.SubprocessError) as exc:
        result["shadow_copies"]["error"] = str(exc)
        log(f"shadow copies: indisponivel ({exc})")
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    appdata = Path(os.environ.get("APPDATA", ""))
    cache_dirs = {
        "npm-cache": local / "npm-cache/_cacache", "npm-global": appdata / "npm/node_modules",
        "pnpm-store": local / "pnpm/store", "pip-cache": local / "pip/cache",
        "yarn-cache": local / "Yarn/Cache", "cargo-cache": local / "Cargo/registry",
        "nuget-cache": appdata / "NuGet/Packages", "gradle-cache": local / "Gradle/caches",
        "go-cache": local / "go/pkg/mod", "electron-cache": local / "electron/Cache",
        "ms-playwright": local / "ms-playwright", "uv-cache": local / "uv/cache",
    }
    for name, folder in cache_dirs.items():
        entry = {"name": name, "path": str(folder), "exists": folder.is_dir(), "bytes": 0, "capped": False}
        if folder.is_dir():
            deadline = time.time() + 1.2
            total = 0
            scanned = 0
            try:
                for dirpath, _dirnames, filenames in os.walk(folder):
                    for fname in filenames:
                        scanned += 1
                        try:
                            total += os.path.getsize(os.path.join(dirpath, fname))
                        except OSError:
                            pass
                        if scanned % 400 == 0 and time.time() > deadline:
                            entry["capped"] = True
                            break
                    if entry["capped"] or scanned > 40000:
                        entry["capped"] = entry["capped"] or scanned > 40000
                        break
            except OSError:
                pass
            entry["bytes"] = total
        result["caches"].append(entry)
    found = [c for c in result["caches"] if c["exists"]]
    if found:
        log("caches: " + ", ".join(f"{c['name']}={human_bytes(c['bytes'])}" for c in found[:8]))
    return result


# ------------------------------------------------------------------ entrada principal
def op_disk_recon(source: str, out_dir: Path, log: Log, options: dict | None = None) -> dict:
    options = options or {}
    out_dir.mkdir(parents=True, exist_ok=True)
    log(f"DISK RECON: {source or '(disco local)'}")
    roots: list[Path] = []
    raw_roots = options.get("roots") or []
    if isinstance(raw_roots, str):
        raw_roots = [part for part in re.split(r"[;\n]+", raw_roots) if part.strip()]
    for raw in raw_roots:
        candidate = Path(str(raw).strip().strip('"')).expanduser()
        if candidate.exists():
            roots.append(candidate.parent if candidate.is_file() else candidate)
        else:
            log(f"raiz ignorada (nao existe): {raw}")
    if not roots and source:
        candidate = Path(source.strip().strip('"'))
        if candidate.exists():
            roots.append(candidate.parent if candidate.is_file() else candidate)
        elif re.match(r"^[A-Za-z]:", source):
            log(f"caminho informado nao existe: {source}")
    if not roots:
        roots.append(Path.home())
    roots = list(dict.fromkeys(str(r.resolve()) for r in roots))
    roots = [Path(r) for r in roots]
    log("raizes: " + "; ".join(str(r) for r in roots))
    budget = {"left": int(options.get("copy_mb", 120)) * 1024 * 1024, "used": 0}
    result: dict = {"source": source, "at": now_iso(), "roots": [str(r) for r in roots]}

    log("== 1/7 projetos, repositorios git e backups ==")
    scanned = _scan_roots(roots, out_dir, log, options)
    result["projects"] = scanned["projects"]
    result["backups"] = scanned["backups"]
    result["backups_copied"] = scanned["backups_copied"]
    repos_info = []
    for repo_path in scanned["repos"][: int(options.get("max_repos", 25))]:
        repos_info.append(_git_repo_info(Path(repo_path), out_dir, log, budget, options))
    result["git_repos"] = repos_info

    log("== 2/7 historico local de editores (VS Code/Cursor/Windsurf) ==")
    result["editor_history"] = _scan_editor_history(out_dir, log, budget, options)

    log("== 3/7 lixeira do Windows ==")
    result["recycle_bin"] = _scan_recycle_bin(out_dir, log, budget, options)

    log("== 4/7 historico de navegadores ==")
    result["browser_history"] = _scan_browser_history(out_dir, log, options)

    log("== 5/7 atalhos recentes ==")
    result["recent"] = _scan_recent_shortcuts(out_dir, log)

    log("== 6/7 shadow copies e caches ==")
    result["system"] = _scan_system(out_dir, log)

    log("== 7/7 consolidando ==")
    write_json(out_dir / "disk-recon.json", result)
    recovered = []
    for repo in repos_info:
        for item in repo.get("extracted", []):
            recovered.append(f"- git `{repo['path']}` -> `{item['file']}` ({item['from']})")
    for res in result["editor_history"].get("resources", []):
        for ver in res.get("versions", []):
            recovered.append(f"- editor `{res['original_path']}` -> `{ver['file']}`")
    for item in result["recycle_bin"].get("entries", []):
        if item.get("copy"):
            recovered.append(f"- lixeira `{item['original_path']}` -> `{item['copy']}`")
    for item in result["backups_copied"]:
        recovered.append(f"- backup `{item['source']}` -> `{item['copy']}`")
    lines = [
        f"# Disk recon - {', '.join(r.name for r in roots)[:120]}", "",
        f"- Data: {now_iso()}", f"- Raizes: {', '.join(str(r) for r in roots)}",
        f"- Copias recuperadas: {len(recovered)} ({human_bytes(budget['used'])})",
        f"- Projetos encontrados: {len(result['projects'])}",
        f"- Repositorios git: {len(result['git_repos'])}",
        f"- Recursos no historico de editores: {result['editor_history']['recovered_files']} copiados",
        f"- Lixeira: {result['recycle_bin']['found']} itens, {result['recycle_bin']['copied']} copiados",
        f"- Navegadores: {sum(b['count'] for b in result['browser_history']['browsers'])} URLs indexadas",
        f"- Backups: {len(result['backups'])} encontrados, {len(result['backups_copied'])} copiados", "",
        "## Projetos encontrados (manifestos)", "",
    ]
    for project in result["projects"][:120]:
        lines.append(f"- `{project['path']}` ({', '.join(project['manifests'][:4])})")
    lines += ["", "## Repositorios git e commits recuperaveis", ""]
    for repo in result["git_repos"]:
        lines.append(f"### {repo['path']}")
        if repo.get("remotes"):
            lines += ["- Remotos: " + "; ".join(repo["remotes"][:2])]
        lines.append(f"- Reflog: {len(repo.get('reflog', []))} entradas; inalcancaveis: {len(repo.get('unreachable', []))}; "
                     f"stashes: {len(repo.get('stashes', []))}; arquivos recuperados: {len(repo.get('extracted', []))}")
        for commit in repo.get("unreachable_commits", [])[:6]:
            lines.append(f"  - commit `{commit['sha'][:12]}` {commit.get('meta', '')[41:200]}")
        lines.append("")
    lines += ["## Arquivos recuperados", "", *(recovered[:400] or ["- nenhuma copia realizada (nada encontrado ou sem espaco/permissao)"]), ""]
    if result["editor_history"].get("editors"):
        lines += ["## Historicos locais de editor", ""]
        for ed in result["editor_history"]["editors"]:
            lines.append(f"- {ed['editor']}: {ed['history_resources']} recursos, {ed['history_versions']} versoes, {ed['copied']} copiadas")
        lines.append("")
    if result["browser_history"].get("links"):
        lines += ["## Links mais recentes do navegador (para achar sites perdidos)", ""]
        lines += [f"- [{i.get('title') or i['url']}]({i['url']}) - {i.get('last_visit')}" for i in result["browser_history"]["links"][:60]]
        lines.append("")
    write_text(out_dir / "disk-recon.md", "\n".join(lines))
    stats = {"projects": len(result["projects"]), "repos": len(result["git_repos"]),
             "editor_copies": result["editor_history"]["recovered_files"],
             "recycle_found": result["recycle_bin"]["found"], "recycle_copied": result["recycle_bin"]["copied"],
             "browser_urls": sum(b["count"] for b in result["browser_history"]["browsers"]),
             "backups": len(result["backups"]), "copied_bytes": budget["used"]}
    ok = any((stats["projects"], stats["repos"], stats["editor_copies"], stats["recycle_found"],
              stats["browser_urls"], stats["backups"]))
    return _ok({"ok": bool(ok), "title": "Disk recon", "source": source, "at": now_iso(),
                "summary": f"{stats['projects']} projetos, {stats['repos']} repos git, {stats['editor_copies']} "
                           f"versoes de editor, {stats['recycle_copied']} da lixeira, {stats['browser_urls']} URLs",
                "stats": stats, "outputs": [str(out_dir / "disk-recon.json"), str(out_dir / "disk-recon.md")]}, log)


def find_recent_projects(source: str, log: Log) -> list[str]:
    """Utilitario: lista projetos encontrados sob source (usado por testes/CLI)."""
    out_dir = Path(source) / "disk-recon-tmp"
    scanned = _scan_roots([Path(source)], out_dir, log, {"depth": 4, "walk_seconds": 15})
    return [p["path"] for p in scanned["projects"]]

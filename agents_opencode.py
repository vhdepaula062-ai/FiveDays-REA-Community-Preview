"""R39 - Agentes specialty: create/manage text-only agents backed by OpenCode Infinite local models.

Design goals:
- List models from local OpenCode installation (catalog) so the user can use all OpenCode Infinite models.
- CRUD agents (name, instructions, model, text-only defaults).
- Chat routes to a local OpenAI-compatible endpoint (OpenCode/llama-server style) configured per-install.
- NO tools/shell/MCP/files/browser/automation. Text conversation only.
- Does not alter R37/R38, does not duplicate weights, does not touch existing clients.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import subprocess
import time
import urllib.request
import urllib.error
from pathlib import Path

from starlette.responses import JSONResponse
from starlette.routing import Route

AGENT_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")
DEFAULT_MODEL_ALIAS = "DeepSeek V4.1 Flash (OpenCode Infinite)"
DEFAULT_MODEL_ID = "opencode/deepseek-v4.1-flash-free"  # safe fallback; real "max" resolved from local catalog when present
MAX_AGENTS = 100
MAX_NAME = 80
MAX_DESC = 280
MAX_PROMPT = 8000
MAX_MSG = 6000
MAX_HISTORY = 40


def _clean(s, limit):
    if not isinstance(s, str):
        return ""
    s = s.strip()
    return s[:limit]


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _data_dir(base: Path) -> Path:
    d = base / "data" / "agents"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _index_path(base: Path) -> Path:
    return _data_dir(base) / "index.json"


def _load_index(base: Path) -> dict:
    p = _index_path(base)
    if not p.exists():
        return {"version": 1, "agents": [], "settings": _default_settings()}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError()
        data.setdefault("version", 1)
        data.setdefault("agents", [])
        data.setdefault("settings", _default_settings())
        if not isinstance(data["agents"], list):
            data["agents"] = []
        return data
    except Exception:
        return {"version": 1, "agents": [], "settings": _default_settings()}


def _save_index(base: Path, data: dict) -> None:
    p = _index_path(base)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(p)


def _default_settings() -> dict:
    return {
        "open_code_base_url": "http://127.0.0.1:4096/v1",  # common local OpenCode-compatible endpoint; user can change
        "open_code_api_key": "",  # local only; never returned to UI in full
        "default_model_id": DEFAULT_MODEL_ID,
        "default_model_alias": DEFAULT_MODEL_ALIAS,
        "text_only": True,
    }


def _public_settings(s: dict) -> dict:
    key = s.get("open_code_api_key") or ""
    return {
        "open_code_base_url": s.get("open_code_base_url") or _default_settings()["open_code_base_url"],
        "has_api_key": bool(key),
        "api_key_masked": ("*" * max(0, len(key) - 4) + key[-4:]) if key else "",
        "default_model_id": s.get("default_model_id") or DEFAULT_MODEL_ID,
        "default_model_alias": s.get("default_model_alias") or DEFAULT_MODEL_ALIAS,
        "text_only": True,
    }


def _sanitize_agent(a: dict) -> dict:
    return {
        "id": a.get("id"),
        "name": a.get("name"),
        "description": a.get("description", ""),
        "model_id": a.get("model_id") or DEFAULT_MODEL_ID,
        "model_alias": a.get("model_alias") or DEFAULT_MODEL_ALIAS,
        "system_prompt": a.get("system_prompt", ""),
        "temperature": a.get("temperature", 0.2),
        "tools": {"shell": False, "files": False, "mcp": False, "browser": False, "network": False},
        "mode": "text_only",
        "created_at": a.get("created_at"),
        "updated_at": a.get("updated_at"),
    }


def _candidate_opencode_paths():
    out = []
    try:
        which = subprocess.run(["where.exe", "opencode"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if which.returncode == 0:
            for line in which.stdout.splitlines():
                line = line.strip()
                if line:
                    out.append(line)
    except Exception:
        pass
    home = Path(os.environ.get("USERPROFILE", ""))
    local = Path(os.environ.get("LOCALAPPDATA", str(home / "AppData" / "Local")))
    for c in [
        # Prefer real CLI first; the desktop OpenCode.exe is an Electron GUI.
        local / "Programs" / "ai.opencode.desktop" / "resources" / "opencode-cli.exe",
        local / "Programs" / "ai.opencode.desktop" / "resources" / "cli" / "opencode.exe",
        local / "Programs" / "ai.opencode.desktop" / "opencode-cli.exe",
        local / "opencode" / "opencode.exe",
        local / "Programs" / "opencode" / "opencode.exe",
        home / ".opencode" / "bin" / "opencode.exe",
        home / "AppData" / "Roaming" / "npm" / "opencode.cmd",
        local / "Programs" / "ai.opencode.desktop" / "opencode.exe",
    ]:
        out.append(str(c))
    seen=set(); uniq=[]
    for c in out:
        k=str(c).lower().strip()
        if not k or k in seen:
            continue
        seen.add(k); uniq.append(str(c))
    return uniq

def _is_gui_opencode(path: str) -> bool:
    p = str(path or "").lower()
    return p.endswith("\\ai.opencode.desktop\\opencode.exe") or p.endswith("/ai.opencode.desktop/opencode.exe")

def _detect_opencode() -> dict:
    # Read-only detection. Does not install or modify anything.
    info = {"installed": False, "version": "", "path": "", "cli_path": "", "gui_path": "", "models": [], "error": ""}
    candidates = _candidate_opencode_paths()
    existing = [c for c in candidates if Path(c).exists()]
    if existing:
        info["installed"] = True
    for c in existing:
        if _is_gui_opencode(c):
            info["gui_path"] = info["gui_path"] or c
        elif not info["cli_path"]:
            info["cli_path"] = c
    if not info["cli_path"] and existing:
        # last resort: any existing candidate
        info["cli_path"] = existing[0]
    info["path"] = info["cli_path"] or info["gui_path"] or ""
    # version (best effort)
    exe = info["cli_path"] or info["path"]
    if exe:
        try:
            v = subprocess.run([exe, "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=8,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            out = ((v.stdout or "") + "\n" + (v.stderr or "")).strip().splitlines()
            line = out[0].strip() if out else ""
            if line and "error" not in line.lower() and "traceback" not in line.lower():
                info["version"] = line[:120]
        except Exception:
            pass
    if not info["installed"]:
        info["error"] = "OpenCode não encontrado."
    return info


def _list_opencode_models() -> dict:
    # Read-only. Uses `opencode models` if available.
    res = {"ok": False, "models": [], "source": "opencode_cli", "error": ""}
    det = _detect_opencode()
    exe = det.get("cli_path") or det.get("path") or "opencode"
    if not det.get("installed"):
        # still try the command in PATH
        exe = shutil.which("opencode") or exe
    # Try plain output first (OpenCode Desktop CLI prints provider/model per line).
    attempts = [
        [exe, "models"],
        [exe, "models", "--format", "json"],
    ]
    last_err = ""
    for args in attempts:
        try:
            p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            raw = (p.stdout or "").strip()
            err = (p.stderr or "").strip()
            if p.returncode != 0 and not raw:
                last_err = err or raw
                continue
            models = []
            # try JSON first if it looks like JSON
            if raw[:1] in "[{":
                try:
                    obj = json.loads(raw)
                    if isinstance(obj, list):
                        for m in obj:
                            if isinstance(m, str):
                                models.append({"id": m, "name": m, "provider": m.split("/")[0] if "/" in m else ""})
                            elif isinstance(m, dict):
                                mid = m.get("id") or m.get("model") or m.get("name")
                                if mid:
                                    models.append({"id": mid, "name": m.get("name") or mid, "provider": m.get("provider") or (mid.split("/")[0] if "/" in str(mid) else "")})
                    elif isinstance(obj, dict) and isinstance(obj.get("models"), list):
                        for m in obj["models"]:
                            if isinstance(m, str):
                                models.append({"id": m, "name": m, "provider": m.split("/")[0] if "/" in m else ""})
                            elif isinstance(m, dict):
                                mid = m.get("id") or m.get("model") or m.get("name")
                                if mid:
                                    models.append({"id": mid, "name": m.get("name") or mid, "provider": m.get("provider") or (mid.split("/")[0] if "/" in str(mid) else "")})
                except Exception:
                    models = []
            # parse plain lines (actual OpenCode Desktop format)
            if not models:
                for line in raw.splitlines():
                    line = line.strip()
                    if not line or line.lower().startswith(("model", "description", "usage", "global flags", "error")):
                        continue
                    if line.startswith("--") or line.startswith("-"):
                        continue
                    token = line.split()[0]
                    # provider/model ids
                    if "/" in token:
                        models.append({"id": token, "name": token, "provider": token.split("/")[0]})
                    elif token.startswith("opencode"):
                        models.append({"id": token, "name": token, "provider": "opencode"})
            if models:
                # de-dup
                seen = set(); uniq = []
                for m in models:
                    if m["id"] in seen: continue
                    seen.add(m["id"]); uniq.append(m)
                # mark default/max hint
                for m in uniq:
                    mid = m["id"].lower()
                    m["recommended"] = ("deepseek" in mid and "v4.1" in mid and "flash" in mid)
                    m["is_max_hint"] = ("max" in mid and "deepseek" in mid and "flash" in mid)
                res = {"ok": True, "models": uniq, "source": "opencode_cli", "error": "", "detected": det}
                return res
            if err and not last_err:
                last_err = err
        except FileNotFoundError:
            last_err = "OpenCode não encontrado no PATH."
            break
        except Exception as e:
            last_err = str(e)[:160]
            continue
    res["detected"] = det
    if last_err:
        # keep a friendly message but include short detail for diagnosis
        res["error"] = "Não foi possível listar modelos do OpenCode. " + last_err[:160]
    else:
        res["error"] = "Não foi possível listar modelos do OpenCode. Confirme que o OpenCode Infinite está instalado."
    return res


def _resolve_default_model(models: list[dict]) -> dict:
    # prefer deepseek v4.1 flash max, then flash, then configured fallback
    best = None
    for m in models:
        mid = (m.get("id") or "").lower()
        if "deepseek" in mid and "v4.1" in mid and "flash" in mid and "max" in mid:
            return {"id": m["id"], "alias": "DeepSeek V4.1 Flash (max) — OpenCode Infinite"}
    for m in models:
        mid = (m.get("id") or "").lower()
        if "deepseek" in mid and "v4.1" in mid and "flash" in mid:
            best = best or m
    if best:
        return {"id": best["id"], "alias": "DeepSeek V4.1 Flash — OpenCode Infinite"}
    return {"id": DEFAULT_MODEL_ID, "alias": DEFAULT_MODEL_ALIAS}


def _http_chat(base_url: str, api_key: str, model_id: str, messages: list[dict], temperature: float, max_tokens: int) -> dict:
    url = base_url.rstrip("/") + "/chat/completions"
    payload = {"model": model_id, "messages": messages, "temperature": temperature, "max_tokens": max_tokens, "stream": False}
    body = json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            raw = resp.read(2_000_000)
    except urllib.error.HTTPError as e:
        detail = e.read(2000).decode("utf-8", errors="ignore")
        raise ValueError(f"Erro HTTP {e.code} do endpoint local: {detail[:200]}")
    except Exception as e:
        raise ValueError(f"Não foi possível conectar ao endpoint local ({base_url}). Confirme que o OpenCode Infinite/servidor local está ativo. Detalhe: {str(e)[:160]}")
    obj = json.loads(raw.decode("utf-8", errors="ignore"))
    # OpenAI-compatible shape
    choices = obj.get("choices") or []
    if choices:
        msg = choices[0].get("message") or {}
        content = msg.get("content") or ""
        return {"ok": True, "content": content, "model": obj.get("model") or model_id, "usage": obj.get("usage"), "raw_id": obj.get("id")}
    # fallback
    return {"ok": True, "content": json.dumps(obj, ensure_ascii=False)[:4000], "model": model_id, "usage": obj.get("usage")}


def install(app, base: Path):
    def same_origin(request):
        return request.headers.get("origin") == str(request.base_url).rstrip("/")

    async def status(request):
        det = _detect_opencode()
        idx = _load_index(base)
        return JSONResponse({
            "ok": True,
            "engine": "agents-r39",
            "opencode": det,
            "settings": _public_settings(idx.get("settings") or _default_settings()),
            "defaults": {
                "model_id": DEFAULT_MODEL_ID,
                "model_alias": DEFAULT_MODEL_ALIAS,
                "text_only": True,
            },
            "notes": [
                "Os agentes usam modelos do OpenCode Infinite instalado neste PC.",
                "Modo padrão: conversa somente texto. Ferramentas/shell/MCP/arquivos/navegador ficam desligados.",
                "Nenhum peso é duplicado; o catálogo vem do OpenCode local."
            ],
        })

    async def models(request):
        # read-only catalog
        import asyncio
        res = await asyncio.to_thread(_list_opencode_models)
        # add fallback default
        if res.get("ok") and res.get("models"):
            res["resolved_default"] = _resolve_default_model(res["models"])
        else:
            res["resolved_default"] = {"id": DEFAULT_MODEL_ID, "alias": DEFAULT_MODEL_ALIAS}
            # provide at least the known fallback option so UI is usable
            res.setdefault("models", [])
            if not any(m.get("id") == DEFAULT_MODEL_ID for m in res["models"]):
                res["models"].append({"id": DEFAULT_MODEL_ID, "name": DEFAULT_MODEL_ID, "provider": "opencode", "recommended": True})
        return JSONResponse(res)

    async def list_agents(request):
        idx = _load_index(base)
        agents = [_sanitize_agent(a) for a in (idx.get("agents") or [])]
        return JSONResponse({"ok": True, "agents": agents, "settings": _public_settings(idx.get("settings") or _default_settings())})

    async def save_agent(request):
        if not same_origin(request):
            return JSONResponse({"ok": False, "error": "Origem local necessária."}, status_code=403)
        try:
            body = await request.json()
        except Exception:
            return JSONResponse({"ok": False, "error": "JSON inválido."}, status_code=400)
        idx = _load_index(base)
        agents = idx.get("agents") or []
        agent_id = _clean(body.get("id") or "", 64) or ("agent_" + secrets.token_hex(6))
        if not AGENT_ID_RE.match(agent_id):
            return JSONResponse({"ok": False, "error": "ID de agente inválido."}, status_code=400)
        name = _clean(body.get("name") or "", MAX_NAME)
        if not name:
            return JSONResponse({"ok": False, "error": "Nome do agente é obrigatório."}, status_code=400)
        desc = _clean(body.get("description") or "", MAX_DESC)
        prompt = _clean(body.get("system_prompt") or "", MAX_PROMPT)
        model_id = _clean(body.get("model_id") or DEFAULT_MODEL_ID, 200) or DEFAULT_MODEL_ID
        model_alias = _clean(body.get("model_alias") or model_id, 200)
        temp = body.get("temperature", 0.2)
        try:
            temp = float(temp)
        except Exception:
            temp = 0.2
        temp = max(0.0, min(2.0, temp))
        # enforce text-only / no tools
        now = _now()
        existing = None
        for a in agents:
            if a.get("id") == agent_id:
                existing = a; break
        record = {
            "id": agent_id,
            "name": name,
            "description": desc,
            "model_id": model_id,
            "model_alias": model_alias,
            "system_prompt": prompt,
            "temperature": temp,
            "tools": {"shell": False, "files": False, "mcp": False, "browser": False, "network": False},
            "mode": "text_only",
            "created_at": (existing.get("created_at") if existing else now),
            "updated_at": now,
        }
        if existing:
            existing.clear(); existing.update(record)
        else:
            if len(agents) >= MAX_AGENTS:
                return JSONResponse({"ok": False, "error": "Limite de agentes atingido."}, status_code=400)
            agents.append(record)
        idx["agents"] = agents
        _save_index(base, idx)
        return JSONResponse({"ok": True, "agent": _sanitize_agent(record)})

    async def delete_agent(request):
        if not same_origin(request):
            return JSONResponse({"ok": False, "error": "Origem local necessária."}, status_code=403)
        try:
            body = await request.json()
        except Exception:
            return JSONResponse({"ok": False, "error": "JSON inválido."}, status_code=400)
        agent_id = _clean(body.get("id") or "", 64)
        idx = _load_index(base)
        agents = idx.get("agents") or []
        new_agents = [a for a in agents if a.get("id") != agent_id]
        if len(new_agents) == len(agents):
            return JSONResponse({"ok": False, "error": "Agente não encontrado."}, status_code=404)
        idx["agents"] = new_agents
        _save_index(base, idx)
        return JSONResponse({"ok": True})

    async def save_settings(request):
        if not same_origin(request):
            return JSONResponse({"ok": False, "error": "Origem local necessária."}, status_code=403)
        try:
            body = await request.json()
        except Exception:
            return JSONResponse({"ok": False, "error": "JSON inválido."}, status_code=400)
        idx = _load_index(base)
        s = idx.get("settings") or _default_settings()
        base_url = _clean(body.get("open_code_base_url") or s.get("open_code_base_url") or "", 300)
        if base_url:
            # only allow loopback
            if not (base_url.startswith("http://127.0.0.1") or base_url.startswith("http://localhost")):
                return JSONResponse({"ok": False, "error": "Apenas endpoint local (127.0.0.1/localhost) é permitido."}, status_code=400)
            s["open_code_base_url"] = base_url.rstrip("/")
        if isinstance(body.get("open_code_api_key"), str) and body.get("open_code_api_key") != "":
            # allow setting; allow special value "__KEEP__" to keep; empty string ignored
            if body.get("open_code_api_key") != "__KEEP__":
                s["open_code_api_key"] = _clean(body.get("open_code_api_key"), 300)
        if body.get("clear_api_key") is True:
            s["open_code_api_key"] = ""
        if isinstance(body.get("default_model_id"), str) and body.get("default_model_id").strip():
            s["default_model_id"] = _clean(body.get("default_model_id"), 200)
        if isinstance(body.get("default_model_alias"), str) and body.get("default_model_alias").strip():
            s["default_model_alias"] = _clean(body.get("default_model_alias"), 200)
        s["text_only"] = True
        idx["settings"] = s
        _save_index(base, idx)
        return JSONResponse({"ok": True, "settings": _public_settings(s)})

    async def chat(request):
        if not same_origin(request):
            return JSONResponse({"ok": False, "error": "Origem local necessária."}, status_code=403)
        try:
            body = await request.json()
        except Exception:
            return JSONResponse({"ok": False, "error": "JSON inválido."}, status_code=400)
        agent_id = _clean(body.get("agent_id") or "", 64)
        message = _clean(body.get("message") or "", MAX_MSG)
        if not message:
            return JSONResponse({"ok": False, "error": "Mensagem vazia."}, status_code=400)
        idx = _load_index(base)
        agents = idx.get("agents") or []
        agent = None
        for a in agents:
            if a.get("id") == agent_id:
                agent = a; break
        if not agent:
            return JSONResponse({"ok": False, "error": "Agente não encontrado."}, status_code=404)
        settings = idx.get("settings") or _default_settings()
        base_url = (settings.get("open_code_base_url") or _default_settings()["open_code_base_url"]).strip()
        api_key = settings.get("open_code_api_key") or ""
        model_id = agent.get("model_id") or settings.get("default_model_id") or DEFAULT_MODEL_ID
        # build text-only messages
        messages = []
        sys_prompt = _clean(agent.get("system_prompt") or "", MAX_PROMPT)
        # enforce text-only policy in system prompt
        guard = ("Você é um agente de conversa textual. Responda apenas em texto. "
                 "Não execute comandos, não acesse arquivos, não use navegador, não use MCP/ferramentas, não realize ações no PC.")
        full_system = (sys_prompt + "\n\n" + guard).strip() if sys_prompt else guard
        messages.append({"role": "system", "content": full_system})
        # optional history (text only)
        history = body.get("history") or []
        if isinstance(history, list):
            for h in history[-MAX_HISTORY:]:
                if not isinstance(h, dict): continue
                role = h.get("role")
                content = _clean(h.get("content") or "", MAX_MSG)
                if role in ("user", "assistant") and content:
                    messages.append({"role": role, "content": content})
        messages.append({"role": "user", "content": message})
        temperature = agent.get("temperature", 0.2)
        try:
            temperature = float(temperature)
        except Exception:
            temperature = 0.2
        temperature = max(0.0, min(2.0, temperature))
        import asyncio

        def _run_cli_chat():
            det = _detect_opencode()
            exe = det.get("cli_path") or det.get("path") or shutil.which("opencode")
            if not exe or not Path(str(exe)).exists():
                raise ValueError("OpenCode CLI não encontrado. Instale o OpenCode no computador.")
            if _is_gui_opencode(str(exe)):
                gui = str(exe)
                exe2 = ""
                for c in _candidate_opencode_paths():
                    if Path(c).exists() and not _is_gui_opencode(c):
                        exe2 = c
                        break
                if not exe2:
                    raise ValueError(f"OpenCode Desktop detectado ({gui}), mas o CLI opencode-cli.exe não foi encontrado.")
                exe = exe2
            # plain prompt for broad CLI compatibility
            parts = []
            for m in messages:
                role = m.get('role')
                content = _clean(m.get('content') or '', MAX_MSG)
                if not content: continue
                if role == 'system':
                    parts.append('[Sistema]\n' + content)
                elif role == 'user':
                    parts.append('Usuário: ' + content)
                elif role == 'assistant':
                    parts.append('Assistente: ' + content)
            prompt = "\n\n".join(parts).strip()
            args = [exe, "run"]
            if model_id:
                args += ["--model", str(model_id)]
            args += ["--", prompt]
            r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, cwd=str(base),
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            out = (r.stdout or "").strip()
            err = (r.stderr or "").strip()
            if r.returncode != 0 and not out:
                raise ValueError("OpenCode falhou: " + (err or out)[:400])
            texts = []
            for line in out.splitlines():
                line=line.strip()
                if not line: continue
                try:
                    ev = json.loads(line)
                except Exception:
                    ev = None
                if isinstance(ev, dict):
                    if ev.get("type") == "text":
                        part = ev.get("part") or {}
                        tx = part.get("text") if isinstance(part, dict) else None
                        if tx: texts.append(tx)
                    elif ev.get("type") == "assistant" and isinstance(ev.get("message"), dict):
                        tx = ev["message"].get("content")
                        if isinstance(tx, str): texts.append(tx)
                    elif isinstance(ev.get("text"), str):
                        texts.append(ev["text"])
            content = "\n".join(texts).strip() if texts else (out or err)
            return {"ok": True, "content": content[:8000], "model": model_id}

        # Prefer real OpenCode CLI (works with OpenCode Desktop install). Fallback to HTTP endpoint only when configured/reachable.
        try:
            det = _detect_opencode()
            has_cli = bool(det.get("cli_path") or (det.get("path") and not _is_gui_opencode(str(det.get("path")))))
            if has_cli:
                result = await asyncio.to_thread(_run_cli_chat)
            else:
                result = await asyncio.to_thread(_http_chat, base_url, api_key, model_id, messages, temperature, 1024)
        except ValueError as e:
            # if HTTP was attempted and failed but CLI exists, try CLI
            try:
                det = _detect_opencode()
                has_cli = bool(det.get("cli_path") or (det.get("path") and not _is_gui_opencode(str(det.get("path")))))
                if has_cli:
                    result = await asyncio.to_thread(_run_cli_chat)
                else:
                    return JSONResponse({"ok": False, "error": str(e)[:400]}, status_code=400)
            except Exception as e2:
                return JSONResponse({"ok": False, "error": str(e2)[:400]}, status_code=400)
        except Exception as e:
            return JSONResponse({"ok": False, "error": "Falha ao consultar o modelo: " + str(e)[:200]}, status_code=500)
        return JSONResponse({
            "ok": True,
            "agent_id": agent_id,
            "model": result.get("model") or model_id,
            "content": result.get("content") or "",
            "usage": result.get("usage"),
        })

    async def chat_direct(request):
        # Direct chat with an OpenCode model (motor mode). Runs inside FiveDays workspace.
        # Used by Engine Talking when an OpenCode model is selected.
        if not same_origin(request):
            return JSONResponse({"ok": False, "error": "Origem local necessária."}, status_code=403)
        try:
            body = await request.json()
        except Exception:
            return JSONResponse({"ok": False, "error": "JSON inválido."}, status_code=400)
        model_id = _clean(body.get("model_id") or "", 200)
        message = _clean(body.get("message") or "", MAX_MSG)
        if not message:
            return JSONResponse({"ok": False, "error": "Mensagem vazia."}, status_code=400)
        system_prompt = _clean(body.get("system_prompt") or "", MAX_PROMPT)
        history = body.get("history") or []
        # Build prompt
        parts = []
        if system_prompt:
            parts.append("[Instruções]\n" + system_prompt)
        if isinstance(history, list):
            for h in history[-MAX_HISTORY:]:
                if not isinstance(h, dict): continue
                role = h.get("role"); content = _clean(h.get("content") or "", MAX_MSG)
                if role in ("user","assistant") and content:
                    parts.append(("Usuário" if role=="user" else "Assistente") + ": " + content)
        parts.append("Usuário: " + message)
        prompt = "\n\n".join(parts)
        # run via opencode CLI (full motor, inside FiveDays workspace dir)
        import asyncio, subprocess, os, shutil
        det = _detect_opencode()
        exe = det.get("cli_path") or det.get("path") or shutil.which("opencode")
        if not exe or not Path(str(exe)).exists():
            return JSONResponse({"ok": False, "error": "OpenCode CLI não encontrado. Instale o OpenCode no computador."}, status_code=400)
        if _is_gui_opencode(str(exe)):
            # Never launch the desktop GUI exe as a CLI.
            gui = str(exe)
            exe = ""
            for c in _candidate_opencode_paths():
                if Path(c).exists() and not _is_gui_opencode(c):
                    exe = c
                    break
            if not exe:
                return JSONResponse({"ok": False, "error": f"OpenCode Desktop detectado ({gui}), mas o CLI opencode-cli.exe não foi encontrado."}, status_code=400)
        workdir = str(base)
        args = [exe, "run"]
        if model_id:
            args += ["--model", model_id]
        args += ["--", prompt]
        def _run():
            try:
                r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, cwd=workdir,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                out = (r.stdout or "").strip()
                err = (r.stderr or "").strip()
                if r.returncode != 0 and not out:
                    return {"ok": False, "error": ("OpenCode falhou: " + (err or out)[:400])}
                # parse json lines when available
                texts = []
                for line in out.splitlines():
                    line=line.strip()
                    if not line: continue
                    try:
                        ev = json.loads(line)
                    except Exception:
                        ev = None
                    if isinstance(ev, dict):
                        if ev.get("type") == "text":
                            part = ev.get("part") or {}
                            tx = part.get("text") if isinstance(part, dict) else None
                            if tx: texts.append(tx)
                        elif ev.get("type") == "assistant" and isinstance(ev.get("message"), dict):
                            tx = ev["message"].get("content")
                            if isinstance(tx,str): texts.append(tx)
                        elif isinstance(ev.get("text"), str):
                            texts.append(ev["text"])
                if texts:
                    return {"ok": True, "content": "\n".join(texts).strip(), "model": model_id}
                # plain text output (current opencode-cli behavior)
                raw = out if out else err
                return {"ok": True, "content": raw[:8000], "model": model_id}
            except subprocess.TimeoutExpired:
                return {"ok": False, "error": "Tempo limite ao consultar OpenCode."}
            except Exception as e:
                return {"ok": False, "error": str(e)[:300]}
        result = await asyncio.to_thread(_run)
        if not result.get("ok"):
            return JSONResponse(result, status_code=400)
        return JSONResponse(result)

    app.router.routes.extend([
        Route("/api/agents/status", status, methods=["GET"]),
        Route("/api/agents/models", models, methods=["GET"]),
        Route("/api/agents/list", list_agents, methods=["GET"]),
        Route("/api/agents/save", save_agent, methods=["POST"]),
        Route("/api/agents/delete", delete_agent, methods=["POST"]),
        Route("/api/agents/settings", save_settings, methods=["POST"]),
        Route("/api/agents/chat", chat, methods=["POST"]),
        Route("/api/agents/chat-direct", chat_direct, methods=["POST"]),
    ])

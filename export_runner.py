"""Native destination selection and explicit export types for Five Days Pro."""
from __future__ import annotations
import asyncio, hashlib, json, os, re, shutil, stat, threading, uuid, zipfile
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from starlette.responses import JSONResponse
from starlette.routing import Route
import adaptive_runner as adaptive
import desktop_runner as desktop

DESTINATIONS: dict[str, Path] = {}
LAST_RESULTS: dict[str, dict] = {}
RUNNING: set[str] = set()
LOCK = threading.Lock()
REPORTS = ("ESPECIFICACAO-FUNCIONAL.md", "especificacao-estatica.json",
           "VALIDACAO-FUNCIONAL.md", "PARECER-IA-LOCAL.md",
           "RESUMO-RECUPERACAO.md")

def not_link(p: Path) -> bool:
    s = p.lstat()
    return not stat.S_ISLNK(s.st_mode) and not (
        getattr(s, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )

def local_source(target: dict) -> Path:
    raw = desktop.core.target_source(target)
    if not raw or urlparse(raw).scheme.lower() in ("http", "https"):
        raise ValueError("Selecione uma cópia local autorizada.")
    p = Path(raw)
    if not p.is_absolute() or not p.exists() or not not_link(p):
        raise ValueError("Origem local ausente ou link não permitido.")
    return p.resolve(strict=True)

def real_dir(path: Path) -> Path:
    path = Path(path)
    if not path.is_absolute() or not path.is_dir():
        raise ValueError("Escolha uma pasta local existente.")
    # Reject reparse points in EVERY existing component, before resolving.
    for part in (path, *path.parents):
        if not not_link(part):
            raise ValueError("Destino contém link ou ponto de junção; escolha uma pasta real.")
    if os.name == "nt" and str(path).startswith("\\\\"):
        raise ValueError("Escolha uma pasta em um disco local, não um endereço de rede.")
    return path.resolve(strict=True)

def validate_destination(folder: Path, source: Path) -> Path:
    folder = real_dir(folder)
    src = source.resolve(strict=True)
    if src.is_dir() and (folder == src or folder.is_relative_to(src)):
        raise ValueError("O destino não pode ficar dentro da pasta original.")
    return folder

def default_folder(source: Path) -> Path:
    return source.parent / "recovery-results"

def choose_folder(start: Path) -> Path | None:
    if not desktop.webview.windows:
        raise ValueError("Janela do painel não está disponível.")
    api = desktop.webview.FileDialog.FOLDER
    selected = desktop.webview.windows[0].create_file_dialog(
        api, directory=str(start if start.is_dir() else start.parent),
        allow_multiple=False)
    if not selected:
        return None
    return Path(selected[0] if not isinstance(selected,str) else selected)

def available_reports(target_folder: Path) -> list[tuple[Path, str]]:
    folder = Path(target_folder).resolve(strict=True)
    found = []
    for name in REPORTS:
        p = folder / name
        if p.is_file() and not_link(p) and p.stat().st_size <= 10 * 1024**2:
            found.append((p, name))
    team = folder / "team-runs"
    if team.is_dir() and not_link(team):
        for p in sorted(team.iterdir())[:100]:
            if (p.is_file() and not_link(p) and re.fullmatch(r"[0-9a-f]{12}\.md",p.name)
                    and p.stat().st_size <= 10*1024**2):
                found.append((p, "team-runs/" + p.name))
    return found

def export_reports(target_folder: Path, output: Path) -> dict:
    files = available_reports(target_folder)
    if not files:
        raise ValueError("Gere primeiro o diagnóstico, a especificação ou o parecer local.")
    output = Path(output)
    if output.exists():
        raise ValueError("A saída já existe; nenhuma substituição será feita.")
    budget = sum(p.stat().st_size for p, _ in files)
    if shutil.disk_usage(output.parent).free < budget*2 + adaptive.RESERVE:
        raise ValueError("Espaço livre insuficiente para os relatórios.")
    output.mkdir(exist_ok=False)
    listed = []
    for src, rel in files:
        dest = output / rel
        dest.parent.mkdir(parents=True,exist_ok=True)
        with src.open("rb") as inp, dest.open("xb") as out:
            shutil.copyfileobj(inp,out)
        if adaptive.digest(src) != adaptive.digest(dest):
            raise ValueError("Relatório alterado durante a cópia; exportação não confirmada.")
        listed.append({"file":rel,"sha256":adaptive.digest(dest)})
    manifest = {"tipo":"relatorios","arquivos":listed,"functional_verified":False,
                "observacao":"Materiais de análise e evidência declarada; não são um projeto reconstruído nem certificam funcionamento."}
    with (output/"MANIFESTO-RELATORIOS.json").open("x",encoding="utf8") as f:
        json.dump(manifest,f,ensure_ascii=False,indent=2)
    zip_path = output/"relatorios.zip"
    with zipfile.ZipFile(zip_path,"x",zipfile.ZIP_DEFLATED) as z:
        for item in listed:
            z.write(output/item["file"],item["file"])
        z.write(output/"MANIFESTO-RELATORIOS.json","MANIFESTO-RELATORIOS.json")
    with zipfile.ZipFile(zip_path) as z:
        if z.testzip():
            raise ValueError("Falha de integridade do ZIP.")
    return {"status":"relatórios exportados","copied":len(listed),"blocked":0,
            "functional_verified":False,"output":str(output),"zip":str(zip_path),
            "kind":"reports"}

def make_output(folder: Path, source: Path, target: dict, kind: str) -> Path:
    folder = validate_destination(folder,source)
    label = re.sub(r"[^A-Za-z0-9_-]+","-",str(target.get("name","projeto"))).strip("-_")[:50] or "projeto"
    prefix = "relatorios" if kind=="reports" else "arquivos"
    # New output path every time; never reuse or overwrite any earlier output.
    return folder / f"{prefix}-{label}-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}"

def get_target(request):
    t = desktop.core.find_target(request.path_params["target_id"])
    if not t:
        raise ValueError("Alvo não encontrado.")
    return t

def selected_folder(target: dict, source: Path) -> Path:
    return DESTINATIONS.get(target["id"],default_folder(source))

async def summary(request):
    try:
        t = get_target(request); src = local_source(t)
        report_count = len(available_reports(desktop.core.target_dir(t)))
        return JSONResponse({"destination":str(selected_folder(t,src)),
                             "default":str(default_folder(src)),
                             "report_count":report_count,
                             "running":t["id"] in RUNNING,
                             "last":LAST_RESULTS.get(t["id"])})
    except (OSError,ValueError) as e:
        return JSONResponse({"error":str(e)[:200]},status_code=400)

async def pick(request):
    try:
        t = get_target(request); src = local_source(t)
        body = await request.json()
        if not isinstance(body,dict) or body.get("owner_confirmed") is not True:
            raise ValueError("Confirme autorização na aba Recuperação.")
        if t["id"] in RUNNING:
            return JSONResponse({"error":"Aguarde a exportação atual."},status_code=409)
        if body.get("reset") is True:
            DESTINATIONS.pop(t["id"],None)
            return JSONResponse({"destination":str(default_folder(src))})
        picked = await asyncio.to_thread(choose_folder,selected_folder(t,src))
        if picked is not None:
            DESTINATIONS[t["id"]] = validate_destination(picked,src)
        return JSONResponse({"destination":str(selected_folder(t,src)), "cancelled":picked is None})
    except (OSError,ValueError,RuntimeError) as e:
        return JSONResponse({"error":str(e)[:200]},status_code=400)

async def run(request):
    t = None; acquired=False
    try:
        t = get_target(request); src = local_source(t)
        body = await request.json()
        if not isinstance(body,dict) or body.get("owner_confirmed") is not True:
            raise ValueError("Confirme autorização na aba Recuperação.")
        kind = body.get("kind","files")
        if kind not in {"files","reports"}:
            raise ValueError("Tipo inválido. Reconstrução funcional exige implementação e testes independentes.")
        if body.get("mode") not in desktop.MODES:
            raise ValueError("Selecione um modo na aba Recuperação.")
        with LOCK:
            if t["id"] in RUNNING:
                return JSONResponse({"error":"Exportação em andamento."},status_code=409)
            RUNNING.add(t["id"]); acquired=True
        folder = selected_folder(t,src)
        if t["id"] not in DESTINATIONS and not folder.exists():
            real_dir(folder.parent)
            folder.mkdir(exist_ok=True)
        output = make_output(folder,src,t,kind)
        if kind == "files":
            result = await asyncio.to_thread(adaptive.preserve,str(src),output,body["mode"],body.get("ai_plan") is True)
            result["kind"]="files"; result["zip"]=str(output/"recuperacao.zip")
        else:
            result = await asyncio.to_thread(export_reports,desktop.core.target_dir(t),output)
        LAST_RESULTS[t["id"]] = result
        return JSONResponse(result)
    except (OSError,ValueError,RuntimeError,zipfile.BadZipFile) as e:
        return JSONResponse({"error":str(e)[:200]},status_code=400)
    finally:
        if acquired:
            with LOCK: RUNNING.discard(t["id"])

async def open_result(request):
    try:
        t = get_target(request); src = local_source(t)
        last = LAST_RESULTS.get(t["id"])
        if not last:
            raise ValueError("Nenhuma exportação confirmada nesta sessão.")
        actual = validate_destination(Path(last["output"]),src)
        opener = getattr(os,"startfile",None)
        if opener is None:
            raise ValueError("Abertura nativa indisponível neste sistema.")
        # Only open the real result path created by this process, never a request-supplied path.
        await asyncio.to_thread(opener,str(actual))
        return JSONResponse({"opened":True})
    except (OSError,ValueError,RuntimeError) as e:
        return JSONResponse({"error":str(e)[:200]},status_code=400)

def install(app):
    """Register independent routes, retaining existing session middleware."""
    app.router.routes.extend([
        Route("/api/export/{target_id}",summary,methods=["GET"]),
        Route("/api/export/{target_id}",run,methods=["POST"]),
        Route("/api/export/{target_id}/pick",pick,methods=["POST"]),
        Route("/api/export/{target_id}/open",open_result,methods=["POST"]),
    ])
    return app


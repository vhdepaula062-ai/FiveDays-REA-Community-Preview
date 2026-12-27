
from __future__ import annotations
import json, os, secrets, socket, stat, sys, threading, time
from pathlib import Path
from urllib.parse import urlparse
import webview, uvicorn
from starlette.responses import JSONResponse, RedirectResponse, Response
from starlette.routing import Route
from starlette.middleware.base import BaseHTTPMiddleware
import server as core

_base=Path(sys.executable).resolve().parent if getattr(sys,"frozen",False) else Path(__file__).resolve().parent
def _pick_real_base(base: Path) -> Path:
    for c in [base, base.parent, base.parent.parent]:
        try:
            lm = c / 'local-models'
            has_real = (lm / 'models').exists() and any((lm/'models').glob('*.gguf'))
            has_runtime = (lm / 'runtime' / 'llama-server.exe').exists()
            if has_real or has_runtime:
                return c
        except Exception:
            pass
    for c in [base, base.parent, base.parent.parent]:
        if (c / 'local-models').exists():
            return c
    return base
BASE=_pick_real_base(_base)
MODES={"restauracao","parcial","integral"}
FEATURES={"Inicialização e encerramento","Navegação e atalhos","Entradas e formulários","Operações principais","Leitura e gravação de dados","Importação e exportação","Configurações e dependências","Integrações autorizadas","Tratamento de erros","Desempenho e compatibilidade"}
STATES={"pending","observed","rebuilt","verified","blocked","na"}
OWNED=set()
TOKEN=secrets.token_urlsafe(32)
RUNTIME={}
def read_plan(target):
    f=core.target_dir(target)/"desktop-plan.json"
    if not f.exists(): return {}
    return json.loads(f.read_text(encoding="utf-8"))
def write_plan(target,record):
    folder=core.target_dir(target)
    f=folder/"desktop-plan.json"; tmp=folder/"desktop-plan.tmp"
    tmp.write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding="utf-8"); os.replace(tmp,f)
    rows=record.get("matrix",[])
    valid=sum(x["status"]=="verified" and bool(x["evidence"]) for x in rows)
    n=sum(x["status"]!="na" for x in rows)
    text=["# Matriz de validação funcional","",f"Modo: {record.get('mode','restauracao')}",f"Cobertura declarada pelo operador: {valid}/{n} áreas com evidência.", "", "Não é certificação automática de equivalência."]
    if record.get("diagnostic"):
        text += ["", "## Diagnóstico",record["diagnostic"]["summary"], "Modo recomendado: "+record["diagnostic"]["recommended"]]
    for x in rows:text+=["",f"## {x['feature']}: {x['status']}",x["evidence"] or "Sem evidência."]
    (folder/"VALIDACAO-FUNCIONAL.md").write_text("\n".join(text),encoding="utf-8")
def diagnose(source):
    remote=urlparse(source).scheme.lower() in ("http","https")
    if remote:
        return {"summary":"Origem remota identificada. Nenhum acesso externo ou download iniciado.",
                "recommended":"Avaliar cópia local autorizada",
                "next_steps":["Obter o próprio código pelo repositório original ou exportação autorizada.","Adicionar a pasta local ao painel."]}
    path=Path(source)
    if not path.exists():
        return {"summary":"Caminho não encontrado.","recommended":"integral / localizar backup","next_steps":["Localizar cópia legítima ou referência de funcionamento."]}
    if path.is_symlink() or getattr(os.lstat(path),"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:
        return {"summary":"Origem aponta para um link/reparse point; não seguido.","recommended":"Selecionar pasta real","next_steps":["Escolher um caminho diretamente autorizado."]}
    if path.is_file():
        ext=path.suffix.lower()
        return {"summary":f"Arquivo local: {ext or 'sem extensão'} | {path.stat().st_size:,} bytes. Conteúdo não executado.",
                "recommended":"integral" if ext in {".exe",".dll",".msi",".zip",".7z",".rar"} else "parcial",
                "next_steps":["Inventariar o material acessível.","Se houver criptografia, usar senha legítima ou registrar bloqueio.","Validar fluxos na cópia isolada."]}
    sources={".py",".js",".ts",".tsx",".jsx",".cs",".rs",".go",".java",".kt",".cpp",".c",".html",".css",".swift"}
    count=code=manifests=binary=skipped=0; limit=50000
    excluded={"node_modules",".git",".venv","venv","__pycache__","build","dist",".cache"}
    for current, dirs, files in os.walk(path,followlinks=False):
        safe=[]
        for name in dirs:
            try:
                s=os.lstat(Path(current)/name)
                if name.lower() in excluded or getattr(s,"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:skipped+=1
                else:safe.append(name)
            except OSError:skipped+=1
        dirs[:]=safe
        for name in files:
            try:
                f=Path(current)/name; s=os.lstat(f)
                if getattr(s,"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:continue
                count+=1; code+=f.suffix.lower() in sources
                manifests+=name.lower() in {"package.json","pyproject.toml","requirements.txt","cargo.toml","pom.xml","go.mod","pubspec.yaml"} or f.suffix.lower()==".csproj"
                binary+=f.suffix.lower() in {".exe",".dll",".msi",".zip",".7z",".rar"}
            except OSError:skipped+=1
            if count>=limit:break
        if count>=limit:break
    rec="restauracao" if code and manifests else "parcial" if code else "integral"
    return {"summary":f"Pasta local: {count:,} arquivos catalogados por extensão; {code:,} arquivos de código; {manifests} manifestos; {binary} binários/arquivos compactados. {skipped} pastas/entradas ignoradas (dependências, links ou inacessíveis)."+(" Limite de inventário atingido." if count>=limit else ""),
            "recommended":rec,"next_steps":["Recomendação por metadados, não por equivalência.","Verificar dependências e configurações sem expor valores secretos.","Registrar os casos de teste na matriz."]}
async def plan(request):
    t=core.find_target(request.path_params["target_id"])
    if not t:return JSONResponse({"error":"Alvo não encontrado"},status_code=404)
    record=read_plan(t)
    if request.method=="GET":return JSONResponse(record)
    body=await request.json()
    if not isinstance(body,dict) or body.get("owner_confirmed") is not True or body.get("mode") not in MODES:
        return JSONResponse({"error":"Confirme autoria e escolha o modo"},status_code=400)
    OWNED.add(t["id"])
    record["mode"]=body["mode"]
    if request.url.path.endswith("/diagnose"):
        import asyncio
        record["diagnostic"]=await asyncio.to_thread(diagnose,core.target_source(t))
    else:
        rows=body.get("matrix",[]); seen=set()
        if not isinstance(rows,list) or len(rows)>len(FEATURES):return JSONResponse({"error":"Matriz inválida"},status_code=400)
        clean=[]
        for x in rows:
            if not isinstance(x,dict) or x.get("feature") not in FEATURES or x["feature"] in seen or x.get("status") not in STATES or not isinstance(x.get("evidence"),str) or len(x["evidence"])>2000:
                return JSONResponse({"error":"Linha inválida"},status_code=400)
            if x["status"]=="verified" and not x["evidence"].strip():return JSONResponse({"error":"Informe evidência para cada validação"},status_code=400)
            seen.add(x["feature"]);clean.append({k:x[k] for k in ("feature","status","evidence")})
        record["matrix"]=clean
    write_plan(t,record)
    return JSONResponse(record)
async def guarded_job(request):
    t=core.find_target(request.path_params["target_id"])
    if not t:return JSONResponse({"error":"Alvo não encontrado"},status_code=404)
    body=await request.json()
    if body.get("owner_confirmed") is not True or t["id"] not in OWNED:return JSONResponse({"error":"Execute o diagnóstico autorizado primeiro"},status_code=403)
    src=core.target_source(t)
    if urlparse(src).scheme.lower() in ("http","https") or not Path(src).exists():return JSONResponse({"error":"Use uma cópia local autorizada do seu projeto."},status_code=400)
    # Do not automatically execute binaries, recover credentials, or access third-party services.
    allowed={"triage","inventory","report_artifact","package_export","full_recover"}
    if body.get("kind") not in allowed:return JSONResponse({"error":"Etapa não habilitada no modo desktop seguro"},status_code=403)
    if body.get("engine") or (body.get("options") or {}).get("ai_plan"):return JSONResponse({"error":"Análise externa desabilitada"},status_code=403)
    return await core.api_start_job(request)
def make_app(port):
    RUNTIME["port"]=int(port)
    core.FULL_RECOVER_ARTIFACT_STEPS=["triage","inventory","report_artifact"]
    app=core.create_app()
    app.router.routes[:]=[r for r in app.router.routes if not getattr(r,"path","").startswith("/api/computer") and getattr(r,"path","")!="/api/targets/{target_id}/jobs"]
    app.router.routes.extend([Route("/api/desktop/{target_id}",plan,methods=["GET","POST"]),Route("/api/desktop/{target_id}/diagnose",plan,methods=["POST"]),Route("/api/targets/{target_id}/jobs",guarded_job,methods=["POST"])])
    class Guard(BaseHTTPMiddleware):
        async def dispatch(self,request,call_next):
            origin=f"http://127.0.0.1:{port}"
            if request.headers.get("host")!=f"127.0.0.1:{port}":return JSONResponse({"error":"Local somente"},status_code=403)
            if request.url.path=="/" and secrets.compare_digest(request.query_params.get("session",""),TOKEN):
                response=RedirectResponse("/",302);response.set_cookie("byet_desktop",TOKEN,httponly=True,samesite="strict");return response
            req_origin=request.headers.get("origin")
            if request.method=="OPTIONS":
                if req_origin not in (None,origin):return JSONResponse({"error":"Origem inválida"},status_code=403)
                return Response(status_code=204, headers={
                    "Access-Control-Allow-Origin": origin,
                    "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
                    "Access-Control-Allow-Headers": "Content-Type, Accept",
                    "Access-Control-Max-Age": "600",
                    "Vary": "Origin",
                })
            if not secrets.compare_digest(request.cookies.get("byet_desktop",""),TOKEN):return JSONResponse({"error":"Sessão local necessária"},status_code=401)
            if request.method=="POST" and req_origin not in (None,origin):return JSONResponse({"error":"Origem inválida"},status_code=403)
            return await call_next(request)
    app.add_middleware(Guard)
    return app
def main():
    with socket.socket() as s:s.bind(("127.0.0.1",0));port=s.getsockname()[1]
    config=uvicorn.Config(make_app(port),host="127.0.0.1",port=port,log_level="warning",access_log=False)
    service=uvicorn.Server(config)
    threading.Thread(target=service.run,daemon=True).start()
    deadline=time.monotonic()+12
    while not service.started and time.monotonic()<deadline:time.sleep(.05)
    if not service.started:raise RuntimeError("Não foi possível iniciar painel local")
    window=webview.create_window("FiveDays REA - R39 P0Day",f"http://127.0.0.1:{port}/?session={TOKEN}",width=1320,height=850,min_size=(950,640),background_color="#111820",text_select=True)
    try:webview.start(gui="edgechromium",debug=False,private_mode=True)
    finally:service.should_exit=True
if __name__=="__main__":main()

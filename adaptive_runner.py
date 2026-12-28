
from __future__ import annotations
import os, stat, uuid, shutil, hashlib, json, zipfile, re
from pathlib import Path, PurePosixPath
from urllib.parse import urlparse
from starlette.responses import JSONResponse
from starlette.routing import Route
import desktop_runner as desktop

MAX_FILES=50000
MAX_BYTES=512*1024*1024
RESERVE=768*1024*1024
def reparse(p):
    s=os.lstat(p)
    return stat.S_ISLNK(s.st_mode) or bool(getattr(s,"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT)
def safe_name(name):
    name=name.replace("\\","/")
    parts=PurePosixPath(name).parts
    if not parts or name.startswith("/") or any(x in (".","..","/") or ":" in x or x.endswith((" ",".")) or re.match(r"(?i)^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(\.|$)",x) for x in parts):return None
    return Path(*parts)
def digest(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        while chunk:=f.read(1024*1024):h.update(chunk)
    return h.hexdigest()
def preserve(source,output,mode,ai_plan=False):
    if mode not in desktop.MODES:raise ValueError("Modo inválido")
    if urlparse(str(source)).scheme.lower() in ("http","https"):raise ValueError("Use uma cópia local obtida por acesso autorizado.")
    raw=Path(source)
    if not raw.exists() or reparse(raw):raise ValueError("Origem local ausente ou link não permitido.")
    src=raw.resolve(); out=Path(output).resolve()
    if src.is_dir() and (src==Path(src.anchor) or out.is_relative_to(src)):raise ValueError("Escolha um projeto específico; saída não pode ficar dentro da origem.")
    if out.exists():raise ValueError("Saída já existe.")
    budget=min(MAX_BYTES,max(0,(shutil.disk_usage(out.parent).free-RESERVE)//2))
    if budget<1024*1024:raise ValueError("Espaço livre insuficiente para cópia e exportação.")
    out.mkdir(); work=out/"workspace";work.mkdir()
    listed=[];blocked=[];total=0;seen=set()
    def copy_stream(rel,size,reader):
        nonlocal total
        key=rel.as_posix().casefold()
        if key in seen:blocked.append({"path":str(rel),"reason":"duplicado"});return
        if len(listed)>=MAX_FILES or total+size>budget:blocked.append({"path":str(rel),"reason":"limite de espaço/arquivos"});return
        dest=(work/rel).resolve()
        if not dest.is_relative_to(work):blocked.append({"path":str(rel),"reason":"caminho inválido"});return
        dest.parent.mkdir(parents=True,exist_ok=True)
        n=0;h=hashlib.sha256()
        try:
            with reader() as f,dest.open("xb") as g:
                while chunk:=f.read(1024*1024):
                    n+=len(chunk)
                    if n>size or total+n>budget:raise ValueError("tamanho excedido")
                    h.update(chunk);g.write(chunk)
            if n!=size or digest(dest)!=h.hexdigest():raise ValueError("falha de integridade")
        except Exception as e:
            if dest.is_file():dest.unlink()
            blocked.append({"path":str(rel),"reason":type(e).__name__+": "+str(e)[:120]});return
        total+=n;seen.add(key);listed.append({"path":rel.as_posix(),"size":n,"sha256":h.hexdigest()})
    if src.is_dir():
        for base,dirs,files in os.walk(src,followlinks=False):
            keep=[]
            for name in dirs:
                f=Path(base)/name
                try:
                    if reparse(f):blocked.append({"path":str(f.relative_to(src)),"reason":"link não seguido"})
                    else:keep.append(name)
                except OSError:blocked.append({"path":str(f.relative_to(src)),"reason":"inacessível"})
            dirs[:]=keep
            for name in files:
                f=Path(base)/name
                try:
                    if reparse(f):blocked.append({"path":str(f.relative_to(src)),"reason":"link não seguido"});continue
                    rel=safe_name(f.relative_to(src).as_posix())
                    if rel is None:blocked.append({"path":str(f.relative_to(src)),"reason":"nome inválido"});continue
                    copy_stream(rel,f.stat().st_size,lambda f=f:f.open("rb"))
                except OSError:blocked.append({"path":str(f.relative_to(src)),"reason":"inacessível"})
    elif zipfile.is_zipfile(src):
        with zipfile.ZipFile(src) as z:
            for item in z.infolist():
                if item.is_dir():continue
                rel=safe_name(item.filename)
                if rel is None or stat.S_ISLNK(item.external_attr>>16):blocked.append({"path":item.filename,"reason":"caminho/link inseguro"});continue
                if item.flag_bits&1:blocked.append({"path":item.filename,"reason":"criptografado; senha legítima necessária"});continue
                copy_stream(rel,item.file_size,lambda item=item:z.open(item))
    else:
        rel=safe_name(src.name)
        if rel is None:raise ValueError("Nome inválido")
        copy_stream(rel,src.stat().st_size,lambda:src.open("rb"))
        blocked.append({"path":src.name,"reason":"artefato preservado; código-fonte e funcionamento não demonstrados"})
    result={"mode":mode,"status":"parcial" if blocked else "arquivos acessíveis preservados","copied":len(listed),"bytes":total,"blocked":len(blocked),"output":str(out),"ai_plan":bool(ai_plan),"functional_verified":False}
    (out/"manifesto.json").write_text(json.dumps({"files":listed,"pending":blocked,"result":result},ensure_ascii=False,indent=2),encoding="utf8")
    report=["# Relatório de recuperação","",f"Modo: {mode}",f"Materiais verificados por SHA-256: {len(listed)}",f"Bytes: {total}",f"Pendências: {len(blocked)}","", "## Limitações","Não foi iniciado nenhum executável ou serviço externo. A preservação de arquivos não comprova funcionamento ou reconstrução integral.","","## Pendências"]
    report.extend("- "+str(x["path"])+": "+str(x["reason"]) for x in blocked[:1000])
    (out/"RELATORIO.md").write_text("\n".join(report),encoding="utf8")
    if ai_plan:
        (out/"PLANO-IA.md").write_text("# Plano de reconstrução autorizado\n\n1. Revisar manifesto e identificar módulos faltantes.\n2. Criar uma cópia de trabalho separada; não modificar originais.\n3. Registrar requisitos e testes funcionais observáveis autorizados.\n4. Implementar somente funcionalidades próprias comprovadas; reconfigurar credenciais por meios oficiais.\n5. Comparar resultados e registrar pendências. Nenhuma equivalência presumida.\n\nNenhum arquivo foi transmitido a uma LLM. Selecione e revise materiais antes de compartilhar.",encoding="utf8")
    with zipfile.ZipFile(out/"recuperacao.zip","w",zipfile.ZIP_DEFLATED,compresslevel=3) as z:
        for row in listed:z.write(work/row["path"],"workspace/"+row["path"])
        for fn in ("manifesto.json","RELATORIO.md","PLANO-IA.md"):
            if (out/fn).exists():z.write(out/fn,fn)
    with zipfile.ZipFile(out/"recuperacao.zip") as z:
        if z.testzip():raise ValueError("Falha na verificação ZIP")
    return result

async def run_adaptive(request):
    import asyncio
    target=desktop.core.find_target(request.path_params["target_id"])
    if not target:return JSONResponse({"error":"Alvo não encontrado"},status_code=404)
    body=await request.json()
    if not isinstance(body,dict) or body.get("owner_confirmed") is not True or body.get("mode") not in desktop.MODES:return JSONResponse({"error":"Confirme autoria e modo"},status_code=400)
    source=desktop.core.target_source(target)
    if urlparse(source).scheme.lower() in ("http","https"):
        return JSONResponse({"error":"Use uma cópia local autorizada."},status_code=400)
    path=Path(source)
    if not path.exists() or reparse(path):
        return JSONResponse({"error":"Origem local indisponível."},status_code=400)
    folder=path.resolve().parent/"recovery-results"
    if folder.exists() and reparse(folder):
        return JSONResponse({"error":"Destino é um link; escolha outra origem."},status_code=400)
    folder.mkdir(exist_ok=True)
    try:result=await asyncio.to_thread(preserve,source,folder/uuid.uuid4().hex[:12],body["mode"],bool(body.get("ai_plan")))
    except Exception as e:return JSONResponse({"error":str(e)[:200]},status_code=400)
    return JSONResponse(result)
original_make_app=desktop.make_app
def make_app(port):
    app=original_make_app(port)
    app.router.routes[:]=[r for r in app.router.routes if getattr(r,"path","")!="/api/targets/{target_id}/jobs"]
    app.router.routes.append(Route("/api/adaptive/{target_id}",run_adaptive,methods=["POST"]))
    return app
if __name__=="__main__":
    desktop.make_app=make_app
    desktop.main()

"""One-shot consent for bounded LOCAL inspection; never execute model-provided commands."""
from __future__ import annotations
import ctypes,os,platform,shutil,struct,stat,secrets,time,threading
from pathlib import Path
from starlette.responses import JSONResponse
from starlette.routing import Route
MAX_SECONDS=120
ALLOWED={".exe",".dll",".msi",".zip",".7z",".rar",".py",".js",".ts",".rs",".cs",".c",".cpp",".java",".kt",".go",".html",".css"}
def reparse(path):
    st=os.lstat(path)
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st,"st_file_attributes",0)&0x400)
def selected_path(core,target_id):
    if not isinstance(target_id,str) or not target_id.strip():raise ValueError("Selecione um alvo proprio.")
    target=core.find_target(target_id)
    if not isinstance(target,dict) or target.get("id")!=target_id:raise ValueError("Alvo inexistente.")
    raw=core.target_source(target)
    if not isinstance(raw,(str,Path)):raise ValueError("Origem invalida.")
    p=Path(raw)
    if not p.is_absolute() or str(p).startswith(("\\\\","//")) or p==Path(p.anchor):raise ValueError("Selecione um projeto ou arquivo local especifico; sem disco inteiro.")
    if any(part==".." for part in p.parts) or not p.exists():raise ValueError("Origem local indisponivel.")
    for ancestor in (p,*p.parents):
        if reparse(ancestor):raise ValueError("Links e pontos de junção nao sao seguidos.")
    resolved=p.resolve(strict=True)
    if resolved!=p.resolve():raise ValueError("Origem alterada.")
    if not resolved.is_dir() and not resolved.is_file():raise ValueError("Origem local indisponivel.")
    # No broad system folders, browser profiles, home directory or credential locations.
    blocked={"windows","programdata","appdata","system volume information","$recycle.bin",".ssh",".aws",".gnupg","credentials","secrets","cookies"}
    if any(part.casefold() in blocked for part in resolved.parts[1:]):raise ValueError("Pasta sensivel nao autorizada por este modo.")
    if resolved.is_dir() and resolved in {Path.home().resolve(),Path.home().parent.resolve()}:raise ValueError("Selecione uma pasta de projeto especifica.")
    return resolved
class Grants:
    def __init__(self,clock=time.monotonic):self.clock=clock;self.lock=threading.Lock();self.record=None
    def issue(self,scope,target_id,confirmed,core):
        if confirmed is not True or scope not in ("system","target"):raise ValueError("Permissao explicita necessaria.")
        path=selected_path(core,target_id) if scope=="target" else None
        if scope=="system" and target_id is not None:raise ValueError("Escopo de sistema nao aceita alvo.")
        token=secrets.token_urlsafe(32)
        with self.lock:self.record=(token,scope,target_id,str(path) if path else None,self.clock()+MAX_SECONDS)
        return token
    def consume(self,token,target_id,core):
        with self.lock:
            rec=self.record
            if not rec or not isinstance(token,str) or not secrets.compare_digest(token,rec[0]):raise ValueError("Permissao local ausente ou invalida.")
            self.record=None # one shot, including failure
        _,scope,expected,path,expires=rec
        if self.clock()>expires:raise ValueError("Permissao expirada; autorize novamente.")
        if scope=="target":
            if target_id!=expected or str(selected_path(core,target_id))!=path:raise ValueError("O alvo mudou; autorize novamente.")
        elif target_id is not None:raise ValueError("Permissao de sistema nao permite alvo.")
        return scope,Path(path) if path else None
GRANTS=Grants()
def pe_metadata(p):
    result={"tipo":"arquivo","extensao":p.suffix.lower(),"bytes":p.stat().st_size,"executado":False}
    if p.suffix.lower() not in (".exe",".dll"):return result
    size=result["bytes"]
    with p.open("rb") as f:
        h=f.read(64)
        if len(h)!=64 or h[:2]!=b"MZ":return dict(result,pe_valido=False)
        offset=struct.unpack_from("<I",h,60)[0]
        if offset<64 or offset>min(size-24,1024*1024):return dict(result,pe_valido=False)
        f.seek(offset);hdr=f.read(24)
        if len(hdr)!=24 or hdr[:4]!=b"PE\0\0":return dict(result,pe_valido=False)
        machine,sections=struct.unpack_from("<HH",hdr,4);optlen,chars=struct.unpack_from("<HH",hdr,20)
        if optlen<2 or offset+24+optlen>size or not 1<=sections<=96:return dict(result,pe_valido=False)
        opt=f.read(min(optlen,72));magic=struct.unpack_from("<H",opt,0)[0]
        if magic not in (0x10b,0x20b):return dict(result,pe_valido=False)
        subsystem=struct.unpack_from("<H",opt,68)[0] if len(opt)>=70 else None
        result.update(pe_valido=True,arquitetura={0x14c:"x86",0x8664:"x64",0xaa64:"ARM64"}.get(machine,"outra"),formato="PE32+" if magic==0x20b else "PE32",secoes=sections,dll=bool(chars&0x2000),subsistema={2:"GUI",3:"console"}.get(subsystem,"outro ou desconhecido"),instalador="nao determinado pelo cabecalho")
    return result
def machine_snapshot(path=None):
    result={"sistema":platform.system(),"versao":platform.release(),"arquitetura":platform.machine(),"cpus_logicas":os.cpu_count(),"runtime_executado":False,"escopo":"leitura local somente"}
    try:
        import psutil
        mem=psutil.virtual_memory();result["ram_gib"]={"total":round(mem.total/2**30,2),"livre":round(mem.available/2**30,2)}
    except (ImportError,OSError):
        if os.name=="nt":
            class M(ctypes.Structure):
                _fields_=[("length",ctypes.c_ulong),("load",ctypes.c_ulong)]+[(n,ctypes.c_ulonglong) for n in ("total","avail","totalpage","availpage","totalvirtual","availvirtual","availlext")]
            m=M();m.length=ctypes.sizeof(m)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
                result["ram_gib"]={"total":round(m.total/2**30,2),"livre":round(m.avail/2**30,2)}
    drive=Path(path.anchor) if path else Path.cwd().anchor
    try:d=shutil.disk_usage(drive);result["disco_gib"]={"total":round(d.total/2**30,2),"livre":round(d.free/2**30,2)}
    except OSError:pass
    if path:
        if path.is_file():result["alvo"]=pe_metadata(path)
        else:result["alvo"]={"tipo":"pasta","executado":False,"analise":"inventario estatico pelo motor autorizado"}
    return result
def install(app,core):
    async def grant(req):
        try:
            # Local authenticated session + same-origin POST, not callable by model outputs.
            if req.headers.get("origin")!=str(req.base_url).rstrip("/"):return JSONResponse({"error":"Origem local necessaria."},status_code=403)
            d=await req.json();token=GRANTS.issue(d.get("scope"),d.get("target_id"),d.get("confirmed"),core)
            return JSONResponse({"token":token,"expires_seconds":MAX_SECONDS})
        except (ValueError,TypeError,OSError,AttributeError) as e:return JSONResponse({"error":str(e)[:160]},status_code=400)
    app.router.routes.append(Route("/api/team/local-grant",grant,methods=["POST"]))

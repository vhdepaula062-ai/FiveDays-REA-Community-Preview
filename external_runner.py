"""Optional external-tool handoff. No automatic prompts, account access, or agent calls."""
from __future__ import annotations
import asyncio, json, os, shutil, stat, subprocess, sys, uuid
from pathlib import Path
from urllib.parse import urlparse
from starlette.responses import JSONResponse
from starlette.routing import Route

BASE=Path(sys.executable).resolve().parent if getattr(sys,"frozen",False) else Path(__file__).resolve().parent
WORK_ROOT=BASE/"external-workspaces"
PROVIDERS={
    "codex":{"label":"OpenAI Codex","recipient":"OpenAI (conta selecionada no Codex)","website":"https://developers.openai.com/codex/"},
    "antigravity":{"label":"Google Antigravity","recipient":"Google ou provedor escolhido no Antigravity","website":"https://antigravity.google/"},
    "claude":{"label":"Anthropic Claude Code","recipient":"Anthropic ou provedor configurado no Claude Code","website":"https://code.claude.com/docs/"},
    "opencode":{"label":"OpenCode","recipient":"Provedor/modelo selecionado no OpenCode","website":"https://opencode.ai/docs/"},
}

def no_link(path):
    st=Path(path).lstat()
    return not stat.S_ISLNK(st.st_mode) and not (getattr(st,"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT)

def real_path(path,root=None):
    try:
        p=Path(path)
        if not p.is_absolute() or not p.exists():return None
        for x in (p,*p.parents):
            if not no_link(x):return None
        actual=p.resolve(strict=True)
        if root is not None and not actual.is_relative_to(Path(root).resolve(strict=True)):return None
        return actual
    except (OSError,ValueError):return None

def native_exe(path,root=None):
    p=real_path(path,root)
    if not p or not p.is_file() or p.suffix.lower()!=".exe":return None
    try:
        with p.open("rb") as f:
            return p if f.read(2)==b"MZ" else None
    except OSError:return None

def pe_metadata(path):
    """Read Windows PE version resources using the built-in version.dll API."""
    try:
        import ctypes
        from ctypes import wintypes
        api=ctypes.WinDLL("version",use_last_error=True)
        size_fn=api.GetFileVersionInfoSizeW
        size_fn.argtypes=[wintypes.LPCWSTR,ctypes.POINTER(wintypes.DWORD)]
        size_fn.restype=wintypes.DWORD
        info_fn=api.GetFileVersionInfoW
        info_fn.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,ctypes.c_void_p]
        info_fn.restype=wintypes.BOOL
        query=api.VerQueryValueW
        query.argtypes=[ctypes.c_void_p,wintypes.LPCWSTR,ctypes.POINTER(ctypes.c_void_p),ctypes.POINTER(wintypes.UINT)]
        query.restype=wintypes.BOOL
        handle=wintypes.DWORD()
        size=size_fn(str(path),ctypes.byref(handle))
        if not size or size>8*1024*1024:return {}
        buf=ctypes.create_string_buffer(size)
        if not info_fn(str(path),0,size,buf):return {}
        ptr=ctypes.c_void_p();length=wintypes.UINT()
        if not query(buf,r"\VarFileInfo\Translation",ctypes.byref(ptr),ctypes.byref(length)):return {}
        if not ptr.value or length.value<4:return {}
        pairs=ctypes.cast(ptr,ctypes.POINTER(ctypes.c_ushort))
        translations=[(pairs[i],pairs[i+1]) for i in range(0,min(length.value//2,8)-1,2)]
        values={}
        for lang,cp in translations:
            for key in ("CompanyName","ProductName","FileDescription","OriginalFilename"):
                ptr=ctypes.c_void_p();length=wintypes.UINT()
                sub="\\StringFileInfo\\%04x%04x\\%s"%(lang,cp,key)
                if query(buf,sub,ctypes.byref(ptr),ctypes.byref(length)) and ptr.value and 0<length.value<4096:
                    values.setdefault(key,ctypes.wstring_at(ptr,length.value).rstrip("\0"))
        return values
    except (OSError,ValueError,AttributeError):
        return {}


def manifest(path,expected,repo_fragment):
    try:
        p=real_path(path)
        if not p or not p.is_file() or p.stat().st_size>256*1024:return False
        data=json.loads(p.read_text(encoding="utf-8-sig"))
        if not isinstance(data,dict):return False
        repository=data.get("repository") or data.get("homepage") or ""
        if isinstance(repository,dict):repository=repository.get("url","")
        if not isinstance(repository,str):return False
        u=urlparse(repository.removeprefix("git+"))
        expected_path="/"+repo_fragment.split("/",1)[1].casefold()
        return (data.get("name")==expected and u.scheme=="https" and u.netloc.casefold()=="github.com"
                and u.path.casefold().rstrip("/").removesuffix(".git")==expected_path)
    except (OSError,ValueError,TypeError):return False

def vendor_match(path,provider,meta=pe_metadata):
    d=meta(path)
    company=str(d.get("CompanyName","")).casefold().strip()
    product=(str(d.get("ProductName",""))+" "+str(d.get("FileDescription",""))).casefold()
    if provider=="antigravity":return company in {"google","google llc","google inc."} and "antigravity" in product
    if provider=="opencode":return company in {"opencode","sst","anomaly"} and "opencode" in product
    if provider=="codex":return "openai" in company and "codex" in product
    if provider=="claude":return "anthropic" in company and "claude" in product
    return False

def detect_installations(localapp=None,appdata=None,home=None,which=shutil.which,meta=pe_metadata):
    # Fixed known locations and matching vendor/package metadata. Never trust arbitrary PATH scripts.
    local=Path(localapp or os.environ.get("LOCALAPPDATA") or "")
    roaming=Path(appdata or os.environ.get("APPDATA") or "")
    home=Path(home or os.environ.get("USERPROFILE") or "")
    out={}
    def save(key,exe,kind,source):
        if key not in out:out[key]={"exe":exe,"kind":kind,"source":source}
    programs=local/"Programs"
    # Known desktop distributions.
    for key,rel in (("antigravity","Antigravity/Antigravity.exe"),
                    ("antigravity","Antigravity IDE/Antigravity IDE.exe"),
                    ("opencode","ai.opencode.desktop/opencode-desktop.exe")):
        exe=native_exe(programs/rel,programs)
        if exe and vendor_match(exe,key,meta):save(key,exe,"desktop","instalação conhecida + identidade do fabricante")
    npm=roaming/"npm"/"node_modules"
    codex=npm/"@openai"/"codex"
    if manifest(codex/"package.json","@openai/codex","github.com/openai/codex"):
        # Platform-specific native executable, never npm .cmd/.ps1 wrappers.
        for arch in ("x64","arm64"):
            vendor=codex/"node_modules"/"@openai"/("codex-win32-"+arch)
            cpu="x86_64-pc-windows-msvc" if arch=="x64" else "aarch64-pc-windows-msvc"
            for loc in (vendor/"vendor"/cpu/"bin"/"codex.exe",vendor/"vendor"/cpu/"codex"/"codex.exe"):
                exe=native_exe(loc,codex)
                if exe and manifest(vendor/"package.json","@openai/codex","github.com/openai/codex"):
                    save("codex",exe,"terminal","pacote npm oficial identificado")
    claude=npm/"@anthropic-ai"/"claude-code"
    if manifest(claude/"package.json","@anthropic-ai/claude-code","github.com/anthropics/claude-code"):
        exe=native_exe(claude/"bin"/"claude.exe",claude)
        if exe:save("claude",exe,"terminal","pacote npm oficial identificado")
    # Official standalone installs/PATH only if direct .exe and matching product+vendor.
    for key,command,kind in (("codex","codex.exe","terminal"),("claude","claude.exe","terminal"),
                             ("antigravity","antigravity.exe","desktop"),("opencode","opencode-desktop.exe","desktop"),
                             ("opencode","opencode.exe","terminal")):
        found=which(command)
        if found:
            exe=native_exe(found)
            if exe and exe.name.casefold()==command.casefold() and vendor_match(exe,key,meta):
                save(key,exe,kind,"executável no PATH + identidade do fabricante")
    standalone=native_exe(home/".local"/"bin"/"claude.exe")
    if standalone and vendor_match(standalone,"claude",meta):save("claude",standalone,"terminal","instalação nativa + identidade do fabricante")
    return out

# Read-only discovery of supported executable names on every mounted local drive.
# Do not open other files, follow links, inspect accounts, or execute candidates.
import threading
import time
_SCAN_LOCK=threading.Lock()
_SCAN_FOUND={}
_SCAN_INFO={"state":"pending","drives":[],"directories":0,"skipped":0,"matches":0}
_SCAN_NAMES={"antigravity.exe":("antigravity","desktop"),"antigravity ide.exe":("antigravity","desktop"),
             "opencode-desktop.exe":("opencode","desktop"),"opencode.exe":("opencode","terminal"),
             "claude.exe":("claude","terminal"),"codex.exe":("codex","terminal")}

def local_drives():
    if os.name!="nt":return []
    import ctypes
    api=ctypes.windll.kernel32
    mask=api.GetLogicalDrives()
    return [Path(chr(65+i)+":\\") for i in range(26)
            if mask&(1<<i) and api.GetDriveTypeW(chr(65+i)+":\\") in (2,3)]

def scan_local_roots(roots,meta=pe_metadata,on_progress=None):
    found={};dirs=skipped=matches=0
    for root in roots:
        root=Path(root)
        stack=[root]
        while stack:
            folder=stack.pop();dirs+=1
            try:
                # Reparse points and operating-system protected folders are not traversed.
                if not no_link(folder):skipped+=1;continue
                with os.scandir(folder) as entries:
                    for item in entries:
                        try:
                            if item.is_dir(follow_symlinks=False):
                                if item.name.casefold() in {"$recycle.bin","system volume information","windows","recovery","config.msi"}:
                                    skipped+=1;continue
                                stack.append(Path(item.path))
                            elif item.name.casefold() in _SCAN_NAMES and item.is_file(follow_symlinks=False):
                                provider,kind=_SCAN_NAMES[item.name.casefold()]
                                exe=native_exe(item.path,root)
                                if exe and vendor_match(exe,provider,meta):
                                    matches+=1
                                    found.setdefault(provider,{"exe":exe,"kind":kind,"source":"Busca em discos locais + identidade do fabricante"})
                        except OSError:skipped+=1
            except (OSError,ValueError):skipped+=1
            if dirs%128==0:
                if on_progress:on_progress(found,dirs,skipped,matches)
                time.sleep(.012)
    if on_progress:on_progress(found,dirs,skipped,matches)
    return found

def _scan_background():
    roots=local_drives()
    with _SCAN_LOCK:_SCAN_INFO.update(state="scanning",drives=[str(x) for x in roots])
    def progress(found,dirs,skipped,matches):
        with _SCAN_LOCK:
            _SCAN_FOUND.update(found);_SCAN_INFO.update(directories=dirs,skipped=skipped,matches=matches)
    try:
        scan_local_roots(roots,on_progress=progress)
        with _SCAN_LOCK:_SCAN_INFO["state"]="complete"
    except Exception:
        with _SCAN_LOCK:_SCAN_INFO["state"]="partial"

def detect_all_installations():
    known=detect_installations()
    with _SCAN_LOCK:
        if _SCAN_INFO["state"]=="pending":
            _SCAN_INFO["state"]="starting"
            threading.Thread(target=_scan_background,daemon=True,name="external-install-discovery").start()
        for key,value in _SCAN_FOUND.items():
            if key not in known:
                exe=native_exe(value["exe"])
                if exe and vendor_match(exe,key):known[key]=value
    return known

def discovery_snapshot():
    with _SCAN_LOCK:return dict(_SCAN_INFO)

def public_status(installations):
    data=[]
    for key,p in PROVIDERS.items():
        install=installations.get(key)
        data.append({"id":key,**p,"detected":install is not None,
                     "source":install["source"] if install else None,
                     "kind":install["kind"] if install else None,
                     "mode":"manual","automatic_send":False,
                     "cost":"O envio manual poderá consumir assinatura, créditos ou tarifa do provedor escolhido."})
    return {"providers":data,"local_default":True,"external_enabled":False,
            "note":"Nenhuma chamada externa é feita pelo painel. A detecção consulta apenas caminhos e identidade de instalação; não confirma conta, saldo, modelo ou assinatura digital."}

def new_workspace(provider,base=WORK_ROOT):
    if not isinstance(provider,str) or provider not in PROVIDERS:raise ValueError("Ferramenta inválida.")
    base=Path(base);parent=real_path(base.parent)
    if parent is None or not parent.is_dir():raise ValueError("Pasta local de trabalho indisponível.")
    base.mkdir(exist_ok=True)
    root=real_path(base,parent)
    if root is None or not root.is_dir():raise ValueError("Pasta de preparação não pode ser link ou junção.")
    work=root/(provider+"-"+uuid.uuid4().hex)
    work.mkdir(exist_ok=False)
    return work

def validate_open(body):
    # No prompt, paths, CLI arguments, credentials or attachments are accepted by this endpoint.
    if not isinstance(body,dict) or set(body)!={"provider","confirmed"} or body.get("confirmed") is not True:
        raise ValueError("Confirme individualmente a abertura manual.")
    key=body.get("provider")
    if not isinstance(key,str) or key not in PROVIDERS:raise ValueError("Ferramenta inválida.")
    return key

def manual_open(provider,base=WORK_ROOT,detector=detect_installations,popen=subprocess.Popen):
    installation=detector().get(provider)
    if installation is None:raise ValueError("Instalação oficial não identificada; abra manualmente se possuir a ferramenta.")
    exe=native_exe(installation["exe"])
    if exe is None:raise ValueError("Executável indisponível.")
    work=new_workspace(provider,base)
    # The interactive process receives no prompt or command and cannot be represented as an
    # isolated/security-restricted agent. The user controls it independently of the panel.
    flags=getattr(subprocess,"CREATE_NEW_CONSOLE",0) if installation["kind"]=="terminal" else 0
    popen([str(exe)],cwd=str(work),shell=False,creationflags=flags)
    return {"opened":True,"provider":provider,"workspace":str(work),"automatic_send":False,
            "note":"Ferramenta aberta para uso manual. Nenhum prompt foi enviado. Em apps gráficos, escolha a pasta vazia acima se a ferramenta reabrir uma sessão anterior."}

def install(app):
    async def status(request):
        try:
            data=public_status(await asyncio.to_thread(detect_all_installations))
            data["discovery"]=discovery_snapshot()
            return JSONResponse(data)
        except Exception:return JSONResponse(public_status({}))
    async def open_tool(request):
        try:
            key=validate_open(await request.json())
            return JSONResponse(await asyncio.to_thread(manual_open,key,detector=detect_all_installations))
        except (OSError,ValueError,RuntimeError) as e:return JSONResponse({"error":str(e)[:200]},status_code=400)
    app.router.routes.extend([
        Route("/api/external",status,methods=["GET"]),
        Route("/api/external/open",open_tool,methods=["POST"]),
    ])
    return app


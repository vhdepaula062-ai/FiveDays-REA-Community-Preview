"""Finite, advisory memory allocation for locally managed FiveDays inference.
Advisory budget and adaptive launch; no system-wide RAM reservation, no force-kill, no process action without an explicit confirmation."""
from __future__ import annotations
import ctypes, json, math, os, time, threading
from pathlib import Path
from ctypes import wintypes
import psutil
from starlette.responses import JSONResponse
from starlette.routing import Route

GIB=1024**3
MIN_FREE_GIB=2.0
# Known normal interactive apps only; browsers/IDEs/recording tools are manual-only
# because they may contain training sessions and unsaved work.
CLOSABLE={"spotify.exe","discord.exe","steam.exe","vlc.exe","telegram.exe","whatsapp.exe","slack.exe","notepad.exe","mspaint.exe","calculatorapp.exe"}
MANUAL={"chrome.exe","msedge.exe","firefox.exe","brave.exe","opera.exe","code.exe","obs64.exe","devenv.exe","pycharm64.exe","idea64.exe","fl64.exe"}
def installed_gib(fallback):
    try:
        kib=ctypes.c_ulonglong()
        if ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory(ctypes.byref(kib)) and kib.value>0:
            return kib.value/(1024**2)
    except (AttributeError,OSError):pass
    return fallback
def capacity(total):
    if not math.isfinite(total) or total<=0:return (0,0)
    reserve=min(6,max(2,math.ceil(total/4)))
    return max(0,math.floor(total-reserve)),reserve
def estimate(model_bytes):
    return max(1.0,model_bytes/GIB*1.35+0.8)
def calculation(total,available,managed,requested,physical=None):
    max_gib,reserve=capacity(total)
    requested=min(max_gib,max(0,int(requested)))
    # Available already excludes memory allocated to the OS/other programs.
    # Reclaim current managed model only for an explicit model switch.
    effective=max(0,min(requested,available+managed-MIN_FREE_GIB))
    shortage=max(0,requested-effective)
    return {"installed_gib":round(physical if physical is not None else total,2),"usable_gib":round(total,2),"available_gib":round(available,2),"managed_gib":round(managed,2),"requested_gib":requested,"maximum_gib":max_gib,"reserve_gib":reserve,"min_free_gib":MIN_FREE_GIB,"effective_gib":round(effective,2),"shortage_gib":round(shortage,2),"over_budget":managed>requested+0.01,"pressure":available<0.75}
def launch_profile(snapshot,model_bytes,physical=None,logical=None):
    """Keep full context; reduce transient batch allocations under pressure.
    mmap pages are managed by the OS. This is an estimate, not a guarantee."""
    need=estimate(model_bytes)
    target=float(snapshot["effective_gib"])
    available=float(snapshot["available_gib"])
    constrained=bool(need>target or snapshot.get("pressure",False))
    physical=physical or psutil.cpu_count(logical=False) or 2
    logical=logical or psutil.cpu_count(logical=True) or physical
    threads=max(1,min(8,physical-1 if physical>2 else physical))
    threads_batch=max(threads,min(12,max(1,logical-2)))
    if constrained:
        threads_batch=min(threads_batch,threads+1)
        batch,ubatch=(64,32) if available<1.0 else (128,64)
        mode="economia"
    else:
        batch,ubatch=512,256
        mode="equilibrado"
    warning=""
    if constrained:
        warning=(f"RAM estimada {need:.1f} GB; orcamento efetivo {target:.1f} GB. "
                 "Tentativa permitida com mmap e lote reduzido; pode haver paginacao, lentidao ou falha real do sistema.")
    return {"mode":mode,"context":4096,"threads":threads,"threads_batch":threads_batch,
            "batch":batch,"ubatch":ubatch,"load_mode":"mmap","estimated_gib":round(need,2),
            "warning":warning,"advisory":True}

def visible_windows():
    if os.name!="nt":return {}
    wins={}
    u=ctypes.windll.user32
    u.IsWindowVisible.argtypes=[wintypes.HWND];u.GetWindowThreadProcessId.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.DWORD)];u.GetWindowTextLengthW.argtypes=[wintypes.HWND]
    CB=ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
    @CB
    def visit(hwnd,lparam):
        if u.IsWindowVisible(hwnd):
            pid=wintypes.DWORD()
            u.GetWindowThreadProcessId(hwnd,ctypes.byref(pid))
            if pid.value and u.GetWindowTextLengthW(hwnd)>0:
                wins.setdefault(pid.value,[]).append(int(hwnd))
        return True
    u.EnumWindows(visit,0)
    return wins
def candidates():
    # Only current user's ordinary GUI apps, no command lines, titles or background/system processes.
    try:owner=psutil.Process(os.getpid()).username()
    except (psutil.Error,OSError):return []
    try:windows=visible_windows()
    except (OSError,AttributeError):return []
    rows=[]
    for pid,hwnds in windows.items():
        if pid==os.getpid():continue
        try:
            p=psutil.Process(pid)
            name=p.name().lower()
            if name not in CLOSABLE|MANUAL or p.username().casefold()!=owner.casefold():continue
            rss=p.memory_info().rss
            if rss<64*1024**2:continue
            rows.append({"pid":pid,"name":name,"started":p.create_time(),"rss_gib":round(rss/GIB,2),"closable":name in CLOSABLE})
        except (psutil.Error,OSError):continue
    return sorted(rows,key=lambda x:x["rss_gib"],reverse=True)[:15]
def close_normal(pid,started):
    if os.name!="nt":raise ValueError("Fechamento normal disponível apenas no Windows.")
    if type(pid) is not int or not isinstance(started,(int,float)) or not math.isfinite(started):raise ValueError("Processo inválido.")
    allowed={x["pid"]:x for x in candidates() if x["closable"]}
    item=allowed.get(pid)
    if item is None or abs(item["started"]-started)>0.001:raise ValueError("Aplicativo não autorizado, alterado ou já encerrado. Atualize a lista.")
    p=psutil.Process(pid)
    if p.name().lower()!=item["name"] or abs(p.create_time()-started)>0.001:raise ValueError("Identidade do aplicativo mudou.")
    windows=visible_windows().get(pid,[])
    # WM_CLOSE asks application to close normally. It may show Save or remain in tray.
    posted=0
    user32=ctypes.windll.user32
    user32.GetWindowThreadProcessId.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.DWORD)]
    user32.PostMessageW.argtypes=[wintypes.HWND,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM];user32.PostMessageW.restype=wintypes.BOOL
    for hwnd in windows:
        actual=wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd,ctypes.byref(actual))
        if actual.value==pid and user32.PostMessageW(hwnd,0x0010,0,0):posted+=1
    return {"pid":pid,"name":item["name"],"requested":posted>0,"note":"Fechamento solicitado; confirme eventual diálogo do aplicativo. Nenhum encerramento forçado."}
class Budget:
    def __init__(self,root,manager):
        self.root=Path(root);self.path=self.root/"ram-budget.json";self.manager=manager;self.lock=threading.RLock()
    def requested(self,total):
        mx,_=capacity(total)
        try:
            x=json.loads(self.path.read_text(encoding="utf-8-sig"))["requested_gib"]
            if type(x) is int and x>=1:return min(mx,x)
        except (OSError,ValueError,KeyError,TypeError):pass
        return min(mx,16)
    def managed(self):
        # Only the process created and owned by this manager. Do not claim external servers.
        proc=getattr(self.manager,"proc",None)
        if proc is None or proc.poll() is not None:return 0.0
        try:return psutil.Process(proc.pid).memory_info().rss/GIB
        except (psutil.Error,OSError):return 0.0
    def snapshot(self,with_candidates=False):
        v=psutil.virtual_memory();total=v.total/GIB;free=v.available/GIB
        with self.lock:
            x=calculation(total,free,self.managed(),self.requested(total),installed_gib(total))
        x["candidates"]=candidates() if with_candidates and x["shortage_gib"]>0.05 else []
        x["policy"]="advisory"
        x["profile"]=getattr(self.manager,"memory_profile",None)
        return x
    def set_budget(self,value):
        v=psutil.virtual_memory();mx,_=capacity(v.total/GIB)
        if type(value) is not int or not 1<=value<=mx:raise ValueError("Selecione um valor inteiro dentro do limite detectado.")
        with self.lock:
            self.root.mkdir(parents=True,exist_ok=True)
            tmp=self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"requested_gib":value,"version":1},indent=2),encoding="utf8")
            tmp.replace(self.path)
        return self.snapshot(True)
    def admit(self,model_bytes):
        # Estimate never blocks a verified model. The actual runtime may still fail.
        x=self.snapshot(False)
        x["profile"]=launch_profile(x,model_bytes)
        return x
    def guard_generation(self):
        # Keep requests valid even if memory changed after launch. No eviction or process action.
        x=self.snapshot(False)
        x["warning"]=("Memoria sob pressao; a consulta pode ficar lenta ou falhar." if x["pressure"] or x["over_budget"] else "")
        return x

def install(app,budget):
    async def get(request):return JSONResponse(budget.snapshot(True))
    async def set_value(request):
        try:
            body=await request.json()
            if not isinstance(body,dict):raise ValueError("Configuração inválida.")
            return JSONResponse(budget.set_budget(body.get("requested_gib")))
        except (ValueError,TypeError,OSError) as e:return JSONResponse({"error":str(e)[:220]},status_code=400)
    async def close(request):
        try:
            body=await request.json()
            if not isinstance(body,dict) or body.get("confirmed") is not True:raise ValueError("Confirme explicitamente o fechamento.")
            apps=body.get("apps")
            if not isinstance(apps,list) or not 1<=len(apps)<=8 or any(not isinstance(a,dict) for a in apps):raise ValueError("Selecione aplicativos da lista.")
            # Validate entire selection against a fresh set before acting.
            allowed={x["pid"]:x for x in candidates() if x["closable"]}
            seen=set()
            for row in apps:
                pid=row.get("pid");started=row.get("started")
                if type(pid) is not int or pid in seen or not isinstance(started,(float,int)) or not math.isfinite(started) or pid not in allowed or abs(allowed[pid]["started"]-started)>0.001:raise ValueError("A lista mudou, ou há aplicativos protegidos. Atualize e confirme novamente.")
                seen.add(pid)
            result=[]
            for row in apps:
                try:result.append(close_normal(row["pid"],row["started"]))
                except (psutil.Error,ValueError,OSError) as e:result.append({"pid":row["pid"],"requested":False,"note":str(e)[:160]})
            return JSONResponse({"results":result,"budget":budget.snapshot(True)})
        except (ValueError,TypeError,OSError) as e:return JSONResponse({"error":str(e)[:220]},status_code=400)
    app.router.routes.extend([Route("/api/team/ram-budget",get,methods=["GET"]),Route("/api/team/ram-budget",set_value,methods=["POST"]),Route("/api/team/ram-budget/close",close,methods=["POST"])])


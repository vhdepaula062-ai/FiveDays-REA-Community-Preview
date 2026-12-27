from __future__ import annotations
import asyncio,hashlib,json,os,secrets,shutil,socket,subprocess,sys,threading,time,urllib.request,zipfile
from pathlib import Path
from starlette.responses import JSONResponse
from starlette.routing import Route
import orchestration_runner as o
import unified_runner as u
import local_runner as advisor
import desktop_runner as desktop
import spec_runner as spec
import psutil
import ram_budget
import chat_features
def _pick_real_base(base: Path) -> Path:
    candidates = [base, base.parent, base.parent.parent]
    def has_real(c: Path) -> bool:
        try:
            lm = c / 'local-models'
            return ((lm / 'models').exists() and any((lm/'models').glob('*.gguf'))) or ((lm / 'runtime' / 'llama-server.exe').exists())
        except Exception:
            return False
    for c in candidates:
        if has_real(c):
            return c
    for c in candidates:
        if (c / 'local-models').exists():
            return c
    return base

BASE=_pick_real_base(u.BASE)
ROOT=BASE/'local-models'
REGFILE=(Path(sys._MEIPASS) if getattr(sys,'frozen',False) else Path(__file__).resolve().parent)/'catalog-registry.json'
REG={x['id']:x for x in json.loads(REGFILE.read_text(encoding='utf-8-sig'))}
CORE={'qwen-coder-7b','dolphin-3-8b','deephat-v1-7b'}
ROOT.mkdir(exist_ok=True); (ROOT/'models').mkdir(exist_ok=True);(ROOT/'runtime').mkdir(exist_ok=True)
u.BASE = BASE
u.ROOT = ROOT
u.RUNTIME = ROOT / 'runtime' / 'llama-server.exe'
STATE=ROOT/'catalog-status.json'
DLLOCK=threading.Lock()
DLCURRENT=None
def read_json(p,default):
    try:return json.loads(p.read_text(encoding='utf-8-sig'))
    except (OSError,ValueError):return default
def write_status(k,row):
    d=read_json(STATE,{'items':{}});d['items'][k]=row
    tmp=STATE.with_suffix('.tmp');tmp.write_text(json.dumps(d,indent=2),encoding='utf8');tmp.replace(STATE)
def hash_file(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
    return h.hexdigest()
def base_running():return read_json(ROOT/'status.json',{}).get('status')=='running'
def bytes_free():return shutil.disk_usage(ROOT).free
def ram_gib():return psutil.virtual_memory().total/1024**3
def compat(m,need):
    if ram_gib()<m.get('ram',0)-.25:return False,'RAM recomendada insuficiente'
    if bytes_free()<need+5_000_000_000:return False,'Espaco insuficiente (reserva de 5 GB)'
    return True,'Compativel por memoria e disco; velocidade depende do hardware'
def dl_file(k,item):
    path=(ROOT if k=='llama.cpp-cpu' else ROOT/'models')/item['file'];part=path.with_suffix(path.suffix+'.part')
    if path.exists():
        if path.stat().st_size!=item['size'] or hash_file(path)!=item['sha256']:raise ValueError('Arquivo existente diverge do SHA256 publicado.')
    else:
        cur=part.stat().st_size if part.exists() else 0
        if cur>item['size']:raise ValueError('Arquivo parcial excede tamanho esperado.')
        if bytes_free()<item['size']-cur+5_000_000_000:raise ValueError('Reserva de disco insuficiente.')
        if cur<item['size']:
            write_status(k,{'status':'downloading','bytes':cur,'total':item['size']})
            p=subprocess.Popen(['curl.exe','--location','--fail','--silent','--show-error','--connect-timeout','30','--retry','2','--retry-delay','20','--limit-rate','4M','--continue-at','-','--output',str(part),item['url']],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            while p.poll() is None:
                write_status(k,{'status':'downloading','bytes':part.stat().st_size if part.exists() else 0,'total':item['size']});time.sleep(5)
            if p.returncode:raise RuntimeError('Download interrompido; parcial preservado. Tente retomar.')
        if part.stat().st_size!=item['size'] or hash_file(part)!=item['sha256']:raise RuntimeError('SHA256 ou tamanho divergente; arquivo parcial preservado.')
        part.replace(path)
    write_status(k,{'status':'verified','bytes':item['size'],'total':item['size'],'sha256':item['sha256'],'file':str(path)})
    return path
def dl_worker(k):
    global DLCURRENT
    try:
        with DLLOCK:
            if not u.RUNTIME.is_file():
                pkg=dl_file('llama.cpp-cpu',REG['llama.cpp-cpu']);target=(ROOT/'runtime').resolve()
                with zipfile.ZipFile(pkg) as z:
                    for x in z.infolist():
                        if not (target/x.filename).resolve().is_relative_to(target) or ((x.external_attr>>16)&0o170000)==0o120000:raise ValueError('ZIP runtime inseguro')
                    z.extractall(target)
                if not u.RUNTIME.is_file():raise ValueError('Runtime CPU esperado ausente')
            dl_file(k,REG[k])
    except Exception as e:
        f=ROOT/'models'/REG[k]['file'];p=f.with_suffix(f.suffix+'.part')
        write_status(k,{'status':'failed','bytes':p.stat().st_size if p.exists() else 0,'total':REG[k]['size'],'error':str(e)[:160]})
    finally:DLCURRENT=None
class CatalogManager(o.TeamManager):
    def __init__(self):
        super().__init__();self.key=None;self.memory_profile=None;self.load_progress={"percent":None,"phase":"idle"}
    def manifest(self):return REG
    def load_state(self):
        a=read_json(ROOT/'status.json',{'items':{}});b=read_json(STATE,{'items':{}})
        return {'items':{**a.get('items',{}),**b.get('items',{})},'status':a.get('status','idle')}
    def save_active(self,active):
        # No API key is persisted. It resides only in this process.
        data={'active':bool(active),'port':self.port,'model':self.model,'pid':self.proc.pid if self.proc else None,'authenticated':True}
        tmp=ROOT/'active-session-pro.tmp';tmp.write_text(json.dumps(data),encoding='utf8');tmp.replace(ROOT/'active-session-pro.json')
    def stop_external(self):
        for name in ['active-session-integrated.json','active-session.json']:
            s=read_json(ROOT/name,{})
            if not s.get('active'):continue
            pid=s.get('pid');k=s.get('model');port=s.get('port')
            if not isinstance(pid,int) or k not in u.LABELS or not isinstance(port,int):raise ValueError('Sessao anterior invalida')
            try:p=psutil.Process(pid)
            except psutil.NoSuchProcess:continue
            if Path(p.exe()).resolve()!=u.RUNTIME.resolve():raise ValueError('Processo anterior nao e o runtime esperado')
            args=p.cmdline()
            def val(key):
                try:return args[args.index(key)+1]
                except (ValueError,IndexError):return None
            if val('-m') is None or Path(val('-m')).resolve()!=self.item(k).resolve() or val('--host')!='127.0.0.1' or val('--port')!=str(port):raise ValueError('Sessao anterior nao verificada')
            p.terminate()
            try:p.wait(8)
            except psutil.TimeoutExpired:raise ValueError('Aguarde encerramento da sessao anterior')
    def start(self,k):
        with self.lock:
            f=self.item(k)
            if self.proc and self.model==k and self.proc.poll() is None:return self.status()
            if self.proc:self.stop()
            else:self.stop_external()
            self.memory_profile=RAM_BUDGET.admit(f.stat().st_size)["profile"]
            if not u.RUNTIME.is_file():raise ValueError('Runtime local ausente; use o catalogo.')
            with socket.socket() as s:s.bind(('127.0.0.1',0));self.port=s.getsockname()[1]
            self.key=secrets.token_urlsafe(32)
            self.load_progress={'percent':None,'phase':'starting','source':'runtime'}
            profile=self.memory_profile
            cmd=[str(u.RUNTIME),'-m',str(f),'--host','127.0.0.1','--port',str(self.port),'-c',str(profile['context']),'-t',str(profile['threads']),'-tb',str(profile['threads_batch']),'-b',str(profile['batch']),'-ub',str(profile['ubatch']),'--load-mode',profile['load_mode'],'-ngl','0','-np','1','--api-key',self.key,'--cors-origins','http://127.0.0.1:1']
            log=(ROOT/'pro-server.log').open('ab')
            try:self.proc=subprocess.Popen(cmd,cwd=u.RUNTIME.parent,stdout=log,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)|getattr(subprocess,'BELOW_NORMAL_PRIORITY_CLASS',0))
            finally:log.close()
            self.model=k;self.ready=False;self.error='';self.save_active(False)
            threading.Thread(target=chat_features.watch,args=(self,self.proc,self.port,self.key),daemon=True).start()
            return self.status()
    def status(self):
        s=super().status();s['memory_profile']=self.memory_profile if self.proc else None
        s['load_progress']=({'percent':100,'phase':'ready','source':'verified'} if s.get('active') and not s.get('loading') else dict(self.load_progress) if s.get('loading') else {'percent':None,'phase':'error' if s.get('error') else 'idle'})
        s['chat_capabilities']=chat_features.capabilities(s.get('active'))
        if s.get('error') and 'integrated-server.log' in s['error']:
            s['error']='Motor local encerrou. Consulte pro-server.log; pode ser falta real de recursos ou incompatibilidade.'
        return s
    def stop(self):
        super().stop();self.key=None;self.memory_profile=None;self.load_progress={'percent':None,'phase':'idle'}
MANAGER=CatalogManager()
RAM_BUDGET=ram_budget.Budget(ROOT,MANAGER)
u.MANAGER=MANAGER;o.MANAGER=MANAGER
for k,m in REG.items():
    if k!='llama.cpp-cpu':u.LABELS[k]=m['label']
orig_req=advisor.json_request
legacy_active=o.read_active
def secure_request(port,route,payload=None,timeout=3):
    if MANAGER.key and MANAGER.port==port and MANAGER.proc and MANAGER.proc.poll() is None:
        if route not in {'/health','/v1/models','/v1/chat/completions'}:raise ValueError('Rota local invalida')
        if route=='/v1/chat/completions':RAM_BUDGET.guard_generation()
        req=urllib.request.Request('http://127.0.0.1:%d%s'%(port,route),data=json.dumps(payload).encode() if payload is not None else None,headers={'Content-Type':'application/json','Authorization':'Bearer '+MANAGER.key},method='POST' if payload is not None else 'GET')
        with advisor.OPENER.open(req,timeout=timeout) as resp:return json.loads(resp.read(2*1024*1024))
    return orig_req(port,route,payload,timeout)
def active():
    if MANAGER.proc and MANAGER.ready and MANAGER.key and MANAGER.proc.poll() is None:
        data=advisor.json_request(MANAGER.port,'/v1/models');served=data['data'][0]['id']
        if MANAGER.item(MANAGER.model).name.casefold() not in served.casefold():raise ValueError('Identidade local divergente')
        return MANAGER.port,MANAGER.model,served
    return legacy_active()
advisor.json_request=secure_request;advisor.active=active
EXTRA_MODEL_DIRS = [
    Path(r"G:\FiveDays-Granite-4.1-8B\pesos"),
]

def _extra_model_dirs():
    seen=set()
    dirs=[ROOT/'models', *EXTRA_MODEL_DIRS]
    for d in dirs:
        try:
            key=str(d.resolve()).lower()
        except Exception:
            key=str(d).lower()
        if key in seen:
            continue
        seen.add(key)
        if d.is_dir():
            yield d

def catalog_data():
    state=MANAGER.load_state().get('items',{});rows=[]
    known_files = set()
    for k,m in REG.items():
        if k=='llama.cpp-cpu':continue
        known_files.add(str(m.get('file','')).lower())
        s=state.get(k,{})
        model_path = (ROOT/'models'/m['file'])
        found_path = model_path if model_path.is_file() else None
        if found_path is None:
            for d in _extra_model_dirs():
                cand = d / m['file']
                if cand.is_file():
                    found_path = cand
                    break
        file_exists = found_path.is_file() if found_path else False
        verified=s.get('status')=='verified' or file_exists
        part=model_path.with_suffix('.gguf.part')
        left=max(0,m['size']-(part.stat().st_size if part.exists() else 0))
        ok,reason=compat(m,left if not verified else 0)
        size = m['size']
        bytes_done = s.get('bytes',0)
        if file_exists:
            try:
                actual = found_path.stat().st_size
                if actual > 0:
                    size = actual
                    bytes_done = actual
            except Exception:
                pass
        st = s.get('status','waiting')
        if file_exists and st not in ('verified','downloading'):
            st = 'verified'
        role = m.get('role','Equipe principal')
        kind = 'embedding' if ('embedding' in str(role).lower() or 'embed' in str(k).lower()) else 'chat'
        rows.append({'id':k,'name':k,'label':m['label'],'size':size,'ram':m.get('ram',12),'license':m['license'],'role':role,'source':m['url'].split('/resolve/')[0],'state':st,'bytes':bytes_done,'compatible':ok,'reason':reason,'certified':False,'chat_capabilities':chat_features.capabilities(k),'core':k in CORE,'error':s.get('error'),'file':m.get('file',''),'installed':file_exists,'path':str(found_path) if found_path else '','kind':kind})
    # include any local GGUFs not present in registry (do not remove/rename anything)
    for d in _extra_model_dirs():
        for pth in sorted(d.glob('*.gguf')):
            if pth.name.lower() in known_files: continue
            known_files.add(pth.name.lower())
            try:
                size = pth.stat().st_size
            except Exception:
                size = 0
            kid = pth.stem
            role = 'Embedding local' if ('embed' in pth.stem.lower() or 'embedding' in str(d).lower()) else 'Modelo local detectado'
            kind = 'embedding' if role == 'Embedding local' else 'chat'
            rows.append({'id':kid,'name':kid,'label':pth.stem,'size':size,'ram':8,'license':'local','role':role,'source':str(d),'state':'verified','bytes':size,'compatible':True,'reason':'Modelo local detectado no disco.','certified':False,'chat_capabilities':{},'core':False,'error':None,'file':pth.name,'installed':True,'path':str(pth),'kind':kind})
    # include embedding GGUFs (separate from chat models)
    try:
        emb_dir = ROOT / 'embedding'
        if emb_dir.exists():
            for pth in sorted(emb_dir.glob('*.gguf')):
                if str(pth).lower() in {str(r.get('path','')).lower() for r in rows}: continue
                try: sz = pth.stat().st_size
                except Exception: sz = 0
                rows.append({'id':pth.stem,'name':pth.stem,'label':pth.stem,'size':sz,'ram':2,'license':'local','role':'Embedding local','source':str(emb_dir),'state':'verified','bytes':sz,'compatible':True,'reason':'Embedding local detectado no disco.','certified':False,'chat_capabilities':{},'core':False,'error':None,'file':pth.name,'installed':True,'path':str(pth),'kind':'embedding'})
    except Exception:
        pass
    vm = psutil.virtual_memory()
    return {'models':rows,'base_busy':base_running(),'download':DLCURRENT,'ram':round(ram_gib(),1),'free':bytes_free(),'ram_total_bytes':vm.total,'ram_used_bytes':vm.used,'ram_available_bytes':vm.available,'ram_percent':vm.percent}
async def get_catalog(request):return JSONResponse(catalog_data())
async def download_catalog(request):
    global DLCURRENT
    b=await request.json()
    if not isinstance(b,dict) or b.get('confirmed') is not True:return JSONResponse({'error':'Confirme o download e a licenca.'},status_code=400)
    k=b.get('model')
    if k not in REG or k=='llama.cpp-cpu':return JSONResponse({'error':'Modelo invalido.'},status_code=400)
    if base_running() or DLCURRENT:return JSONResponse({'error':'Aguarde a fila atual.'},status_code=409)
    try:MANAGER.item(k);return JSONResponse({'ready':True})
    except Exception:pass
    row=next(x for x in catalog_data()['models'] if x['id']==k)
    if not row['compatible']:return JSONResponse({'error':row['reason']},status_code=400)
    DLCURRENT=k;threading.Thread(target=dl_worker,args=(k,),daemon=True).start()
    return JSONResponse({'accepted':True,'model':k},status_code=202)


# --- R39 local chat bridge (for restored R35 UI) ---
_LOCAL_CHAT = None
_LOCAL_CHAT_ACTIVE = ''
_LOCAL_CHAT_LOCK = threading.Lock()
def _get_local_chat():
    global _LOCAL_CHAT
    if _LOCAL_CHAT is None:
        import localchat as _lc
        _LOCAL_CHAT = _lc.LocalChat()
    return _LOCAL_CHAT
async def team_status(request):
    try:
        s=await asyncio.to_thread(MANAGER.status)
        models=[]
        for x in s.get('models',[]):
            if x.get('id') in CORE or x.get('state')=='verified' or x.get('installed'):
                models.append(x)
        seen={m.get('id') for m in models}
        for m in catalog_data().get('models',[]):
            mid = m.get('id')
            if mid in seen:
                # merge missing fields (kind/size/path/installed)
                for ex in models:
                    if ex.get('id') == mid:
                        for kk in ('kind','size','path','file','installed','label','role'):
                            if ex.get(kk) in (None,'') and m.get(kk) not in (None,''):
                                ex[kk]=m.get(kk)
                        break
                continue
            if m.get('state')=='verified' or m.get('installed') or (m.get('bytes',0)>0 and m.get('state')!='waiting'):
                models.append(m)
        s['models']=models
        s['active']=getattr(MANAGER,'model',None) or s.get('active') or _LOCAL_CHAT_ACTIVE
        return JSONResponse(s)
    except Exception as e:
        return JSONResponse({'error':str(e)[:160]},status_code=400)

async def api_models(request):
    data = catalog_data()
    data['active'] = _LOCAL_CHAT_ACTIVE
    emb = False
    for m in data.get('models',[]):
        m.setdefault('name', m.get('id'))
        m.setdefault('size_gib', round((m.get('size') or 0)/1024/1024/1024,2))
        m['loaded'] = (m.get('id') == _LOCAL_CHAT_ACTIVE)
        kind = m.get('kind') or ('embedding' if ('embedding' in str(m.get('role','')).lower() or 'embed' in str(m.get('id','')).lower()) else 'chat')
        m['kind'] = kind
        if kind == 'embedding': emb = True
    # include embedding model from local-models/embedding if present
    try:
        emb_dir = ROOT / 'embedding'
        if emb_dir.exists():
            for p in sorted(emb_dir.glob('*.gguf')):
                if any(str(x.get('path','')).lower()==str(p).lower() for x in data.get('models',[])):
                    emb = True; continue
                st = p.stat()
                data.setdefault('models',[]).append({
                    'id': p.stem, 'name': p.stem, 'label': p.stem, 'size': st.st_size,
                    'size_gib': round(st.st_size/1024/1024/1024,2), 'ram': 2,
                    'license': 'local', 'role': 'Embedding local', 'source': str(emb_dir),
                    'state': 'verified', 'bytes': st.st_size, 'compatible': True,
                    'reason': 'Embedding local detectado no disco.', 'certified': False,
                    'chat_capabilities': {}, 'core': False, 'error': None,
                    'file': p.name, 'installed': True, 'path': str(p), 'kind': 'embedding', 'loaded': False
                })
                emb = True
    except Exception:
        pass
    data['runtime'] = True
    data['embedding'] = emb
    return JSONResponse(data)

async def team_load(request):
    global _LOCAL_CHAT_ACTIVE
    try:
        b=await request.json()
    except Exception:
        b={}
    model = (b.get('model') or b.get('name') or b.get('id') or '').strip()
    if not model:
        return JSONResponse({'ok':False,'error':'Modelo não informado.'},status_code=400)
    def _do():
        global _LOCAL_CHAT_ACTIVE
        chat = _get_local_chat()
        r = chat.load(model)
        # localchat.load() returns None on success, or raises on failure.
        if isinstance(r, dict) and r.get('ok') is False:
            return r
        _LOCAL_CHAT_ACTIVE = model
        if isinstance(r, dict):
            return r
        return {'ok': True, 'active': model, 'model': model}
    try:
        r = await asyncio.to_thread(_do)
        if isinstance(r, dict):
            if r.get('ok') is False or r.get('error'):
                return JSONResponse({'ok':False,'error':r.get('error','Falha ao carregar.')},status_code=400)
            return JSONResponse({'ok':True,'active':_LOCAL_CHAT_ACTIVE or model,'model':_LOCAL_CHAT_ACTIVE or model})
        _LOCAL_CHAT_ACTIVE = model
        return JSONResponse({'ok':True,'active':model,'model':model})
    except Exception as e:
        return JSONResponse({'ok':False,'error':str(e)[:300]},status_code=500)

async def team_stop(request):
    global _LOCAL_CHAT_ACTIVE
    def _do():
        global _LOCAL_CHAT_ACTIVE
        chat = _get_local_chat()
        try:
            r = chat.stop()
        except Exception:
            r = {'ok':True}
        _LOCAL_CHAT_ACTIVE = ''
        return r
    try:
        r = await asyncio.to_thread(_do)
        return JSONResponse(r if isinstance(r,dict) else {'ok':True})
    except Exception as e:
        _LOCAL_CHAT_ACTIVE=''
        return JSONResponse({'ok':True,'warning':str(e)[:200]})

async def team_chat(request):
    global _LOCAL_CHAT_ACTIVE
    try:
        b=await request.json()
    except Exception:
        return JSONResponse({'ok':False,'error':'JSON inválido.'},status_code=400)
    messages = b.get('messages') or []
    question = (b.get('question') or '').strip()
    if not question and isinstance(messages,list):
        for m in reversed(messages):
            if isinstance(m,dict) and m.get('role')=='user':
                question = str(m.get('content') or '').strip(); break
    if not question:
        return JSONResponse({'ok':False,'error':'Mensagem vazia.'},status_code=400)
    thinking = b.get('thinking') or 'medium'
    continuation = b.get('continuation') or ''
    prompt = question
    if continuation:
        prompt = continuation + "\n\n" + question
    def _do():
        chat = _get_local_chat()
        if not _LOCAL_CHAT_ACTIVE:
            return {'ok':False,'error':'Nenhum modelo local carregado. Carregue um modelo na IA Local.'}
        return chat.answer(prompt, report=bool(b.get('report')), thinking=thinking)
    try:
        r = await asyncio.to_thread(_do)
        if isinstance(r, dict):
            if r.get('ok'):
                text = r.get('text') or r.get('answer') or r.get('content') or ''
                return JSONResponse({'ok':True,'answer':text,'content':text,'text':text,'model':r.get('model') or _LOCAL_CHAT_ACTIVE})
            return JSONResponse({'ok':False,'error':r.get('error','Falha na resposta local.')},status_code=400)
        if isinstance(r, str):
            text = r
            return JSONResponse({'ok':True,'answer':text,'content':text,'text':text,'model':_LOCAL_CHAT_ACTIVE})
        return JSONResponse({'ok':False,'error':'Resposta inválida do modelo local.'},status_code=500)
    except Exception as e:
        return JSONResponse({'ok':False,'error':str(e)[:300]},status_code=500)

async def api_learning(request):
    return JSONResponse({'rounds':0,'steps':0,'lessons':0,'models':0,'registry':0,'legacy':0,'recent':0,'warnings':[],'snapshot':'','updated':'','rows':[]})

def make_app(port):
    app=o.make_app(port)
    _replace = {'/api/team/models','/api/team/load','/api/team/stop','/api/team/chat','/api/models','/api/learning','/api/catalog','/api/catalog/download'}
    app.router.routes[:] = [r for r in app.router.routes if getattr(r,'path','') not in _replace]
    app.router.routes.extend([
        Route('/api/team/models',team_status,methods=['GET']),
        Route('/api/team/load',team_load,methods=['POST']),
        Route('/api/team/stop',team_stop,methods=['POST']),
        Route('/api/team/chat',team_chat,methods=['POST']),
        Route('/api/models',api_models,methods=['GET']),
        Route('/api/learning',api_learning,methods=['GET']),
        Route('/api/catalog',get_catalog,methods=['GET']),
        Route('/api/catalog/download',download_catalog,methods=['POST'])
    ])
    import catalog_provider_api
    catalog_provider_api.install_routes(app,sys.modules[__name__])
    import export_runner
    export_runner.install(app)
    import creation_runner
    creation_runner.install(app, MANAGER)
    import external_runner
    external_runner.install(app)
    import reference_api
    reference_api.install(app)
    import training_runner
    training_runner.install(app)
    ram_budget.install(app,RAM_BUDGET)
    import chat_report
    chat_report.install(app,BASE)
    import window_operator
    window_operator.install(app,desktop.core)
    import web_operator
    web_operator.install(app,desktop.core)
    import chat_bridge
    chat_bridge.install(app)
    import security_arsenal
    security_arsenal.install(app,desktop.core)
    import pentest_engine
    pentest_engine.install(app,desktop.core)
    import agents_opencode
    agents_opencode.install(app, BASE)
    return app
if __name__=='__main__':
    desktop.diagnose=spec.diagnose;desktop.write_plan=spec.write_plan
    desktop.core.STATIC=Path(sys._MEIPASS)/'static' if getattr(sys,'frozen',False) else BASE/'static'
    desktop.make_app=make_app
    import brand_runner
    brand_runner.install(desktop.webview)
    try:desktop.main()
    finally:o.CANCEL.set();MANAGER.stop()



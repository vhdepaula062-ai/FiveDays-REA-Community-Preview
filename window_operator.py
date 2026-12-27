"""Local, opt-in accessibility operator for one explicitly registered executable.
No global input, shell, arbitrary code, credentials, or automatic target execution.
"""
from __future__ import annotations
import ctypes, os, time, threading, secrets, re
from ctypes import wintypes
from pathlib import Path
import psutil
from starlette.responses import JSONResponse
from starlette.routing import Route
from local_access import selected_path, reparse
MAX_NODES=100
TTL=120
SAFE_BUTTONS={'calcular','somar','calculate','add','detalhes','details','visualizar','preview','sobre','about','próxima página','next page','página anterior','previous page'}
SENSITIVE=re.compile(r'password|senha|token|credential|credencial|secret|segredo|api.?key|chave|login|sign.?in|autentica|pagamento|payment|comprar|buy|excluir|delete|remover|remove|enviar|send|publish|publicar|transfer|formatar|uninstall|instalar|install|licen[çc]a|license|unlock|desbloquear',re.I)
def checked_exe(core,target_id,relative):
    base=selected_path(core,target_id)
    if base.is_file():
        if relative not in ('',None): raise ValueError('O alvo ja e um arquivo especifico.')
        p=base
    else:
        if not isinstance(relative,str) or not relative.strip():raise ValueError('Informe o caminho relativo do executavel autorizado dentro do projeto.')
        rel=Path(relative)
        if rel.is_absolute() or rel.anchor or '..' in rel.parts:raise ValueError('Use caminho relativo dentro do alvo.')
        p=base/rel
        if any(reparse(x) for x in (p,*p.parents) if x.exists()):raise ValueError('Links nao permitidos.')
        p=p.resolve(strict=True)
        if not p.is_relative_to(base):raise ValueError('Executavel fora do alvo.')
    if p.suffix.lower()!='.exe' or not p.is_file():raise ValueError('Selecione um executavel local existente.')
    # No operating system, shell, browsers, credential tools, host panel, or hidden control.
    if p.name.casefold() in {'cmd.exe','powershell.exe','pwsh.exe','wscript.exe','cscript.exe','mshta.exe','explorer.exe','chrome.exe','msedge.exe','firefox.exe','regedit.exe','taskmgr.exe','rundll32.exe','mmc.exe'} or p.name.casefold().startswith('fivedays rea'):raise ValueError('Aplicativo fora do escopo do operador de projetos.')
    return p
def windows_for(exe):
    if os.name!='nt':raise ValueError('Este operador requer Windows.')
    u=ctypes.WinDLL('user32',use_last_error=True)
    F=ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
    u.EnumWindows.argtypes=[F,wintypes.LPARAM];u.GetWindowThreadProcessId.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.DWORD)]
    u.IsWindowVisible.argtypes=[wintypes.HWND];u.GetWindowTextW.argtypes=[wintypes.HWND,wintypes.LPWSTR,ctypes.c_int]
    found=[]
    @F
    def enum(hwnd,_):
        if not u.IsWindowVisible(hwnd):return True
        pid=wintypes.DWORD();u.GetWindowThreadProcessId(hwnd,ctypes.byref(pid))
        try:
            proc=psutil.Process(pid.value)
            if Path(proc.exe()).resolve()!=exe:return True
            b=ctypes.create_unicode_buffer(251);u.GetWindowTextW(hwnd,b,251)
            if b.value and not SENSITIVE.search(b.value):found.append({'hwnd':int(hwnd),'pid':pid.value,'started':proc.create_time(),'title':b.value[:120]})
        except (psutil.Error,OSError,ValueError):pass
        return len(found)<10
    u.EnumWindows(enum,0);return found
def uia():
    import clr
    p=Path(os.environ.get('WINDIR',r'C:\Windows'))/'Microsoft.NET'/'Framework64'/'v4.0.30319'/'WPF'
    for name in ('UIAutomationTypes.dll','UIAutomationClient.dll'):clr.AddReference(str(p/name))
    from System.Windows.Automation import AutomationElement,TreeWalker,ControlType,InvokePattern
    from System import IntPtr
    return AutomationElement,TreeWalker,ControlType,InvokePattern,IntPtr
def snapshot(win,invoke_id=None,expected_label=None):
    A,W,C,I,P=uia()
    start=A.FromHandle(P(win['hwnd']))
    if start is None or int(start.Current.ProcessId)!=win['pid']:raise ValueError('Janela mudou.')
    walker=W.ControlViewWalker
    rows=[];q=[(start,0)];seen=0;match=None
    while q and seen<MAX_NODES:
        node,depth=q.pop(0);seen+=1
        try:
            cur=node.Current
            if int(cur.ProcessId)!=win['pid'] or bool(cur.IsPassword):continue
            typ=str(cur.ControlType.ProgrammaticName).split('.')[-1]
            name=str(cur.Name or '')[:100]
            if SENSITIVE.search(name):continue
            # Do not read text field content, document content, or any value pattern.
            if typ in ('Edit','Document','Text','DataItem','ListItem','TreeItem','Hyperlink'):name=''
            key='.'.join(str(x) for x in node.GetRuntimeId())
            can=typ=='Button' and name.strip().casefold() in SAFE_BUTTONS and bool(cur.IsEnabled) and not bool(cur.IsOffscreen) and bool(node.GetCurrentPropertyValue(A.IsInvokePatternAvailableProperty))
            if name:rows.append({'id':key,'tipo':typ,'nome':name,'acao_disponivel':can})
            if key==invoke_id and can and (expected_label is None or name==expected_label):match=node
            if depth<6:
                child=walker.GetFirstChild(node)
                while child is not None and len(q)+seen<MAX_NODES:
                    q.append((child,depth+1));child=walker.GetNextSibling(child)
        except Exception:continue
    if invoke_id is not None:
        if match is None:raise ValueError('Controle nao esta mais disponivel ou nao e uma acao permitida.')
        pattern=match.GetCurrentPattern(I.Pattern);pattern.Invoke()
    return rows
class Operator:
    def __init__(self,clock=time.monotonic):self.clock=clock;self.lock=threading.RLock();self.record=None
    def observe(self,core,body):
        if body.get('confirmed') is not True:raise ValueError('Autorize expressamente observar esta janela.')
        tid=body.get('target_id');rel=body.get('exe_relative');exe=checked_exe(core,tid,rel);wins=windows_for(exe)
        if not wins:raise ValueError('Abra manualmente a copia autorizada do executavel; o operador nao abre arquivos desconhecidos.')
        requested=body.get('window')
        if requested is None and len(wins)>1:return {'windows':[{'id':w['hwnd'],'title':w['title']} for w in wins],'need_window':True}
        win=next((w for w in wins if w['hwnd']==requested),None) if requested is not None else wins[0]
        if win is None:raise ValueError('Selecione novamente a janela.')
        backend='FlaUI UIA3'
        try:
            from flaui_adapter import scan
            rows=scan(win)
            if not rows:raise ValueError('Sem controles FlaUI.')
        except Exception:
            backend='Windows UIA nativa'
            rows=snapshot(win)
        token=secrets.token_urlsafe(24)
        with self.lock:self.record={'token':token,'tid':tid,'relative':rel,'path':exe,'window':win,'rows':rows,'backend':backend,'expires':self.clock()+TTL}
        return {'token':token,'target_id':tid,'window_title':win['title'],'backend':backend,'controls':rows,'expires_seconds':TTL,'observed':True}
    def _record(self,core,token,target):
        r=self.record
        if not r or not isinstance(token,str) or not secrets.compare_digest(token,r['token']) or target!=r['tid'] or self.clock()>r['expires']:raise ValueError('Observacao ausente, expirada ou de outro alvo.')
        if checked_exe(core,target,r['relative'])!=r['path']:raise ValueError('Origem alterada.')
        if r['window'] not in windows_for(r['path']):raise ValueError('Janela alterada; observe novamente.')
        return r
    def context(self,core,token,target):
        with self.lock:
            r=self._record(core,token,target)
            return {'window':r['window']['title'],'controls':[{'id':x['id'][:70],'tipo':x['tipo'],'nome':x['nome'][:60],'acao_disponivel':x['acao_disponivel']} for x in r['rows'][:12]],'backend':r.get('backend','Windows UIA nativa'),'scope':'observacao local de controles; sem execucao de binario ou alteracao'}
    def advise(self,core,body):
        if body.get('confirmed') is not True:raise ValueError('Autorize a sugestao local.')
        with self.lock:
            r=self._record(core,body.get('token'),body.get('target_id'));controls=list(r['rows'])
        import local_runner as advisor
        from operator_policy import recommend
        return {'suggestion':recommend(advisor,controls,body.get('objective')),'executed':False}
    def act(self,core,body):
        if body.get('confirmed') is not True:raise ValueError('Confirme a acao especifica.')
        with self.lock:
            r=self._record(core,body.get('token'),body.get('target_id'));self.record=None
            row=next((x for x in r['rows'] if x['id']==body.get('control_id') and x['acao_disponivel']),None)
            if not row or body.get('label')!=row['nome']:raise ValueError('Acao invalida ou nao autorizada.')
            if r.get('backend')=='FlaUI UIA3':
                from flaui_adapter import scan
                scan(r['window'],row['id'],row['nome'],body.get('value'))
            else:snapshot(r['window'],row['id'],row['nome'])
            return {'invoked':True,'control':row['nome'],'runtime_test_complete':False,'notice':'Invocacao confirmada; observe novamente para verificar o resultado.'}
OP=Operator()
def install(app,core):
    import asyncio
    async def handle(request):
        try:
            if request.headers.get('origin')!=str(request.base_url).rstrip('/'):return JSONResponse({'error':'Origem local necessaria.'},status_code=403)
            d=await request.json()
            fn=OP.observe if request.url.path.endswith('/observe') else OP.advise if request.url.path.endswith('/advise') else OP.act
            if request.url.path.endswith('/advise'):
                import local_runner as advisor
                if advisor.LOCK.locked():raise ValueError('Aguarde o modelo atual.')
                async with advisor.LOCK:return JSONResponse(await asyncio.to_thread(fn,core,d))
            return JSONResponse(await asyncio.to_thread(fn,core,d))
        except (ValueError,TypeError,OSError,AttributeError,RuntimeError) as e:return JSONResponse({'error':str(e)[:200]},status_code=400)
        except Exception:return JSONResponse({'error':'A API de acessibilidade nao conseguiu acessar a janela.'},status_code=400)
    app.router.routes.extend([Route('/api/operator/observe',handle,methods=['POST']),Route('/api/operator/act',handle,methods=['POST']),Route('/api/operator/advise',handle,methods=['POST'])])

"""Playwright operator for registered loopback projects, fresh browser context.
Does not attach to personal browsing, send data to external sites or submit forms.
"""
from urllib.parse import urlsplit
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import threading,time,secrets,os
from starlette.responses import JSONResponse
from starlette.routing import Route
from window_operator import SAFE_BUTTONS,SENSITIVE
TTL=120
def approved_url(core,tid,host_origin=None):
    target=core.find_target(tid)
    if not target or target.get('id')!=tid:raise ValueError('Selecione site local cadastrado.')
    source=core.target_source(target);u=urlsplit(str(source))
    if u.scheme!='http' or u.hostname not in ('127.0.0.1','localhost') or not u.port or u.username or u.password or u.query or u.fragment:
        raise ValueError('Somente projeto web local HTTP em loopback, sem credenciais, query ou fragmento.')
    origin=f'http://{u.netloc}'
    if origin==host_origin:raise ValueError('O painel FiveDays nao e um alvo permitido.')
    return str(source),origin
class BrowserOperator:
    def __init__(self):
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='fivedays-local-web')
        self.s=None;self.timer=None
    def run(self,fn,*args):return self.pool.submit(fn,*args).result(timeout=150 if fn==self.advise else 45)
    def _close(self,token=None):
        if self.s is None or (token is not None and token!=self.s['token']):return
        s=self.s;self.s=None
        for item in ('context','browser','pw'):
            try:(s[item].stop if item=='pw' else s[item].close)()
            except Exception:pass
    def _expire(self,token):
        try:self.pool.submit(self._close,token)
        except RuntimeError:pass
    def _rows(self,page):
        rows=[]
        for role in ('button','tab'):
            for loc in page.get_by_role(role).all()[:70]:
                try:
                    label=(loc.get_attribute('aria-label',timeout=500) or loc.inner_text(timeout=500)).strip()[:100]
                    if not label or SENSITIVE.search(label) or not loc.is_visible() or not loc.is_enabled():continue
                    if role=='button' and label.casefold() not in SAFE_BUTTONS:continue
                    # Only non-submit buttons or tab navigation; no form submit.
                    if role=='button' and loc.evaluate("(e)=>e.tagName==='BUTTON' && e.type==='submit' && !!e.form"):continue
                    if page.get_by_role(role,name=label,exact=True).count()!=1:continue
                    rows.append({'id':'web:'+str(len(rows)),'tipo':role,'nome':label,'acao_disponivel':True,'operation':'select' if role=='tab' else 'invoke'})
                    if len(rows)>=30:return rows
                except Exception:continue
        return rows
    def observe(self,core,body,host_origin):
        if body.get('confirmed') is not True:raise ValueError('Autorize abrir uma sessao local isolada.')
        tid=body.get('target_id');url,origin=approved_url(core,tid,host_origin)
        self._close()
        from playwright.sync_api import sync_playwright
        pw=sync_playwright().start();browser=None;ctx=None
        try:
            browser=pw.chromium.launch(channel='msedge',headless=True,args=['--disable-background-networking','--disable-sync'])
            ctx=browser.new_context(accept_downloads=False,service_workers='block',ignore_https_errors=False)
            def boundary(route):
                try:
                    u=urlsplit(route.request.url)
                    if f'{u.scheme}://{u.netloc}'==origin and route.request.method=='GET':route.continue_()
                    else:route.abort()
                except Exception:route.abort()
            ctx.route('**/*',boundary)
            if hasattr(ctx,'route_web_socket'):ctx.route_web_socket('**/*',lambda s:s.close())
            page=ctx.new_page();page.set_default_timeout(3000);page.goto(url,wait_until='domcontentloaded',timeout=8000)
            if not page.url.startswith(origin+'/') and page.url!=origin:raise ValueError('Navegacao saiu do alvo.')
            rows=self._rows(page);token=secrets.token_urlsafe(24);self.s={'pw':pw,'browser':browser,'context':ctx,'page':page,'token':token,'tid':tid,'origin':origin,'url':url,'rows':rows,'expires':time.monotonic()+TTL}
            self.timer=threading.Timer(TTL+1,self._expire,args=(token,));self.timer.daemon=True;self.timer.start()
            return {'token':token,'target_id':tid,'window_title':page.title()[:100],'backend':'Playwright / Edge isolado','controls':rows,'expires_seconds':TTL,'observed':True}
        except Exception:
            try:
                if ctx:ctx.close()
                if browser:browser.close()
            finally:pw.stop()
            raise
    def _get(self,core,body,host_origin):
        s=self.s;token=body.get('token')
        if not s or not isinstance(token,str) or not secrets.compare_digest(token,s['token']) or body.get('target_id')!=s['tid'] or time.monotonic()>s['expires']:raise ValueError('Observacao expirada ou alvo alterado.')
        url,origin=approved_url(core,s['tid'],host_origin)
        if url!=s['url'] or origin!=s['origin']:raise ValueError('Alvo alterado.')
        return s
    def act(self,core,body,host_origin):
        if body.get('confirmed') is not True:raise ValueError('Confirme a acao.')
        s=self._get(core,body,host_origin)
        row=next((r for r in s['rows'] if r['id']==body.get('control_id') and r['nome']==body.get('label')),None)
        if not row:raise ValueError('Controle nao autorizado.')
        page=s['page']
        try:
            if not any(x['nome']==row['nome'] and x['tipo']==row['tipo'] for x in self._rows(page)):raise ValueError('Controle mudou.')
            loc=page.get_by_role(row['tipo'],name=row['nome'],exact=True)
            if loc.count()!=1:raise ValueError('Controle ambiguo.')
            loc.click(timeout=3000)
            if not page.url.startswith(s['origin']+'/') and page.url!=s['origin']:raise ValueError('Navegacao saiu do alvo local.')
            after=self._rows(page)
            token=secrets.token_urlsafe(24);s.update(token=token,rows=after,expires=time.monotonic()+TTL)
            self.timer=threading.Timer(TTL+1,self._expire,args=(token,));self.timer.daemon=True;self.timer.start()
            return {'invoked':True,'control':row['nome'],'observed_controls':after,'token':token,'target_id':s['tid'],'window_title':page.title()[:100],'backend':'Playwright / Edge isolado','runtime_test_complete':False,'notice':'Controle acionado; nova observacao disponivel, sem declarar sucesso funcional.'}
        except Exception:self._close();raise
    def advise(self,core,body,host_origin):
        if body.get('confirmed') is not True:raise ValueError('Autorize sugestao.')
        s=self._get(core,body,host_origin)
        import local_runner as advisor
        from operator_policy import recommend
        return {'suggestion':recommend(advisor,s['rows'],body.get('objective')),'executed':False}
OP=BrowserOperator()
def install(app,core):
    import asyncio
    async def handle(req):
        try:
            origin=str(req.base_url).rstrip('/')
            if req.headers.get('origin')!=origin:return JSONResponse({'error':'Origem local necessaria.'},status_code=403)
            d=await req.json()
            if req.url.path.endswith('/close'):
                if d.get('confirmed') is not True:raise ValueError('Confirme encerrar a sessao local.')
                await asyncio.to_thread(OP.run,OP._close,d.get('token'));return JSONResponse({'closed':True})
            fn=OP.observe if req.url.path.endswith('/observe') else OP.advise if req.url.path.endswith('/advise') else OP.act
            if req.url.path.endswith('/advise'):
                import local_runner as advisor
                if advisor.LOCK.locked():raise ValueError('Aguarde o modelo atual.')
                async with advisor.LOCK:return JSONResponse(await asyncio.to_thread(OP.run,fn,core,d,origin))
            return JSONResponse(await asyncio.to_thread(OP.run,fn,core,d,origin))
        except (ValueError,TypeError,OSError,TimeoutError,RuntimeError) as e:return JSONResponse({'error':str(e)[:180]},status_code=400)
        except Exception:return JSONResponse({'error':'Playwright nao conseguiu acessar o projeto local.'},status_code=400)
    app.router.routes.extend([Route('/api/web-operator/'+x,handle,methods=['POST']) for x in ('observe','act','advise','close')])

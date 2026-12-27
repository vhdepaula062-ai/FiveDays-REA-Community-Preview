"""Discovery endpoints for a portable, opt-in model registry."""
import asyncio,json,threading,time
from pathlib import Path
from starlette.responses import JSONResponse
from starlette.routing import Route
from provider_catalog import PROVIDERS, valid_file
def install_routes(app,c):
    lock=threading.Lock()
    candidates={}
    saved=c.ROOT/'catalog-custom-v1.json'
    def load():
        # Registrations are made exclusively from verified provider metadata.
        # Validate persisted records before exposing them to the runtime.
        data=c.read_json(saved,{})
        for k,m in data.items():
            if not isinstance(m,dict) or m.get('id')!=k or not k.startswith('ext-') or len(k)!=28:continue
            if m.get('file')!=k[4:]+'.gguf' or not valid_file(m['file'],m.get('size'),m.get('sha256')):continue
            if not str(m.get('url','')).startswith(('https://huggingface.co/','https://github.com/')):continue
            c.REG[k]=m;c.u.LABELS[k]=m['label']
    load()
    async def discover(req):
        try:
            b=await req.json();provider=b.get('provider');q=b.get('query','')
            if provider=='ollama':
                try:
                    items=await asyncio.to_thread(PROVIDERS['ollama'].installed)
                    return JSONResponse({'installed':items,'note':'Runtime local detectado. Adaptador de inferencia nativo ainda em validacao.'})
                except Exception:return JSONResponse({'installed':[],'note':'Ollama local nao encontrado. Integracao nativa ainda em validacao.'})
            if provider not in ('huggingface','github'):raise ValueError('Fonte invalida.')
            if provider=='huggingface' and b.get('mode')=='search':
                return JSONResponse({'repositories':await asyncio.to_thread(PROVIDERS[provider].search,q)})
            artifacts=await asyncio.to_thread(PROVIDERS[provider].files,q)
            rows=[]
            with lock:
                now=time.monotonic()
                for ident,entry in list(candidates.items()):
                    if now-entry[0]>900:candidates.pop(ident,None)
                for a in artifacts[:45]:
                    m=a.record();candidates[m['id']]=(now,m)
                    compatible,reason=c.compat(m,m['size'])
                    rows.append({key:m[key] for key in ('id','label','size','ram','license','provider','source','revision')}|{'compatible':compatible,'reason':reason})
            return JSONResponse({'artifacts':rows,'note':'Compatibilidade estimada; teste real depois do download. Pesos divididos, restritos e arquivos sem SHA256 nao aparecem.'})
        except Exception as e:return JSONResponse({'error':str(e)[:180]},status_code=400)
    async def register(req):
        try:
            b=await req.json()
            if b.get('confirmed') is not True:raise ValueError('Confirme fonte, licenca e registro.')
            k=b.get('model')
            with lock:
                if k not in candidates or time.monotonic()-candidates[k][0]>900:raise ValueError('Consulte a fonte novamente.')
                m=candidates[k][1]
                # Deduplicate by exact weight digest; existing registered file is reused.
                prev=next((key for key,row in c.REG.items() if row.get('sha256')==m['sha256']),None)
                if prev:return JSONResponse({'model':prev,'registered':True,'existing':True})
                snapshot=c.read_json(saved,{})
                snapshot[k]=m
                tmp=saved.with_suffix('.tmp');tmp.write_text(json.dumps(snapshot,indent=2),encoding='utf8');tmp.replace(saved)
                c.REG[k]=m;c.u.LABELS[k]=m['label']
            return JSONResponse({'model':k,'registered':True})
        except Exception as e:return JSONResponse({'error':str(e)[:180]},status_code=400)
    app.router.routes.extend([Route('/api/catalog/discover',discover,methods=['POST']),Route('/api/catalog/register',register,methods=['POST'])])


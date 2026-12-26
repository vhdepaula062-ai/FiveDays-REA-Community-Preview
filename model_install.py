"""Consent-based downloads, only the fixed reviewed official artifact allowlist."""
import hashlib,json,os,shutil,stat,sys,tempfile,urllib.request,zipfile
from pathlib import Path
ROOT=Path(sys.executable).resolve().parent if getattr(sys,'frozen',False) else Path(__file__).resolve().parent
ASSETS=Path(getattr(sys,'_MEIPASS',Path(__file__).parent))/'static'
MODELS=json.loads((ASSETS/'models-approved.json').read_text('utf-8'))
BASE=ROOT/'local-models'
MODEL_PREF=ROOT/'local-data'/'model-location.json'
RUNTIME_URL='https://github.com/ggml-org/llama.cpp/releases/download/b10661/llama-b10661-bin-win-cpu-x64.zip'
RUNTIME_SHA='3b6f60586da145371cea04ed3a1d02dea58122b4cc33a5885e304194663d7b13'
def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()
def plain_directory(path):
    path=Path(path)
    if not path.is_dir() or not path.is_absolute() or path==Path(path.anchor):raise ValueError("Selecione uma pasta dedicada de modelos.")
    for q in [path,*path.parents]:
        st=q.lstat()
        if q.is_symlink() or getattr(st,'st_file_attributes',0)&getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',1024):raise ValueError("Pasta de modelos não pode ser um redirecionamento.")
    return path
def model_store():
    if MODEL_PREF.is_file() and not MODEL_PREF.is_symlink():
        try:
            val=json.loads(MODEL_PREF.read_text('utf-8'))['directory']
            q=Path(val)
            if isinstance(val,str) and q.is_absolute() and q!=Path(q.anchor):return q
        except (ValueError,KeyError,TypeError,OSError):pass
    return BASE
def choose_store(path):
    q=plain_directory(Path(path).absolute()).resolve(strict=True)
    # The folder picker selects an existing dedicated folder; no automatic migration.
    DATA=MODEL_PREF.parent
    DATA.mkdir(exist_ok=True)
    plain_directory(DATA)
    if MODEL_PREF.is_symlink():raise ValueError("Preferência de armazenamento inválida.")
    temp=DATA/('model-location-'+__import__('uuid').uuid4().hex+'.tmp')
    with temp.open('x',encoding='utf-8') as f:json.dump({'directory':str(q)},f)
    os.replace(temp,MODEL_PREF)
    return q
def model_path(m):return model_store()/('embedding' if m['kind']=='embedding' else 'models')/m['file']
def embedding_path():
    return next(model_path(m) for m in MODELS if m['kind']=='embedding')
def existing_source(m,folder):
    roots=[]
    if folder:roots.append(Path(folder))
    roots.append(BASE)
    if os.environ.get('LOCALAPPDATA'):
        roots.extend(Path(os.environ['LOCALAPPDATA'])/v/'local-models' for v in ('FiveDaysCommunity-0.2.3','FiveDaysCommunity-0.2.2','FiveDaysCommunity-0.2.1','FiveDaysCommunity-0.2'))
    group='embedding' if m['kind']=='embedding' else 'models'
    for root in roots:
        for q in (root/m['file'],root/group/m['file'],root/'local-models'/group/m['file']):
            try:
                if q.is_file() and not q.is_symlink() and q.resolve()!=model_path(m).resolve():return q
            except OSError:continue
    return None
def inventory(folder=None):
    out=[]
    for m in MODELS:
        present=model_path(m).is_file()
        source=existing_source(m,folder)
        out.append(dict(m,installed=present,found=bool(source and not present)))
    return out
def plan(ids,folder=None):
    if not isinstance(ids,list) or not ids or len(ids)>len(MODELS) or any(not isinstance(x,str) for x in ids) or len(set(ids))!=len(ids):raise ValueError('Selecione modelos válidos.')
    found={m['id']:m for m in MODELS}
    if any(x not in found for x in ids):raise ValueError('Modelo fora do catálogo.')
    selected=[found[x] for x in ids]
    return {'models':selected,'download_bytes':sum(m['bytes'] for m in selected if not model_path(m).is_file() and not existing_source(m,folder)),'copy_bytes':sum(m['bytes'] for m in selected if not model_path(m).is_file() and existing_source(m,folder))}
def verified_file(url,dest,expected,progress,source=None):
    dest.parent.mkdir(parents=True,exist_ok=True)
    if dest.is_file():
        if digest(dest)!=expected:raise RuntimeError('Hash divergente no arquivo existente: '+dest.name+'. Preserve-o em outra pasta antes de tentar novamente.')
        progress('verificado',dest.name,100);return
    part=dest.with_name(dest.name+'.part')
    if part.exists():raise RuntimeError('Arquivo parcial encontrado; preserve ou mova manualmente: '+part.name)
    if source:
        if digest(source)!=expected:raise RuntimeError('GGUF localizado, mas o hash não coincide com a fonte oficial: '+source.name)
        shutil.copyfile(source,part)
    else:
        req=urllib.request.Request(url,headers={'User-Agent':'FiveDays-Community-Preview/0.2'})
        with urllib.request.urlopen(req,timeout=120) as r,part.open('xb') as f:
            if not r.geturl().startswith('https://'):raise RuntimeError('Origem sem HTTPS.')
            wanted=int(r.headers.get('Content-Length') or 0);done=0
            for chunk in iter(lambda:r.read(1024*1024),b''):
                f.write(chunk);done+=len(chunk);progress('download',dest.name,min(99,int(done*100/wanted)) if wanted else 0)
    if digest(part)!=expected:raise RuntimeError('Hash divergente. O arquivo parcial foi preservado: '+part.name)
    part.rename(dest);progress('verificado',dest.name,100)
def prepare_runtime(progress):
    r=BASE/'runtime'
    if (r/'llama-server.exe').is_file():return
    if r.exists():raise RuntimeError('Pasta runtime incompleta; use outra instalação ou revise os arquivos manualmente.')
    z=BASE/'llama-b10661-bin-win-cpu-x64.zip';verified_file(RUNTIME_URL,z,RUNTIME_SHA,progress)
    stage=Path(tempfile.mkdtemp(prefix='runtime-staging-',dir=BASE))
    with zipfile.ZipFile(z) as f:
        assert f.testzip() is None
        for m in f.infolist():
            name=m.filename.replace('\\','/');target=(stage/name).resolve()
            if not target.is_relative_to(stage.resolve()) or stat.S_ISLNK((m.external_attr>>16)&0xffff) or m.file_size>1000000000:raise RuntimeError('Estrutura inesperada no pacote de runtime.')
        f.extractall(stage)
    servers=list(stage.rglob('llama-server.exe'))
    if len(servers)!=1:raise RuntimeError('Runtime não encontrado na extração.')
    servers[0].parent.rename(r)
    (r/'.fivedays-runtime-sha256').write_text(RUNTIME_SHA,'utf-8')
def install(ids,folder,progress):
    store=model_store()
    if store==BASE:store.mkdir(exist_ok=True)
    plain_directory(store)
    p=plan(ids,folder);required=p['download_bytes']+p['copy_bytes']
    if shutil.disk_usage(store).free<required:raise RuntimeError('Espaço livre insuficiente no destino dos modelos.')
    if not (BASE/'runtime'/'llama-server.exe').is_file() and shutil.disk_usage(ROOT).free<1000000000:raise RuntimeError('Espaço livre insuficiente na instalação para o runtime.')
    for m in p['models']:
        dest=model_path(m)
        if dest.parent.exists():plain_directory(dest.parent)
        if dest.is_symlink():raise RuntimeError('Arquivo de modelo redirecionado; escolha outra pasta.')
        verified_file(m['url'],model_path(m),m['sha'],progress,existing_source(m,folder))
    prepare_runtime(progress)
    return {'ok':True}

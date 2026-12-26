"""Explicit in-app updater for official Community Preview binaries."""
from pathlib import Path
import hashlib, json, os, re, shutil, stat, subprocess, sys, urllib.request, urllib.parse

APP_NAME="FiveDays Community Preview.exe"
HOST="raw.githubusercontent.com"
REPO="vhdepaula062-ai/FiveDays-REA-Community-Preview"
OWNER={"schema":1,"application":"FiveDaysCommunityUpdater"}
MAX_BYTES=80_000_000

def hash_file(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()

def plain(path):
    st=path.lstat()
    return not path.is_symlink() and not (getattr(st,"st_file_attributes",0)&getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",1024))

def validate_root(app):
    app=Path(app)
    if app.name!=APP_NAME or not app.is_file() or not plain(app):raise ValueError("Aplicativo Community instalado não reconhecido.")
    root=app.parent
    for p in [root,*root.parents]:
        if not plain(p):raise ValueError("Pasta de instalação não suportada.")
    return root

def version_tuple(v):
    if not isinstance(v,str) or not re.fullmatch(r"[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}",v):raise ValueError("Versão inválida.")
    return tuple(map(int,v.split(".")))

def app_url(version):
    version_tuple(version)
    return "https://"+HOST+"/"+REPO+"/refs/tags/community-preview-v"+version+"/FiveDays%20Community%20Preview.exe"

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise ValueError("Redirecionamento inesperado da atualização.")

def download_to(url,path,expected,progress):
    if urllib.parse.urlparse(url).hostname!=HOST or urllib.parse.urlparse(url).scheme!="https":raise ValueError("Origem de atualização inválida.")
    opener=urllib.request.build_opener(NoRedirect())
    h=hashlib.sha256();total=0
    req=urllib.request.Request(url,headers={"User-Agent":"FiveDays-Community-Updater"})
    with opener.open(req,timeout=35) as r:
        if r.geturl()!=url:raise ValueError("Origem final inválida.")
        length=r.headers.get("Content-Length")
        expected_size=int(length) if length else None
        if expected_size is not None and not 0<expected_size<=MAX_BYTES:raise ValueError("Tamanho de atualização inválido.")
        with path.open("xb") as f:
            for block in iter(lambda:r.read(256*1024),b""):
                total+=len(block)
                if total>MAX_BYTES:raise ValueError("Atualização excede o limite.")
                h.update(block);f.write(block)
                progress(dict(state="downloading",percent=min(95,int(total*100/expected_size)) if expected_size else 0,bytes=total))
    if h.hexdigest()!=expected or (expected_size is not None and total!=expected_size):
        raise ValueError("Arquivo de atualização não corresponde ao hash oficial.")
    with path.open("rb") as f:
        if f.read(2)!=b"MZ":raise ValueError("Aplicativo inválido.")

def ensure_stage(root):
    stage=root/".fivedays-update"
    if not stage.exists():
        stage.mkdir()
        (stage/"owner.json").write_text(json.dumps(OWNER),"utf-8")
    if not stage.is_dir() or not plain(stage):raise ValueError("Área de atualização inválida.")
    m=stage/"owner.json"
    if not m.is_file() or not plain(m) or json.loads(m.read_text("utf-8"))!=OWNER:raise ValueError("Área de atualização não reconhecida.")
    return stage

def clean_completed(app):
    # Only remove exact transient files from our own successful transaction.
    try:
        root=validate_root(app);stage=root/".fivedays-update"
        if not stage.exists():return
        stage=ensure_stage(root);status=stage/"status.json";request=stage/"request.json"
        if not status.is_file() or not request.is_file() or not plain(status) or not plain(request):return
        s=json.loads(status.read_text("utf-8"));q=json.loads(request.read_text("utf-8"))
        if s.get("new_sha")!=q.get("new_sha"):return
        current=hash_file(app)
        if not ((s.get("ok") is True and current==q.get("new_sha")) or (s.get("ok") is False and current==q.get("old_sha"))):return
        for name,key in [("helper.exe","helper_sha"),("payload.exe","new_sha")]:
            f=stage/name
            if f.is_file() and plain(f) and hash_file(f)==q.get(key):f.unlink()
        if not (stage/"helper.exe").exists() and not (stage/"payload.exe").exists():request.unlink()
    except (OSError,ValueError,KeyError):return

def prepare(app,helper,helper_sha,installed,update,progress,fetch=download_to):
    root=validate_root(app)
    if not update.get("ok") or not update.get("available") or version_tuple(update["version"])<=version_tuple(installed):raise ValueError("Não há atualização mais recente.")
    expected=update.get("app_sha256")
    if not isinstance(expected,str) or not re.fullmatch(r"[0-9a-f]{64}",expected):raise ValueError("Manifesto sem hash do aplicativo.")
    helper=Path(helper)
    if not helper.is_file() or not plain(helper) or hash_file(helper)!=helper_sha:raise ValueError("Atualizador interno não verificado.")
    clean_completed(app)
    stage=ensure_stage(root)
    payload=stage/"payload.exe";staged_helper=stage/"helper.exe";request=stage/"request.json"
    if any(p.exists() for p in (payload,staged_helper,request)):
        raise ValueError("Atualização anterior pendente. Preserve a área e consulte o suporte.")
    old_sha=hash_file(app)
    q=dict(schema=1,version=update["version"],old_sha=old_sha,new_sha=expected,helper_sha=helper_sha)
    with request.open("x",encoding="utf-8") as f:json.dump(q,f)
    created=[request]
    try:
        # exclusive files in a dedicated stage; no writes elsewhere
        created.append(payload)
        fetch(app_url(update["version"]),payload,expected,progress)
        if hash_file(payload)!=expected:raise ValueError("Hash inválido.")
        created.append(staged_helper)
        with helper.open("rb") as src,staged_helper.open("xb") as dst:shutil.copyfileobj(src,dst)
        if hash_file(staged_helper)!=helper_sha:raise ValueError("Atualizador não verificado.")
        progress(dict(state="ready",percent=100))
        return q
    except Exception:
        for f in created:
            try:
                if f.is_file() and plain(f):f.unlink()
            except OSError:pass
        raise

def start_apply(app,q):
    root=validate_root(app);stage=ensure_stage(root)
    helper=stage/"helper.exe";payload=stage/"payload.exe";request=stage/"request.json"
    if not all(p.is_file() and plain(p) for p in (helper,payload,request)):raise ValueError("Preparação incompleta.")
    if json.loads(request.read_text("utf-8"))!=q or hash_file(helper)!=q["helper_sha"] or hash_file(payload)!=q["new_sha"] or hash_file(app)!=q["old_sha"]:raise ValueError("Arquivos alterados.")
    subprocess.Popen([str(helper),str(os.getpid()),str(app),q["old_sha"],q["new_sha"]],cwd=str(root),
                     creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),close_fds=True)

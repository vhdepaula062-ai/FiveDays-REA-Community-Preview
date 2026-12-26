"""Community features: catalog-only agent discovery, local text inference, reviewed evidence."""
from pathlib import Path
from itertools import islice
import hashlib, json, shutil, stat, re, zipfile, http.client

PRODUCTS = [
 ("OpenAI Codex", ("codex",), ("OpenAI Codex","Codex")),
 ("Google Antigravity", ("antigravity",), ("Antigravity","Google Antigravity")),
 ("Anthropic Claude Code", ("claude",), ("Claude Code","Anthropic Claude Code")),
 ("OpenCode", ("opencode",), ("OpenCode",)),
 ("OpenBot", ("openbot",), ("OpenBot","Open Bot")),
 ("OpenMouse / OpenMause", ("openmouse","openmause"), ("OpenMouse","OpenMause")),
 ("OpenGrok", ("opengrok",), ("OpenGrok",)),
 ("ChatGPT / Dots", (), ("ChatGPT",)),
 ("Gemini CLI", ("gemini",), ("Gemini CLI",)),
 ("Grok CLI", ("grok",), ("Grok CLI",)),
 ("Cursor", ("cursor",), ("Cursor",)),
 ("GitHub Copilot CLI", ("copilot",), ("GitHub Copilot CLI",)),
 ("Ollama", ("ollama",), ("Ollama",)),
 ("LM Studio", ("lms",), ("LM Studio",)),
 ("Jan", ("jan",), ("Jan",)),
]
def installed_app_names():
    try: import winreg
    except ImportError: return set()
    names=set()
    key_path=r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
    expected={alias.casefold() for _,_,aliases in PRODUCTS for alias in aliases}
    for hive in (winreg.HKEY_CURRENT_USER,winreg.HKEY_LOCAL_MACHINE):
        for flag in (0,winreg.KEY_WOW64_32KEY,winreg.KEY_WOW64_64KEY):
            try:
                with winreg.OpenKey(hive,key_path,0,winreg.KEY_READ|flag) as parent:
                    for i in range(min(winreg.QueryInfoKey(parent)[0],4096)):
                        try:
                            with winreg.OpenKey(parent,winreg.EnumKey(parent,i)) as child:
                                name,_=winreg.QueryValueEx(child,"DisplayName")
                                if isinstance(name,str) and name.casefold() in expected:names.add(name.casefold())
                        except OSError:continue
            except OSError:continue
    return names

def provider_catalog(which=shutil.which, names=None):
    names=installed_app_names() if names is None else names
    rows=[]
    for name,commands,aliases in PRODUCTS:
        cli=any(which(cmd) is not None for cmd in commands)
        app=any(x.casefold() in names for x in aliases)
        rows.append(dict(name=name,detected=cli or app,source="PATH" if cli else "Aplicativos instalados" if app else "Nao identificado",mode="local_text" if name=="Ollama" else "manual"))
    return rows

# Fixed loopback Ollama inference only. Never discover or invoke agent/MCP endpoints.
def ollama_request(path,body=None,timeout=5):
    if path not in ("/api/tags","/api/chat"):raise ValueError("Endpoint invalido.")
    conn=http.client.HTTPConnection("127.0.0.1",11434,timeout=timeout)
    try:
        data=None if body is None else json.dumps(body,ensure_ascii=False).encode("utf-8")
        conn.request("GET" if body is None else "POST",path,body=data,
                     headers={"Content-Type":"application/json","Accept":"application/json"})
        response=conn.getresponse()
        if response.status!=200:raise ValueError("Ollama indisponivel ou resposta nao autorizada.")
        raw=response.read(1048577)
        if len(raw)>1048576:raise ValueError("Resposta grande demais.")
        return json.loads(raw.decode("utf-8"))
    finally:conn.close()

def local_inference_models(request=ollama_request):
    d=request("/api/tags")
    rows=[]
    for m in d.get("models",[])[:200]:
        if not isinstance(m,dict):continue
        n=m.get("name");size=m.get("size");digest=m.get("digest")
        if (isinstance(n,str) and 0<len(n)<=160 and re.fullmatch(r"[A-Za-z0-9_.:/-]+",n)
            and not n.lower().endswith(":cloud") and not m.get("remote_host") and not m.get("remote_model")
            and type(size) is int and size>0 and isinstance(digest,str) and re.fullmatch(r"[0-9a-f]{64}",digest)):
            rows.append(dict(name=n,size=size,digest=digest))
    return rows

def local_text_answer(name,question,reviewed,request=ollama_request):
    if reviewed is not True or not isinstance(question,str) or not 1<=len(question.strip())<=3000:
        raise ValueError("Revise e confirme o texto antes de enviar.")
    if name not in {m["name"] for m in local_inference_models(request)}:raise ValueError("Modelo local nao confirmado.")
    d=request("/api/chat",{"model":name,"messages":[{"role":"user","content":question.strip()}],
                            "stream":False,"options":{"num_predict":1024},"keep_alive":0},timeout=180)
    msg=d.get("message",{})
    if msg.get("tool_calls") or not isinstance(msg.get("content"),str) or not msg["content"].strip():
        raise ValueError("Resposta de texto indisponivel.")
    return dict(text=msg["content"],limited=d.get("done_reason")=="length")

MAX_BYTES=64000
ALLOWED_PREFIXES=("metrics","summary","evaluation","verification","training-report","training_report","results","relatorio","metricas")
def reparse(path):
    st=path.lstat()
    return path.is_symlink() or bool(getattr(st,"st_file_attributes",0)&getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",1024))
def allowed_evidence(path):
    return (path.suffix.lower() in {".json",".txt",".md"} and len(path.name)<=100
            and re.fullmatch(r"[A-Za-z0-9_.-]+",path.name)
            and path.stem.lower().startswith(ALLOWED_PREFIXES) and not path.name.startswith("."))
class Evidence:
    def __init__(self):self.root=None;self.files={};self.reviewed={}
    def select(self,folder):
        self.root=None;self.files={};self.reviewed={}
        path=Path(folder)
        if reparse(path) or not path.is_dir():raise ValueError("Selecione uma pasta local normal.")
        self.root=path.resolve(strict=True)
        rows=[];excluded=0
        for child in sorted(islice(self.root.iterdir(),250),key=lambda p:p.name.casefold()):
            try:
                if not allowed_evidence(child) or reparse(child) or not child.is_file() or child.stat().st_size>MAX_BYTES:
                    excluded+=1;continue
                key=str(len(rows)+1);self.files[key]=child
                rows.append(dict(id=key,name=child.name,size=child.stat().st_size))
            except OSError:excluded+=1
        return dict(files=rows,excluded=excluded)
    def preview(self,key):
        path=self.files.get(key)
        if path is None or reparse(path) or path.resolve(strict=True).parent!=self.root:raise ValueError("Arquivo nao disponivel.")
        with path.open("rb") as f:raw=f.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:raise ValueError("Arquivo muito grande.")
        contents=raw.decode("utf-8-sig")
        if path.suffix.lower()==".json":json.loads(contents)
        if any(ord(c)<32 and c not in "\r\n\t" for c in contents):raise ValueError("Arquivo nao e texto.")
        self.reviewed[key]=(path.name,raw)
        return dict(name=path.name,text=contents,sha256=hashlib.sha256(raw).hexdigest())
    def export(self,keys,confirmed,target):
        if confirmed is not True or not isinstance(keys,list) or not 1<=len(keys)<=10 or len(set(keys))!=len(keys):
            raise ValueError("Selecione e revise ate dez evidencias.")
        if not all(isinstance(k,str) and k in self.reviewed for k in keys):raise ValueError("Revise cada arquivo selecionado primeiro.")
        target=Path(target)
        if target.suffix.lower()!=".zip":target=target.with_suffix(".zip")
        manifest={"schema":1,"status":"candidate_review_required","source":"Google Colab","automatic_promotion":False,
                  "files":[{"name":self.reviewed[k][0],"sha256":hashlib.sha256(self.reviewed[k][1]).hexdigest()} for k in keys]}
        with zipfile.ZipFile(target,"x",compression=zipfile.ZIP_DEFLATED) as z:
            for k in keys:
                name,raw=self.reviewed[k];z.writestr("evidence/"+name,raw)
            z.writestr("candidate-manifest.json",json.dumps(manifest,ensure_ascii=False,indent=2))
        return dict(file=target.name,sha256=hashlib.sha256(target.read_bytes()).hexdigest())

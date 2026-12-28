"""Provider-neutral model discovery. Metadata only; never executes remote code."""
from __future__ import annotations
import hashlib, json, re, urllib.parse, urllib.request
from dataclasses import dataclass, asdict
from typing import Protocol
PAIR=re.compile(r"^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$")
HASH=re.compile(r"^[a-f0-9]{64}$")
REV=re.compile(r"^[a-f0-9]{40}$")
FILE=re.compile(r"^[A-Za-z0-9_.-]{1,180}\.gguf$",re.I)
NAME=re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]*(?::[a-zA-Z0-9_.-]+)?$")
def get_json(url):
    req=urllib.request.Request(url,headers={"Accept":"application/json","User-Agent":"FiveDays-ModelCatalog/1"})
    with urllib.request.urlopen(req,timeout=15) as response:
        return json.loads(response.read(4*1024*1024))
def pair(s):
    if not isinstance(s,str) or not PAIR.fullmatch(s) or any(x in (".","..") for x in s.split("/")):raise ValueError("Informe o identificador autor/repositorio.")
    return s
def model_name(s):
    if not isinstance(s,str) or len(s)>140 or not NAME.fullmatch(s) or s.endswith(":cloud"):raise ValueError("Informe nome local do modelo Ollama.")
    return s
@dataclass(frozen=True)
class Artifact:
    provider:str
    repository:str
    revision:str
    name:str
    size:int
    sha256:str
    license:str
    url:str
    runtime:str="llama.cpp"
    def record(self):
        key=hashlib.sha256((self.provider+":"+self.repository+":"+self.revision+":"+self.sha256).encode()).hexdigest()[:24]
        return {"id":"ext-"+key,"label":self.repository+" / "+self.name,"file":key+".gguf","url":self.url,"size":self.size,"sha256":self.sha256,"license":self.license,"ram":round(max(4,self.size/1024**3*1.35+2),1),"role":"Modelo adicional","provider":self.provider,"revision":self.revision,"source":self.repository,"runtime":self.runtime}
def valid_file(name,size,digest):
    return isinstance(name,str) and FILE.fullmatch(name) and not re.search(r"-\d{5}-of-\d{5}\.gguf$",name,re.I) and not name.lower().startswith("mmproj") and isinstance(size,int) and 0<size<2**48 and isinstance(digest,str) and HASH.fullmatch(digest)
class Provider(Protocol):
    def files(self,repo:str)->list[Artifact]:...
class HuggingFace:
    def __init__(self,fetch=get_json):self.fetch=fetch
    def search(self,query):
        if not isinstance(query,str) or not 2<=len(query)<=100:raise ValueError("Digite de 2 a 100 caracteres.")
        params=urllib.parse.urlencode({"search":query,"filter":"gguf","sort":"downloads","direction":-1,"limit":30})
        rows=self.fetch("https://huggingface.co/api/models?"+params)
        return [dict(repo=x["id"],provider="huggingface") for x in rows if isinstance(x,dict) and isinstance(x.get("id"),str) and PAIR.fullmatch(x["id"])]
    def files(self,repo):
        repo=pair(repo)
        meta=self.fetch("https://huggingface.co/api/models/"+repo+"?blobs=true")
        rev=meta.get("sha","")
        if meta.get("private") or meta.get("gated") or not REV.fullmatch(rev):raise ValueError("Repositorio privado/restrito ou sem revisao verificavel.")
        lic=meta.get("cardData",{}).get("license") or "nao informada; verificar licenca no repositorio"
        out=[]
        for x in meta.get("siblings",[]):
            lfs=x.get("lfs") or {};name=x.get("rfilename");size=x.get("size",lfs.get("size"));sha=lfs.get("sha256") or lfs.get("oid")
            if valid_file(name,size,sha):
                out.append(Artifact("huggingface",repo,rev,name,size,sha,str(lic),"https://huggingface.co/"+repo+"/resolve/"+rev+"/"+urllib.parse.quote(name)))
        return out
class GitHub:
    def __init__(self,fetch=get_json):self.fetch=fetch
    def files(self,repo):
        repo=pair(repo);base="https://api.github.com/repos/"+repo
        meta=self.fetch(base)
        if meta.get("private"):raise ValueError("Somente repositorios publicos.")
        lic=(meta.get("license") or {}).get("spdx_id") or "nao informada; verificar licenca no repositorio"
        out=[]
        for rel in self.fetch(base+"/releases?per_page=10"):
            if rel.get("draft"):continue
            tag=rel.get("tag_name","")
            for x in rel.get("assets",[]):
                name=x.get("name");size=x.get("size");sha=(x.get("digest") or "").removeprefix("sha256:")
                if not valid_file(name,size,sha) or not tag or len(tag)>100:continue
                url="https://github.com/"+repo+"/releases/download/"+urllib.parse.quote(tag,safe="")+"/"+urllib.parse.quote(name)
                if x.get("browser_download_url")!=url:continue
                out.append(Artifact("github",repo,tag,name,size,sha,lic,url))
        return out
class Ollama:
    """Native local runtime metadata; these models use Ollama, not GGUF download adapter."""
    def __init__(self,fetch=get_json):self.fetch=fetch
    def installed(self):
        rows=self.fetch("http://127.0.0.1:11434/api/tags").get("models",[])
        return [{"name":x["name"],"size":x.get("size"),"digest":x.get("digest"),"runtime":"ollama","provider":"ollama","details":x.get("details",{})} for x in rows if isinstance(x,dict) and isinstance(x.get("name"),str) and NAME.fullmatch(x["name"]) and not x["name"].endswith(":cloud")]
    def pull_request(self,name):
        return {"model":model_name(name),"stream":True}
PROVIDERS={"huggingface":HuggingFace(),"github":GitHub(),"ollama":Ollama()}


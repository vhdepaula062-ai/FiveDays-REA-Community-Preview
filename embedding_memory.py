"""Dedicated, optional local embedding engine. Never starts while another llama server is active."""
from __future__ import annotations
import argparse, contextlib, hashlib, json, math, os, secrets, socket, sqlite3, struct, subprocess,time,urllib.request
from pathlib import Path
import psutil,reference_library as refs
import sys
BASE=Path(sys.executable).resolve().parent if getattr(sys,"frozen",False) else Path(__file__).resolve().parent;ROOT=BASE/"local-models"; DB=BASE/"reference-library"/"semantic-v1.sqlite3"
MODEL=ROOT/"embedding"/"Qwen3-Embedding-0.6B-Q8_0.gguf";RUNTIME=ROOT/"runtime"/"llama-server.exe"
SHA="06507c7b42688469c4e7298b0a1e16deff06caf291cf0a5b278c308249c3e439"
SIZE=639150592
def read(p,default):
    try:return json.loads(p.read_text(encoding="utf-8-sig"))
    except (OSError,ValueError):return default
def model_verified():
    m=read(ROOT/"approved-models-status.json",{}).get("items",{}).get("qwen3-embedding-06b",{})
    return m.get("status")=="verified" and m.get("sha256")==SHA and MODEL.is_file() and MODEL.stat().st_size==SIZE
def busy():
    for p in psutil.process_iter(["name"]):
        try:
            if (p.info.get("name") or "").lower()=="llama-server.exe":return True
        except (psutil.NoSuchProcess,psutil.AccessDenied):continue
    return False
class Engine:
    def __init__(self):self.p=None;self.port=None;self.key=None
    def request(self,path,data=None,timeout=15):
        if path not in ("/health","/v1/embeddings"):raise ValueError("Invalid embedding route")
        req=urllib.request.Request(f"http://127.0.0.1:{self.port}{path}",data=json.dumps(data).encode() if data is not None else None,headers={"Content-Type":"application/json","Authorization":"Bearer "+self.key},method="POST" if data is not None else "GET")
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=timeout) as r:return json.loads(r.read(2*1024*1024))
    def __enter__(self):
        if busy():raise RuntimeError("Another local model is active. Wait.")
        if not model_verified() or not RUNTIME.is_file():raise RuntimeError("Embedding model not verified or runtime missing")
        with socket.socket() as s:s.bind(("127.0.0.1",0));self.port=s.getsockname()[1]
        self.key=secrets.token_urlsafe(32)
        cmd=[str(RUNTIME),"-m",str(MODEL),"--host","127.0.0.1","--port",str(self.port),"--embeddings","--pooling","last","-c","2048","-t","4","-ngl","0","-np","1","--api-key",self.key,"--cors-origins","http://127.0.0.1:1"]
        self.p=subprocess.Popen(cmd,cwd=RUNTIME.parent,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)|getattr(subprocess,"BELOW_NORMAL_PRIORITY_CLASS",0))
        try:
            deadline=time.monotonic()+90
            while time.monotonic()<deadline:
                if self.p.poll() is not None:raise RuntimeError("Embedding runtime exited")
                try:
                    if self.request("/health",timeout=2).get("status")=="ok":return self
                except Exception:pass
                time.sleep(1)
            raise TimeoutError("Embedding startup timeout")
        except Exception:self.__exit__(None,None,None);raise
    def embed(self,text):
        if not isinstance(text,str) or not text.strip() or len(text)>3000:raise ValueError("Invalid embedding input")
        data=self.request("/v1/embeddings",{"model":MODEL.name,"input":text},timeout=180)
        vector=data["data"][0]["embedding"]
        if not isinstance(vector,list) or not 16<=len(vector)<=4096 or any(not isinstance(v,(float,int)) or not math.isfinite(v) for v in vector):raise ValueError("Invalid embedding vector")
        return [float(v) for v in vector]
    def __exit__(self,*_):
        if self.p and self.p.poll() is None:
            self.p.terminate()
            try:self.p.wait(8)
            except subprocess.TimeoutExpired:self.p.kill();self.p.wait()
        self.p=None;self.key=None
def chunks():
    n=0
    for r,txt in refs.entries():
        lines=txt.splitlines()
        for i in range(0,len(lines),40):
            text="\n".join(lines[i:i+40])[:1500].strip()
            if len(text)<50:continue
            yield {"repo":r["repo"],"path":r["path"],"revision":r["revision"],"license":r["license"],"source":r["source"],"excerpt":text}
            n+=1
            if n>=160:return
def pack(v):return struct.pack("<"+"f"*len(v),*v)
def unpack(b):return struct.unpack("<"+"f"*(len(b)//4),b)
def cosine(a,b):
    if len(a)!=len(b):return -1.0
    norm=math.sqrt(sum(x*x for x in a)*sum(y*y for y in b))
    return sum(x*y for x,y in zip(a,b))/norm if norm else -1.0
def build(provider,db=DB,items=None):
    db=Path(db);db.parent.mkdir(exist_ok=True)
    if items is None:items=chunks()
    with contextlib.closing(sqlite3.connect(db)) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS docs (id TEXT PRIMARY KEY, record TEXT NOT NULL, model TEXT NOT NULL, vector BLOB NOT NULL)")
        for r in items:
            raw=json.dumps(r,ensure_ascii=False,sort_keys=True);key=hashlib.sha256(raw.encode()).hexdigest()
            if conn.execute("SELECT 1 FROM docs WHERE id=? AND model=?",(key,SHA)).fetchone():continue
            v=provider.embed(r["excerpt"])
            conn.execute("INSERT OR REPLACE INTO docs VALUES (?,?,?,?)",(key,raw,SHA,pack(v)));conn.commit()
        return conn.execute("SELECT count(*) FROM docs WHERE model=?",(SHA,)).fetchone()[0]
def query(provider,q,db=DB,limit=2):
    db=Path(db)
    if not db.is_file():return []
    v=provider.embed("Instruct: Retrieve software engineering references relevant to the query.\nQuery: "+q[:1000])
    with contextlib.closing(sqlite3.connect(f"file:{db.resolve().as_posix()}?mode=ro",uri=True)) as conn:
        rows=[(cosine(v,unpack(blob)),json.loads(record)) for record,blob in conn.execute("SELECT record,vector FROM docs WHERE model=?",(SHA,))]
    return [r|{"excerpt":r["excerpt"][:700]} for _,r in sorted(rows,key=lambda x:-x[0])[:limit]]
def status():
    count=0
    try:
        if DB.exists():
            with contextlib.closing(sqlite3.connect(f"file:{DB.resolve().as_posix()}?mode=ro",uri=True)) as conn:count=conn.execute("SELECT count(*) FROM docs WHERE model=?",(SHA,)).fetchone()[0]
    except sqlite3.Error:pass
    return {"verified":model_verified(),"indexed_chunks":count,"db_bytes":DB.stat().st_size if DB.exists() else 0,"busy":busy()}
def main():
    arg=argparse.ArgumentParser();arg.add_argument("--build",action="store_true");arg.add_argument("--query");a=arg.parse_args()
    if a.build:
        with Engine() as engine:print(json.dumps({"indexed_chunks":build(engine)}))
    elif a.query:
        with Engine() as engine:print(json.dumps(query(engine,a.query),ensure_ascii=False))
    else:print(json.dumps(status()))
if __name__=="__main__":main()




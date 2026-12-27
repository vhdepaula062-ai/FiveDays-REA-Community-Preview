"""Verify known real LoRA artifacts without loading or executing model code."""
import hashlib, io, json, math, stat, struct, zipfile
from pathlib import Path
from functools import lru_cache
BASE_MODEL="Qwen/Qwen2.5-Coder-1.5B-Instruct"
REVISION="2e1fd397ee46e1388853d2af2c993145b0f1098a"
ARTIFACTS=[('20261224-151936-FiveDays-LoRA.zip', 'ee5abaa83d9ef5bb4f4e20839d7bd4449575f059eef6025993ff050344679aaa', 'Piloto LoRA V1', 27, 'JSON 12/12; acao 1/12', 'sem promocao'), ('20261224-160810-FiveDays-Planner-V2.zip', '2375ef7777d93c19ba1a2b2ae84f02359958cdefda1fd377a57180e940f6a781', 'Planner V2', 54, '32/45 vs base 9/45', 'regressao; sem promocao'), ('20261224-162546-FiveDays-Planner-V3.zip', '37f65741b58b3ea376e7d947cf1eb49ef6afcbc68bba3e5a0bd06f0e73e8feef', 'Planner V3', 108, '37/45 vs base 8/45', 'candidato; lacunas pendentes'), ('20261224-172617-FiveDays-Code-Quality-V1.zip', '0178b98f2ac2529a919ba0a8d828396adb227328618f4799f3558a0ee65311a7', 'Code Quality V1', 18, '10/32 vs base 12/32', 'reprovado; sem promocao'), ('20261224-175859-FiveDays-Code-Quality-V2.zip', '269d33a2b1f8237aa6f2b07d45e9095cbea9ab706dc5f6e01a4324b62dbafd0b', 'Code Quality V2', 30, '11/32 vs base 18/32', 'reprovado; sem promocao')]
def regular(path):
    try:
        s=path.lstat(); return not stat.S_ISLNK(s.st_mode) and not (getattr(s,"st_file_attributes",0)&getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",0))
    except OSError: return False

def inspect_tensor(b):
    if len(b)<8:raise ValueError("short")
    n=int.from_bytes(b[:8],"little"); start=8+n
    if not 0<n<1024*1024 or start>=len(b):raise ValueError("header")
    header=json.loads(b[8:start]); nums=[]; params=0; matrices=0; nonzero=0; count=0
    for k,v in header.items():
        if k=="__metadata__":continue
        if not k.endswith((".lora_A.weight",".lora_B.weight")) or v["dtype"]!="F32":raise ValueError("unexpected tensor")
        a,e=v["data_offsets"];s=v["shape"]
        if not 0<=a<e<=len(b)-start or (e-a)%4 or math.prod(s)*4!=e-a:raise ValueError("offset")
        nums.append((a,e)); params+=(e-a)//4
        vals=struct.iter_unpack("<f",b[start+a:start+e]); is_b=".lora_B.weight" in k
        if is_b:matrices+=1
        for (v,) in vals:
            if not math.isfinite(v):raise ValueError("nonfinite")
            if is_b:count+=1;nonzero+=v!=0
    pos=0
    for a,e in sorted(nums):
        if a!=pos:raise ValueError("gap or overlap")
        pos=e
    if pos!=len(b)-start or not matrices or not nonzero:raise ValueError("no trained B tensors")
    return dict(tensors=len(nums),trainable_parameters=params,b_matrices=matrices,b_nonzero=nonzero,b_total=count,tensor_sha256=hashlib.sha256(b).hexdigest())

def inspect_archive(path,expected,expected_steps,mtime,size):
    raw=Path(path).read_bytes()
    if len(raw)>32*1024*1024 or hashlib.sha256(raw).hexdigest()!=expected:raise ValueError("hash")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None:raise ValueError("CRC")
        names=z.namelist(); weights=[n for n in names if n.endswith("/adapter_model.safetensors")]
        if len(weights)!=1:raise ValueError("weights")
        w=weights[0]; cfg=json.loads(z.read(w.rsplit("/",1)[0]+"/adapter_config.json")); meta=json.loads(z.read("manifest.json" if "manifest.json" in names else "metrics.json"))
        if cfg.get("base_model_name_or_path")!=BASE_MODEL or cfg.get("peft_type")!="LORA" or cfg.get("init_lora_weights") is not True or meta.get("revision")!=REVISION or (meta.get("model") or meta.get("base"))!=BASE_MODEL:raise ValueError("model revision")
        declared=meta.get("steps",meta.get("updates",meta.get("optimizer_step_attempts")))
        if declared!=expected_steps or not isinstance(declared,int) or declared<=0:raise ValueError("steps")
        if "steps.jsonl" in names:
            logs=[json.loads(line) for line in z.read("steps.jsonl").splitlines()];losses=[v["loss"] for v in logs];observed=sum(v.get("optimizer_step") is True for v in logs)
        elif "steps.json" in names:
            logs=json.loads(z.read("steps.json"));losses=[v["loss"] for v in logs];observed=len(logs) if all("step" in v for v in logs) else declared if len(logs)==declared*4 else 0
        else:
            losses=meta.get("losses",[]);observed=declared if len(losses)==declared*4 else 0
        if observed!=declared or not losses or not all(isinstance(x,(float,int)) and math.isfinite(x) for x in losses):raise ValueError("logs")
        if len(losses)<2:raise ValueError("missing logs")
        result=inspect_tensor(z.read(w));result.update(rank=cfg["r"],steps=declared,logged_losses=len(losses),loss_first=losses[0],loss_last=losses[-1],sha256=expected,bytes=len(raw),revision=REVISION,base_model=BASE_MODEL)
        return result

def dashboard_proof(pilot):
    root=Path(pilot)/"verified-lora-artifacts";rows=[]
    for filename,digest,label,steps,eval_result,decision in ARTIFACTS:
        p=root/filename;row=dict(name=label,artifact=filename,base_model=BASE_MODEL,verified=False,decision=decision,evaluation=eval_result,local_model_promoted=False)
        try:
            if not all(regular(x) for x in (p,root,*root.parents)) or not p.is_file():raise ValueError("missing")
            s=p.stat();
            if not 0<s.st_size<=32*1024*1024:raise ValueError("size")
            result=inspect_archive(str(p),digest,steps,s.st_mtime_ns,s.st_size);row.update(result);row["verified"]=True
        except (OSError,ValueError,KeyError,TypeError,zipfile.BadZipFile,struct.error):row["error"]="Arquivo ausente, divergente ou evidencias insuficientes."
        rows.append(row)
    return rows

# R23: validated supplemental registry. Archive data is never executed or extracted.
import re
_legacy_dashboard_proof=dashboard_proof
REGISTRY_FILE="lora-evidence-registry-v2.json"
def _extra_proof(pilot, item):
    root=Path(pilot)
    row=dict(name=item.get("label","Adaptador adicional")[:100],artifact=Path(item.get("path","")).name[:120],base_model=item.get("model","")[:150],verified=False,decision=item.get("decision","")[:180],evaluation=item.get("evaluation","")[:180],local_model_promoted=False)
    try:
        rel=item.get("path")
        if not isinstance(rel,str) or not re.fullmatch(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+){1,4}",rel) or any(s in (".","..") for s in rel.split("/")):raise ValueError("path")
        if rel.split("/")[0] not in ("verified-lora-artifacts","colab-downloads"):raise ValueError("root")
        p=root.joinpath(*rel.split("/"))
        if not p.resolve().is_relative_to(root.resolve()) or not all(regular(x) for x in (p,*p.parents)) or not p.is_file():raise ValueError("path")
        digest=item["sha256"]
        if not isinstance(digest,str) or not re.fullmatch("[0-9a-f]{64}",digest):raise ValueError("hash format")
        if not 0<p.stat().st_size<=32*1024*1024:raise ValueError("size")
        raw=p.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=digest:raise ValueError("hash")
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            infos=z.infolist()
            if len(infos)>100 or sum(x.file_size for x in infos)>128*1024*1024 or any(x.file_size>32*1024*1024 for x in infos):raise ValueError("zip bound")
            names=[x.filename for x in infos]
            if len(set(names))!=len(names) or any(n.startswith(("/","\\")) or ".." in n.replace("\\","/").split("/") for n in names):raise ValueError("unsafe archive")
            if z.testzip() is not None:raise ValueError("CRC")
            weights=[n for n in names if n.endswith("/adapter_model.safetensors")]
            if len(weights)!=1:raise ValueError("weights")
            w=weights[0];cfg=json.loads(z.read(w.rsplit("/",1)[0]+"/adapter_config.json"));meta=json.loads(z.read("manifest.json" if "manifest.json" in names else "metrics.json"))
            if cfg.get("base_model_name_or_path")!=item["model"] or cfg.get("peft_type")!="LORA" or cfg.get("init_lora_weights") is not True or meta.get("model")!=item["model"]:raise ValueError("base")
            if item["revision"]!=meta.get("revision"):raise ValueError("revision")
            if item["revision"] is not None and not re.fullmatch("[0-9a-f]{40}",item["revision"]):raise ValueError("revision format")
            steps=meta.get("steps")
            if type(steps)!=int or steps!=item["steps"] or not 0<steps<=100000:raise ValueError("steps")
            t=inspect_tensor(z.read(w))
            if t["trainable_parameters"]!=item["values"]:raise ValueError("count")
            if item["proof"]=="step-log":
                logs=json.loads(z.read("steps.json"));assert isinstance(logs,list)
                if len(logs)!=steps or [x.get("step") for x in logs]!=list(range(1,steps+1)) or not all(math.isfinite(x["loss"]) and math.isfinite(x["gradient_norm"]) and x["gradient_norm"]>0 for x in logs):raise ValueError("step proof")
                def tensor_bytes(raw):
                    n=int.from_bytes(raw[:8],"little");start=8+n
                    if not 0<n<1024*1024 or start>=len(raw):raise ValueError("header")
                    h=json.loads(raw[8:start]);out={};ranges=[]
                    for k,v in h.items():
                        if k=="__metadata__":continue
                        a,b=v["data_offsets"]
                        if not 0<=a<b<=len(raw)-start or v["dtype"]!="F32" or math.prod(v["shape"])*4!=b-a:raise ValueError("tensor")
                        ranges.append((a,b));out[k]=(tuple(v["shape"]),raw[start+a:start+b])
                    pos=0
                    for a,b in sorted(ranges):
                        if a!=pos:raise ValueError("offset")
                        pos=b
                    if pos!=len(raw)-start:raise ValueError("tail")
                    return out
                before=tensor_bytes(z.read("before.safetensors"));after=tensor_bytes(z.read("after.safetensors"));actual=tensor_bytes(z.read(w))
                if after!=actual or before.keys()!=actual.keys() or before==actual:raise ValueError("before/after")
                losses=[x["loss"] for x in logs];proof_label="Log por passo e antes/depois"
            elif item["proof"]=="cloud-aggregate":
                if meta.get("trainable_values")!=item["values"] or not isinstance(meta.get("base"),dict) or not isinstance(meta.get("candidate"),dict):raise ValueError("metrics")
                losses=[meta["loss_first"],meta["loss_last"]]
                if not all(type(x) in (int,float) and math.isfinite(x) for x in losses):raise ValueError("loss")
                proof_label="Checkpoint real e perdas agregadas (sem log local por passo)"
            else:raise ValueError("proof")
            row.update(t,verified=True,rank=cfg["r"],steps=steps,logged_losses=len(losses),loss_first=losses[0],loss_last=losses[-1],sha256=digest,bytes=len(raw),revision=item["revision"] or "não registrada",proof_level=item["proof"],proof_label=proof_label)
    except (OSError,ValueError,KeyError,TypeError,AssertionError,AttributeError,OverflowError,zipfile.BadZipFile,struct.error):
        row["error"]="Arquivo, hash ou evidência divergente; não comprovado."
    return row
def dashboard_proof(pilot):
    rows=_legacy_dashboard_proof(pilot)
    for row in rows:row["proof_level"]="step-log";row["proof_label"]="Log de treinamento por passo"
    root=Path(pilot);reg=root/REGISTRY_FILE
    if not reg.is_file() or not regular(reg) or not 0<reg.stat().st_size<=128*1024:return rows
    try:
        items=json.loads(reg.read_text(encoding="utf-8-sig"))
        if not isinstance(items,list):return rows
        existing={r.get("sha256") for r in rows}
        for item in items[:100]:
            if not isinstance(item,dict) or not isinstance(item.get("sha256"),str) or item["sha256"] in existing:continue
            if not all(isinstance(item.get(k),str) for k in ("label","path","model","evaluation","decision","proof")):continue
            row=_extra_proof(root,item);rows.append(row);existing.add(item["sha256"])
    except (OSError,ValueError,TypeError,AttributeError):pass
    return rows

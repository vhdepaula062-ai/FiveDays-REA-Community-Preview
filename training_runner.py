"""Read-only FiveDays training dashboard: selected metadata, no model calls."""
from __future__ import annotations
import asyncio, datetime, json, math, os, re, stat, sys
from pathlib import Path
from starlette.responses import JSONResponse
from starlette.routing import Route
from lora_evidence import dashboard_proof
BASE=Path(sys.executable).resolve().parent if getattr(sys,"frozen",False) else Path(__file__).resolve().parent
PILOT=BASE/"training-pilot-5days"; MODEL_ROOT=BASE/"local-models"
KNOWN_RUNS={
 "creation-calculators-v1":"Calculadora: funções individuais (V1)",
 "creation-executables-v2":"Calculadora: executáveis e equipe (V2)",
 "rust-tauri-calculator-team-v1":"Rust/Tauri: primeira rodada",
 "rust-tauri-calculator-team-v2-feedback":"Rust/Tauri: revisão com feedback (V2)",
 "rust-tauri-calculator-team-v3-guided":"Rust/Tauri: orientação por etapa (V3)"}
KNOWN_LESSONS={"lesson-creation-format-v1.json","lesson-rust-tauri-v1-preliminary.json"}
SAFE_NAME=re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,110}$")
SHA=re.compile(r"^[0-9a-fA-F]{64}$")
PRIVATE_PATTERNS=(
 (re.compile(r"(?i)\b(?:https?://|file://|plugin://|sandbox:)[^\s\"'<>]+"),"[link omitido]"),
 (re.compile(r"(?i)\b[A-Z]:[\\/][^\r\n\"'<>]+"),"[caminho local omitido]"),
 (re.compile(r"\\\\[^\\\s]+\\[^\r\n\"'<>]+"),"[caminho de rede omitido]"),
 (re.compile(r"(?i)(?:/home/|/Users/|/mnt/|/tmp/|/var/)[^\s\"'<>]+"),"[caminho local omitido]"),
 (re.compile(r"(?i)\b(?:sk-[A-Za-z0-9_-]{8,}|gh[pousr]_[A-Za-z0-9_-]{8,}|github_pat_[A-Za-z0-9_-]{8,}|hf_[A-Za-z0-9_-]{10,}|AIza[A-Za-z0-9_-]{15,}|xox[baprs]-[A-Za-z0-9-]{8,}|Bearer\s+[A-Za-z0-9._~-]{8,})"),"[credencial omitida]"),
 (re.compile(r"(?i)\b(?:api[_ -]?key|token|password|senha|secret|authorization)\s*[:=]\s*[\"']?[^ \r\n\"'<>;,]{4,}"),"[credencial omitida]"),
 (re.compile(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b"),"[e-mail omitido]"),
 (re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]"),""))
def cleaned(v,limit=500):
 if not isinstance(v,str):return None
 s=v[:2000].replace("\r"," ").replace("\n"," ")
 for rx,repl in PRIVATE_PATTERNS:s=rx.sub(repl,s)
 return s.strip()[:limit] or None
def artifact(v):
 if not isinstance(v,str) or re.search(r"[:\\]|^/|\.\./|[\x00-\x1f]",v):return None
 n=v.rsplit("/",1)[-1];return n if SAFE_NAME.fullmatch(n) else None
def number(v):return v if isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) else None
def regular(p):
 try:
  s=Path(p).lstat();return not stat.S_ISLNK(s.st_mode) and not(getattr(s,"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT)
 except OSError:return False
def valid_root(r):
 r=Path(r);return r.is_absolute() and r.is_dir() and all(regular(p) for p in (r,*r.parents))
def safe_json(root,p,issues):
 root=Path(root);p=Path(p)
 try:
  if not valid_root(root) or not p.exists():return None
  if not p.is_relative_to(root) or not p.is_file():return None
  if not all(regular(x) for x in (p,*[q for q in p.parents if q.is_relative_to(root)])) or p.stat().st_size>2*1024*1024:raise ValueError()
  return json.loads(p.read_text(encoding="utf-8-sig"))
 except (OSError,ValueError,TypeError):
  issues.append({"source":artifact(p.name) or "metadado","message":"Registro temporariamente inacessível ou inválido; sem conclusão presumida."});return None
def updated(p):
 try:return datetime.datetime.fromtimestamp(Path(p).stat().st_mtime).astimezone().isoformat(timespec="seconds")
 except OSError:return None
def evidence(root,folder,issues):
 j=safe_json(root,folder/"validation-results.json",issues)
 if not isinstance(j,list):return []
 out=[]
 for r in j[:200]:
  if not isinstance(r,dict):continue
  row={k:cleaned(r.get(k),160) for k in ("model","build","tests","gui")}
  row["source_modified"]=r.get("source_modified") if isinstance(r.get("source_modified"),bool) else None
  row["bytes"]=number(r.get("bytes"))
  for k in ("source","exe"):row[k]=artifact(r.get(k))
  for k in ("source_sha256","exe_sha256"):
   v=r.get(k);row[k]=v.casefold() if isinstance(v,str) and SHA.fullmatch(v) else None
  exe=folder/(row["exe"] or "__missing__")
  try:
   row["exe_present"]=bool(row["exe"] and exe.is_file() and regular(exe))
   row["exe_size_matches"]=bool(row["exe_present"] and row["bytes"] is not None and exe.stat().st_size==row["bytes"])
  except OSError:row["exe_present"]=row["exe_size_matches"]=False
  row["hash_reverified"]=False;out.append(row)
 return out
def stage(r,detailed):
 row={k:cleaned(r.get(k),100) for k in ("model","role","stage","name","status","finish_reason","format")}
 row["file"]=artifact(r.get("file"))
 for k in ("generation_seconds","load_seconds","passed","total"):row[k]=number(r.get(k))
 usage=r.get("usage");usage=usage if isinstance(usage,dict) else {}
 row["tokens"]={k:number(usage.get(k)) for k in ("prompt_tokens","completion_tokens","total_tokens")}
 row["error"]=cleaned(r.get("error"),400) if detailed else ("Falha registrada; detalhe não publicado neste metadado." if r.get("error") else None)
 row["tip"]=cleaned(r.get("tip"),400) if detailed else None
 return row
def runs(root,issues):
 if not valid_root(root):return []
 out=[]
 for folder in sorted(root.iterdir(),key=lambda p:p.name):
  if not folder.is_dir() or not regular(folder) or not SAFE_NAME.fullmatch(folder.name):continue
  p=folder/"status.json";j=safe_json(root,p,issues)
  if not isinstance(j,dict):continue
  known=folder.name in KNOWN_RUNS;detailed=known or j.get("dashboard_safe") is True
  raw=j.get("results");rows=[stage(r,detailed) for r in raw[:250] if isinstance(r,dict)] if isinstance(raw,list) else []
  counts={}
  for r in rows:
   k=r["status"] or "não informado";counts[k]=counts.get(k,0)+1
  day=re.fullmatch(r"daily-(\d{4}-\d{2}-\d{2})",folder.name)
  title=KNOWN_RUNS.get(folder.name,"Checkpoint diário "+day.group(1) if day else folder.name.replace("-"," "))
  out.append({"id":folder.name,"title":title,
   "status":cleaned(j.get("status"),80),"current":cleaned(j.get("current"),100),"updated":updated(p),"stage_count":len(rows),"counts":counts,
   "stages":rows,"truncated_records":bool(isinstance(raw,list) and len(raw)>250),"validation":evidence(root,folder,issues) if detailed else [],
   "scope":"desafio sintético conhecido" if known else "metadados locais","functional_verified":False})
 return out
def lessons(root,issues):
 if not valid_root(root):return []
 out=[]
 for p in sorted(root.glob("lesson-*.json")):
  if not SAFE_NAME.fullmatch(p.name):continue
  j=safe_json(root,p,issues)
  if not isinstance(j,dict):continue
  approved=p.name in KNOWN_LESSONS or j.get("dashboard_safe") is True
  l={"id":p.name,"updated":updated(p),"status":cleaned(j.get("status") or j.get("state"),100),"kind":cleaned(j.get("kind"),100),"detail_available":approved}
  if approved:
   for k in ("case","challenge","model","task","observed","expected","feedback","resolution","rule"):l[k]=cleaned(j.get(k),700)
   l["evidence"]="Arquivo de lição e status do desafio no histórico local." if j.get("evidence") else None
   hold=j.get("holdout");l["holdout"]=[cleaned(x,350) for x in hold[:30] if isinstance(x,str)] if isinstance(hold,list) else []
   f=j.get("findings");l["findings"]=[{**{k:cleaned(r.get(k),500) for k in ("model","observed","expected","test")},"file":artifact(r.get("file"))} for r in f[:50] if isinstance(r,dict)] if isinstance(f,list) else []
  else:l["note"]="Lição registrada; detalhe textual requer revisão e marcação dashboard_safe no metadado."
  out.append(l)
 # The guided synthetic V3 benchmark persists one lesson row per completed step.
 folder=root/"rust-tauri-calculator-team-v3-guided"
 if folder.is_dir() and regular(folder):
  path=folder/"lessons.json";j=safe_json(root,path,issues)
  if isinstance(j,dict) and isinstance(j.get("rows"),list):
   f=[]
   for r in j["rows"][:100]:
    if not isinstance(r,dict):continue
    f.append({k:cleaned(r.get(k),500) for k in ("stage","model","status","error","tip")}|{"generation_seconds":number(r.get("generation_seconds"))})
   out.append({"id":"rust-tauri-calculator-team-v3-guided/lessons","updated":updated(path),"status":"feedback por etapa registrado",
    "kind":cleaned(j.get("kind"),100),"detail_available":True,"challenge":"Rust/Tauri V3 — orientação e lições por etapa","guided_rows":f})
 return out
def baseline(root,issues):
 j=safe_json(root,root/"baseline-evaluation.json",issues)
 if not isinstance(j,dict):return None
 result={k:number(j.get(k)) for k in ("dataset_rows","train","test")}
 for name in ("baseline","incremental_nb"):
  m=j.get(name);result[name]={k:number(m.get(k)) for k in ("cases","correct","abstained","accuracy")} if isinstance(m,dict) else None
 limits=j.get("limits");result["limits"]=[cleaned(x,350) for x in limits[:20] if isinstance(x,str)] if isinstance(limits,list) else []
 result["classifier_saved"]=bool((root/"classifier-v0.json").is_file() and regular(root/"classifier-v0.json"))
 result["scope"]="Classificador de metadados em fixtures sintéticas; não é fine-tuning dos modelos de linguagem."
 return result
def model_status(root,issues):
 if not valid_root(root):return []
 merged={}
 for fn in ("status.json","catalog-status.json"):
  j=safe_json(root,root/fn,issues)
  if isinstance(j,dict) and isinstance(j.get("items"),dict):merged.update(j["items"])
 out=[]
 for k,m in merged.items():
  if not isinstance(k,str) or not SAFE_NAME.fullmatch(k) or not isinstance(m,dict) or k=="llama.cpp-cpu":continue
  h=m.get("sha256");out.append({"id":k,"state":cleaned(m.get("status"),60),"bytes":number(m.get("bytes")),"total":number(m.get("total")),
   "sha_recorded":isinstance(h,str) and bool(SHA.fullmatch(h)),"weight_fine_tuning_verified":False})
 return out
def evolution(history):
 ids={r["id"]:r for r in history};out=[]
 a,b=ids.get("rust-tauri-calculator-team-v1"),ids.get("rust-tauri-calculator-team-v2-feedback")
 if a and b:
  pairs=[]
  for label,prev,nxt in (("Configuração Tauri","tauri-config","config"),("HTML","frontend-html","html"),("Rust principal","rust-main","rust"),("Cargo","cargo-toml","cargo"),("CSS","frontend-css","css")):
   old=next((x for x in a["stages"] if x["stage"]==prev),None);new=next((x for x in b["stages"] if x["stage"]==nxt),None)
   if old and new:pairs.append({"label":label,"before":old["status"],"after":new["status"],"before_error":old["error"],"after_error":new["error"]})
  out.append({"title":"Rust/Tauri — comparação descritiva V1 → feedback V2","before":a["counts"],"after":b["counts"],"pairs":pairs,
   "limitation":"As listas de etapas mudaram e os contratos não são idênticos. Contagens de fontes/pareceres não medem qualidade funcional; compilação e testes independentes ainda são necessários."})
 a,b=ids.get("rust-tauri-calculator-team-v2-feedback"),ids.get("rust-tauri-calculator-team-v3-guided")
 if a and b:
  pairs=[]
  # Match identical stage IDs only; partial V3 results remain clearly labelled.
  for old in a["stages"]:
   nxt=next((x for x in b["stages"] if x["stage"] and x["stage"]==old["stage"]),None)
   if nxt:pairs.append({"label":old["stage"],"before":old["status"],"after":nxt["status"],"before_error":old["error"],"after_error":nxt["error"]})
  out.append({"title":"Rust/Tauri — V2 → V3 guiada ("+str(b["status"])+")","before":a["counts"],"after":b["counts"],"pairs":pairs,
   "limitation":"V3 pode estar em andamento; compare somente etapas já registradas e não trate a contagem como resultado final, compilação ou prova de pesos treinados."})
 a,b=ids.get("creation-calculators-v1"),ids.get("creation-executables-v2")
 if a and b:out.append({"title":"Calculadora — função V1 e executáveis V2","before":a["counts"],"after":b["counts"],"pairs":[],
   "limitation":"Os desafios são diferentes. Compare testes efetivamente registrados por versão; não conclua que um peso foi atualizado a partir da mudança de formato ou resultado."})
 return out
def dashboard(pilot=PILOT,models_root=MODEL_ROOT):
 issues=[];history=runs(Path(pilot),issues);memory=lessons(Path(pilot),issues);weights=model_status(Path(models_root),issues);base=baseline(Path(pilot),issues);proof=dashboard_proof(Path(pilot));valid_proof=sum(x["verified"] for x in proof)
 return {"schema":1,"checked_at":datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
  "summary":{"runs":len(history),"lessons":len(memory),"models_verified":sum(x["state"]=="verified" for x in weights),"stage_records":sum(x["stage_count"] for x in history),"failed_stages":sum(x["counts"].get("failed",0) for x in history)},
  "fine_tuning":proof,"scope":{"llm_fine_tuning_verified":valid_proof>0,"llm_note":("Fine-tuning LoRA real: "+str(valid_proof)+" adaptador(es) com hash e matrizes treinadas validados; evidências por passo ou agregadas, conforme indicado. Treino de adaptador e qualidade funcional sao evidencias separadas; nenhum modelo local foi substituido. Mostramos candidatos, nao uma garantia de desempenho." if valid_proof else "Nenhum artefato LoRA com evidencias verificaveis encontrado. Inferencia e memoria nao equivalem a treinamento de pesos."),
  "classifier_note":"O classificador incremental de metadados tem avaliação própria; não equivale a treinamento dos pesos das LLMs.",
  "evidence_note":"Resultados são registros locais. Hashes anotados não foram recalculados nesta tela; build, testes numéricos, revisão e GUI são indicadores separados."},
  "models":weights,"history":history,"lessons":memory,"baseline":base,"evolution":evolution(history),"read_issues":issues}
def install(app):
 async def read_training(request):
  try:return JSONResponse(await asyncio.to_thread(dashboard))
  except (OSError,ValueError,TypeError):return JSONResponse({"error":"Histórico temporariamente indisponível."},status_code=503)
 app.router.routes.append(Route("/api/training/dashboard",read_training,methods=["GET"]))
 return app


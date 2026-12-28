"""Bounded read-only knowledge retrieval for FiveDays chat.
No execution, new analysis, external providers, raw projects, test rubrics, secrets or model switching."""
from __future__ import annotations
import re, unicodedata, json
from typing import Callable
STOP=set("a o os as de da do das dos e em um uma para por com no na nos nas que se eu meu minha voce como qual quais esse essa este esta isto isso ser tem ter vai sao foi mais muito me sobre me diga agora hoje ele ela".split())
SECRET=re.compile(r"(?:sk-(?:proj-)?[A-Za-z0-9_-]{25,}|gh[pousr]_[A-Za-z0-9]{25,}|github_pat_[A-Za-z0-9_]{30,}|AIza[A-Za-z0-9_-]{30,}|hf_[A-Za-z0-9]{25,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)",re.I)
def norm(s):
    return "".join(c for c in unicodedata.normalize("NFKD",str(s).casefold()) if not unicodedata.combining(c))
def words(s):return {x for x in re.findall(r"[a-z0-9]{2,}",norm(s)) if x not in STOP}
def text(s,n=240):
    if not isinstance(s,str):return ""
    s=SECRET.sub("[redigido]",s)
    s=re.sub(r"[\x00-\x1f\x7f]+"," ",s).strip()
    return s[:n]
def simple_greeting(s):
    return norm(s).strip(" !?.,;:") in {"oi","ola","opa","bom dia","boa tarde","boa noite","e ai","salve","hello","hi","obrigado","valeu"}
def select(rows,q,keys,recent=False,limit=2):
    hits=[]
    for row in rows:
        if not isinstance(row,dict):continue
        content=" ".join(str(row.get(k,"")) for k in keys)
        common=len(q & words(content))
        if common or recent:hits.append((common,str(row.get("updated") or ""),row))
    return [v for _,_,v in sorted(hits,key=lambda z:(z[0],z[1]),reverse=True)[:limit]]
def collect(question,history_chars=0,active_model=None,target_summary=None,snapshot_fn=None,reference_fn=None):
    if simple_greeting(question) and not target_summary:return {"context":"","sources":[],"scope":"greeting"}
    q=words(question);training=bool(q&{"treino","treinamento","aprendizado","aprender","lora","modelo","modelos","fivedays","motor","progresso","resultado","evolucao","prova","teste","testes","memoria","github","ghidra","calculadora"})
    # Keep total context small on CPU, and retain room for the existing 4096-token model context.
    budget=min(2400,max(700,9000-history_chars))
    entries=[];sources=[]
    def add(source,body):
        body=text(body,850)
        if not body:return
        entries.append((source,body))
    try:
        if snapshot_fn is None:
            import training_runner
            snapshot_fn=training_runner.dashboard
        # Never mix unrelated training projects into an authorized target analysis.
        d=snapshot_fn() if not target_summary else {}
        lessons=[x for x in d.get("lessons",[]) if x.get("detail_available") is True]
        runs=d.get("history",[])
        if training and not target_summary:
            models=[text(x.get("id"),60)+": "+text(x.get("state"),30) for x in d.get("models",[]) if isinstance(x,dict)]
            add("Painel FiveDays / inventário","Modelo em chat: "+str(active_model or "não informado")+". Rodadas registradas: "+str(len(runs))+". Lições registradas: "+str(len(lessons))+". Modelos: "+", ".join(models[:12])+". Estados de pesos e resultados são somente os registros verificados/metadados; LoRA candidato não é modelo ativo.")
        for m in select(runs,q,("title","current","id"),recent=training,limit=2):
            results=[]
            for stage in m.get("stages",[]):
                if not isinstance(stage,dict):continue
                a,b=stage.get("passed"),stage.get("total")
                if isinstance(a,(int,float)) and isinstance(b,(int,float)) and 0<=a<=b and b>0:
                    results.append(f"{text(stage.get('stage'),70)}: {a}/{b}")
            add("Treino / "+text(m.get("id"),90),text(m.get("status"),70)+" | "+text(m.get("current"),240)+" | "+", ".join(results[:5])+". Registro de teste, não prova de autonomia.")
        # No findings, raw content, holdouts, guided_rows, or private frozen evaluation.
        for l in select(lessons,q,("case","challenge","task","observed","feedback","resolution","id"),recent=training,limit=2):
            add("Lição / "+text(l.get("id"),95), " | ".join(text(l.get(k),170) for k in ("case","status","observed","feedback","resolution") if l.get(k)))
    except (OSError,ValueError,TypeError,ImportError,AttributeError):pass
    if target_summary and isinstance(target_summary,dict):
        # Explicit authorized static diagnosis, never raw project source.
        mods=[{"arquivo":text(m.get("arquivo"),65),"extensao":text(m.get("extensao"),25),"simbolos":[text(x,45) for x in m.get("simbolos",[])[:3]]} for m in target_summary.get("modulos",[])[:4] if isinstance(m,dict)]
        name=text(target_summary.get("target_name"),90)
        langs=target_summary.get("linguagens_por_extensao",{})
        if not isinstance(langs,dict):langs={}
        safe_langs={text(k,35):v for k,v in list(langs.items())[:12] if isinstance(k,str) and isinstance(v,int) and 0<=v<=350}
        add("Diagnóstico do alvo autorizado"+(" / "+name if name else ""),json.dumps({"linguagens_observadas_por_extensao":safe_langs,"modulos_catalogados":target_summary.get("modulos_catalogados"),"limite":"Inventário estático de extensões, não execução.","inventario":text(target_summary.get("inventario"),180),"modulos":mods,"erros_estaticos":target_summary.get("erros_estaticos"),"limitado":target_summary.get("limitado")},ensure_ascii=False))
    if len(q)>=1:
        try:
            if reference_fn is None:
                import reference_library
                reference_fn=reference_library.search
            refs=reference_fn(question[:1000],limit=2,max_chars=700)
            for r in refs[:2]:
                if isinstance(r,dict):add("Referência / "+text(r.get("repo"),70)+" "+text(r.get("path"),80),text(r.get("excerpt"),300)+" | licença: "+text(r.get("license"),30))
        except (OSError,ValueError,TypeError,ImportError,AttributeError):pass
    # Prioritize explicitly opted-in target, then training/ref as ranked, preserve complete entries.
    entries.sort(key=lambda x:0 if x[0].startswith("Diagnóstico") else 1)
    parts=[];remaining=budget
    for source,body in entries:
        prefix="["+text(source,160)+"] "
        allowed=remaining-len(prefix)-1
        if allowed<80:break
        chunk=prefix+body[:allowed]
        parts.append(chunk);sources.append(source);remaining-=len(chunk)+1
    return {"context":"\n".join(parts),"sources":sources,"scope":"read-only-local"}


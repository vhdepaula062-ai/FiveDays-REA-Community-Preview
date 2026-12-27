"""Authorized static target context for local chat only. Never executes project code."""
from collections import Counter
from pathlib import Path
import re, time
from chat_context import text, words, norm
SESSION_CACHE={}
LANG={'.py':'Python','.js':'JavaScript','.ts':'TypeScript','.jsx':'JavaScript JSX','.tsx':'TypeScript TSX','.html':'HTML','.css':'CSS','.c':'C','.cpp':'C++','.h':'C/C++ headers','.hpp':'C++ headers','.cs':'C#','.rs':'Rust','.go':'Go','.java':'Java','.kt':'Kotlin','.swift':'Swift'}
def gather(desktop,advisor,target_id,confirmed,question,cache=None):
    if confirmed is not True or not isinstance(target_id,str) or not target_id.strip():
        raise ValueError("Selecione o alvo e confirme autoria/autorização no próprio chat.")
    target=desktop.core.find_target(target_id)
    if not target or target.get("id")!=target_id:raise ValueError("Alvo não encontrado; selecione novamente.")
    source=desktop.core.target_source(target)
    if not isinstance(source,(str,Path)):raise ValueError("Origem do alvo inválida.")
    local=Path(source)
    if local.is_absolute() and not local.exists():raise ValueError("O alvo selecionado "+str(target.get("name") or target_id)+" esta indisponivel no caminho cadastrado. Selecione o caminho correto; nenhum outro alvo sera analisado.")
    key=(target_id,str(source))
    cache=SESSION_CACHE if cache is None else cache
    record=desktop.read_plan(target)
    if not isinstance(record,dict):raise ValueError("Registro do alvo inválido.")
    force=norm(question).strip().startswith(("reanalisar alvo","atualizar diagnostico do alvo"))
    cached=(key in cache or target_id in desktop.OWNED) and record.get("chat_source_identity")==str(source)
    diag=record.get("diagnostic")
    generated=False
    start=time.monotonic()
    if force or not cached or not isinstance(diag,dict) or not diag.get("summary"):
        # Existing static path only: no external download, executable launch, license bypass or original-file write.
        diag=desktop.diagnose(source)
        if not isinstance(diag,dict) or not isinstance(diag.get("summary"),str) or not diag["summary"].strip():raise ValueError("Não foi possível obter evidência estática do alvo.")
        new=dict(record);new["diagnostic"]=diag;new["chat_source_identity"]=str(source)
        requested=new.get("mode")
        if requested not in desktop.MODES:
            recommended=diag.get("recommended")
            new["mode"]=recommended if recommended in desktop.MODES else "parcial"
        if not isinstance(new.get("matrix",[]),list):raise ValueError("Matriz do alvo inválida.")
        desktop.write_plan(target,new);record=new;cache[key]=True;generated=True
    arch=diag.get("architecture") or {}
    rows=arch.get("files",[]) if isinstance(arch,dict) else []
    rows=[r for r in rows if isinstance(r,dict) and isinstance(r.get("path"),str)]
    langs=Counter(LANG.get(r.get("language"),"Outra extensão") for r in rows if r.get("language") in LANG)
    base=advisor.build_summary(record)
    query=words(question)
    def build_row(r):
        name=Path(r["path"]).name
        # Reuse preexisting redaction and safe identifiers, do not emit raw file contents.
        if not advisor.spec.label_ok(name):return None
        names=[v.get("name","") for v in r.get("symbols",[])[:30] if isinstance(v,dict)]
        imports=advisor.labels(r.get("imports",[]),8);labels=advisor.labels(r.get("ui_labels",[]),6)
        symbols=advisor.labels(names,12);ext=r.get("language")
        score=len(query & words(" ".join([name]+symbols+imports+labels)))
        return score,{"arquivo":name,"extensao":ext,"simbolos":symbols,"imports":imports,"rotulos":labels}
    relevant=[v for v in (build_row(r) for r in rows) if v]
    relevant.sort(key=lambda x:(-x[0],x[1]["arquivo"].casefold()))
    summary=dict(base);summary["modulos"]=[x[1] for x in relevant[:5]] if relevant else base.get("modulos",[])[:5]
    summary["linguagens_por_extensao"]=dict(langs.most_common(12))
    summary["modulos_catalogados"]=len(rows)
    summary["target_name"]=text(target.get("name") or "Alvo selecionado",90)
    summary["limite_evidencia"]="Contagem de extensões dos módulos catalogados, não prova de tecnologia exclusiva ou execução. Sem acesso remoto automático."
    meta={"target_id":target_id,"target":summary["target_name"],"auto_generated":generated,"module_count":len(rows),"languages":summary["linguagens_por_extensao"],"limited":bool(arch.get("truncated",False) if isinstance(arch,dict) else False),"diagnostic_seconds":round(time.monotonic()-start,2),"scope":"static-only"}
    return summary,meta

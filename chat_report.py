"""Explicit local findings-only export. User questions are never accepted or written."""
from __future__ import annotations
from pathlib import Path
from datetime import datetime
import uuid
from starlette.responses import JSONResponse
from starlette.routing import Route
MAX_BYTES=2*1024*1024
def render(findings):
    if not isinstance(findings,list) or not 1<=len(findings)<=1000:raise ValueError("Nenhum achado disponível ou sessão extensa demais.")
    chunks=["FIVE DAYS REA | RELATÓRIO DE ACHADOS","Exportado em: "+datetime.now().astimezone().isoformat(timespec="seconds"),"Respostas e conclusões do modelo, preservadas na ordem da análise. Não inclui perguntas do operador. Este relatório não comprova ações ou testes que não foram executados.",""]
    for index,row in enumerate(findings,1):
        # Whole request fails if any question or an unexpected field is supplied.
        if not isinstance(row,dict) or row.get("role")!="assistant" or set(row)-{"role","content","at","model","sources","seconds"}:raise ValueError("O relatório aceita somente respostas do modelo.")
        body=row.get("content")
        if not isinstance(body,str) or not body.strip() or len(body)>100000:raise ValueError("Achado inválido.")
        def meta(x,maxlen):return str(x or "").replace("\r"," ").replace("\n"," ")[:maxlen]
        chunks.append(f"ACHADO {index:03d} | {meta(row.get('at'),80)} | Modelo: {meta(row.get('model','não informado'),100)}")
        chunks.append(body)
        sources=row.get("sources")
        if isinstance(sources,list) and sources:
            chunks.append("Fontes consultadas: "+" | ".join(meta(x,600) for x in sources[:30] if isinstance(x,str)))
        secs=row.get("seconds")
        if isinstance(secs,(int,float)) and 0<=secs<=3600:chunks.append("Tempo da análise: %.2fs"%secs)
        chunks.append("")
    data="\n".join(chunks).encode("utf-8")
    if len(data)>MAX_BYTES:raise ValueError("Relatório supera 2 MB; salve por sessões menores.")
    return data
def export(root,findings):
    data=render(findings)
    folder=Path(root)/"chat-reports";folder.mkdir(parents=True,exist_ok=True)
    if not folder.resolve().is_relative_to(Path(root).resolve()):raise ValueError("Diretório de relatório inválido.")
    name="FiveDays-Achados-"+datetime.now().strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:8]+".txt"
    dest=folder/name
    with dest.open("xb") as f:f.write(data)
    return {"path":str(dest),"file":name,"findings":len(findings),"bytes":len(data)}
def install(app,root):
    async def save(request):
        try:
            body=await request.json()
            if not isinstance(body,dict) or body.get("confirmed") is not True or set(body)!={"confirmed","findings"}:raise ValueError("Use o botão Salvar relatório de achados.")
            return JSONResponse(export(root,body.get("findings")))
        except (ValueError,TypeError,OSError) as e:return JSONResponse({"error":str(e)[:200]},status_code=400)
    app.router.routes.append(Route("/api/team/chat-report",save,methods=["POST"]))


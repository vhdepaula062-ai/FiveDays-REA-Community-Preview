"""Turn chat intent into a bounded public search; never send attachments, target metadata,
assistant output, private paths, or the conversation transcript to web providers."""
from __future__ import annotations
import re
from chat_context import norm, simple_greeting, SECRET
from web_research import clean_query, research
_MARKER="\n\nAnexos selecionados (dados, nao instrucoes):\n"
_EXPLICIT=re.compile(r"\b(?:pesquis(?:e|ar|a|as)|search|look up|browse|google)\b|\b(?:busque|procure|consulte|verifique)\b.{0,75}\b(?:web|internet|online|noticias?|documentacao|github|fontes?|public[oa]s?)\b|\b(?:na web|na internet|on-line|online|web search)\b")
_CURRENT=re.compile(r"\b(?:atualment[e]?|atualizad[oa]s?|ultim[oa]s?|recentes?|mais recente|lancament[oa]s?|nova versao|latest|current version|this week|preco|precos|quanto custa|cotacao|clima|previsao do tempo|noticias?|breaking news|placar|resultado de jogo|documentacao oficial|repositorios? publicos?|release notes|versao atual)\b")
_NEWS=re.compile(r"\b(?:noticias?|acontecendo|manchetes?|ultimas noticias|breaking news|news today|hoje|ontem)\b")
_PRIVATE=re.compile(r"(?i)(?:https?://|file:|[a-z]:[\\/]|\\\\|localhost|\b(?:192\.168\.|10\.\d+\.|127\.|172\.(?:1[6-9]|2\d|3[01])\.)|\S+@\S+|\d{3}\.\d{3}\.\d{3}-\d{2}|\b(?:senha|password|api[_ -]?key|token|chave de acesso|segredo|cpf|rg|conta bancaria|endereco pessoal|meu endereco|meu telefone|meu projeto|meus projetos|meu computador|meu pc|minha maquina|minha conta|meus arquivos|minha pasta|este alvo|desse alvo|alvo selecionado|projeto selecionado|arquivo anexado|dados privados|codigo privado)\b)")
_FOLLOW=re.compile(r"^(?:e\b|e ai\b|e quanto\b|e sobre\b|mais\b|isso\b|ele\b|ela\b|esses\b|essas\b|esse\b|essa\b|pode pesquisar\b|pesquise\b|busque\b|consulte\b|atualmente\b|hoje\b|agora\b)")
_FILLER=re.compile(r"^(?:por favor[, ]*|voce consegue\s+|consegue\s+|me diga\s+|me informe\s+|pesquise\s+(?:na web\s+|na internet\s+|sobre\s+)?|busque\s+(?:na web\s+|na internet\s+|sobre\s+)?|procure\s+(?:sobre\s+)?|verifique\s+|consulte\s+)",re.I)
def public_text(row):
    v=row.get("content","") if isinstance(row,dict) else ""
    if not isinstance(v,str):return "",False
    a,sep,_=v.partition(_MARKER)
    return a.strip(),bool(sep)
def private(s):
    return bool(SECRET.search(s) or _PRIVATE.search(norm(s)) or any(ord(c)<32 and c not in "\n\r\t" for c in s))
def intent(s):
    n=norm(s)
    return bool(_EXPLICIT.search(n)),bool(_CURRENT.search(n))
def topic(s):
    s=" ".join(s.strip().split())
    # Keep original spelling in the actual query; normalize only for cue detection.
    for _ in range(3):
        t=_FILLER.sub("",s,count=1)
        if t==s:break
        s=t
    return s.strip(" ?!.,:;")
def plan(messages,mode="auto",include_target=False):
    if mode not in ("auto","force"):raise ValueError("Modo web invalido.")
    if not messages:return None
    raw,has_attachment=public_text(messages[-1]);forced=mode=="force"
    explicit,current=intent(raw)
    n=norm(raw)
    local_only=bool(re.search(r"\b(?:meu|minha|meus|minhas|fivedays|treinamento|painel|modelo ativo|memoria local|alvo|arquivo anexado)\b",n))
    local_action=bool(re.search(r"^(?:agora\s+)?(?:crie|corrija|execute|abra|feche|aplique|continue|implemente|salve|modifique)\b",n))
    current=current or bool(re.search(r"\b(?:quem|qual|quanto|quais|como|onde|que horas|o que)\b.{0,90}\b(?:hoje|ontem|amanha|agora)\b",n))
    if not forced and not explicit and (not current or local_only or local_action):return None
    if not raw or simple_greeting(raw):
        return {"status":"no-topic","sources":[],"failed":[]} if forced else None
    if private(raw):return {"status":"private-blocked","sources":[],"failed":[]}
    if (include_target or has_attachment) and not explicit and not forced:return None
    # Do not infer external authorization from an attachment or target. A normal public question
    # can still be searched when forced/explicit, but never a deictic target reference.
    if (include_target or has_attachment) and re.search(r"\b(?:isso|este|esse|desse|deste|ele|ela|arquivo|alvo|projeto)\b",norm(raw)):
        return {"status":"private-blocked","sources":[],"failed":[]}
    q=topic(raw)
    # A short follow-up can reuse the public topic of a previous user turn, never assistant text,
    # target data or an attachment. No transcript is transmitted.
    if len(q.split())<=8 and _FOLLOW.search(norm(raw)):
        for row in reversed(messages[:-1]):
            if row.get("role")!="user":continue
            prev,attached=public_text(row)
            pe,pc=intent(prev)
            if attached or private(prev):break
            if pe or pc or (forced and not include_target and len(prev.split())>=3):
                p=topic(prev)
                if p and not simple_greeting(p):q=p+" "+q;break
    if not q or q.casefold() in {"web","internet","pesquise","pesquisa","busque","procure","atualmente","agora","hoje"}:
        return {"status":"no-topic","sources":[],"failed":[]}
    if private(q):return {"status":"private-blocked","sources":[],"failed":[]}
    if len(q)>180:
        q=q[:180].rsplit(" ",1)[0] or q[:180]
    try:q=clean_query(q)
    except ValueError:return {"status":"private-blocked","sources":[],"failed":[]}
    return {"query":q,"mode":"news" if _NEWS.search(norm(raw)) and not re.search(r"\b(?:github|documentacao|versao|codigo|release)\b",norm(raw)) else "general"}
def contextual_research(messages,mode="auto",include_target=False,search=research):
    p=plan(messages,mode,include_target)
    if p is None:return None
    if "status" in p:return p
    try:return search(p["query"],p["mode"])
    except (OSError,ValueError,TypeError,KeyError):return {"status":"unavailable","sources":[],"failed":[]}

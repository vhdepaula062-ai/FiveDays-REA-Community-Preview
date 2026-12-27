"""Chat capabilities are opt-in; progress comes from the authenticated llama.cpp SSE stream."""
import json, math, time, urllib.request

THINKING = {"direct":0,"low":128,"medium":384,"high":768,"max":1536}
def capabilities(model):
    # This installed Qwen3.5 text checkpoint supports enable_thinking.
    # No installed verified multimodal projector is configured for the runtime.
    return {"text_attachments":bool(model),"images":False,"thinking":list(THINKING) if model=="qwen35-4b-text" else []}

def thinking_options(model, level):
    if level is None or level=="default":
        return {}
    caps = capabilities(model).get("thinking") or []
    if level not in caps:
        # R39: do not block chat for models without declared thinking levels.
        return {}
    n=THINKING[level]
    return {"chat_template_kwargs":{"enable_thinking":n>0},"reasoning_budget_tokens":n}

def apply_event(state, packet):
    d=packet.get("data",{})
    if not isinstance(d,dict) or packet.get("event") not in ("status_change","model_status"):
        return state
    if d.get("status")=="unloaded":
        return {"percent":None,"phase":"error","source":"runtime"}
    p=d.get("progress")
    if d.get("status")!="loading" or not isinstance(p,dict):return state
    stages=p.get("stages"); current=p.get("current"); value=p.get("value")
    if not isinstance(stages,list) or not stages or current not in stages or type(value) not in (int,float) or not math.isfinite(value) or not 0<=value<=1:
        return state
    percent=min(99, int(100*(stages.index(current)+value)/len(stages)))
    return {"percent":max(state.get("percent") or 0,percent),"phase":"loading","stage":current,"source":"runtime"}

def watch(manager, proc, port, key):
    # Dedicated read-only listener scoped to exactly the current managed process.
    deadline=time.monotonic()+600
    while time.monotonic()<deadline and manager.proc is proc and proc.poll() is None and not manager.ready:
        try:
            req=urllib.request.Request(f"http://127.0.0.1:{port}/models/sse",headers={"Authorization":"Bearer "+key,"Accept":"text/event-stream"})
            from local_runner import OPENER
            with OPENER.open(req,timeout=2) as stream:
                for raw in stream:
                    if manager.proc is not proc or proc.poll() is not None or manager.ready:return
                    if not raw.startswith(b"data:"):continue
                    try:packet=json.loads(raw[5:].strip())
                    except (ValueError,TypeError):continue
                    if not isinstance(packet,dict):continue
                    manager.load_progress=apply_event(manager.load_progress,packet)
                    if manager.load_progress.get("phase")=="error":return
        except (OSError,ValueError):time.sleep(.2)

from starlette.responses import JSONResponse
from starlette.routing import Route
import reference_library as lib,embedding_memory as memory
def install(app):
    async def get_state(request):
        data=memory.read(lib.ROOT/"manifest.json",{})
        files=data.get("files",[]) if isinstance(data,dict) else []
        categories={}
        for r in files:
            if isinstance(r,dict):categories[r.get("category","other")]=categories.get(r.get("category","other"),0)+1
        return JSONResponse({"status":data.get("status","waiting"),"files":len(files),"bytes":data.get("bytes",0),"errors":len(data.get("errors",[])),"categories":categories,"memory":memory.status()})
    async def search(request):
        try:
            body=await request.json();q=body.get("query","")
            if not isinstance(q,str) or not 2<=len(q)<=500:raise ValueError("Digite uma consulta de 2 a 500 caracteres.")
            return JSONResponse({"results":lib.search(q,limit=5,max_chars=3500),"method":"busca lexical local; memoria semantica depende de indexacao real"})
        except Exception as e:return JSONResponse({"error":str(e)[:140]},status_code=400)
    app.router.routes.extend([Route("/api/reference-library",get_state,methods=["GET"]),Route("/api/reference-library/search",search,methods=["POST"])])


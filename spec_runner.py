
from __future__ import annotations
from pathlib import Path
import ast, os, stat, re, json
import adaptive_runner as adaptive
import desktop_runner as desktop
orig_diagnose=desktop.diagnose
orig_write_plan=desktop.write_plan
SKIP={"python","lib","node_modules",".git",".venv","venv","__pycache__","dist","build","recovery-results",".cache","models"}
SECRET_NAME=re.compile(r"(?i)(password|secret|credential|api.?key|token|cookie|session|private.?key)")
IDENT=re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]{0,100}$")
def label_ok(value):
    return isinstance(value,str) and 0<len(value)<=100 and not SECRET_NAME.search(value) and not any(x in value for x in ("http:","https:","\\","@","\n","\r")) and not re.search(r"[A-Za-z0-9_-]{32,}",value)
def call_name(node):
    f=node.func
    if isinstance(f,ast.Name):return f.id
    if isinstance(f,ast.Attribute):
        prefix=f.value.id if isinstance(f.value,ast.Name) else ""
        return (prefix+"." if prefix else "")+f.attr
    return ""
def scan(path):
    files=[];errors=[];skipped=0;tot=0
    for base,dirs,names in os.walk(path,followlinks=False):
        keep=[]
        for name in dirs:
            x=Path(base)/name
            try:
                if name.lower() in SKIP or getattr(os.lstat(x),"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:skipped+=1
                else:keep.append(name)
            except OSError:skipped+=1
        dirs[:]=keep
        for name in names:
            f=Path(base)/name
            if SECRET_NAME.search(name) or f.suffix.lower() not in {".py",".cs",".cpp",".c",".h",".hpp",".rs",".go",".ts",".tsx",".js",".jsx",".html",".css",".java"}:continue
            try:
                s=os.lstat(f)
                if getattr(s,"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT or s.st_size>500000:continue
                if len(files)>=350 or tot+s.st_size>10*1024**2:raise StopIteration
                rel=f.relative_to(path).as_posix()
                row={"path":rel,"size":s.st_size,"language":f.suffix.lower(),"symbols":[],"imports":[],"ui_labels":[],"calls":[]}
                code=f.read_text(encoding="utf-8-sig",errors="replace")
                tot+=s.st_size
                if f.suffix.lower()==".py":
                    try:t=ast.parse(code)
                    except SyntaxError as e:errors.append({"file":rel,"error":"syntax","line":e.lineno});files.append(row);continue
                    symbols=[];imports=set();labels=set();calls=set()
                    for n in ast.walk(t):
                        if isinstance(n,ast.Import):
                            imports.update(x.name for x in n.names if IDENT.fullmatch(x.name))
                        if isinstance(n,ast.ImportFrom) and n.module and IDENT.fullmatch(n.module):imports.add(n.module)
                        if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
                            sym={"name":n.name,"line":n.lineno,"kind":"class" if isinstance(n,ast.ClassDef) else "function"}
                            if hasattr(n,"args"):sym["params"]=[a.arg for a in n.args.posonlyargs+n.args.args+n.args.kwonlyargs if not SECRET_NAME.search(a.arg)]
                            symbols.append(sym)
                        if isinstance(n,ast.Call):
                            c=call_name(n)
                            if c and IDENT.fullmatch(c) and not SECRET_NAME.search(c):calls.add(c)
                            for kw in n.keywords:
                                if kw.arg in {"label","title","tag","default_value"} and isinstance(kw.value,ast.Constant) and label_ok(kw.value.value):labels.add(kw.value.value)
                        if isinstance(n,(ast.Assign,ast.AnnAssign)):
                            targets=n.targets if isinstance(n,ast.Assign) else [n.target]
                            for target in targets:
                                if isinstance(target,ast.Name) and not SECRET_NAME.search(target.id) and re.search(r"(?i)preset|effect|mode|rate|voice",target.id):
                                    symbols.append({"name":target.id,"line":n.lineno,"kind":"configuration symbol"})
                    row.update(symbols=symbols[:120],imports=sorted(imports)[:100],ui_labels=sorted(labels)[:140],calls=sorted(calls)[:160])
                elif f.suffix.lower() in {".cpp",".c",".cs",".h",".hpp",".rs",".go"}:
                    row["symbols"]=[{"name":x,"kind":"candidate symbol"} for x in sorted(set(re.findall(r"\b([A-Za-z_][A-Za-z0-9_]{2,70})\s*\([^;{}]{0,200}\)\s*\{",code)))[:100] if not SECRET_NAME.search(x)]
                try:
                    from syntax_inventory import inspect_code
                    parsed=inspect_code(f.suffix.lower(),code)
                    if parsed:
                        row["parser"]={"engine":parsed["engine"],"syntax_error":parsed["syntax_error"],"truncated":parsed["truncated"]}
                        if f.suffix.lower()!=".py" and parsed["symbols"]:row["symbols"]=parsed["symbols"]
                        if parsed["syntax_error"]:errors.append({"file":rel,"error":"tree-sitter syntax error (static evidence)"})
                except (ImportError,ValueError,TypeError,RuntimeError):pass
                files.append(row)
            except StopIteration:return {"files":files,"errors":errors,"excluded_dirs":skipped,"truncated":True}
            except OSError:errors.append({"file":name,"error":"unreadable"})
    return {"files":files,"errors":errors,"excluded_dirs":skipped,"truncated":False}
def diagnose(source):
    r=orig_diagnose(source);p=Path(source)
    if p.is_dir() and not desktop.os.path.islink(p) and not getattr(os.lstat(p),"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:
        r["architecture"]=scan(p)
        r["summary"]+=" | Mapeamento estático: "+str(len(r["architecture"]["files"]))+" módulos de código próprios."
        r["next_steps"] += ["Consulte ESPECIFICACAO-FUNCIONAL.md para símbolos e elementos detectados. Verifique comportamento acessível antes de reconstruir."]
    return r
def write_plan(target,record):
    orig_write_plan(target,record)
    diag=record.get("diagnostic") or {};arch=diag.get("architecture")
    if not arch:return
    folder=desktop.core.target_dir(target)
    lines=["# Especificação funcional preliminar gerada pelo painel","","Inventário estático: nomes, assinaturas e controles detectados. Isto não confirma comportamento em execução. Não foram lidos valores de segredos, amostras de áudio ou arquivos de sessão.","",diag["summary"],""]
    for f in arch["files"]:
        lines += ["## "+f["path"],f"Tamanho: {f['size']} bytes", "Dependências detectadas: "+", ".join(f["imports"]), "Controles ou rótulos detectados: "+", ".join(f["ui_labels"])]
        for x in f["symbols"]:lines.append("- "+x["kind"]+" "+x["name"]+("("+", ".join(x.get("params",[]))+")" if "params" in x else "")+(" (linha "+str(x["line"])+")" if "line" in x else ""))
        lines += ["Chamadas identificadas: "+", ".join(f["calls"]),""]
    lines+=["## Limitações",f"Pastas de dependências ou links ignorados: {arch['excluded_dirs']}",f"Leitura limitada: {arch['truncated']}",f"Erros de análise: {len(arch['errors'])}","Testes de comportamento, equivalência e desempenho devem ser executados em cópia isolada. Não há garantia automática."]
    (folder/"ESPECIFICACAO-FUNCIONAL.md").write_text("\n".join(lines),encoding="utf8")
    (folder/"especificacao-estatica.json").write_text(json.dumps(arch,ensure_ascii=False,indent=2),encoding="utf8")
if __name__=="__main__":
    desktop.diagnose=diagnose
    desktop.write_plan=write_plan
    desktop.make_app=adaptive.make_app
    desktop.main()

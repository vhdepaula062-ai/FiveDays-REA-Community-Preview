from pathlib import Path
import importlib,re,sys
VENDOR=Path(__file__).resolve().parent/'vendor-python'
if VENDOR.is_dir() and str(VENDOR) not in sys.path:sys.path.insert(0,str(VENDOR))
LANG={'.py':('tree_sitter_python','language'),'.js':('tree_sitter_javascript','language'),'.jsx':('tree_sitter_javascript','language'),'.ts':('tree_sitter_typescript','language_typescript'),'.tsx':('tree_sitter_typescript','language_tsx'),'.rs':('tree_sitter_rust','language'),'.c':('tree_sitter_c','language'),'.h':('tree_sitter_c','language'),'.cpp':('tree_sitter_cpp','language'),'.hpp':('tree_sitter_cpp','language'),'.cs':('tree_sitter_c_sharp','language'),'.java':('tree_sitter_java','language'),'.go':('tree_sitter_go','language'),'.html':('tree_sitter_html','language'),'.css':('tree_sitter_css','language')}
SENSITIVE=re.compile(r'password|secret|credential|api.?key|token|cookie|session|private.?key',re.I)
DECL={'function_definition','function_declaration','method_declaration','method_definition','function_item','class_definition','class_declaration','struct_item','struct_specifier','interface_declaration','type_alias_declaration','type_spec','enum_item','enum_declaration','constructor_declaration'}
def inspect_code(suffix,source):
    if suffix not in LANG:return None
    from tree_sitter import Language,Parser
    mod,func=LANG[suffix];parser=Parser(Language(getattr(importlib.import_module(mod),func)()))
    data=source.encode('utf-8');tree=parser.parse(data);root=tree.root_node;stack=[root];seen=0;rows=[]
    while stack and seen<20000:
        n=stack.pop();seen+=1
        if n.type in DECL:
            name=n.child_by_field_name('name')
            if name is None:
                name=n.child_by_field_name('declarator')
                for _ in range(6):
                    if name is None or name.type in ('identifier','field_identifier','type_identifier'):break
                    name=name.child_by_field_name('declarator') or name.child_by_field_name('name')
            if name is not None and name.type in ('identifier','field_identifier','type_identifier'):
                t=data[name.start_byte:name.end_byte].decode('utf-8','replace')
                if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,100}',t) and not SENSITIVE.search(t):rows.append({'name':t,'kind':n.type,'line':n.start_point.row+1})
        if len(rows)>=120:break
        stack.extend(reversed(n.named_children))
    return {'engine':'tree-sitter','syntax_error':root.has_error,'symbols':rows,'truncated':bool(stack)}

"""FlaUI UIA3 adapter; the caller enforces scoped window and one-shot consent."""
from pathlib import Path
import sys,re
def _load():
    import clr
    root=Path(getattr(sys,'_MEIPASS',Path(__file__).parent))/'vendor-flaui'
    if not root.exists():raise RuntimeError('FlaUI ausente.')
    if str(root) not in sys.path:sys.path.insert(0,str(root))
    for n in ('Interop.UIAutomationClient.dll','FlaUI.Core.dll','FlaUI.UIA3.dll'):
        clr.AddReference(str(root/n))
    from FlaUI.UIA3 import UIA3Automation
    from FlaUI.Core.Definitions import ScrollAmount
    from System import IntPtr
    return UIA3Automation,ScrollAmount,IntPtr
SAFE_NUMERIC={'número','numero','number','valor','value','quantidade','quantity','entrada','input'}
def scan(win,invoke_id=None,expected_label=None,value=None):
    from window_operator import SENSITIVE,SAFE_BUTTONS,MAX_NODES
    A,Scroll,P=_load();rows=[];match=None
    with A() as engine:
        start=engine.FromHandle(P(win['hwnd']))
        if start is None or int(start.Properties.ProcessId.ValueOrDefault)!=win['pid']:raise ValueError('Janela alterada.')
        q=[(start,0)];seen=0
        while q and seen<MAX_NODES:
            n,depth=q.pop(0);seen+=1
            try:
                prop=n.Properties
                if int(prop.ProcessId.ValueOrDefault)!=win['pid'] or bool(prop.IsPassword.ValueOrDefault):continue
                typ=str(n.ControlType);name=str(n.Name or '')[:100]
                if SENSITIVE.search(name):continue
                if typ in ('Document','Text','DataItem','ListItem','TreeItem','Hyperlink'):name=''
                if typ=='Edit' and name.casefold() not in SAFE_NUMERIC:name=''
                rid='.'.join(str(x) for x in prop.RuntimeId.ValueOrDefault)
                if not rid:continue
                enabled=bool(prop.IsEnabled.ValueOrDefault) and not bool(prop.IsOffscreen.ValueOrDefault)
                actions=[]
                if enabled:
                    if typ=='Button' and name.strip().casefold() in SAFE_BUTTONS and n.Patterns.Invoke.IsSupported:actions.append(('invoke',name))
                    if typ=='TabItem' and name and n.Patterns.SelectionItem.IsSupported:actions.append(('select',name))
                    if typ=='Edit' and name.casefold() in SAFE_NUMERIC and n.Patterns.Value.IsSupported and not n.Patterns.Value.Pattern.IsReadOnly.ValueOrDefault:actions.append(('value',name))
                    if depth>0 and typ in ('Pane','List','DataGrid','Tree','Table') and n.Patterns.Scroll.IsSupported:
                        sp=n.Patterns.Scroll.Pattern
                        if sp.VerticallyScrollable.ValueOrDefault:actions.extend([('scroll_down',name or 'Painel rolavel'),('scroll_up',name or 'Painel rolavel')])
                if not actions and name:rows.append({'id':'fla:'+rid,'tipo':typ,'nome':name,'acao_disponivel':False,'operation':'none'})
                for op,label in actions:
                    key='fla:'+rid+':'+op
                    rows.append({'id':key,'tipo':typ,'nome':label,'acao_disponivel':True,'operation':op})
                    if key==invoke_id and label==expected_label:match=(n,op)
                if depth<6:
                    for child in n.FindAllChildren():
                        if len(q)+seen>=MAX_NODES:break
                        q.append((child,depth+1))
            except Exception:continue
        if invoke_id is not None:
            if match is None:raise ValueError('Controle alterado ou indisponivel. Observe novamente.')
            node,op=match
            if op=='invoke':node.Patterns.Invoke.Pattern.Invoke()
            elif op=='select':node.Patterns.SelectionItem.Pattern.Select()
            elif op=='value':
                if not isinstance(value,str) or not re.fullmatch(r'[+-]?[0-9]{1,10}(?:[.,][0-9]{1,6})?',value):raise ValueError('Somente numero de teste nao sensivel.')
                node.Patterns.Value.Pattern.SetValue(value)
            elif op in ('scroll_down','scroll_up'):node.Patterns.Scroll.Pattern.Scroll(ScrollAmount.NoAmount,ScrollAmount.SmallIncrement if op=='scroll_down' else ScrollAmount.SmallDecrement)
            else:raise ValueError('Acao nao permitida.')
        return rows

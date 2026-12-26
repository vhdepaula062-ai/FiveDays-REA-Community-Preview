import sys,json,hashlib,threading,datetime
from pathlib import Path
import webview
from localchat import LocalChat,catalog,EMBEDDING,RUNTIME
import model_install
import community_features
import community_updater
ASSETS=Path(getattr(sys,'_MEIPASS',Path(__file__).parent))/'static'
ROOT=Path(sys.executable).resolve().parent if getattr(sys,'frozen',False) else Path(__file__).resolve().parent
DATA=ROOT/'local-data'
CURRENT_VERSION="0.2.4"
HELPER_SHA="caf3ed3603af2057ce2fc05384b6c1a4c4a311d3d1d0d06a56cacace44dda355"
def learning():
    return dict(rounds=0,steps=0,registry=0,recent=0,legacy=0,lessons=0,models=len(catalog()),rows=[],warnings=['Esta edição comunitária não inclui pesos ajustados, checkpoints ou histórico privado.'],updated=datetime.datetime.now().astimezone().isoformat(timespec='seconds'),snapshot='Community Preview: sem histórico de treinamento local')
class Bridge:
    def __init__(self):
        self._update_state={"state":"idle","percent":0};self._update_request=None;self._evidence=community_features.Evidence();self._engine=LocalChat();self._lock=threading.Lock();self._window=None;self._maximized=False;self._source_models=None;self._install_status=dict(state="idle",file="",percent=0)
        if getattr(sys,"frozen",False):community_updater.clean_completed(Path(sys.executable))
    def models(self):
        models=[]
        for title,path in catalog().items():
            try:models.append(dict(name=title,size=round(path.stat().st_size/1024**3,2),loaded=self._engine.name==title))
            except OSError:pass
        return dict(models=models,embedding=model_install.embedding_path().is_file(),runtime=RUNTIME.is_file(),active=self._engine.name or '')
    def model_options(self):
        pref=DATA/'contribution-preference.json'
        try:enabled=json.loads(pref.read_text('utf-8')).get('voluntary_examples') is True
        except Exception:enabled=False
        return dict(models=model_install.inventory(self._source_models),runtime=RUNTIME.is_file(),contribute=enabled,destination=str(model_install.model_store()))
    def training_preference(self,enabled):
        if type(enabled) is not bool:return dict(ok=False)
        try:
            if DATA.is_symlink():raise ValueError()
            DATA.mkdir(exist_ok=True);target=DATA/'contribution-preference.json'
            if target.is_symlink():raise ValueError()
            target.write_text(json.dumps({'voluntary_examples':enabled,'automatic_collection':False,'automatic_upload':False}),'utf-8')
            return dict(ok=True)
        except Exception:return dict(ok=False)
    def choose_model_destination(self):
        if self._window is None:return dict(ok=False)
        if not self._lock.acquire(blocking=False):return dict(ok=False,error="Aguarde a operação atual.")
        try:
            if self._engine.name:return dict(ok=False,error="Descarregue o modelo antes de trocar o destino.")
            paths=self._window.create_file_dialog(webview.FileDialog.FOLDER,allow_multiple=False)
            if not paths:return dict(ok=False)
            dest=model_install.choose_store(paths[0])
            return dict(ok=True,models=model_install.inventory(self._source_models),destination=str(dest))
        except Exception as e:return dict(ok=False,error=str(e)[:200])
        finally:self._lock.release()
    def locate_models(self):
        if self._window is None:return dict(ok=False)
        paths=self._window.create_file_dialog(webview.FileDialog.FOLDER,allow_multiple=False)
        if not paths:return dict(ok=False)
        self._source_models=str(paths[0])
        return dict(ok=True,models=model_install.inventory(self._source_models))
    def install_models(self,ids):
        if not self._lock.acquire(blocking=False):return dict(ok=False,error="Aguarde a operação atual.")
        try:
            self._install_status=dict(state="preparando",file="",percent=0)
            def progress(state,file,percent):self._install_status=dict(state=state,file=file,percent=percent)
            return model_install.install(ids,self._source_models,progress)
        except Exception as e:return dict(ok=False,error=str(e)[:300])
        finally:
            self._install_status=dict(state="idle",file="",percent=0)
            self._lock.release()
    def model_install_progress(self):return self._install_status
    def check_update(self):
        try:
            import urllib.request, urllib.parse, re, base64
            url="https://api.github.com/repos/vhdepaula062-ai/FiveDays-REA-Community-Preview/contents/update-manifest.json?ref=main"
            req=urllib.request.Request(url,headers={"User-Agent":"FiveDays-Community-Preview/"+CURRENT_VERSION,"Accept":"application/vnd.github+json","Cache-Control":"no-cache"})
            with urllib.request.urlopen(req,timeout=10) as response:
                final=urllib.parse.urlparse(response.geturl())
                if final.scheme!="https" or final.hostname!="api.github.com":raise ValueError("Origem diferente")
                raw=response.read(64001)
            if len(raw)>64000:raise ValueError("Resposta excede o limite")
            envelope=json.loads(raw.decode("utf-8"))
            if envelope.get("path")!="update-manifest.json" or envelope.get("encoding")!="base64" or not isinstance(envelope.get("content"),str):raise ValueError("Resposta incompatível")
            payload=base64.b64decode("".join(envelope["content"].split()),validate=True)
            if len(payload)>16000:raise ValueError("Manifesto excede o limite")
            d=json.loads(payload.decode("utf-8-sig"));version=d["version"];sha=d["setup_sha256"];app_sha=d.get("app_sha256")
            if not isinstance(version,str) or not re.fullmatch(r"[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}",version) or not isinstance(sha,str) or not re.fullmatch(r"[0-9a-fA-F]{64}",sha):raise ValueError("Manifesto inválido")
            installed=tuple(map(int,CURRENT_VERSION.split(".")));remote=tuple(map(int,version.split(".")))
            status="available" if remote>installed else "current" if remote==installed else "ahead"
            if not isinstance(app_sha,str) or not re.fullmatch(r"[0-9a-fA-F]{64}",app_sha):raise ValueError("Hash do aplicativo ausente.")
            download="https://github.com/vhdepaula062-ai/FiveDays-REA-Community-Preview/raw/refs/tags/community-preview-v"+version+"/FiveDays%20Community%20Setup.exe"
            return dict(ok=True,available=status=="available",status=status,installed=CURRENT_VERSION,version=version,sha256=sha,app_sha256=app_sha.lower(),download=download)
        except Exception:return dict(ok=False,installed=CURRENT_VERSION,error="Não foi possível consultar o GitHub. Confira a conexão e tente novamente.")
    def update_progress(self):return self._update_state
    def prepare_app_update(self,confirmed):
        if confirmed is not True or not getattr(sys,"frozen",False):return dict(ok=False,error="Confirme a atualização no aplicativo instalado.")
        if not self._lock.acquire(blocking=False):return dict(ok=False,error="Aguarde a operação atual.")
        try:
            self._update_state={"state":"checking","percent":0}
            helper=Path(sys._MEIPASS)/"updater"/"FiveDaysUpdateHelper.exe"
            def progress(state):self._update_state=state
            update=self.check_update()
            self._update_request=community_updater.prepare(Path(sys.executable),helper,HELPER_SHA,CURRENT_VERSION,update,progress)
            return dict(ok=True,version=self._update_request["version"])
        except Exception as e:
            self._update_state={"state":"error","percent":0};return dict(ok=False,error=str(e)[:230])
        finally:self._lock.release()
    def apply_app_update(self,confirmed):
        if confirmed is not True or not self._update_request or self._window is None:return dict(ok=False,error="Atualização não preparada.")
        if not self._lock.acquire(blocking=False):return dict(ok=False,error="Aguarde a operação atual.")
        try:
            self._engine.stop()
            community_updater.start_apply(Path(sys.executable),self._update_request)
            self._update_request=None
        except Exception as e:return dict(ok=False,error=str(e)[:230])
        finally:self._lock.release()
        self._window.destroy()
        return dict(ok=True)
    def learning(self):return learning()
    def load(self,name):
        if not self._lock.acquire(blocking=False):return dict(ok=False,error='Aguarde a operação atual.')
        try:
            if name not in catalog():return dict(ok=False,error='Modelo não localizado. Atualize o catálogo.')
            self._engine.load(name);return dict(ok=True,active=name)
        except Exception as e:return dict(ok=False,error=str(e)[:260])
        finally:self._lock.release()
    def unload(self):
        if not self._lock.acquire(blocking=False):return dict(ok=False,error='Aguarde a operação atual.')
        try:self._engine.stop();return dict(ok=True)
        finally:self._lock.release()
    def answer(self,question,report=False,thinking="medium",continuation=""):
        if not self._lock.acquire(blocking=False):return dict(ok=False,error='Aguarde a operação atual.')
        try:
            q=str(question).strip()
            if not q or len(q)>6000:return dict(ok=False,error='Informe texto de 1 até 6000 caracteres.')
            if not self._engine.name:return dict(ok=False,error='Carregue um modelo local antes de enviar.')
            if not isinstance(continuation,str) or len(continuation)>2800:return dict(ok=False,error="Trecho de continuação inválido.")
            result=self._engine.answer_result(q,report=bool(report),thinking=thinking,continuation=continuation)
            return dict(ok=True,model=self._engine.name,**result)
        except Exception as e:return dict(ok=False,error=str(e)[:260])
        finally:self._lock.release()
    def save_report(self,content):
        content=str(content)
        if not content.strip() or len(content)>100000:return dict(ok=False,error='Relatório vazio ou muito longo.')
        if self._window is None:return dict(ok=False,error='Janela indisponível.')
        dialog_type=webview.FileDialog.SAVE if hasattr(webview,'FileDialog') else webview.SAVE_DIALOG
        path=self._window.create_file_dialog(dialog_type,save_filename='FiveDays-R38-relatorio.txt')
        if not path:return dict(ok=False,error='Operação cancelada.')
        target=Path(path[0] if isinstance(path,(tuple,list)) else path)
        if target.suffix.lower()!='.txt':target=target.with_suffix('.txt')
        try:
            with target.open('x',encoding='utf-8') as f:f.write(content)
            return dict(ok=True,file=target.name)
        except FileExistsError:return dict(ok=False,error='Arquivo já existe. Escolha outro nome.')
        except OSError as e:return dict(ok=False,error=str(e)[:200])
    def external_presence(self):
        return dict(providers=community_features.provider_catalog())
    def ollama_models(self):
        try:return dict(ok=True,models=community_features.local_inference_models())
        except Exception:return dict(ok=False,error="Ollama local nao respondeu. Abra o aplicativo e tente novamente.")
    def ollama_text(self,name,question,reviewed):
        if not self._lock.acquire(blocking=False):return dict(ok=False,error="Aguarde a operacao atual.")
        try:return dict(ok=True,**community_features.local_text_answer(name,question,reviewed))
        except Exception:return dict(ok=False,error="Nao foi possivel obter uma resposta local de texto.")
        finally:self._lock.release()
    def contribution_folder(self):
        if self._window is None:return dict(ok=False)
        paths=self._window.create_file_dialog(webview.FileDialog.FOLDER,allow_multiple=False)
        if not paths:return dict(ok=False)
        try:return dict(ok=True,**self._evidence.select(paths[0]))
        except Exception:return dict(ok=False,error="Selecione uma pasta local de resultados valida.")
    def contribution_preview(self,key):
        try:return dict(ok=True,**self._evidence.preview(key))
        except Exception:return dict(ok=False,error="Arquivo invalido, alterado ou nao legivel como texto UTF-8.")
    def contribution_export(self,keys,confirmed):
        if self._window is None or confirmed is not True:return dict(ok=False)
        picked=self._window.create_file_dialog(webview.FileDialog.SAVE,save_filename="FiveDays-Colab-candidato.zip")
        if not picked:return dict(ok=False)
        try:return dict(ok=True,**self._evidence.export(keys,confirmed,picked[0]))
        except Exception:return dict(ok=False,error="Revise todos os arquivos e escolha um ZIP novo.")
    def save_package(self,records):
        if self._window is None:return dict(ok=False,error='Janela indisponível.')
        if not isinstance(records,dict) or not records or len(records)>5:return dict(ok=False,error='Selecione registros de texto.')
        allowed={"relatorio.txt","matriz-validacao.txt","anotacoes.txt","plano.txt","rascunho.txt"}
        if any(k not in allowed or not isinstance(v,str) or len(v)>50000 for k,v in records.items()):return dict(ok=False,error='Conteúdo inválido.')
        dialog_type=webview.FileDialog.SAVE if hasattr(webview,'FileDialog') else webview.SAVE_DIALOG
        picked=self._window.create_file_dialog(dialog_type,save_filename='FiveDays-R38-registros.zip')
        if not picked:return dict(ok=False,error='Operação cancelada.')
        target=Path(picked[0] if isinstance(picked,(tuple,list)) else picked)
        if target.suffix.lower()!='.zip':target=target.with_suffix('.zip')
        try:
            import zipfile
            with zipfile.ZipFile(target,'x',compression=zipfile.ZIP_DEFLATED) as z:
                for name,content in records.items():z.writestr(name,content)
            return dict(ok=True,file=target.name)
        except FileExistsError:return dict(ok=False,error='Arquivo já existe. Escolha outro nome.')
        except OSError:return dict(ok=False,error='Não foi possível salvar.')
    def library_records(self):
        path=DATA/'library-state.json'
        if not path.exists():return dict(ok=True,records=[])
        try:
            if path.is_symlink() or path.stat().st_size>800000:raise ValueError()
            rows=json.loads(path.read_text('utf8'))
            if not isinstance(rows,list) or len(rows)>50:raise ValueError()
            return dict(ok=True,records=rows)
        except Exception:return dict(ok=False,error='Biblioteca indisponível. Nenhum arquivo foi alterado.')
    def library_save(self,records):
        path=DATA/'library-state.json'
        if not isinstance(records,list) or len(records)>50:return dict(ok=False,error='Limite de 50 documentos.')
        clean=[];seen=set()
        for r in records:
            if not isinstance(r,dict):return dict(ok=False,error='Registro inválido.')
            rid=r.get('id');name=r.get('name');content=r.get('content')
            if not all(isinstance(x,str) for x in (rid,name,content)):return dict(ok=False,error='Dados inválidos.')
            if not rid or rid in seen or len(rid)>64 or not name or len(name)>180 or any(c in name for c in ('/',chr(92))) or not content.strip() or len(content)>3000:return dict(ok=False,error='Revise o documento.')
            seen.add(rid);clean.append(dict(id=rid,name=name,content=content))
        try:
            if path.is_symlink() or path.parent.is_symlink():raise ValueError()
            path.parent.mkdir(exist_ok=True)
            import secrets
            tmp=path.parent/('library-state-'+secrets.token_hex(8)+'.tmp')
            with tmp.open('x',encoding='utf8') as f:json.dump(clean,f,ensure_ascii=False)
            tmp.replace(path)
            return dict(ok=True)
        except Exception:return dict(ok=False,error='Não foi possível salvar a biblioteca.')
    def memory_info(self):
        try:
            import ctypes
            from ctypes import wintypes
            class MemoryStatus(ctypes.Structure):
                _fields_=[("dwLength",wintypes.DWORD),("dwMemoryLoad",wintypes.DWORD),
                    ("ullTotalPhys",ctypes.c_ulonglong),("ullAvailPhys",ctypes.c_ulonglong),
                    ("ullTotalPageFile",ctypes.c_ulonglong),("ullAvailPageFile",ctypes.c_ulonglong),
                    ("ullTotalVirtual",ctypes.c_ulonglong),("ullAvailVirtual",ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual",ctypes.c_ulonglong)]
            data=MemoryStatus();data.dwLength=ctypes.sizeof(data)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(data)):raise OSError()
            return dict(ok=True,total=round(data.ullTotalPhys/1024**3,2),available=round(data.ullAvailPhys/1024**3,2),used=round((data.ullTotalPhys-data.ullAvailPhys)/1024**3,2),percent=int(data.dwMemoryLoad))
        except Exception:return dict(ok=False,error='Não foi possível consultar RAM.')
    def pick_project_folder(self):
        if self._window is None:return dict(ok=False,error='Janela indisponível.')
        try:
            paths=self._window.create_file_dialog(webview.FileDialog.FOLDER,allow_multiple=False)
            if not paths:return dict(ok=False)
            value=str(paths[0])
            if len(value)>1500:return dict(ok=False,error='Caminho muito longo.')
            return dict(ok=True,path=value)
        except Exception:return dict(ok=False,error='Não foi possível selecionar a pasta.')
    def projects(self):
        path=DATA/'project-state.json'
        if not path.exists():return dict(ok=True,records=[])
        try:
            if path.is_symlink() or path.stat().st_size>300000:raise ValueError()
            rows=json.loads(path.read_text('utf8'))
            if not isinstance(rows,list) or len(rows)>50:raise ValueError()
            return dict(ok=True,records=rows)
        except Exception:return dict(ok=False,error='Cadastro não pôde ser lido; nenhum arquivo foi alterado.')
    def save_projects(self,records):
        path=DATA/'project-state.json'
        if not isinstance(records,list) or len(records)>50:return dict(ok=False,error='Limite de 50 projetos.')
        clean=[];seen=set()
        for r in records:
            if not isinstance(r,dict):return dict(ok=False,error='Registro inválido.')
            rid=r.get('id');name=r.get('name');source=r.get('source','');notes=r.get('notes','');mode=r.get('mode','Restauração')
            if not all(isinstance(x,str) for x in (rid,name,source,notes,mode)):return dict(ok=False,error='Dados inválidos.')
            if not rid or len(rid)>64 or rid in seen or not name.strip() or len(name)>80 or len(source)>180 or any(c in source for c in ('/',chr(92))) or len(notes)>3000 or mode not in ('Integral','Parcial','Restauração'):return dict(ok=False,error='Revise os dados do projeto.')
            kind=r.get('kind','file' if source else 'none');ref=r.get('ref','')
            if kind not in ('none','file','folder','link') or not isinstance(ref,str) or len(ref)>1500 or any(ord(c)<32 for c in ref):
                return dict(ok=False,error='Referência inválida.')
            if kind=='folder':
                from pathlib import PureWindowsPath
                if not PureWindowsPath(ref).is_absolute():return dict(ok=False,error='Selecione uma pasta válida.')
            elif kind=='link':
                from urllib.parse import urlsplit
                try:
                    u=urlsplit(ref)
                    if u.scheme not in ('http','https') or not u.hostname or u.username or u.password or any(c.isspace() for c in ref):raise ValueError()
                except ValueError:return dict(ok=False,error='Link HTTP ou HTTPS inválido.')
            elif ref:return dict(ok=False,error='Referência incompatível.')
            seen.add(rid);clean.append(dict(id=rid,name=name.strip(),source=source,kind=kind,ref=ref,notes=notes,mode=mode))
        try:
            if path.is_symlink() or path.parent.is_symlink():raise ValueError()
            path.parent.mkdir(exist_ok=True)
            import secrets
            temp=path.parent/('project-state-'+secrets.token_hex(8)+'.tmp')
            with temp.open('x',encoding='utf8') as f:json.dump(clean,f,ensure_ascii=False)
            temp.replace(path)
            return dict(ok=True)
        except Exception:return dict(ok=False,error='Não foi possível salvar o cadastro.')
    def window_control(self,action):
        if self._window is None:return False
        if action=='minimize':self._window.minimize()
        elif action=='maximize':
            if self._maximized:self._window.restore()
            else:self._window.maximize()
            self._maximized=not self._maximized
        elif action=='close':
            if self._lock.locked():return False
            self._window.destroy()
        else:return False
        return True
    def _close(self):
        if self._lock.locked():return False
        self._engine.stop();return True
if __name__=='__main__':
    if '--self-test' in sys.argv:
        b=Bridge();m=b.models();l=b.learning();assert len(m['models'])<=4 and l['rounds']==0 and l['steps']==0
        print(json.dumps(dict(models=len(m['models']),rounds=l['rounds'],steps=l['steps'],recent=l['recent'],registry=l['registry'],lessons=l['lessons'],warnings=l['warnings']),ensure_ascii=False))
    else:
        b=Bridge();win=webview.create_window('FiveDays REA - Community Preview | Workspace',str(ASSETS/'index.html'),js_api=b,width=1300,height=810,min_size=(900,640),background_color='#101419',text_select=True,frameless=True,easy_drag=False)
        b._window=win;win.events.closing+=b._close
        webview.start(debug=False,private_mode=True,icon=str(ASSETS/'fivedays-hydra.ico'))

import unittest, pathlib, hashlib, json, shutil
import community_updater as u
import model_install as m
import localchat

ROOT=pathlib.Path(__file__).resolve().parent/'build'/'internal-update-fixtures'
def fresh(name):
    p=ROOT/(name+'-'+__import__('uuid').uuid4().hex)
    p.mkdir(parents=True,exist_ok=False)
    return p
class Tests(unittest.TestCase):
    def test_prepare_and_cleanup(self):
        d=fresh('updater');app=d/u.APP_NAME;app.write_bytes(b'MZold')
        helper=d/'bundled-helper.exe';helper.write_bytes(b'MZhelper')
        payload=b'MZnew';new=hashlib.sha256(payload).hexdigest();old=u.hash_file(app);hh=u.hash_file(helper)
        update=dict(ok=True,available=True,version='0.2.5',app_sha256=new)
        def fetch(url,path,sha,progress):
            self.assertEqual(url,u.app_url('0.2.5'));self.assertEqual(sha,new)
            path.write_bytes(payload)
        q=u.prepare(app,helper,hh,'0.2.4',update,lambda x:None,fetch)
        stage=d/'.fivedays-update'
        self.assertEqual(u.hash_file(stage/'payload.exe'),new)
        self.assertEqual(u.hash_file(app),old)
        with self.assertRaises(ValueError):u.prepare(app,helper,hh,'0.2.4',update,lambda x:None,fetch)
        app.write_bytes(payload)
        (stage/'previous.bak').write_bytes(b'MZold')
        (stage/'status.json').write_text(json.dumps({'ok':True,'new_sha':new}),'utf-8')
        u.clean_completed(app)
        self.assertFalse((stage/'payload.exe').exists())
        self.assertFalse((stage/'helper.exe').exists())
        self.assertFalse((stage/'request.json').exists())
        self.assertEqual((stage/'previous.bak').read_bytes(),b'MZold')
    def test_wrong_hash(self):
        d=fresh('bad');app=d/u.APP_NAME;app.write_bytes(b'MZold');h=d/'helper';h.write_bytes(b'MZhelper')
        def fetch(url,path,sha,progress):path.write_bytes(b'MZwrong')
        with self.assertRaises(ValueError):u.prepare(app,h,u.hash_file(h),'0.2.4',dict(ok=True,available=True,version='0.2.5',app_sha256='a'*64),lambda v:None,fetch)
        self.assertEqual(app.read_bytes(),b'MZold')
        self.assertFalse((d/'.fivedays-update'/'payload.exe').exists())
        self.assertFalse((d/'.fivedays-update'/'request.json').exists())
    def test_storage(self):
        root=fresh('model-root');dest=fresh('other-drive-simulated')
        values=(m.ROOT,m.BASE,m.MODEL_PREF)
        try:
            m.ROOT=root;m.BASE=root/'local-models';m.MODEL_PREF=root/'local-data'/'model-location.json'
            prev=m.BASE/'models';prev.mkdir(parents=True)
            chat=next(x for x in m.MODELS if x['kind']=='chat')
            (prev/chat['file']).write_bytes(b'old model not moved')
            self.assertTrue(m.model_path(chat).is_file());self.assertEqual(m.choose_store(dest),dest)
            self.assertEqual(m.model_store(),dest);self.assertFalse(m.model_path(chat).is_file())
            self.assertTrue(m.existing_source(chat,None).is_file())
            m.model_path(chat).parent.mkdir()
            m.model_path(chat).write_bytes(b'new model fixture')
            self.assertIn(chat['name'],localchat.catalog());self.assertTrue((prev/chat['file']).is_file())
            self.assertEqual(json.loads(m.MODEL_PREF.read_text())['directory'],str(dest))
        finally:m.ROOT,m.BASE,m.MODEL_PREF=values

if __name__=='__main__':unittest.main(verbosity=2)

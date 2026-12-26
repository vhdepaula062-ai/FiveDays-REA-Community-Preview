import json, tempfile, unittest, hashlib, zipfile, ast
from pathlib import Path
from html.parser import HTMLParser
import community_features as c

class Tests(unittest.TestCase):
    def test_catalog(self):
        rows=c.provider_catalog(lambda command: "mock" if command=="openbot" else None, {"chatgpt"})
        assert len(rows)==15
        by={r["name"]:r for r in rows}
        self.assertTrue(by["OpenBot"]["detected"])
        self.assertEqual(by["OpenBot"]["mode"],"manual")
        self.assertTrue(by["ChatGPT / Dots"]["detected"])
        self.assertFalse(by["OpenCode"]["detected"])
    def test_local_models_and_chat(self):
        calls=[]
        def request(path,body=None,timeout=5):
            calls.append((path,body))
            if path=="/api/tags":
                return {"models":[{"name":"example:local","size":123,"digest":"a"*64},
                                  {"name":"example:cloud","size":123,"digest":"b"*64},
                                  {"name":"example:remote","size":123,"digest":"c"*64,"remote_host":"https://example.invalid"},
                                  {"name":"bad","size":0,"digest":"d"*64}]}
            self.assertEqual(body["messages"],[{"role":"user","content":"Quanto é 2+2?"}])
            self.assertNotIn("tools",body)
            self.assertEqual(body["stream"],False)
            return {"message":{"content":"4"},"done_reason":"stop"}
        self.assertEqual([m["name"] for m in c.local_inference_models(request)],["example:local"])
        with self.assertRaises(ValueError):c.local_text_answer("example:local","hello",False,request)
        with self.assertRaises(ValueError):c.local_text_answer("example:cloud","hello",True,request)
        self.assertEqual(c.local_text_answer("example:local","Quanto é 2+2?",True,request)["text"],"4")
        self.assertEqual(sum(path=="/api/chat" for path,_ in calls),1)
    def test_tool_reply_rejected(self):
        def request(path,body=None,timeout=5):
            return {"models":[{"name":"test","size":123,"digest":"a"*64}]} if path=="/api/tags" else {"message":{"content":"x","tool_calls":[{}]}}
        with self.assertRaises(ValueError):c.local_text_answer("test","hello",True,request)
    def test_evidence(self):
        root=Path(__file__).resolve().parent/'test-fixtures'
        root.mkdir(exist_ok=True)
        data=root/'sample'
        data.mkdir(exist_ok=True)
        (data/'summary.json').write_text('{"cases":16,"correct":12}',encoding='utf-8')
        (data/'metrics.txt').write_text('steps=32',encoding='utf-8')
        (data/'private.txt').write_text('not read',encoding='utf-8')
        (data/'adapter.safetensors').write_bytes(b'synthetic placeholder')
        (data/'results-large.txt').write_bytes(b'x'*(c.MAX_BYTES+1))
        e=c.Evidence();listing=e.select(data)
        self.assertEqual({x["name"] for x in listing["files"]},{"summary.json","metrics.txt"})
        self.assertEqual(listing["excluded"],3)
        ids={x["name"]:x["id"] for x in listing["files"]}
        with self.assertRaises(ValueError):e.export([ids["summary.json"]],True,root/'not-reviewed.zip')
        r=e.preview(ids["summary.json"])
        self.assertEqual(r["text"],'{"cases":16,"correct":12}')
        (data/'summary.json').write_text('{"changed":true}',encoding='utf-8')
        with self.assertRaises(ValueError):e.export([ids["summary.json"]],False,root/'not-consented.zip')
        target=root/("candidate-"+__import__('secrets').token_hex(4)+".zip")
        out=e.export([ids["summary.json"]],True,target)
        with zipfile.ZipFile(target) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(set(z.namelist()),{"evidence/summary.json","candidate-manifest.json"})
            raw=z.read("evidence/summary.json")
            self.assertEqual(raw,b'{"cases":16,"correct":12}')
            m=json.loads(z.read("candidate-manifest.json"))
            self.assertFalse(m["automatic_promotion"])
            self.assertEqual(m["files"][0]["sha256"],hashlib.sha256(raw).hexdigest())
        self.assertEqual(out["sha256"],hashlib.sha256(target.read_bytes()).hexdigest())
        with self.assertRaises(FileExistsError):e.export([ids["summary.json"]],True,target)
    def test_ui(self):
        class Parser(HTMLParser):
            def __init__(self):super().__init__();self.ids=[]
            def handle_starttag(self,tag,attrs):
                self.ids.extend(v for k,v in attrs if k=="id")
        p=Path(__file__).resolve().parent;html=(p/'static'/'index.html').read_text('utf-8')
        parser=Parser();parser.feed(html)
        self.assertEqual(len(set(parser.ids)),len(parser.ids))
        for name in ("trainingOpen","trainingDialog","trainingFolder","trainingExport","trainingReviewed","providerCards","extCustomAdd","ollamaCheck","ollamaSend"):
            self.assertIn(name,parser.ids)
        self.assertIn("connect-src 'none'",html)
        self.assertIn('community-features.js',html)
        ast.parse((p/'r38.py').read_text('utf-8'))

if __name__=="__main__":unittest.main(verbosity=2)

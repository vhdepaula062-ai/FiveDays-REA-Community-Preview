from pathlib import Path
import asyncio,tempfile,unittest
import chat_report as r
from starlette.applications import Starlette
from unittest import mock
class Req:
 def __init__(self,body):self.body=body
 async def json(self):return self.body
class Tests(unittest.TestCase):
 def setUp(self):self.sample={"role":"assistant","content":"A interface e o motor devem permanecer separados.\nTeste independente recomendado.","at":"2026-12-24T13:00:00-03:00","model":"qwen","sources":["Lição de teste"],"seconds":1.4}
 def test_findings(self):
  report=r.render([self.sample,self.sample]).decode()
  self.assertIn("ACHADO 001",report);self.assertIn("ACHADO 002",report);self.assertIn(self.sample["content"],report);self.assertIn("Lição de teste",report)
 def test_questions_rejected(self):
  with self.assertRaises(ValueError):r.render([self.sample,{"role":"user","content":"PERGUNTA QUE NÃO DEVE SER SALVA"}])
  with self.assertRaises(ValueError):r.render([self.sample|{"question":"QUESTION"}])
 def test_write_two_unique(self):
  with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as d:
   a=r.export(d,[self.sample]);b=r.export(d,[self.sample]);self.assertNotEqual(a["path"],b["path"]);self.assertTrue(Path(a["path"]).is_relative_to(Path(d)/"chat-reports"));self.assertIn(self.sample["content"],Path(a["path"]).read_text(encoding="utf8"))
 def test_confirmation(self):
  with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as d:
   app=Starlette();r.install(app,d);fn=app.routes[-1].endpoint
   self.assertEqual(asyncio.run(fn(Req({"findings":[self.sample]}))).status_code,400)
   self.assertEqual(asyncio.run(fn(Req({"confirmed":True,"findings":[{"role":"user","content":"question"}]}))).status_code,400)
   self.assertFalse((Path(d)/"chat-reports").exists())
   self.assertEqual(asyncio.run(fn(Req({"confirmed":True,"findings":[self.sample]}))).status_code,200)
 def test_ui_only_answers(self):
  text=(Path(__file__).parent/"static/team.js").read_text(encoding="utf8")
  self.assertIn("findings.push({role:'assistant',",text);self.assertIn("{confirmed:true,findings}",text)
  self.assertNotIn("findings.push({role:'user'",text); self.assertNotIn("{confirmed:true,transcript}",text)
if __name__=="__main__":unittest.main(verbosity=2)


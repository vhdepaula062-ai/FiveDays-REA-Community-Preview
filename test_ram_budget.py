from pathlib import Path
import asyncio, json, tempfile, types, unittest
from unittest import mock
import ram_budget as rb
from starlette.applications import Starlette
G=rb.GIB
class Req:
 def __init__(self,body):self.body=body
 async def json(self):return self.body
def vm(total,free):return types.SimpleNamespace(total=int(total*G),available=int(free*G))
class TestBudget(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory(dir=Path(__file__).parent)
  self.b=rb.Budget(Path(self.temp.name),types.SimpleNamespace(proc=None))
 def tearDown(self):self.temp.cleanup()
 def test_limits(self):
  self.assertEqual(rb.capacity(23.85),(17,6))
  self.assertEqual(rb.capacity(8),(6,2))
  self.assertEqual(rb.capacity(2),(0,2))
 def test_effective(self):
  q=rb.calculation(23.85,0.72,6.6,16,24)
  self.assertEqual(q["installed_gib"],24);self.assertEqual(q["effective_gib"],5.32)
  self.assertEqual(q["shortage_gib"],10.68);self.assertTrue(q["pressure"])
 def test_protection(self):
  with mock.patch.object(rb.psutil,"virtual_memory",return_value=vm(23.85,12)),mock.patch.object(rb,"candidates",return_value=[]):
   self.assertEqual(self.b.snapshot()["requested_gib"],16)
   self.assertEqual(self.b.set_budget(8)["requested_gib"],8)
   self.assertEqual(rb.Budget(self.b.root,self.b.manager).snapshot()["requested_gib"],8)
   with self.assertRaises(ValueError):self.b.set_budget(18)
   with self.assertRaises(ValueError):self.b.set_budget(True)
   with self.assertRaises(ValueError):self.b.admit(10*G)
   self.assertEqual(self.b.admit(2*G)["requested_gib"],8)
 def test_pressure_and_lower_budget(self):
  with mock.patch.object(rb.psutil,"virtual_memory",return_value=vm(23.85,.7)),mock.patch.object(self.b,"managed",return_value=6.2):
   with self.assertRaises(ValueError):self.b.guard_generation()
   with self.assertRaises(ValueError):self.b.admit(4.7*G)
  with mock.patch.object(rb.psutil,"virtual_memory",return_value=vm(23.85,8)),mock.patch.object(self.b,"managed",return_value=10):
   with mock.patch.object(rb,"candidates",return_value=[]):self.b.set_budget(8)
   with self.assertRaises(ValueError):self.b.guard_generation()
 def test_routes(self):
  app=Starlette();rb.install(app,self.b)
  route={ (r.path,next(iter(r.methods-{"HEAD"}))):r.endpoint for r in app.routes}
  close=route[("/api/team/ram-budget/close","POST")]
  sample=[{"pid":81,"name":"spotify.exe","started":10.2,"rss_gib":1.2,"closable":True},{"pid":82,"name":"chrome.exe","started":10.3,"rss_gib":2.5,"closable":False}]
  with mock.patch.object(rb,"candidates",return_value=sample),mock.patch.object(rb,"close_normal",return_value={"pid":81,"requested":True}) as call,mock.patch.object(rb.psutil,"virtual_memory",return_value=vm(23.85,5)):
   self.assertEqual(asyncio.run(close(Req({"apps":[{"pid":81,"started":10.2}]}))).status_code,400)
   self.assertEqual(asyncio.run(close(Req({"confirmed":True,"apps":[{"pid":82,"started":10.3}]}))).status_code,400)
   self.assertEqual(asyncio.run(close(Req({"confirmed":True,"apps":[{"pid":81,"started":99}]}))).status_code,400)
   self.assertEqual(call.call_count,0)
   self.assertEqual(asyncio.run(close(Req({"confirmed":True,"apps":[{"pid":81,"started":10.2}]}))).status_code,200)
   call.assert_called_once_with(81,10.2)
  # real closed processes never touched.
 def test_invalid_setting(self):
  self.b.path.write_text('{"requested_gib":"16"}')
  with mock.patch.object(rb.psutil,"virtual_memory",return_value=vm(23.85,10)):
   self.assertEqual(self.b.snapshot()["requested_gib"],16)
 def test_no_force_kill(self):
  s=Path(rb.__file__).read_text(encoding="utf8")
  self.assertNotIn(".terminate(",s);self.assertNotIn(".kill(",s)
  self.assertNotIn("chrome.exe",rb.CLOSABLE);self.assertNotIn("obs64.exe",rb.CLOSABLE)
  self.assertIn("PostMessageW",s)
if __name__=="__main__":unittest.main(verbosity=2)


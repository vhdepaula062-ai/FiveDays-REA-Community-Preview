import unittest,tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import chat_target,chat_context
class TestTarget(unittest.TestCase):
 def test_target_missing_fails_closed(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td)
   entry={"id":"a","name":"Projeto A"}
   core=SimpleNamespace(find_target=lambda i:entry,target_source=lambda t:root/"missing")
   d=SimpleNamespace(core=core,diagnose=Mock())
   with self.assertRaisesRegex(ValueError,"Projeto A"):chat_target.gather(d,None,"a",True,"qual o nome")
   d.diagnose.assert_not_called()
 def test_target_context_excludes_other_training(self):
  snap=Mock(return_value={"history":[{"id":"other","title":"Projeto B treinamento"}]})
  refs=Mock(return_value=[])
  a=chat_context.collect("FiveDays treinamento",target_summary={"target_name":"Projeto A","modulos":[]},snapshot_fn=snap,reference_fn=refs)
  self.assertIn("Projeto A",a["context"]);self.assertNotIn("Projeto B",a["context"]);snap.assert_not_called()
 def test_authorization_required(self):
  with self.assertRaises(ValueError):chat_target.gather(None,None,"a",False,"nome")
if __name__=="__main__":unittest.main(verbosity=2)

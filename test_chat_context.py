import unittest
from unittest.mock import Mock
import chat_context as c
class Tests(unittest.TestCase):
 def setUp(self):
  self.d={"lessons":[{"id":"lesson-contract","detail_available":True,"case":"contrato API","status":"aprendizado","observed":"cliente e servidor divergentes","feedback":"alinhar contrato","holdout":["RESPOSTA_SECRETA_DA_PROVA"],"findings":[{"file":"RAW_PRIVATE_CODE"}]},{"id":"private","detail_available":False,"case":"PRIVATE_NOT_APPROVED","feedback":"DO_NOT_SEE"}],"history":[{"id":"planner-v2","title":"LoRA treinamento","status":"candidato","current":"32/45","stages":[{"stage":"prova","passed":32,"total":45,"error":"RAW_LOG"}]}],"models":[{"id":"deephat-v1-7b","state":"verified"}]}
  self.refs=Mock(return_value=[{"repo":"tauri","path":"docs/ipc","excerpt":"IPC contrato e comando","license":"MIT"}])
 def test_greeting_no_retrieval(self):
  f=Mock(return_value=self.d);a=c.collect("Olá!",snapshot_fn=f,reference_fn=self.refs);self.assertEqual(a["scope"],"greeting");self.assertFalse(f.called);self.assertFalse(self.refs.called)
 def test_grounded(self):
  a=c.collect("como melhorar contrato API e treinamento?",active_model="deephat",snapshot_fn=lambda:self.d,reference_fn=self.refs)
  self.assertIn("contrato",a["context"]);self.assertIn("32/45",a["context"]);self.assertIn("Referência",a["context"]);self.assertIn("deephat",a["context"])
  for forbidden in ("RESPOSTA_SECRETA_DA_PROVA","RAW_PRIVATE_CODE","DO_NOT_SEE","RAW_LOG"):self.assertNotIn(forbidden,a["context"])
 def test_bound(self):
  a=c.collect("treinamento memória resultado",history_chars=8500,snapshot_fn=lambda:self.d,reference_fn=self.refs);self.assertLessEqual(len(a["context"]),700)
 def test_target_opt_in(self):
  a=c.collect("analise o módulo",target_summary={"inventario":"interface","modulos":[{"arquivo":"foo.py","extensao":"python","simbolos":["somar"],"raw":"PRIVATE"}]},snapshot_fn=lambda:self.d,reference_fn=self.refs)
  self.assertIn("Diagnóstico do alvo autorizado",a["context"]);self.assertIn("foo.py",a["context"]);self.assertNotIn("PRIVATE",a["context"])
 def test_source_unavailable(self):
  f=Mock(side_effect=OSError("unavailable"));a=c.collect("Como funciona o motor?",snapshot_fn=f,reference_fn=f);self.assertEqual(a["context"],"")
 def test_secret_redaction(self):
  v="sk-"+"a"*40;self.assertNotIn(v,c.text(v))
if __name__=="__main__":unittest.main(verbosity=2)


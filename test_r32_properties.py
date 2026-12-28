import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent/'vendor-python'))
from hypothesis import given,settings,strategies as st
from operator_policy import validate_proposal
import json
@settings(max_examples=100,database=None,deadline=None)
@given(st.text(min_size=1,max_size=20),st.text(min_size=1,max_size=20))
def test_action_proposal(a,b):
 rows=[{'id':a,'acao_disponivel':True}]
 assert validate_proposal(json.dumps({'control_id':a}),rows)==rows[0]
 if b!=a:
  try:validate_proposal(json.dumps({'control_id':b}),rows)
  except ValueError:pass
  else:raise AssertionError('Unknown ID accepted')
 try:validate_proposal('{"control_id":null,"control_id":null}',rows)
 except ValueError:pass
 else:raise AssertionError('Duplicate keys accepted')
if __name__=='__main__':test_action_proposal();print('100 property cases passed')

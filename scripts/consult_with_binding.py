"""Explicit CLI switch; the existing UI/native app remains unchanged."""
from pathlib import Path
import sys,argparse,json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from langchain_core.messages import HumanMessage
from src.optional_binding_graph import build_app
from reports.condition_graph_v1.natural.runtime import MODES

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8');p=argparse.ArgumentParser()
    p.add_argument('--binding-mode',choices=MODES,default='native');p.add_argument('--question',required=True);p.add_argument('--trace',action='store_true');a=p.parse_args()
    result=build_app(a.binding_mode).invoke({'messages':[HumanMessage(content=a.question)]})
    print(result['messages'][-1].content)
    if a.trace:print(json.dumps(result.get('binding_diagnostics',{'mode':'native'}),ensure_ascii=False,indent=2))

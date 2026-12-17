"""Optional fragment planner CLI; default --mode native."""
from pathlib import Path
import sys,json,argparse
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.fragment_binding_graph import build_app
from reports.condition_fragments_v1.core import MODES
from langchain_core.messages import HumanMessage
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--mode',choices=['native',*MODES],default='native');ap.add_argument('--question',required=True);ap.add_argument('--trace',action='store_true');a=ap.parse_args()
    result=build_app(a.mode).invoke(dict(messages=[HumanMessage(content=a.question)]));print(result['messages'][-1].content)
    if a.trace:print(json.dumps(result.get('fragment_diagnostics',{}),ensure_ascii=False,indent=2))

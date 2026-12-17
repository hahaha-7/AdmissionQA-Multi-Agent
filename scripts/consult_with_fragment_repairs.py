from pathlib import Path
import sys,argparse,json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.fragment_repair_graph import build_app
from langchain_core.messages import HumanMessage
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--enable-repairs',action='store_true');ap.add_argument('--question',required=True);ap.add_argument('--trace',action='store_true');a=ap.parse_args();r=build_app(a.enable_repairs).invoke(dict(messages=[HumanMessage(content=a.question)]));print(r['messages'][-1].content)
    if a.trace:print(json.dumps(r.get('repair_diagnostics',{}),ensure_ascii=False,indent=2))

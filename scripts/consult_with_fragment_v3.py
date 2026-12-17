"""Explicit repair entry. Default still invokes the original native app."""
from pathlib import Path
import sys,argparse,json
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--enable-v3',action='store_true');ap.add_argument('--question',required=True);ap.add_argument('--trace',action='store_true');a=ap.parse_args()
    if a.enable_v3:
        from reports.condition_fragments_v3.adapter import plan
        from verify_phase4_tasks import execute_native
        result=plan(a.question);execution=execute_native(result['state'],a.question);print(execution['answer'])
        if a.trace:print(json.dumps(result['diagnostics'],ensure_ascii=False,indent=2))
    else:
        from src.graph import app
        from langchain_core.messages import HumanMessage
        print(app.invoke(dict(messages=[HumanMessage(content=a.question)]))['messages'][-1].content)

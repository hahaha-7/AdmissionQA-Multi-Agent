"""Replay saved model outputs; records are NOT new raw-query model predictions."""
from pathlib import Path
import sys,json,contextlib,io,hashlib
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from unittest.mock import patch
from langchain_core.messages import AIMessage
from reports.condition_fragments_v4 import upstream,adapter
from reports.condition_fragments_v3 import fallback
from reports.condition_fragments_v2.evaluation import score
from verify_phase4_tasks import execute_native
OUT=ROOT/'reports/fragment_occurrence_replay_20261211_01';OLD=ROOT/'reports/fragment_repairs_20261211_03';DATA=ROOT/'reports/fragment_validation_20261210_01/data'
def lines(p):return [json.loads(s) for s in p.read_text(encoding='utf-8').splitlines()]
def main():
    OUT.mkdir(exist_ok=True);calls=lines(OLD/'model_calls.jsonl');qs=lines(DATA/'inputs.jsonl');refs={r['id']:r for r in lines(DATA/'references.jsonl')};predictions=[];scored=[]
    class Replay:
        def __init__(self,rows,name,model):self.rows=[r for r in rows if any(c['name']==name for c in r.get('tool_calls',[]))];self.name=name;self.model=model;self.i=0
        def invoke(self,args):
            if self.i>=len(self.rows):raise RuntimeError('no recorded compatible model response; requires fresh execution')
            row=self.rows[self.i];self.i+=1;toolcalls=row['tool_calls'];parsed=self.model.model_validate(next(c['args'] for c in toolcalls if c['name']==self.name));return dict(parsed=parsed,raw=AIMessage(content='',tool_calls=toolcalls))
    for q in qs:
        cs=[r for r in calls if r['id']==q['id']];a=Replay(cs,'Frame',upstream.Frame);b=Replay(cs,'Plan',fallback.Plan)
        try:
            with patch.object(upstream,'CHAIN',a),patch.object(fallback,'CHAIN',b),contextlib.redirect_stdout(io.StringIO()):result=adapter.plan(q['question']);execution=execute_native(result['state'],q['question'])
            row=dict(id=q['id'],result=result,execution=execution,status='complete',frame_responses_consumed=a.i,native_responses_consumed=b.i);predictions.append(row)
        except Exception as exc:predictions.append(dict(id=q['id'],status='requires_fresh_execution',error=str(exc)))
    with (OUT/'predictions.jsonl').open('x',encoding='utf-8') as f:
        for row in predictions:f.write(json.dumps(row,ensure_ascii=False)+'\n')
    for row in predictions:
        s=score(row['result']['state'],row['execution'],refs[row['id']]) if row['status']=='complete' else {'business_correct':False};scored.append(dict(id=row['id'],**s))
    eligible=[s for s in scored if s['id']!='FC028'];report=dict(n=47,complete=sum(s['business_correct'] for s in eligible),failures=[s['id'] for s in eligible if not s['business_correct']],API_calls=0,source='Saved model response replay, no new extraction or independent test. Source-index normalization amended; original _03 results preserved.',human_verified=0,per_case=scored)
    (OUT/'evaluation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({k:v for k,v in report.items() if k!='per_case'},ensure_ascii=False))
if __name__=='__main__':main()

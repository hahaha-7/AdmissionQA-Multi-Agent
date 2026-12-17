"""Reproduce the saved-response historical48 local-repair comparison, no API."""
import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import run_local_plan_repair as r
import run_condition_followup as prior
from reports.local_plan_repair_v1 import repair
from reports.condition_fragments_v1.core import infer
from reports.condition_fragments_v1.adapter import to_contracts
from reports.condition_graph_v1.natural.metrics import score
def main():
    r.verify();base=r.ROOT/'reports/condition_followup_20261211_01';rows=[]
    for split in ['development','frozen_expression_check']:
        qs={q['id']:q for q in r.util.lines(base/(split+'_inputs.jsonl'))};refs={x['id']:x for x in r.util.lines(base/(split+'_references.jsonl'))};calls=r.util.lines(base/(split+'_live/model_calls.jsonl'))
        for p in r.util.lines(base/(split+'_live/predictions.jsonl')):
            id=p['id'];old=p['modes']['proposed'];state=old['state'];notes=[];failure=None
            try:
                fixed=repair(qs[id]['question'],r.raw_frame(calls,id));state=to_contracts(fixed['graph'],infer(fixed['graph']));notes=fixed['audit']
            except ValueError as exc:failure=str(exc)
            biz=prior.expected_business(refs[id]);result=r.evaluate_state(state,qs[id]['question'],refs[id],biz);rows.append(dict(id=id,old=score(old['state'],old['execution'],biz),new=result['business'],binding=result['binding'],notes=notes,retained_old_on_failure=failure))
    saved=r.util.lines(r.OUT/'prior48_regression.jsonl');assert json.loads(json.dumps(rows,ensure_ascii=False))==saved,'historical replay differs'
    print('historical48 saved-response comparison reproduced without API calls')
if __name__=='__main__':main()

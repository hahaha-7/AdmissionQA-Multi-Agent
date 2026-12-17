"""Fixed-proposal diagnostics, not model accuracy or formal ablation."""
from pathlib import Path
import sys,json,importlib.util,io,contextlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.task_contract import compile_plan
from src.evidence_gateway import get_evidence_gateway,file_sha
from src.nodes.data_analyst import sql_executor_node
from src.nodes.contract_guard import contract_guard_node
from src.nodes.rag_expert import rag_expert_node
P=Path(__file__).resolve().parents[1];R=P/'reports/phase2_followup_20261210_01'
def lines(p):return [json.loads(s) for s in p.read_text(encoding='utf-8').splitlines()]
def run():
    old_file=R/'source_v1/src/task_contract.py'
    protocol=json.loads((R/'run/pilot_protocol.json').read_text(encoding='utf-8'))
    assert file_sha(old_file)==protocol['source_sha256'][str(P/'src/task_contract.py')]
    spec=importlib.util.spec_from_file_location('phase2_previous_contract',old_file);old=importlib.util.module_from_spec(spec)
    sys.modules[spec.name]=old;spec.loader.exec_module(old)
    row=next(r for r in lines(R/'run/planner_runs.jsonl') if r['id']=='B18-09')
    proposal=row['planning_validation']['initial_proposal'];g=get_evidence_gateway()
    majors={f.get('major_norm') for f in g.facts.values() if f.get('major_norm')}
    provinces={f.get('province') for f in g.facts.values() if f.get('province')}
    before=old.compile_plan(row['question'],proposal,majors,provinces);after=compile_plan(row['question'],proposal,majors,provinces)
    b=[c for c in before['cards'].values() if c['target']=='major_profile'];a=[c for c in after['cards'].values() if c['target']=='major_profile']
    assert b and all(c['channel']=='guard' for c in b)
    assert a and all(c['channel']=='text' and c['scope']==dict(major='计算机科学与技术') for c in a)
    profile=dict(same_proposal=True,source= str(R/'run/planner_runs.jsonl'),
        before_statuses=[c['status'] for c in b],after_statuses=[c['status'] for c in a],
        after_bindings=[c['contextual_binding'] for c in a])
    base=P/'reports/task_contract_phase2_20261210/phase2-contract-20261210-04'
    call=next(c for c in lines(base/'planner_model_calls.jsonl') if c['id']=='B18-13')
    assert len(call['tool_calls'])==1
    question=next(r['question'] for r in lines(base/'planner_runs.jsonl') if r['id']=='B18-13')
    c=compile_plan(question,call['tool_calls'][0]['args'],majors,provinces)
    def replay(cache):
        st=dict(plan=list(c['plan']),plan_task_ids=list(c['plan_task_ids']),task_contracts=c['cards'],tool_evidence=[],contract_outcomes=[],past_steps=[])
        actual=0;records=[]
        while st['plan']:
            card=st['task_contracts'][st['plan_task_ids'][0]]
            dispatch=st if cache else dict(st,tool_evidence=[])
            if card['channel']=='sql':update=sql_executor_node(dispatch)
            elif card['channel']=='guard':update=contract_guard_node(st)
            else:raise ValueError('unexpected diagnostic route')
            if update.get('tool_evidence'):
                actual+=1;records.extend((r['fact_id'],r['min_score']) for r in update['tool_evidence'][0]['records'])
            for key,value in update.items():
                if key in {'tool_evidence','contract_outcomes','past_steps'}:st[key].extend(value)
                else:st[key]=value
        return dict(actual_SQL_calls=actual,unique_record_values=sorted(set(records)),all_outcomes=len(st['contract_outcomes']),
            reused_outcomes=sum(o['action']=='evidence_reused' for o in st['contract_outcomes']))
    with contextlib.redirect_stdout(io.StringIO()):uncached=replay(False);cached=replay(True)
    assert uncached['actual_SQL_calls']==4 and cached['actual_SQL_calls']==2
    assert uncached['unique_record_values']==cached['unique_record_values'] and uncached['all_outcomes']==cached['all_outcomes']
    result=dict(status='fixed_proposal_diagnostics_passed',LLM_calls=0,shared_profile=profile,uncached=uncached,cached=cached,
        interpretation='Same saved proposals; deterministic implementation diagnostics, not end-to-end method superiority or independent-test results.')
    with (R/'fixed_proposal_diagnostics.json').open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(status=result['status'],shared_profile_before=profile['before_statuses'],shared_profile_after=profile['after_statuses'],SQL_calls_before=4,SQL_calls_after=2,records_unchanged=True),ensure_ascii=False))
if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8');run()

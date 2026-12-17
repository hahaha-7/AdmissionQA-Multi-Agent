"""Freeze and replay saved model plans through native tools and adjudication.

AI development plans and labeled controlled fixtures, never human evaluations.
No model calls; no official DB modifications; no final-answer accuracy claim.
"""
from pathlib import Path
import sys,json,argparse,contextlib,io
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from src.evidence_gateway import file_sha,DEFAULT_DB,get_evidence_gateway
from src.evidence_adjudication import get_evidence_service,render_decision
from src.nodes.data_analyst import sql_generator_node,sql_executor_node
from src.nodes.rag_expert import rag_expert_node
from src.nodes.contract_guard import contract_guard_node
from src.nodes.synthesizer import synthesizer_node
from src.nodes.router import task_router
from src.task_contract import active_card
from phase3_controlled_fixtures import controlled_service,controlled_fixture
P=Path(__file__).resolve().parents[1];R=P/'reports/phase3_evidence_20261210_01'
INPUT=P/'reports/phase2_followup_20261210_01/regression_v2/run/planner_runs.jsonl'
FIXTURES={'B18-16':'same_scope_conflict','B18-17':'unknown_province','B18-18':'certified_correction'}
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def write(p,data):
    with p.open('x',encoding='utf-8') as f:json.dump(data,f,ensure_ascii=False,indent=2)
def prepare():
    files=[P/'src/evidence_adjudication.py',P/'src/evidence_gateway.py',P/'src/nodes/evidence_review.py',P/'src/nodes/contract_guard.py',
        P/'src/nodes/rag_expert.py',P/'src/nodes/synthesizer.py',P/'src/nodes/data_analyst.py',P/'src/task_contract.py',P/'src/state.py',
        P/'scripts/phase3_controlled_fixtures.py',Path(__file__),P/'tests/test_evidence_phase3.py',P/'src/nodes/planner.py',P/'src/nodes/router.py',P/'src/graph.py',
        P/'experiments/admissions_qa/algorithm/conflict_resolver.py']
    write(R/'protocol.json',dict(status='saved_AI_plan_replay_and_controlled_fixtures',source_sha256={str(p):file_sha(p) for p in files},
        input_path=str(INPUT),input_sha256=file_sha(INPUT),database_sha256=file_sha(DEFAULT_DB),LLM_calls_budget=0,
        independent_test=False,human_verified_questions=0,controlled_cases=FIXTURES,
        declared_checks=['B18-13 year scope_difference','B18-14 subject scope_difference','B18-15 policy years preserve fees',
            'B18-16 unresolved same-scope controlled conflict','B18-17 metadata unknown, no user-province clarification',
            'B18-18 certified controlled correction selected','B18-09 exact profile with historical date',
            'B18-08 correct year policy retrieval','all controlled replies explicitly labeled']))
    write(R/'controlled_fixtures.json',{case:controlled_fixture(name) for case,name in FIXTURES.items()})
def run():
    protocol=read(R/'protocol.json');assert file_sha(INPUT)==protocol['input_sha256']
    assert all(file_sha(Path(p))==h for p,h in protocol['source_sha256'].items())
    rows=[json.loads(line) for line in INPUT.read_text(encoding='utf-8').splitlines()];results=[]
    for row in rows:
        service=controlled_service(FIXTURES[row['id']]) if row['id'] in FIXTURES else get_evidence_service()
        state=dict(row,past_steps=[],tool_evidence=[],contract_outcomes=[],evidence_decisions=[]);trace=[]
        with contextlib.ExitStack() as stack,contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
            for module in ['evidence_review','rag_expert','synthesizer']:stack.enter_context(patch('src.nodes.'+module+'.get_evidence_service',return_value=service))
            while state['plan']:
                if len(trace)>=60:raise ValueError('unexpected loop')
                card=active_card(state);route=task_router(state)
                if route=='data_analyst':state.update(sql_generator_node(state));update=sql_executor_node(state)
                elif route=='rag_agent':update=rag_expert_node(state)
                elif route=='contract_guard':update=contract_guard_node(state)
                else:raise ValueError('unexpected route '+route)
                trace.append(dict(contract_id=card['id'],route=route,source_text=card['source_text'],outcomes=update.get('contract_outcomes',[]),
                    tool_evidence=update.get('tool_evidence',[])))
                for key,value in update.items():
                    if key in {'past_steps','tool_evidence','contract_outcomes','evidence_decisions'}:state[key].extend(value)
                    else:state[key]=value
            final=synthesizer_node(state);state['evidence_decisions'].extend(final.get('evidence_decisions',[]))
        result=dict(id=row['id'],controlled=row['id'] in FIXTURES,question=row['question'],decisions=state['evidence_decisions'],
            contract_outcomes=state['contract_outcomes'],tool_evidence=state['tool_evidence'],trace=trace,answer=final['messages'][0].content)
        results.append(result)
        print(json.dumps(dict(id=row['id'],decisions=[d['status'] for d in result['decisions']],controlled=result['controlled']),ensure_ascii=False),flush=True)
    with (R/'business_replay.jsonl').open('x',encoding='utf-8') as f:
        for r in results:f.write(json.dumps(r,ensure_ascii=False)+'\n')
    byid={r['id']:r for r in results}
    def decisions(id):return byid[id]['decisions']
    checks=dict(year_difference=any(d['status']=='scope_difference' for d in decisions('B18-13')),
        subject_difference=any(d['status']=='scope_difference' for d in decisions('B18-14')),
        policy_year_difference=any(d['status']=='scope_difference' for d in decisions('B18-15')),
        controlled_conflict=any(d['status']=='unresolved_conflict' for d in decisions('B18-16')),
        evidence_metadata_unknown=any(d['status']=='unresolved_metadata' for d in decisions('B18-17')) and not any('province' in d.get('missing_fields',[]) for d in decisions('B18-17')),
        controlled_correction=any(d.get('resolution',{}).get('assertion',{}).get('value')=='490' and d['decision']=='adopt' for d in decisions('B18-18')),
        correct_profile=any('professional_i25800:F001' in d['selected_ids'] for d in decisions('B18-09')),
        policy_year_retrieval=any('charter_2026:F008' in d['selected_ids'] for d in decisions('B18-08')),
        controlled_output_labeled=all('受控' in byid[id]['answer'] for id in FIXTURES))
    assert file_sha(DEFAULT_DB)==protocol['database_sha256']
    assert all(file_sha(Path(p))==h for p,h in protocol['source_sha256'].items())
    report=dict(status='business_replay_complete',cases=30,unaltered_official_context_cases=27,controlled_cases=3,checks=checks,checks_passed=sum(checks.values()),
        LLM_calls=0,new_training=0,official_database_unchanged=True,independent_test=False,human_verified_questions=0,
        input_is_saved_AI_plans=True,end_to_end_model_accuracy_evaluated=False,
        unresolved_by_case={r['id']:[d['status'] for d in r['decisions'] if d['decision']=='unresolved'] for r in results if any(d['decision']=='unresolved' for d in r['decisions'])},
        non_adjudicated_guard_outcomes={r['id']:[o for o in r['contract_outcomes'] if o.get('action') in {'clarify','review'} and o['contract_id'] not in {d['contract_id'] for d in r['decisions']}] for r in results
            if any(o.get('action') in {'clarify','review'} and o['contract_id'] not in {d['contract_id'] for d in r['decisions']} for o in r['contract_outcomes'])},
        interpretation='Rule/integration checks on archived AI development plans. Controlled conflicts do not establish real official contradictions; general textual contradiction detection is not implemented.')
    write(R/'business_replay_report.json',report);print(json.dumps(report,ensure_ascii=False))

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8');a=argparse.ArgumentParser();a.add_argument('mode',choices=['prepare','run']);args=a.parse_args()
    prepare() if args.mode=='prepare' else run()

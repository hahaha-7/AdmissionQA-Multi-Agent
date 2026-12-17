"""Frozen planner-only development pilot. AI references, not answer accuracy."""
from pathlib import Path
import argparse,json,sys,time,contextlib,io
PROJECT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(PROJECT))
from src.evidence_gateway import file_sha

def read(p):return json.loads(p.read_text(encoding='utf-8'))
def write(p,v):
    with p.open('x',encoding='utf-8') as f:json.dump(v,f,ensure_ascii=False,indent=2);f.write('\n')

def prepare(cases,out):
    if (out/'pilot_protocol.json').exists():raise ValueError('refusing overwrite')
    n=len((cases/'inputs.jsonl').read_text(encoding='utf-8').splitlines())
    files=[PROJECT/'src/task_contract.py',PROJECT/'src/nodes/planner.py',PROJECT/'src/nodes/contract_guard.py',PROJECT/'src/nodes/router.py',
        PROJECT/'src/nodes/data_analyst.py',PROJECT/'src/nodes/rag_expert.py',PROJECT/'src/nodes/synthesizer.py',PROJECT/'src/state.py',PROJECT/'src/graph.py',
        PROJECT/'src/evidence_gateway.py',PROJECT/'scripts/replay_task_contract_phase2.py',Path(__file__)]
    write(out/'pilot_protocol.json',dict(status='phase2_planner_only_seen_AI_business_cases',cases_dir=str(cases),
        inputs_sha256=file_sha(cases/'inputs.jsonl'),source_sha256={str(p):file_sha(p) for p in files},
        case_count=n,request_budget=2*n,requests_per_case_maximum=2,requested_model='deepseek-v4-pro',temperature=0,max_retries=0,
        SQL_or_text_tools_executed_in_pilot=False,answer_accuracy_reported=False,human_verified_questions=0,independent_test=False,
        subject_check_normalization='历史类/历史及物理类/物理视为相同科类，仅评价时去除后缀类；原文契约保留原值',
        targeted_checks=dict(B18_13='two_query_years',B18_11='two_query_majors',B18_14='two_subject_tracks',
            B18_04='province_clarification',B18_05='no_negated_SQL_request',B18_06='policy_mechanism_not_numeric_plan',B18_17='evidence_review_not_missing_user_province')))

def run(out):
    if (out/'planner_runs.jsonl').exists():raise ValueError('refusing overwrite')
    protocol=read(out/'pilot_protocol.json');cases=Path(protocol['cases_dir'])
    assert all(file_sha(Path(p))==h for p,h in protocol['source_sha256'].items())
    assert file_sha(cases/'inputs.jsonl')==protocol['inputs_sha256']
    from langchain_core.callbacks import BaseCallbackHandler
    from langchain_core.messages import HumanMessage
    from src.nodes import planner
    from src.utils.llm import llm
    assert llm.model_name==protocol['requested_model'] and llm.max_retries==0
    calls=[];current={};fatal=[]
    class Tracker(BaseCallbackHandler):
        raise_error=True
        def on_chat_model_start(self,serialized,messages,*,run_id,**kwargs):
            if len(calls)>=protocol['request_budget'] or sum(c['id']==current['id'] for c in calls)>=2:raise RuntimeError('frozen request budget')
            calls.append(dict(id=current['id'],run_id=str(run_id),started=time.time(),requested_model=llm.model_name))
        def on_llm_end(self,response,*,run_id,**kwargs):
            r=next(r for r in reversed(calls) if r['run_id']==str(run_id));m=response.generations[0][0].message
            r.update(success=True,wall_seconds=time.time()-r.pop('started'),response_text=m.content,tool_calls=m.tool_calls,
                finish_reason=m.response_metadata.get('finish_reason'),usage=m.usage_metadata)
        def on_llm_error(self,error,*,run_id,**kwargs):
            safe=dict(error_type=type(error).__name__,http_status=getattr(error,'status_code',None));fatal.append(safe)
            next(r for r in reversed(calls) if r['run_id']==str(run_id)).update(success=False,**safe)
    planner.planner_chain=planner.planner_chain.with_config(dict(callbacks=[Tracker()]))
    results=[]
    with (out/'planner_runs.jsonl').open('x',encoding='utf-8') as f,(out/'planner_model_calls.jsonl').open('x',encoding='utf-8') as cf:
        last=0
        for line in (cases/'inputs.jsonl').read_text(encoding='utf-8').splitlines():
            q=json.loads(line);current['id']=q['id']
            with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
                result=planner.planner_node(dict(messages=[HumanMessage(content=q['question'])]))
            row=dict(id=q['id'],question=q['question'],**result);results.append(row);f.write(json.dumps(row,ensure_ascii=False)+'\n');f.flush()
            for r in calls[last:]:cf.write(json.dumps(r,ensure_ascii=False)+'\n')
            cf.flush();last=len(calls)
            print(json.dumps(dict(case=q['id'],cards=len(result['task_contracts']),statuses=[c['status'] for c in result['task_contracts'].values()]),ensure_ascii=False),flush=True)
            if fatal:break
    assert all(file_sha(Path(p))==h for p,h in protocol['source_sha256'].items())
    lookup={r['id']:r for r in results}
    def cards(id):return list(lookup.get(id,{}).get('task_contracts',{}).values())
    def values(id,field):return {c['scope'][field] for c in cards(id) if c['channel']=='sql' and field in c['scope']}
    checks=dict(
        two_query_years=values('B18-13','year')=={'2024','2025'},
        two_query_majors=values('B18-11','major')=={'英语','工商管理'},
        two_subject_tracks={v.removesuffix('类') for v in values('B18-14','subject_track')}=={'历史','物理'},
        province_clarification=any(c['status']=='needs_clarification' and c['missing_fields']==['province'] for c in cards('B18-04')),
        no_negated_SQL_request=bool(cards('B18-05')) and not any(c['channel']=='sql' for c in cards('B18-05')),
        policy_mechanism_not_numeric_plan=any(c['channel']=='text' and c['target']=='policy' for c in cards('B18-06')) and not any(c['channel']=='sql' for c in cards('B18-06')),
        evidence_review_not_missing_user_province=any(c['target']=='evidence_review' and c['status']=='needs_review' and not c['missing_fields'] for c in cards('B18-17')))
    checks['shared_major_profile_ready']=any(c['target']=='major_profile' and c['channel']=='text' and c['scope'].get('major')=='计算机科学与技术' for c in cards('B18-09'))
    report=dict(status='planner_pilot_complete' if len(results)==protocol.get('case_count',18) and not fatal else 'stopped_on_transport_failure',
        cases_completed=len(results),model_calls=len(calls),fatal_errors=fatal,targeted_checks=checks,
        repaired_cases=[r['id'] for r in results if r.get('planning_validation',{}).get('repair_attempted')],
        repair_accepted_cases=[r['id'] for r in results if r.get('planning_validation',{}).get('repair_accepted')],
        remaining_grounding_issue_cases=[r['id'] for r in results if r.get('planning_validation',{}).get('remaining_issues')],
        schema_fallback_cases=[r['id'] for r in results if any('proposal_validation_failed:' in issue for c in r['task_contracts'].values() for issue in c['issues'])],
        result_scope='planner_and_contract_behavior_only_not_answer_accuracy',human_verified_questions=0,independent_test=False)
    write(out/'pilot_report.json',report);print(json.dumps(report,ensure_ascii=False))

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8');p=argparse.ArgumentParser();p.add_argument('mode',choices=['prepare','run']);p.add_argument('--output-dir',type=Path,required=True);p.add_argument('--cases-dir',type=Path)
    a=p.parse_args()
    if a.mode=='prepare':prepare(a.cases_dir.resolve(),a.output_dir.resolve())
    else:run(a.output_dir.resolve())

"""Finite-budget, append-only baseline validation before new algorithm experiments."""
from pathlib import Path
import sys,json,random,hashlib,re,time,io,contextlib,platform
sys.path.insert(0,str(Path(__file__).resolve().parents[1]));sys.path.insert(0,str(Path(__file__).resolve().parent))
from collections import Counter
from copy import deepcopy
from src.evidence_gateway import get_evidence_gateway,file_sha,DEFAULT_DB
from src.evidence_adjudication import EvidenceService,canon
from phase4_comparison import CandidateView,run_variant,score_decision,aggregate
from readiness_metrics import native_score,reader_score
from readiness_data import cases
from verify_phase4_tasks import execute_native
P=Path(__file__).resolve().parents[1];O=P/'reports/baseline_readiness_20261210_01';OLD=P/'reports/phase4_validation_20261210_01'
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def lines(p):return [json.loads(x) for x in p.read_text(encoding='utf-8').splitlines() if x.strip()]
def write(p,v):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:json.dump(v,f,ensure_ascii=False,indent=2)
def jl(p,rows):
    with p.open('x',encoding='utf-8') as f:
        for row in rows:f.write(json.dumps(row,ensure_ascii=False)+'\n')

READER='''你是高校招生资料阅读器。只用给定证据回答；所有方法使用同一指令。
返回一个纯JSON对象：{"action":"answer|clarify|unresolved","claims":[{"task":"任务id","value":null,"unit":null,"evidence_ids":["E01"],"quote":"证据text中的逐字原文"}],"clarification_fields":[],"answer":"中文回答"}。
按每个任务分别给claim。数值用value返回，最低分单位为分，计划人数为人；预留比例上限用数值及%（保留不超过的含义）；住宿费单位统一元/生/学年。非数值解释的value、unit为null。每个claim引用正确证据并给非空逐字quote，不得引用无关条款凑完整性。
只能采用与所问年度、省份、科类、专业等条件相符的证据。证据缺少关键范围，不代表无限适用，不能要求用户补充证据本应自带的省份。用户查询缺条件时，action=clarify并点名缺失字段；证据范围不明或同口径同级数值矛盾时action=unresolved，不给唯一数字。来源登记中已授权、同主体同范围的supersede更正可以取代旧值；发布时间较晚单独不构成更正。
program_constraints如提供则须遵守，但不能凭它补造未提供证据。source.url仅用于溯源，不用于猜测测试情形。发布日不是招生年度，快照不保证现行有效性。'''

def prepare():
    for sub in ['cases','results','frozen_source']:(O/sub).mkdir(exist_ok=True)
    allcases=cases();inputs=[];refs=[]
    for row in allcases:
        inputs.append({k:v for k,v in row.items() if k not in {'reference','decision_reference','scenario'}})
        refs.append(dict(id=row['id'],panel=row['panel'],split=row['split'],reference=row['reference'],decision_reference=row.get('decision_reference'),scenario=row.get('scenario'),source='AI_provisional_not_human'))
    jl(O/'cases/inputs.jsonl',inputs);jl(O/'cases/references.jsonl',refs)
    gen=[];gre=[];g=get_evidence_gateway()
    for row in [r for r in allcases if r['panel']=='knowledge']:
        if int(row['id'][1:])-20 not in [1,3,4,6,8,9,13,14]:continue
        reference=dict(action='answer',tasks=[])
        for task,item in zip(row['oracle_tasks'],row['reference']['tasks']):
            fid=item['required_ids'][0];fact=g.facts[fid];value=None;unit=None;kind=fact['kind']
            if kind in {'score','plan'}:value=fact['min_score' if kind=='score' else 'planned_count'];unit='分' if kind=='score' else '人'
            elif kind=='charter_clause':
                text=re.sub(r'\s+','',fact['text'])
                if '预留计划' in text:
                    m=re.search(r'(?:不超过|不得超过)[^。；]*?(\d+(?:\.\d+)?)%',text)
                    if m:value=m[1];unit='%'
                if '住宿费' in text:
                    m=re.search(r'住宿费(?:标准)?为(\d+(?:\.\d+)?)元',text)
                    if m:value=m[1];unit='元/生/学年'
            reference['tasks'].append(dict(id=task['id'],kind=kind,scope=item['scope'],allowed_ids=item['required_ids'],value=value,unit=unit))
        gen.append(dict(id=row['id'],question=row['question'],tasks=row['oracle_tasks'],fixture=None,inventory_ids=None,controlled=False));gre.append(dict(id=row['id'],**reference))
    control=[r for r in allcases if r['panel']=='conflict' and r['split']=='holdout'];anchor=control[0]['anchor_id']
    for family in ['same_scope_conflict','missing_province','certified_correction','missing_user_province']:
        row=next(r for r in control if r['anchor_id']==anchor and r['scenario']==family);gold=row['decision_reference'];ref=dict(id=row['id'],action={'adopt':'answer','clarify':'clarify','unresolved':'unresolved'}[gold['decision']],missing_fields=gold['missing_fields'],tasks=[])
        if gold['decision']=='adopt':ref['tasks']=[dict(id='numeric',kind='score' if row['target']=='admission_min' else 'plan',scope=row['scope'],allowed_ids=gold['allowed_evidence_ids'],value=gold['assertion']['value'],unit=gold['assertion']['unit'])]
        gen.append(dict(id=row['id'],question=row['question'],tasks=[dict(id='numeric',target=row['target'],scope=row['scope'])],fixture=row['fixture'],inventory_ids=row['inventory_ids'],controlled=True));gre.append(ref)
    assert len(gen)==12
    jl(O/'cases/generation_inputs.jsonl',gen);jl(O/'cases/generation_references.jsonl',gre)
    files=list((P/'src').rglob('*.py'))+[P/'scripts'/name for name in ['readiness_data.py','readiness_metrics.py','readiness_run.py','phase4_dataset.py','phase4_comparison.py','verify_phase4_tasks.py','revision_cycle.py']]+[P/'experiments/admissions_qa/algorithm/conflict_resolver.py']+list((P/'tests').glob('*.py'))
    from src.utils.llm import llm
    protocol=dict(status='frozen_development_readiness_not_publication_validation',date='2026-12-10',source_hashes={str(p.relative_to(P)):file_sha(p) for p in files},input_hashes={str(p.relative_to(O)):file_sha(p) for p in (O/'cases').iterdir()},database_sha256=file_sha(DEFAULT_DB),model=llm.model_name,temperature=0,max_retries=0,max_tokens=2048,maximum_calls=116,live_questions=40,live_calls_max=80,reader_calls=36,reader_prompt=READER,seed=20261210,splits={'development':12,'holdout':48},human_verified_questions=0,new_training=0,independent_test=False,predeclared_gates={'software_tests':'all_pass','known_two_regressions':'both_pass','previous_64_decisions':'all_strict_pass','frozen_data_metrics_and_method':'hash_verified','method_visible_scenario_hint_leak':'zero','holdout_task_binding_minimum':0.80,'holdout_controlled_wrong_adoptions':0,'result_accounting':'all_60_recorded_no_silent_drop'},gate_interpretation='Permission to start controlled algorithm experiments against a documented baseline; not a claim of human-validated accuracy, originality, or publication readiness.',limitations=['AI-authored references, small source snapshot, no independent human semantic evaluation.','New conflict anchors but reused known mutation taxonomy; not natural observed contradictions.','Common reader receives oracle subtasks, so planning is evaluated separately.','Holdout labels are known to the dataset author; held out from tuning, not a third-party blind test.'])
    write(O/'protocol.json',protocol)
    for path in files:
        dest=O/'frozen_source'/path.relative_to(P);dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(path.read_bytes())
    print(json.dumps(dict(status='frozen',counts=Counter((x['panel']+'_'+x['split']) for x in inputs),model=llm.model_name,maximum_calls=116),ensure_ascii=False))

def verify():
    p=read(O/'protocol.json');assert file_sha(DEFAULT_DB)==p['database_sha256']
    assert all(file_sha(P/k)==v for k,v in p['source_hashes'].items()),'source changed after freeze'
    assert all(file_sha(O/k)==v for k,v in p['input_hashes'].items()),'inputs/metrics/reference changed';return p

def make_context(case,config):
    g=get_evidence_gateway();s=EvidenceService(gateway=CandidateView(g,case['inventory_ids']) if case['inventory_ids'] else g,fixture=case['fixture']);ids=[];constraints=[]
    if config=='sparse_RAG':
        from revision_cycle import bm25_all
        ids=bm25_all(s,case['question'],10)
    else:
        for t in case['tasks']:
            scope=canon(t['scope']);numeric=t['target'] in {'admission_min','planned_count'}
            if config=='naive_dual':
                if numeric:
                    kind='score' if t['target']=='admission_min' else 'plan'
                    if not case['controlled'] and all(k in scope for k in ['year','province','subject_track','major']):ids.extend(e['evidence_id'] for e in g.lookup(kind,year=int(scope['year']),province=scope['province'],subject_track=scope['subject_track'],major=scope['major'])['evidence'])
                    elif all(k in scope for k in ['year','province','subject_track','major']):
                        for f in s.facts.values():
                            if f['kind']==kind and all(str(f.get({'year':'admission_year','major':'major_norm'}.get(k,k)))==str(v) for k,v in scope.items()):ids.append(f['id'])
                else:ids.extend(e['evidence_id'] for e in g.retrieve_text(t['source_text']+' '+scope.get('major',''),k=5)['evidence'])
            else:
                if numeric:d=s.resolve(t['target'],scope);pool=d.get('evidence',[])
                else:d,b=s.text(dict(t,question=t['source_text']));pool=b['evidence']
                ids.extend(e['evidence_id'] for e in pool);constraints.append(dict(task=t['id'],decision=d['decision'],status=d['status'],selected_ids=d['selected_ids'],missing_fields=d['missing_fields']))
    ids=list(dict.fromkeys(ids))[:10];mapping={fid:f'E{i:02d}' for i,fid in enumerate(ids,1)};evidence=[]
    for fid in ids:
        f=s.facts[fid];source=s.registry.get(f['source_id'],{});fields={k:f[k] for k in ['kind','admission_year','province','subject_track','major_norm','batch_raw','category_family','subject_req_raw','group_code','min_score','max_score','planned_count','title'] if f.get(k) is not None}
        evidence.append(dict(id=mapping[fid],fields=fields,text=(f.get('text') or json.dumps(fields,ensure_ascii=False))[:1100],source=dict(url=f['source_url'],published_date=f.get('published_date'),role=source.get('role'),issuer=source.get('issuer')),supersedes=[mapping[x] for x in f.get('supersedes',[]) if x in mapping],authorized_relations=[dict(relation=a,from_id=mapping[b],to_id=mapping[c]) for a,b,c in source.get('authorized_relations',[]) if b in mapping and c in mapping],current_effectiveness_verified=False))
    for c in constraints:c['selected_ids']=[mapping[x] for x in c['selected_ids'] if x in mapping]
    result=dict(question=case['question'],tasks=case['tasks'],evidence=evidence,program_constraints=constraints)
    serialized=json.dumps(result,ensure_ascii=False)
    for token in ['same_scope_conflict','missing_province','certified_correction','missing_user_province','D4-','phase4:','derived_from','allowed_evidence_ids','decision_reference']:
        assert token not in serialized,'method input leaks scenario/reference: '+token
    return result,mapping

def offline():
    verify();g=get_evidence_gateway();refs={r['id']:r for r in lines(O/'cases/references.jsonl')};runs=[]
    for r in lines(O/'cases/inputs.jsonl'):
        if r['panel']!='conflict':continue
        s=EvidenceService(gateway=CandidateView(g,r['inventory_ids']),fixture=r['fixture'])
        for config in ['full','four_field_latest','no_scope','no_source_priority','no_corrections','no_selection_guard','latest_on_conflict']:
            d=run_variant(s,r['target'],r['scope'],config);runs.append(dict(id=r['id'],config=config,split=r['split'],decision=d,score=score_decision(d,refs[r['id']]['decision_reference'])))
    jl(O/'results/conflict_runs.jsonl',runs)
    report={split:{c:aggregate([r for r in runs if r['config']==c and r['split']==split]) for c in ['full','four_field_latest','no_scope','no_source_priority','no_corrections','no_selection_guard','latest_on_conflict']} for split in ['development','holdout']}
    write(O/'results/conflict_report.json',report)
    # Recompile exactly the two old failed proposals, without any new API call.
    from src.task_contract import compile_plan
    prev=P/'reports/revision_cycle_20261210_01';saved=lines(prev/'results/fresh_runs.jsonl');calls=lines(prev/'results/fresh_model_calls.jsonl');reg=[]
    for id in ['N04','N10']:
        row=next(x for x in saved if x['id']==id);call=next(x for x in reversed(calls) if x['id']==id);args=call['tool_calls'][0]['args'];c=compile_plan(row['question'],args)
        with contextlib.redirect_stdout(io.StringIO()):execution=execute_native(dict(plan=c['plan'],plan_task_ids=c['plan_task_ids'],task_contracts=c['cards'],condition_scopes=c['scopes']),row['question'])
        reg.append(dict(id=id,compiled=c,execution=execution,passed=bool(execution['decisions']) and all(d['decision']=='adopt' for d in execution['decisions'])))
    jl(O/'results/known_regressions.jsonl',reg)
    oldrefs={x['id']:x['gold'] for x in lines(OLD/'cases/decision_references.jsonl')};oldpass=[]
    for row in lines(OLD/'cases/decision_inputs.jsonl'):
        d=EvidenceService(gateway=CandidateView(g,row['inventory_ids']),fixture=row['fixture']).resolve(row['target'],row['scope']);oldpass.append(dict(id=row['id'],score=score_decision(d,oldrefs[row['id']])))
    write(O/'results/old64_regression.json',dict(n=64,strict_correct=sum(x['score']['strict_correct'] for x in oldpass),rows=oldpass))
    # Validate all 36 payloads and scorer references before any reader prediction.
    contexts=[]
    for c in lines(O/'cases/generation_inputs.jsonl'):
        for config in ['sparse_RAG','naive_dual','revised']:
            ctx,mapping=make_context(c,config);contexts.append(dict(id=c['id'],config=config,context=ctx,id_mapping=mapping))
    jl(O/'cases/precomputed_reader_contexts.jsonl',contexts)
    # This derived-input manifest is fixed before predictions, append-only to the protocol.
    write(O/'reader_context_freeze.json',dict(sha256=file_sha(O/'cases/precomputed_reader_contexts.jsonl'),count=36,scenario_leaks=0,derived_before_predictions=True))
    print(json.dumps(dict(conflict=report['holdout']['full'],known_regressions=sum(x['passed'] for x in reg),old64_correct=sum(x['score']['strict_correct'] for x in oldpass),payloads=36,scenario_leaks=0),ensure_ascii=False));verify()

def live():
    proto=verify();from src.nodes import planner
    from src.utils.llm import llm
    from langchain_core.messages import HumanMessage
    from langchain_core.callbacks import BaseCallbackHandler
    current={};calls=[];fatal=[]
    class Tracker(BaseCallbackHandler):
        raise_error=True
        def on_chat_model_start(self,serialized,messages,*,run_id,**kwargs):
            if len(calls)>=80 or sum(c['id']==current['id'] for c in calls)>=2:raise RuntimeError('request budget')
            calls.append(dict(id=current['id'],run_id=str(run_id),start=time.time()))
        def on_llm_end(self,response,*,run_id,**kwargs):
            call=next(c for c in calls if c['run_id']==str(run_id));m=response.generations[0][0].message;call.update(seconds=time.time()-call.pop('start'),raw=m.content,tool_calls=m.tool_calls,usage=m.usage_metadata,reported_model=m.response_metadata.get('model_name'))
        def on_llm_error(self,error,*,run_id,**kwargs):fatal.append(dict(type=type(error).__name__,status=getattr(error,'status_code',None)))
    planner.planner_chain=planner.planner_chain.with_config(dict(callbacks=[Tracker()]));rows=[x for x in lines(O/'cases/inputs.jsonl') if x['panel']!='conflict'];random.Random(proto['seed']).shuffle(rows)
    with (O/'results/live_runs.jsonl').open('x',encoding='utf-8') as log,(O/'results/live_calls.jsonl').open('x',encoding='utf-8') as cf:
        count=0
        for row in rows:
            current['id']=row['id']
            with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
                compiled=planner.planner_node(dict(messages=[HumanMessage(content=row['question'])]));execution=execute_native(compiled,row['question'])
            result=dict(id=row['id'],panel=row['panel'],split=row['split'],compiled=compiled,execution=execution);log.write(json.dumps(result,ensure_ascii=False)+'\n');log.flush()
            for c in calls[count:]:cf.write(json.dumps(c,ensure_ascii=False)+'\n')
            cf.flush();count=len(calls);print(json.dumps(dict(id=row['id'],calls=sum(c['id']==row['id'] for c in calls),issues=compiled['planning_validation']['remaining_issues'])),flush=True)
            if fatal:break
    write(O/'results/live_status.json',dict(calls=len(calls),fatal=fatal,completed=sum(1 for _ in lines(O/'results/live_runs.jsonl'))));verify()

def reader():
    verify();freeze=read(O/'reader_context_freeze.json');assert file_sha(O/'cases/precomputed_reader_contexts.jsonl')==freeze['sha256']
    from src.utils.llm import llm
    from langchain_core.messages import SystemMessage,HumanMessage
    rows=lines(O/'cases/precomputed_reader_contexts.jsonl');random.Random(20261210).shuffle(rows)
    with (O/'results/reader_runs.jsonl').open('x',encoding='utf-8') as log:
        for row in rows:
            start=time.perf_counter()
            try:
                m=llm.invoke([SystemMessage(content=READER),HumanMessage(content=json.dumps(row['context'],ensure_ascii=False))]);result=dict(id=row['id'],config=row['config'],raw=m.content,seconds=time.perf_counter()-start,usage=m.usage_metadata,reported_model=m.response_metadata.get('model_name'))
                try:result['parsed']=json.loads(re.sub(r'^```(?:json)?\s*|\s*```$','',m.content.strip()))
                except Exception:result['parse_error']=True
            except Exception as exc:
                result=dict(id=row['id'],config=row['config'],error=dict(type=type(exc).__name__,status=getattr(exc,'status_code',None)));log.write(json.dumps(result,ensure_ascii=False)+'\n');log.flush();return
            log.write(json.dumps(result,ensure_ascii=False)+'\n');log.flush();print(json.dumps(dict(id=row['id'],config=row['config'],action=result.get('parsed',{}).get('action'))),flush=True)
    verify()

def analyze():
    verify();refs={r['id']:r for r in lines(O/'cases/references.jsonl')};scores=[]
    for row in lines(O/'results/live_runs.jsonl'):scores.append(dict(id=row['id'],panel=row['panel'],split=row['split'],**native_score(row['compiled'],row['execution'],refs[row['id']]['reference'])))
    jl(O/'results/live_scores.jsonl',scores);summary={}
    for split in ['development','holdout']:
        for panel in ['task','knowledge']:
            rs=[s for s in scores if s['split']==split and s['panel']==panel];tp=sum(s['binding_tp'] for s in rs);fp=sum(s['binding_fp'] for s in rs);fn=sum(s['binding_fn'] for s in rs)
            summary[panel+'_'+split]=dict(n=len(rs),binding_exact=sum(s['binding_exact'] for s in rs),business_correct=sum(s['business_correct'] for s in rs),binding_micro_F1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0,failures=[s['id'] for s in rs if not s['business_correct']])
    ctx={(r['id'],r['config']):r for r in lines(O/'cases/precomputed_reader_contexts.jsonl')};gold={r['id']:r for r in lines(O/'cases/generation_references.jsonl')};rr=[]
    for row in lines(O/'results/reader_runs.jsonl'):
        c=ctx[(row['id'],row['config'])];rr.append(dict(id=row['id'],config=row['config'],score=reader_score(row.get('parsed'),c['context'],c['id_mapping'],gold[row['id']])))
    jl(O/'results/reader_scores.jsonl',rr);reader_summary={c:dict(n=sum(r['config']==c for r in rr),correct=sum(r['score']['correct'] for r in rr if r['config']==c),unsupported_claims=sum(r['score']['unsupported'] for r in rr if r['config']==c),failures=[r['id'] for r in rr if r['config']==c and not r['score']['correct']]) for c in ['sparse_RAG','naive_dual','revised']}
    report=dict(live=summary,reader=reader_summary,conflict_holdout=read(O/'results/conflict_report.json')['holdout'],known_regressions=[r['passed'] for r in lines(O/'results/known_regressions.jsonl')],old64_strict=read(O/'results/old64_regression.json')['strict_correct'],API_calls=read(O/'results/live_status.json')['calls']+len(rr),live_fatal=read(O/'results/live_status.json')['fatal'],formal_human_validation=False)
    write(O/'results/report.json',report);print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=='__main__':sys.stdout.reconfigure(encoding='utf-8');globals()[sys.argv[1]]()

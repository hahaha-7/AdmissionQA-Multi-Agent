"""Frozen natural-question, common-extraction experiment. Never trains or edits native nodes."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
import argparse,json,hashlib,time,contextlib,io,statistics,collections,random,shutil
OUT=ROOT/'reports/natural_binding_20261210_01'
MODES=('strong_rule_global','greedy_same_heads','global_same_heads','global_structured')

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,x):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:json.dump(x,f,ensure_ascii=False,indent=2)
def lines(p):return [json.loads(s) for s in p.read_text(encoding='utf-8').splitlines() if s.strip()]
def jsonl(p,rows):
    with p.open('x',encoding='utf-8') as f:
        for r in rows:f.write(json.dumps(r,ensure_ascii=False)+'\n')

def prepare():
    from reports.condition_graph_v1.natural.data import build
    from reports.condition_graph_v1.natural.runtime import models
    from src.utils.llm import llm
    models();rows,refs=build();(OUT/'data').mkdir(parents=True,exist_ok=True)
    jsonl(OUT/'data/inputs.jsonl',rows);jsonl(OUT/'data/references.jsonl',refs)
    baseline=json.loads((ROOT/'reports/baseline_readiness_20261210_05/protocol.json').read_text(encoding='utf-8'))
    paths=list((ROOT/'reports/condition_graph_v1/natural').glob('*.py'))+[Path(__file__),ROOT/'src/optional_binding_graph.py',ROOT/'scripts/consult_with_binding.py']+list((ROOT/'tests').glob('test_natural_binding*.py'))
    paths+=list((ROOT/'reports/condition_graph_v1').glob('*.py'))+[ROOT/'reports/condition_graph_v1/reports/run_20261210_01/models.json']
    paths+=[OUT/'data/inputs.jsonl',OUT/'data/references.jsonl']
    frozen={str(p.relative_to(ROOT)):sha(p) for p in paths}
    for p in paths:
        dest=OUT/'frozen_source'/p.relative_to(ROOT);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dest)
    previous=[]
    for folder in ['reports/baseline_readiness_20261210_05/cases','reports/condition_graph_v1/reports/run_20261210_01/data']:
        for p in (ROOT/folder).glob('*inputs.jsonl'):
            previous.extend(lines(p))
    duplicates=[r['id'] for r in rows if r['question'] in {p.get('question') for p in previous}]
    if duplicates:raise ValueError('exact_prior_question_duplicates:'+str(duplicates))
    protocol=dict(date='2026-12-10',status='frozen_before_any_live_prediction',source_hashes=frozen,native_source_hashes=baseline['source_hashes'],database_sha256=baseline['database_sha256'],
        models_frozen=True,new_training=0,model=dict(requested_model=llm.model_name,temperature=llm.temperature,max_tokens=llm.max_tokens,max_retries=llm.max_retries),
        request_budget=192,per_question_frame_max=2,per_question_native_max=2,seed=0,secondary_seeds=[1,2],modes=MODES,
        question_count=len(rows),split_counts=dict(collections.Counter(r['split'] for r in rows)),human_verified_questions=0,
        design='One literal-validated actual LLM frame per question; all four methods receive identical upstream errors and candidate pools. Unsupported frames get ONE shared native fallback. No gold relations given. References only read by separate evaluation after saved predictions.',
        scorer='Programmatic task-scope multiset and source-ID/action consistency, not independently judged answer accuracy.',
        limitation='48 AI-authored source-linked questions; 12 development and 36 locked expression variants; no new human annotations, no real logs; evidence scopes reused. Cannot prove publication novelty or generalization.',
        candidates='Identical four-field candidates, exact joint search <=100000 products, literal local fields retained in null candidate for ALL methods. Strong rule uses explicit group domains and global constraints; ambiguity retains only literal local fields.',
        latency='Common extraction time + per-method binding and original tools; not concurrent service throughput. No final LLM generator is added.',
        questions_duplicate_of_checked_prior_inputs=duplicates,checked_prior_input_count=len(previous))
    write(OUT/'protocol.json',protocol);print(json.dumps(dict(prepared=len(rows),splits=protocol['split_counts'],model=protocol['model']),ensure_ascii=False))

def verify():
    p=json.loads((OUT/'protocol.json').read_text(encoding='utf-8'));changed=[]
    for rel,digest in dict(p['source_hashes'],**p['native_source_hashes']).items():
        if not (ROOT/rel).exists() or sha(ROOT/rel)!=digest:changed.append(rel)
    db=ROOT/'experiments/admissions_qa/evidence/official_knowledge.sqlite'
    if sha(db)!=p['database_sha256']:changed.append(str(db))
    if changed:raise ValueError('frozen_file_changed:'+str(changed))
    return p

def run():
    p=verify()
    from reports.condition_graph_v1.natural.upstream import extract_frame,FrameUnavailable
    from reports.condition_graph_v1.natural.runtime import bind_graph,to_contracts
    from src.nodes import planner
    from src.utils.llm import llm
    from langchain_core.callbacks import BaseCallbackHandler
    from langchain_core.messages import HumanMessage
    from verify_phase4_tasks import execute_native
    assert llm.model_name==p['model']['requested_model'] and llm.max_retries==0
    calls=[];fatal=[];current={};saved=0
    class Tracker(BaseCallbackHandler):
        raise_error=True
        def on_chat_model_start(self,serialized,messages,*,run_id,**kwargs):
            if len(calls)>=p['request_budget'] or sum(c['id']==current['id'] and c['stage']==current['stage'] for c in calls)>=2:raise RuntimeError('request_budget_exceeded')
            calls.append(dict(id=current['id'],stage=current['stage'],run_id=str(run_id),start=time.perf_counter(),requested_model=llm.model_name))
        def on_llm_end(self,response,*,run_id,**kwargs):
            r=next(c for c in reversed(calls) if c['run_id']==str(run_id));m=response.generations[0][0].message
            r.update(success=True,wall_seconds=time.perf_counter()-r.pop('start'),response_text=m.content,tool_calls=m.tool_calls,usage=m.usage_metadata,reported_model=m.response_metadata.get('model_name'))
        def on_llm_error(self,error,*,run_id,**kwargs):
            safe=dict(type=type(error).__name__,status=getattr(error,'status_code',None));fatal.append(safe)
            r=next((c for c in reversed(calls) if c['run_id']==str(run_id)),None)
            if r:r.update(success=False,error=safe,wall_seconds=time.perf_counter()-r.pop('start'))
    tracker=Tracker();planner.planner_chain=planner.planner_chain.with_config(dict(callbacks=[tracker]))
    rows=lines(OUT/'data/inputs.jsonl');random.Random(p['seed']).shuffle(rows)
    with (OUT/'model_calls.jsonl').open('x',encoding='utf-8') as cf,(OUT/'predictions.jsonl').open('x',encoding='utf-8') as rf:
        logged=0
        for row in rows:
            current.update(id=row['id'],stage='frame');start=time.perf_counter();result=dict(id=row['id'],family=row['family'],split=row['split']);fallback=None
            try:
                with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
                    try:
                        extracted=extract_frame(row['question'],[tracker]);result.update(shared_extraction=extracted)
                        # No references used. All downstream versions preflight before any tool runs.
                        planned={}
                        for mode in MODES:
                            bt=time.perf_counter();prediction,pools,pre=bind_graph(extracted['graph'],mode)
                            planned[mode]=dict(prediction=prediction,state=to_contracts(extracted['graph'],prediction),binding_seconds=time.perf_counter()-bt)
                    except (FrameUnavailable,ValueError,StopIteration) as exc:
                        fallback=type(exc).__name__+':'+str(exc)[:200]
                    result['common_extraction_seconds']=time.perf_counter()-start
                    if fallback:
                        current['stage']='native_fallback';ft=time.perf_counter()
                        state=planner.planner_node(dict(messages=[HumanMessage(content=row['question'])]));result['native_planning_seconds']=time.perf_counter()-ft
                        if fatal:raise RuntimeError('native_model_failure')
                        tt=time.perf_counter();execution=execute_native(state,row['question']);elapsed=time.perf_counter()-tt
                        result.update(fallback=True,fallback_reason=fallback,modes={m:dict(state=state,execution=execution,binding_seconds=0,tool_seconds=elapsed) for m in MODES})
                    else:
                        result.update(fallback=False,modes={})
                        # Rotate local tool timing order; all methods still use the identical immutable tools.
                        ordered=list(MODES);random.Random(row['id']).shuffle(ordered)
                        for mode in ordered:
                            tt=time.perf_counter();execution=execute_native(planned[mode]['state'],row['question'])
                            result['modes'][mode]=dict(planned[mode],execution=execution,tool_seconds=time.perf_counter()-tt)
                        result['secondary_bindings']={str(seed):{m:bind_graph(extracted['graph'],m,seed)[0]['bindings'] for m in MODES} for seed in p['secondary_seeds']}
                result['status']='complete';saved+=1
            except Exception as exc:
                result.update(status='failed',error=dict(type=type(exc).__name__,status=getattr(exc,'status_code',None)))
                fatal.append(result['error'])
            rf.write(json.dumps(result,ensure_ascii=False)+'\n');rf.flush()
            for c in calls[logged:]:cf.write(json.dumps(c,ensure_ascii=False)+'\n')
            cf.flush();logged=len(calls)
            print(json.dumps(dict(id=row['id'],complete=saved,fallback=result.get('fallback'),calls=len(calls),status=result['status']),ensure_ascii=False),flush=True)
            if fatal:break
    write(OUT/'run_status.json',dict(status='complete' if saved==len(rows) and not fatal else 'stopped',completed=saved,planned=len(rows),calls=len(calls),fatal=fatal))
    verify()

def evaluate():
    verify()
    from reports.condition_graph_v1.natural.metrics import score,upstream_score
    from reports.condition_graph_v1.natural.runtime import bind_graph
    refs={r['id']:r for r in lines(OUT/'data/references.jsonl')};inputs=lines(OUT/'data/inputs.jsonl');preds={r['id']:r for r in lines(OUT/'predictions.jsonl')};scored=[];upstream=[]
    for q in inputs:
        row=preds.get(q['id'],{});ref=refs[q['id']]
        for mode in MODES:
            item=row.get('modes',{}).get(mode)
            s=score(item['state'],item['execution'],ref) if item else dict(binding_exact=False,business_correct=False,matched_tasks=0,expected_tasks=len(ref['tasks']),extra_tasks=0,wrong_adoptions=0,overclarifications=0,checks=[])
            s.update(id=q['id'],mode=mode,split=q['split'],family=q['family'],fallback=row.get('fallback'),failed=row.get('status')!='complete')
            if item:s.update(binding_seconds=item['binding_seconds'],tool_seconds=item['tool_seconds'],common_extraction_seconds=row['common_extraction_seconds'],native_planning_seconds=row.get('native_planning_seconds',0))
            scored.append(s)
        if not row.get('fallback') and row.get('status')=='complete':
            graph=row['shared_extraction']['graph'];_,pools,pre=bind_graph(graph,'strong_rule_global')
            upstream.append(dict(id=q['id'],split=q['split'],**upstream_score(graph,ref,pools,pre)))
    def summary(rs):
        lat=[r['binding_seconds']+r['tool_seconds']+r['common_extraction_seconds']+r['native_planning_seconds'] for r in rs if 'binding_seconds' in r]
        return dict(n=len(rs),binding_exact=sum(r['binding_exact'] for r in rs),business_complete=sum(r['business_correct'] for r in rs),matched_tasks=sum(r['matched_tasks'] for r in rs),expected_tasks=sum(r['expected_tasks'] for r in rs),extra_tasks=sum(r['extra_tasks'] for r in rs),wrong_adoptions=sum(r['wrong_adoptions'] for r in rs),overclarifications=sum(r['overclarifications'] for r in rs),failures=[r['id'] for r in rs if not r['business_correct']],mean_common_inclusive_seconds=statistics.mean(lat) if lat else None,median_common_inclusive_seconds=statistics.median(lat) if lat else None,mean_binding_ms=statistics.mean(r.get('binding_seconds',0)*1000 for r in rs),mean_tool_ms=statistics.mean(r.get('tool_seconds',0)*1000 for r in rs))
    report=dict(status=json.loads((OUT/'run_status.json').read_text(encoding='utf-8')),question_count=len(inputs),human_verified=0,new_training=0,summary={split:{m:summary([r for r in scored if r['mode']==m and r['split']==split]) for m in MODES} for split in ['development','test']},
        by_family={f:{m:summary([r for r in scored if r['mode']==m and r['split']=='test' and r['family']==f]) for m in MODES} for f in sorted({q['family'] for q in inputs})},
        upstream=upstream,fallback_count=sum(bool(r.get('fallback')) for r in preds.values()),fallback_reasons=dict(collections.Counter(r.get('fallback_reason') for r in preds.values() if r.get('fallback'))),
        interpretation='All denominators include upstream errors and shared fallback. Automated source/action consistency on AI probes; no human independent QA accuracy or statistical superiority claimed.',per_question=scored)
    test={m:{r['id']:r for r in scored if r['mode']==m and r['split']=='test'} for m in MODES}
    report['paired_vs_strong_rule']={m:dict(wins=[i for i,r in test[m].items() if r['business_correct'] and not test[MODES[0]][i]['business_correct']],losses=[i for i,r in test[m].items() if not r['business_correct'] and test[MODES[0]][i]['business_correct']]) for m in MODES[1:]}
    report['seed_binding_changes']={str(seed):{m:[r['id'] for r in preds.values() if r.get('secondary_bindings') and r['secondary_bindings'][str(seed)][m]!=r['modes'][m]['prediction']['bindings']] for m in MODES} for seed in [1,2]}
    write(OUT/'evaluation.json',report)
    print(json.dumps({k:v for k,v in report.items() if k in ['status','summary','fallback_count','fallback_reasons','paired_vs_strong_rule','seed_binding_changes']},ensure_ascii=False,indent=2))

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('stage',choices=['prepare','run','evaluate','verify']);a=ap.parse_args()
    globals()[a.stage]()

"""Freeze, shared live extraction, actual unchanged tools, and separate scoring."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
import json,time,argparse,hashlib,random,statistics,collections,contextlib,io,shutil
OUT=ROOT/'reports/fragment_validation_20261210_01';PKG=ROOT/'reports/condition_fragments_v1'
from reports.condition_fragments_v1.core import MODES,infer

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def lines(p):return [json.loads(s) for s in Path(p).read_text(encoding='utf-8').splitlines() if s.strip()]
def write(p,x):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:json.dump(x,f,ensure_ascii=False,indent=2)
def jl(p,rows):
    with Path(p).open('x',encoding='utf-8') as f:
        for row in rows:f.write(json.dumps(row,ensure_ascii=False)+'\n')

def prepare():
    from reports.condition_fragments_v1.data import build
    from src.utils.llm import llm
    old=read(ROOT/'reports/natural_binding_20261210_01/protocol.json');baseline=read(ROOT/'reports/baseline_readiness_20261210_05/protocol.json');migration=read(ROOT/'reports/condition_graph_v1/migration_20261210.json')
    protected=read(Path("C:/Users/ha'ha'ha/Documents/Codex/2026-12-02/new-chat/business18-cases-20261209-01/algorithm_branch_freeze.json"))['protected_artifacts']
    oldhash={str(ROOT/r):h for r,h in dict(old['source_hashes'],**baseline['source_hashes']).items()}
    oldhash.update({str(p):h for p,h in protected.items()})
    oldhash.update({str(ROOT/'reports/condition_graph_v1'/x['path']):x['sha256'] for x in migration['verified_files']})
    for p in (ROOT/'reports/natural_binding_20261210_01').rglob('*'):
        if p.is_file():oldhash[str(p)]=sha(p)
    if any(not Path(p).exists() or sha(p)!=h for p,h in oldhash.items()):raise ValueError('old artifact mismatch')
    (OUT/'data').mkdir(parents=True,exist_ok=True);rows,refs=build();jl(OUT/'data/inputs.jsonl',rows);jl(OUT/'data/references.jsonl',refs)
    oldquestions=lines(ROOT/'reports/natural_binding_20261210_01/data/inputs.jsonl')
    if {r['question'] for r in rows}&{r['question'] for r in oldquestions}:raise ValueError('old question duplicated')
    files=list(PKG.glob('*.py'))+[Path(__file__),ROOT/'src/fragment_binding_graph.py',ROOT/'scripts/consult_with_fragments.py',ROOT/'tests/test_fragment_binding.py']+list((OUT/'data').glob('*'))
    frozen={str(p.relative_to(ROOT)):sha(p) for p in files}
    for p in files:
        dest=OUT/'frozen_source'/p.relative_to(ROOT);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dest)
    write(OUT/'protocol.json',dict(date='2026-12-10',status='frozen_before_live',source_hashes=frozen,protected_hashes=oldhash,database_sha256=baseline['database_sha256'],model=dict(requested_model=llm.model_name,temperature=llm.temperature,max_tokens=llm.max_tokens,max_retries=llm.max_retries),
        question_count=48,split_counts=dict(collections.Counter(r['split'] for r in rows)),modes=MODES,request_budget=192,seed=17,new_training=0,human_verified=0,
        design='Same actual LLM fragment graph for every method. No standard tasks/relations supplied. Unsupported/invalid frames share one native fallback. At most 2 frame calls + 2 native calls per question. References opened only by evaluate stage.',
        baseline='Whole-group strongest single attached packet plus unknowns; direct independent field union without dependency traversal; strong rule exhaustive backward graph traversal including all composition, override and field uncertainty; proposed finite support worklist. Strong rule is intentionally capable and may tie.',
        ablations='no_composition keeps strongest single attached fragment but keeps propagation; no_field_uncertainty clears whole requested condition if a required field unresolved; no_propagation retains direct composition only.',
        outcomes='Task/effective-scope multiset, source-ID/action completeness, inappropriate adoption and clarification, common model vs binding/tools timing. Not human final-answer accuracy. Safe auxiliary unresolved review allowed only for pre-annotated unresolved profile; strict score retained.',
        limitations='AI-authored provisional source-linked references, reused evidence scopes, expression-level development/test split (12/36), no independent human data; no mathematical novelty or publication claim.',
        old_regression='48 old questions are exposed regression. Replay saved old proposals and fallback plans; no new model extraction, no gold relations. This diagnoses compatible execution only, not new upstream improvement.',
        conflict='Unchanged resolver on the existing 64 candidate-given cases including marked controlled fixtures; regression not a new conflict algorithm gain.'))
    print(json.dumps(dict(prepared=48,protected_files=len(oldhash),model=llm.model_name),ensure_ascii=False))

def verify():
    p=read(OUT/'protocol.json');changed=[path for path,h in p['protected_hashes'].items() if not Path(path).exists() or sha(path)!=h]
    changed += [rel for rel,h in p['source_hashes'].items() if sha(ROOT/rel)!=h]
    if sha(ROOT/'experiments/admissions_qa/evidence/official_knowledge.sqlite')!=p['database_sha256']:changed.append('official_database')
    if changed:raise ValueError('frozen artifact changed:'+str(changed[:10]))
    return p

def live():
    p=verify()
    from reports.condition_fragments_v1.upstream import extract
    from reports.condition_fragments_v1.schema import UnsupportedFrame
    from reports.condition_fragments_v1.adapter import to_contracts
    from src.nodes import planner
    from src.utils.llm import llm
    from langchain_core.callbacks import BaseCallbackHandler
    from langchain_core.messages import HumanMessage
    from verify_phase4_tasks import execute_native
    assert llm.max_retries==0 and llm.model_name==p['model']['requested_model']
    calls=[];fatal=[];current={};complete=0
    class Tracker(BaseCallbackHandler):
        raise_error=True
        def on_chat_model_start(self,serialized,messages,*,run_id,**kwargs):
            if len(calls)>=p['request_budget'] or sum(c['id']==current['id'] and c['stage']==current['stage'] for c in calls)>=2:raise RuntimeError('budget exceeded')
            calls.append(dict(id=current['id'],stage=current['stage'],run_id=str(run_id),start=time.perf_counter(),requested_model=llm.model_name))
        def on_llm_end(self,response,*,run_id,**kwargs):
            c=next(c for c in reversed(calls) if c['run_id']==str(run_id));m=response.generations[0][0].message;c.update(success=True,seconds=time.perf_counter()-c.pop('start'),tool_calls=m.tool_calls,response_text=m.content,usage=m.usage_metadata,reported_model=m.response_metadata.get('model_name'))
        def on_llm_error(self,error,*,run_id,**kwargs):
            safe=dict(type=type(error).__name__,status=getattr(error,'status_code',None));fatal.append(safe);c=next((c for c in reversed(calls) if c['run_id']==str(run_id)),None)
            if c:c.update(success=False,error=safe,seconds=time.perf_counter()-c.pop('start'))
    tracker=Tracker();planner.planner_chain=planner.planner_chain.with_config(dict(callbacks=[tracker]));qs=lines(OUT/'data/inputs.jsonl');random.Random(p['seed']).shuffle(qs)
    with (OUT/'predictions.jsonl').open('x',encoding='utf-8') as rf,(OUT/'model_calls.jsonl').open('x',encoding='utf-8') as cf:
        logged=0
        for q in qs:
            current.update(id=q['id'],stage='frame');start=time.perf_counter();row=dict(id=q['id'],split=q['split'],family=q['family'])
            try:
                with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
                    fallback=None
                    try:frame=extract(q['question'],[tracker]);row['extraction']=frame
                    except (UnsupportedFrame,ValueError) as exc:fallback=type(exc).__name__+':'+str(exc)[:200]
                    row['extraction_seconds']=time.perf_counter()-start;row['fallback']=fallback
                    if fallback:
                        current['stage']='native';start=time.perf_counter();state=planner.planner_node(dict(messages=[HumanMessage(content=q['question'])]));row['native_planning_seconds']=time.perf_counter()-start
                        if fatal:raise RuntimeError('native model failed')
                        start=time.perf_counter();execution=execute_native(state,q['question']);elapsed=time.perf_counter()-start
                        row['modes']={m:dict(state=state,execution=execution,binding_seconds=0,tool_seconds=elapsed) for m in MODES}
                    else:
                        row['modes']={};order=list(MODES);random.Random(q['id']).shuffle(order)
                        for mode in order:
                            start=time.perf_counter();pred=infer(frame['graph'],mode);state=to_contracts(frame['graph'],pred);bt=time.perf_counter()-start
                            start=time.perf_counter();execution=execute_native(state,q['question']);row['modes'][mode]=dict(prediction=pred,state=state,execution=execution,binding_seconds=bt,tool_seconds=time.perf_counter()-start)
                row['status']='complete';complete+=1
            except Exception as exc:
                err=dict(type=type(exc).__name__,status=getattr(exc,'status_code',None));row.update(status='failed',error=err);fatal.append(err)
            rf.write(json.dumps(row,ensure_ascii=False)+'\n');rf.flush()
            for c in calls[logged:]:cf.write(json.dumps(c,ensure_ascii=False)+'\n')
            cf.flush();logged=len(calls);print(json.dumps(dict(id=q['id'],complete=complete,calls=len(calls),fallback=bool(row.get('fallback')),status=row['status']),ensure_ascii=False),flush=True)
            if fatal:break
    write(OUT/'run_status.json',dict(status='complete' if complete==48 and not fatal else 'stopped',completed=complete,planned=48,calls=len(calls),fatal=fatal));verify()

def evaluate():
    verify()
    from reports.condition_fragments_v1.evaluation import score
    qs=lines(OUT/'data/inputs.jsonl');refs={r['id']:r for r in lines(OUT/'data/references.jsonl')};rows={r['id']:r for r in lines(OUT/'predictions.jsonl')};scores=[]
    for q in qs:
        row=rows.get(q['id'],{})
        for m in MODES:
            item=row.get('modes',{}).get(m)
            s=score(item['state'],item['execution'],refs[q['id']]) if item else dict(binding_exact=False,business_correct=False,strict_binding_exact=False,strict_business_correct=False,wrong_adoptions=0,overclarifications=0,matched_tasks=0,expected_tasks=len(refs[q['id']]['tasks']),extra_tasks=0,checks=[])
            s.update(id=q['id'],split=q['split'],family=q['family'],mode=m,fallback=row.get('fallback'),model_failed=row.get('status')!='complete')
            if item:s.update(binding_ms=item['binding_seconds']*1000,tool_ms=item['tool_seconds']*1000,common_seconds=row['extraction_seconds']+row.get('native_planning_seconds',0))
            scores.append(s)
    def aggregate(rs):
        return dict(n=len(rs),binding_exact=sum(s['binding_exact'] for s in rs),business_complete=sum(s['business_correct'] for s in rs),strict_complete=sum(s['strict_business_correct'] for s in rs),wrong_adoptions=sum(s['wrong_adoptions'] for s in rs),overclarifications=sum(s['overclarifications'] for s in rs),matched_tasks=sum(s['matched_tasks'] for s in rs),expected_tasks=sum(s['expected_tasks'] for s in rs),extra_tasks=sum(s['extra_tasks'] for s in rs),binding_ms=statistics.mean(s.get('binding_ms',0) for s in rs),tool_ms=statistics.mean(s.get('tool_ms',0) for s in rs),common_seconds=statistics.mean(s.get('common_seconds',0) for s in rs),failures=[s['id'] for s in rs if not s['business_correct']])
    summary={split:{m:aggregate([s for s in scores if s['split']==split and s['mode']==m]) for m in MODES} for split in ['development','test']}
    indexed={m:{s['id']:s for s in scores if s['split']=='test' and s['mode']==m} for m in MODES}
    paired={m:dict(proposed_wins=[i for i,s in indexed['proposed'].items() if s['business_correct'] and not indexed[m][i]['business_correct']],proposed_losses=[i for i,s in indexed['proposed'].items() if not s['business_correct'] and indexed[m][i]['business_correct']]) for m in MODES if m!='proposed'}
    report=dict(run_status=read(OUT/'run_status.json'),summary=summary,by_family={f:{m:aggregate([s for s in scores if s['family']==f and s['split']=='test' and s['mode']==m]) for m in MODES} for f in sorted({q['family'] for q in qs})},paired=paired,fallback_count=sum(bool(r.get('fallback')) for r in rows.values()),fallback_reasons=dict(collections.Counter(r['fallback'] for r in rows.values() if r.get('fallback'))),per_question=scores,human_verified=0,new_training=0,interpretation='Automated task/scope/evidence/action consistency on frozen AI probes. Full denominators include upstream failures and shared fallback. Not human answer accuracy or a novelty proof.')
    write(OUT/'evaluation.json',report);print(json.dumps({k:v for k,v in report.items() if k in ['run_status','summary','paired','fallback_count','fallback_reasons']},ensure_ascii=False,indent=2))

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('stage',choices=['prepare','verify','live','evaluate']);a=ap.parse_args();globals()[a.stage]()

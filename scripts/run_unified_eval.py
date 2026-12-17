"""Freeze before model calls; never supplies final references to planning/readers."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
import json,time,hashlib,platform,argparse,random,contextlib,io,statistics,collections
OUT=ROOT/'reports/unified_comparison_20261211_01';BASE=ROOT/'reports/independent_review_20261211_01';FINAL=BASE/'最终技术复核_v1'
SYSTEMS=('basic_RAG','strong_rule','proposed');MECHANISMS=('strong_rule','proposed','no_composition','no_field_uncertainty','no_propagation')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def lines(p):return [json.loads(s) for s in p.read_text(encoding='utf-8').splitlines() if s.strip()]
def write(p,x):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:json.dump(x,f,ensure_ascii=False,indent=2)
def jl(p,rows):
    with p.open('x',encoding='utf-8') as f:
        for r in rows:f.write(json.dumps(r,ensure_ascii=False)+'\n')

def prepare():
    from src.evidence_gateway import get_evidence_gateway,DEFAULT_DB
    from src.utils.llm import llm
    from unified_eval_components import FlatRAG,fit_context,READER_PROMPT
    g=get_evidence_gateway();data=lines(BASE/'questions.jsonl');ordinary=[q for q in data if q['family']!='scope_and_conflict'];control=[q for q in data if q['family']=='scope_and_conflict'];assert len(ordinary)==24 and len(control)==12
    final=read(FINAL/'review_status.json');assert final['references_frozen'] and sha(FINAL/'final_references.jsonl')==final['final_reference_sha256']
    OUT.mkdir(exist_ok=True);jl(OUT/'inputs.jsonl',ordinary);jl(OUT/'controlled_questions.jsonl',control)
    baseline=FlatRAG(g);assert len(baseline.ids)==1338 and any(g.facts[i]['kind']=='plan' for i in baseline.ids)
    for q in ordinary:assert len(json.dumps(fit_context(baseline.retrieve(q['question'])),ensure_ascii=False))<=16000
    paths=list((ROOT/'src').rglob('*.py'))
    for package in ['condition_graph_v1/natural','condition_fragments_v1','condition_fragments_v2','condition_fragments_v3','condition_fragments_v4']:paths+=list((ROOT/'reports'/package).glob('*.py'))
    paths += [Path(__file__),ROOT/'scripts/unified_eval_components.py',ROOT/'scripts/verify_phase4_tasks.py',ROOT/'scripts/phase4_comparison.py',ROOT/'experiments/admissions_qa/algorithm/conflict_resolver.py',ROOT/'tests/test_unified_eval_components.py',OUT/'inputs.jsonl',OUT/'controlled_questions.jsonl',BASE/'controlled_fixtures.jsonl',FINAL/'final_references.jsonl',FINAL/'adjudication_rules.json',FINAL/'coverage_limits.json']
    hashes={str(p):sha(p) for p in paths};write(OUT/'protocol.json',dict(date='2026-12-11',status='frozen_before_any_new36_model_prediction',source_and_data_hashes=hashes,database_sha256=sha(DEFAULT_DB),requested_model=llm.model_name,temperature=llm.temperature,max_tokens=llm.max_tokens,max_retries=llm.max_retries,request_budget=168,planning_calls_per_question_max=4,reader_calls_per_system_question=1,systems=SYSTEMS,mechanisms=MECHANISMS,ordinary_questions=24,controlled_questions=12,context_character_limit=16000,basic_rag_top_k=5,reader_prompt=READER_PROMPT,random_order_seed=31,
        baseline='One raw-question character unigram/bigram BM25 over all 1338 snapshot facts, SQL tables rendered as text. No task decomposition, routing, or condition propagation.',shared_planning='Strong rule and proposed/ablations use one actual LLM frame including errors; unsupported frames share one native Plan fallback. Same SQL/text/resolver nodes. Final reader same model, schema, prompt and context cap for all three systems.',mechanism_layer='No extra reader calls: native source-ID/action consistency measured before the common reader; not final generated-answer accuracy.',controlled_layer='12 candidate-given fixtures run unchanged resolver plus no_scope/latest_on_conflict variants, separately from ordinary24. Expected invariance labels already frozen; current resolver not modified to match them.',
        scoring='Automatic typed target/scope/value/citation/action consistency; policy wording is NOT independently human-scored. Final answers saved for future human review.',reference_provenance='Five human initial submissions per user confirmation; AI final technical audit under user-approved rules. No additional human final adjudicator.',limits=['AI-authored templated questions, repeated evidence scopes, not real logs','No source-disjoint generalization claim','No user-missing-field cases in this batch','Frozen-system rerun is experimental verification, no publication or novelty guarantee'],new_training=0,platform=platform.platform(),python=platform.python_version()))
    write(OUT/'preflight.json',dict(reference_hash_verified=True,ordinary=24,controlled=12,baseline_all_snapshot_facts=1338,baseline_has_tables=True,context_preflight_passed=True,old_inference_and_resolver_unmodified=True,API_calls_so_far=0));print('frozen: ordinary24 x 3 shared readers; controlled12 separate; request budget168')

def verify():
    from src.evidence_gateway import DEFAULT_DB
    p=read(OUT/'protocol.json');bad=[path for path,h in p['source_and_data_hashes'].items() if not Path(path).exists() or sha(Path(path))!=h]
    if sha(DEFAULT_DB)!=p['database_sha256']:bad.append('database')
    if bad:raise ValueError('frozen input changed:'+str(bad[:4]))
    return p

def run():
    p=verify()
    from src.evidence_gateway import get_evidence_gateway
    from src.utils.llm import llm
    from reports.condition_fragments_v4.upstream import extract
    from reports.condition_fragments_v3.fallback import native_plan
    from reports.condition_fragments_v1.schema import UnsupportedFrame
    from reports.condition_fragments_v1.core import infer
    from reports.condition_fragments_v1.adapter import to_contracts
    from unified_eval_components import FlatRAG,tool_pack,fit_context,read_answer
    from verify_phase4_tasks import execute_native
    from langchain_core.callbacks import BaseCallbackHandler
    assert llm.model_name==p['requested_model'] and llm.max_retries==0
    g=get_evidence_gateway();rag=FlatRAG(g);calls=[];fatal=[];current={};completed=0
    class Tracker(BaseCallbackHandler):
        raise_error=True
        def on_chat_model_start(self,serialized,messages,*,run_id,**kwargs):
            same=[c for c in calls if c['id']==current['id'] and c['stage']==current['stage']];limit=4 if current['stage']=='planning' else 1
            if len(calls)>=p['request_budget'] or len(same)>=limit:raise RuntimeError('API budget exceeded')
            calls.append(dict(id=current['id'],stage=current['stage'],run_id=str(run_id),start=time.perf_counter(),requested_model=llm.model_name))
        def on_llm_end(self,response,*,run_id,**kwargs):
            c=next(c for c in reversed(calls) if c['run_id']==str(run_id));m=response.generations[0][0].message;c.update(success=True,seconds=time.perf_counter()-c.pop('start'),tool_calls=m.tool_calls,response_text=m.content,usage=m.usage_metadata,reported_model=m.response_metadata.get('model_name'))
        def on_llm_error(self,error,*,run_id,**kwargs):
            safe=dict(type=type(error).__name__,status=getattr(error,'status_code',None));fatal.append(safe);c=next((c for c in calls if c['run_id']==str(run_id)),None)
            if c:c.update(success=False,error=safe,seconds=time.perf_counter()-c.pop('start'))
    tracker=Tracker();questions=lines(OUT/'inputs.jsonl');random.Random(p['random_order_seed']).shuffle(questions)
    with (OUT/'predictions.jsonl').open('x',encoding='utf-8') as rf,(OUT/'model_calls.jsonl').open('x',encoding='utf-8') as cf:
        logged=0
        for q in questions:
            current.update(id=q['id'],stage='planning');row=dict(id=q['id'],mechanisms={},systems={});start=time.perf_counter()
            try:
                with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
                    try:frame=extract(q['question'],[tracker]);row.update(extraction=frame,fallback=False)
                    except (UnsupportedFrame,ValueError) as exc:row.update(fallback=True,fallback_reason=str(exc));shared=native_plan(q['question'],[tracker])
                    row['shared_planning_seconds']=time.perf_counter()-start
                    shared_execution=None
                    for mode in MECHANISMS:
                        bt=time.perf_counter()
                        if row['fallback']:state=shared;pred=None
                        else:pred=infer(frame['graph'],mode);state=to_contracts(frame['graph'],pred)
                        binding=time.perf_counter()-bt;tt=time.perf_counter()
                        if row['fallback'] and shared_execution is not None:execution=shared_execution
                        else:execution=execute_native(state,q['question'])
                        if row['fallback']:shared_execution=execution
                        row['mechanisms'][mode]=dict(prediction=pred,state=state,execution=execution,binding_seconds=binding,tool_seconds=time.perf_counter()-tt)
                    order=list(SYSTEMS);random.Random(q['id']).shuffle(order)
                    for system in order:
                        start=time.perf_counter()
                        pack=rag.retrieve(q['question'],p['basic_rag_top_k']) if system=='basic_RAG' else tool_pack(row['mechanisms'][system]['execution'],g)
                        context=fit_context(pack,p['context_character_limit']);packtime=time.perf_counter()-start;current['stage']='reader:'+system;start=time.perf_counter();answer=read_answer(q['question'],context,[tracker])
                        row['systems'][system]=dict(context=context,answer=answer,pack_seconds=packtime,reader_seconds=time.perf_counter()-start,reader_valid=answer is not None)
                row['status']='complete';completed+=1
            except Exception as exc:
                error=dict(type=type(exc).__name__,status=getattr(exc,'status_code',None));row.update(status='failed',error=error);fatal.append(error)
            rf.write(json.dumps(row,ensure_ascii=False)+'\n');rf.flush()
            for c in calls[logged:]:cf.write(json.dumps(c,ensure_ascii=False)+'\n')
            cf.flush();logged=len(calls);print(json.dumps(dict(id=q['id'],completed=completed,calls=len(calls),status=row['status'],fallback=row.get('fallback')),ensure_ascii=False),flush=True)
            if fatal:break
    write(OUT/'run_status.json',dict(completed=completed,planned=24,calls=len(calls),fatal=fatal,status='complete' if completed==24 and not fatal else 'stopped'));verify()

def controlled():
    verify()
    from src.evidence_gateway import get_evidence_gateway
    from src.evidence_adjudication import EvidenceService
    from phase4_comparison import CandidateView,run_variant
    g=get_evidence_gateway();out=[]
    for row in lines(BASE/'controlled_fixtures.jsonl'):
        service=EvidenceService(gateway=CandidateView(g,row['inventory_ids']),fixture=row['fixture']);out.append(dict(id=row['id'],scenario=row['scenario'],decisions={m:run_variant(service,row['target'],row['scope'],m) for m in ['full','no_scope','latest_on_conflict']}))
    jl(OUT/'controlled_predictions.jsonl',out);print('12 controlled candidate-given predictions saved; original resolver unchanged')

def evaluate():
    verify()
    from unified_eval_components import score_answer
    from reports.condition_fragments_v2.evaluation import score as score_native
    from phase4_comparison import score_decision
    refs={r['id']:r for r in lines(FINAL/'final_references.jsonl')};preds={r['id']:r for r in lines(OUT/'predictions.jsonl')};questions=lines(OUT/'inputs.jsonl');scored=[];mechanism=[];control=[]
    for q in questions:
        row=preds.get(q['id'],{})
        for system in SYSTEMS:
            item=row.get('systems',{}).get(system,{});ids=[r['id'] for r in item.get('context',{}).get('records',[])];s=score_answer(item.get('answer'),refs[q['id']],ids);scored.append(dict(id=q['id'],system=system,**s,reader_seconds=item.get('reader_seconds'),common_planning_seconds=0 if system=='basic_RAG' else row.get('shared_planning_seconds'),reader_valid=item.get('reader_valid',False)))
        for mode in MECHANISMS:
            item=row.get('mechanisms',{}).get(mode)
            s=score_native(item['state'],item['execution'],refs[q['id']]) if item else dict(business_correct=False,wrong_adoptions=0,overclarifications=0)
            mechanism.append(dict(id=q['id'],mode=mode,**s))
    for row in lines(OUT/'controlled_predictions.jsonl'):
        t=refs[row['id']]['tasks'][0];gold=dict(decision=t['action'],family='conflict' if t['action']=='unresolved' else 'adopt',assertion=dict(value=t['assertion']['value'],unit=t['assertion']['unit'],operator='=') if t.get('assertion') else None,allowed_evidence_ids=t['required_ids'],missing_fields=[])
        for mode,d in row['decisions'].items():control.append(dict(id=row['id'],scenario=row['scenario'],mode=mode,**score_decision(d,gold)))
    report=dict(run_status=read(OUT/'run_status.json'),systems={m:dict(n=24,typed_reference_complete=sum(s['typed_reference_complete'] for s in scored if s['system']==m),binding_exact=sum(s['binding_exact'] for s in scored if s['system']==m),correct_tasks=sum(s['correct_tasks'] for s in scored if s['system']==m),expected_tasks=48,wrong_adoptions=sum(s['wrong_adoptions'] for s in scored if s['system']==m),unsupported_citations=sum(s['unsupported_citations'] for s in scored if s['system']==m),invalid_readers=sum(not s['reader_valid'] for s in scored if s['system']==m),failures=[s['id'] for s in scored if s['system']==m and not s['typed_reference_complete']]) for m in SYSTEMS},mechanisms={m:dict(n=24,evidence_action_complete=sum(s['business_correct'] for s in mechanism if s['mode']==m),wrong_adoptions=sum(s['wrong_adoptions'] for s in mechanism if s['mode']==m),overclarifications=sum(s['overclarifications'] for s in mechanism if s['mode']==m),failures=[s['id'] for s in mechanism if s['mode']==m and not s['business_correct']]) for m in MECHANISMS},controlled={m:dict(n=12,correct=sum(s['strict_correct'] for s in control if s['mode']==m),wrong_adoptions=sum(s['wrong_adoption'] for s in control if s['mode']==m),failures=[s['id'] for s in control if s['mode']==m and not s['strict_correct']]) for m in ['full','no_scope','latest_on_conflict']},fallback_count=sum(bool(r.get('fallback')) for r in preds.values()),human_final_answer_scored=False,reference_provenance='Five user-confirmed human initial forms + AI technical final review under user-approved rules',no_novelty_claim=True,no_real_log_generalization_claim=True,per_answer=scored,per_mechanism=mechanism,per_controlled=control)
    write(OUT/'evaluation.json',report);print(json.dumps({k:v for k,v in report.items() if not k.startswith('per_')},ensure_ascii=False,indent=2))

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('stage',choices=['prepare','verify','run','controlled','evaluate']);a=ap.parse_args();globals()[a.stage]()

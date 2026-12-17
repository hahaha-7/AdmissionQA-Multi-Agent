"""Versioned dev checks, frozen expression probes, and scope-invariance regression."""
from pathlib import Path
import sys,json,time,hashlib,collections,contextlib,io,argparse,random
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
OUT=ROOT/'reports/condition_followup_20261211_01'
OLD=ROOT/'reports/unified_comparison_20261211_01/continuation_01'
MODES=['whole_group','independent_fields','strong_rule','proposed','no_composition','no_field_uncertainty','no_propagation']
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def lines(p):return [json.loads(s) for s in p.read_text(encoding='utf-8').splitlines() if s.strip()]
def write(p,obj):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:json.dump(obj,f,ensure_ascii=False,indent=2)
def jl(p,rows):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:
        for r in rows:f.write(json.dumps(r,ensure_ascii=False)+'\n')
def task_signature(t):
    return json.dumps(dict(target=t['target'],scope=t['scope'],action=t['action'],missing_fields=sorted(t.get('missing_fields',[]))),ensure_ascii=False,sort_keys=True)
def binding_score(pred,ref):
    actual=[t for t in pred['tasks'] if t.get('role','requested')=='requested'];a=collections.Counter(map(task_signature,actual));b=collections.Counter(map(task_signature,ref['expected']));hit=sum((a&b).values())
    return dict(exact=a==b,correct_tasks=hit,expected_tasks=sum(b.values()),extra_tasks=sum((a-b).values()),wrong_executions=sum(n for sig,n in (a-b).items() if json.loads(sig)['action']=='execute'),inappropriate_clarifications=sum(n for sig,n in (a-b).items() if json.loads(sig)['action']=='clarify'))
def summarize(rows,mode):
    rr=[r for r in rows if r['mode']==mode]
    return dict(n=len(rr),exact=sum(r['binding']['exact'] for r in rr),wrong_executions=sum(r['binding']['wrong_executions'] for r in rr),inappropriate_clarifications=sum(r['binding']['inappropriate_clarifications'] for r in rr),mean_binding_ms=sum(r.get('binding_ms',0) for r in rr)/len(rr) if rr else None,failures=[r['id'] for r in rr if not r['binding']['exact']])

def prepare():
    from condition_followup_data import build
    qs,refs=build();OUT.mkdir(exist_ok=False)
    for split in ['development','frozen_expression_check']:
        jl(OUT/(split+'_inputs.jsonl'),[q for q in qs if q['split']==split]);ids={q['id'] for q in qs if q['split']==split};jl(OUT/(split+'_references.jsonl'),[r for r in refs if r['id'] in ids])
    write(OUT/'scope_rule_v2.json',dict(rule='Complete authoritative anchor plus province-unknown candidates, all other identity fields and exact numeric assertions equal; retain unknowns without selecting or excluding them.',unsupported=['text entailment','multiple unknown applicability dimensions','different numeric assertion','incomplete anchor','unverified metadata','correction relations involving unknown records'],source='User-approved same-value principle, implemented conservatively',is_originality_claim=False))
    write(OUT/'baseline_preservation.json',dict(files={str(p):sha(p) for p in OLD.glob('*') if p.is_file()},AI_authored=48,human_verified_new=0,new_training=0));print('prepared 24 development + 24 frozen-expression candidates; not human gold')

def development():
    from reports.condition_fragments_v1.core import infer
    rows=[]
    for r in lines(OUT/'development_references.jsonl'):
        for m in MODES:
            start=time.perf_counter();p=infer(r['graph'],m);rows.append(dict(id=r['id'],mode=m,prediction=p,binding=binding_score(p,r),binding_ms=(time.perf_counter()-start)*1000))
    summary={m:summarize(rows,m) for m in MODES};jl(OUT/'development_predictions.jsonl',rows);write(OUT/'development_report.json',dict(summary=summary,oracle_graph=True,AI_annotations=True,not_end_to_end=True));print(json.dumps(summary,ensure_ascii=False))
    if summary['proposed']['exact']!=24 or summary['strong_rule']['exact']!=24:raise ValueError('development gate not passed')

def freeze():
    from src.evidence_gateway import DEFAULT_DB
    from src.utils.llm import llm
    assert read(OUT/'development_report.json')['summary']['proposed']['exact']==24
    files=[Path(__file__),ROOT/'scripts/condition_followup_data.py',ROOT/'reports/scope_invariance_v2.py',ROOT/'tests/test_scope_invariance_v2.py']+list((ROOT/'src').rglob('*.py'))
    for pkg in ['condition_fragments_v1','condition_fragments_v2','condition_fragments_v3','condition_fragments_v4']:files+=list((ROOT/'reports'/pkg).glob('*.py'))
    files += [ROOT/'experiments/admissions_qa/algorithm/conflict_resolver.py',ROOT/'scripts/verify_phase4_tasks.py']+list(OUT.glob('*inputs.jsonl'))+list(OUT.glob('*references.jsonl'))+[OUT/'scope_rule_v2.json',DEFAULT_DB]
    write(OUT/'protocol.json',dict(date='2026-12-11',status='frozen_before_new_live_predictions',files={str(p):sha(p) for p in files},model=llm.model_name,temperature=llm.temperature,max_tokens=llm.max_tokens,max_retries=llm.max_retries,request_budget=192,per_question_budget=4,shared_extraction=True,modes=MODES,evaluation='Task target/action/known scope/missing fields multiset; tool evidence/action separate. No human semantic answer accuracy.',limitations=['AI-authored provisional references','same snapshot, no source-disjoint claim','new expressions, not independently human-verified test','strong rule computes same closure semantics; no novelty assumed','reference graphs only used in oracle diagnostics'],new_training=0));print('frozen method, references, inputs and snapshot')
def verify():
    p=read(OUT/'protocol.json');bad=[f for f,h in p['files'].items() if sha(Path(f))!=h];bad += [f for f,h in read(OUT/'baseline_preservation.json')['files'].items() if sha(Path(f))!=h]
    if bad:raise ValueError('frozen file changed:'+str(bad[:5]))
    return p

def expected_business(ref):
    from src.evidence_gateway import get_evidence_gateway
    from src.evidence_adjudication import profile_entities
    g=get_evidence_gateway();tasks=[]
    for t in ref['expected']:
        target=t['target'];scope=t['scope'];ids=[]
        if t['action']=='clarify':action='clarify'
        elif t['action']=='review':action='unresolved'
        elif target in {'admission_min','planned_count'}:
            kind='score' if target=='admission_min' else 'plan';mapping={'year':'admission_year','major':'major_norm'};facts=[f for f in g.facts.values() if f['kind']==kind and all(str(f.get(mapping.get(k,k)))==v for k,v in scope.items())]
            if len(facts)>1:raise ValueError('reference needs explicit identity review: '+ref['id'])
            ids=[f['id'] for f in facts];action='adopt' if ids else 'unresolved'
        elif target=='policy':ids=['charter_2025:F018'];action='adopt'
        elif target=='major_profile':
            ids=[f['id'] for f in g.facts.values() if f['kind']=='major_profile' and scope['major'] in profile_entities(f)]
            if len(ids)>1:raise ValueError('ambiguous profile reference: '+ref['id'])
            action='adopt' if ids else 'unresolved'
        else:action='unresolved'
        tasks.append(dict(target=target,scope=scope,action=action,required_ids=ids,missing_fields=t['missing_fields'],attributes={}))
    return dict(id=ref['id'],tasks=tasks)

def live(split):
    protocol=verify();dest=OUT/(split+'_live');dest.mkdir(exist_ok=False)
    from reports.condition_fragments_v4.upstream import extract
    from reports.condition_fragments_v3.fallback import native_plan
    from reports.condition_fragments_v1.schema import UnsupportedFrame
    from reports.condition_fragments_v1.core import infer
    from reports.condition_fragments_v1.adapter import to_contracts
    from verify_phase4_tasks import execute_native
    from reports.scope_invariance_v2 import ScopeInvariantEvidenceService
    from src.utils.llm import llm
    from langchain_core.callbacks import BaseCallbackHandler
    from unittest.mock import patch
    assert llm.model_name==protocol['model'] and llm.max_retries==0
    service=ScopeInvariantEvidenceService();calls=[];fatal=[];current={};prior=sum(len(lines(p)) for p in OUT.glob('*_live/model_calls.jsonl'))
    class Tracker(BaseCallbackHandler):
        raise_error=True
        def on_chat_model_start(self,serialized,messages,*,run_id,**kw):
            if prior+len(calls)>=protocol['request_budget'] or sum(c['id']==current['id'] for c in calls)>=4:raise RuntimeError('frozen call budget')
            calls.append(dict(id=current['id'],run_id=str(run_id),started=time.perf_counter()))
        def on_llm_end(self,response,*,run_id,**kw):
            c=next(c for c in calls if c['run_id']==str(run_id));msg=response.generations[0][0].message;c.update(success=True,seconds=time.perf_counter()-c.pop('started'),usage=msg.usage_metadata,reported_model=msg.response_metadata.get('model_name'),tool_calls=msg.tool_calls,response_text=msg.content)
        def on_llm_error(self,error,*,run_id,**kw):
            issue=dict(type=type(error).__name__,status=getattr(error,'status_code',None));fatal.append(issue);c=next((c for c in calls if c['run_id']==str(run_id)),None)
            if c:c.update(success=False,seconds=time.perf_counter()-c.pop('started'),error=issue)
    qs=lines(OUT/(split+'_inputs.jsonl'));random.Random(47).shuffle(qs);complete=0;tracker=Tracker()
    with (dest/'predictions.jsonl').open('x',encoding='utf-8') as rf,(dest/'model_calls.jsonl').open('x',encoding='utf-8') as cf:
        logged=0
        for q in qs:
            current['id']=q['id'];row=dict(id=q['id'],question=q['question'],modes={});start=time.perf_counter()
            try:
                with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
                    try:frame=extract(q['question'],[tracker]);row.update(frame=frame,fallback=False)
                    except (UnsupportedFrame,ValueError) as exc:row.update(fallback=True,fallback_reason=str(exc));native=native_plan(q['question'],[tracker])
                    row['planning_seconds']=time.perf_counter()-start
                    for m in MODES:
                        start=time.perf_counter();pred=None if row['fallback'] else infer(frame['graph'],m);state=native if row['fallback'] else to_contracts(frame['graph'],pred);elapsed=(time.perf_counter()-start)*1000
                        with contextlib.ExitStack() as stack:
                            for module in ['synthesizer','rag_expert','evidence_review']:stack.enter_context(patch('src.nodes.'+module+'.get_evidence_service',return_value=service))
                            execution=execute_native(state,q['question'])
                        row['modes'][m]=dict(prediction=pred,state=state,execution=execution,binding_ms=elapsed)
                    row['status']='complete';complete+=1
            except Exception as exc:row.update(status='failed',error=dict(type=type(exc).__name__,status=getattr(exc,'status_code',None)));fatal.append(row['error'])
            rf.write(json.dumps(row,ensure_ascii=False)+'\n');rf.flush()
            for c in calls[logged:]:cf.write(json.dumps(c,ensure_ascii=False)+'\n')
            cf.flush();logged=len(calls);print(json.dumps(dict(id=q['id'],status=row['status'],calls=len(calls),fallback=row.get('fallback')),ensure_ascii=False),flush=True)
            if fatal:break
    write(dest/'run_status.json',dict(status='complete' if complete==len(qs) and not fatal else 'stopped',complete=complete,planned=len(qs),calls=len(calls),fatal=fatal));verify()

def evaluate(split):
    verify();dest=OUT/(split+'_live');preds={r['id']:r for r in lines(dest/'predictions.jsonl')};refs=lines(OUT/(split+'_references.jsonl'));scored=[];questions={q['id']:q for q in lines(OUT/(split+'_inputs.jsonl'))}
    from reports.condition_fragments_v1.core import infer
    from reports.condition_graph_v1.natural.metrics import score
    oracle=[]
    for ref in refs:
        biz=expected_business(ref);row=preds.get(ref['id'])
        for mode in MODES:
            op=infer(ref['graph'],mode);oracle.append(dict(id=ref['id'],mode=mode,binding=binding_score(op,ref)));item=(row or {}).get('modes',{}).get(mode)
            if item:
                p=item['prediction']
                if p is None:
                    reverse={'ready':'execute','needs_clarification':'clarify','needs_review':'review','skip':'skip'};p=dict(tasks=[dict(target=c['target'],scope=c['scope'],role=c['role'],action=reverse.get(c['status'],'review'),missing_fields=c.get('missing_fields',[])) for c in item['state']['task_contracts'].values()])
                b=binding_score(p,ref);business=score(item['state'],item['execution'],biz)
            else:b=dict(exact=False,correct_tasks=0,expected_tasks=len(ref['expected']),extra_tasks=0,wrong_executions=0,inappropriate_clarifications=0);business=dict(business_correct=False,wrong_adoptions=0,overclarifications=0)
            scored.append(dict(id=ref['id'],family=questions[ref['id']]['family'],mode=mode,binding=b,business=business,binding_ms=item['binding_ms'] if item else 0,fallback=bool((row or {}).get('fallback'))))
    summary={m:dict(**summarize(scored,m),tool_evidence_action_complete=sum(r['business']['business_correct'] for r in scored if r['mode']==m),wrong_adoptions=sum(r['business']['wrong_adoptions'] for r in scored if r['mode']==m),overclarifications=sum(r['business']['overclarifications'] for r in scored if r['mode']==m)) for m in MODES}
    write(dest/'evaluation.json',dict(summary=summary,oracle_graph_summary={m:summarize(oracle,m) for m in MODES},run_status=read(dest/'run_status.json'),fallback_count=sum(bool(r.get('fallback')) for r in preds.values()),AI_reference=True,human_verified=False,final_LLM_reader_used=False,per_question=scored));print(json.dumps(summary,ensure_ascii=False,indent=2))

def conflict_regression():
    verify()
    from copy import deepcopy
    from src.evidence_gateway import get_evidence_gateway
    from src.evidence_adjudication import EvidenceService
    from reports.scope_invariance_v2 import ScopeInvariantEvidenceService,render_invariance_note
    from phase4_comparison import CandidateView,score_decision
    g=get_evidence_gateway();fixtures=lines(ROOT/'reports/independent_review_20261211_01/controlled_fixtures.jsonl');refs={r['id']:r for r in lines(ROOT/'reports/independent_review_20261211_01/最终技术复核_v1/final_references.jsonl')};records=[]
    for f in fixtures:
        ref=refs[f['id']]['tasks'][0];gold=dict(decision=ref['action'],family='conflict' if ref['action']=='unresolved' else 'adopt',assertion=dict(ref['assertion'],operator='=') if ref.get('assertion') else None,allowed_evidence_ids=ref['required_ids'],missing_fields=[])
        for name,cls in [('original',EvidenceService),('invariance_v2',ScopeInvariantEvidenceService)]:
            d=cls(CandidateView(g,f['inventory_ids']),fixture=f['fixture']).resolve(f['target'],f['scope']);records.append(dict(id=f['id'],mode=name,decision=d,score=score_decision(d,gold),note=render_invariance_note(d)))
    jl(OUT/'conflict_regression_predictions.jsonl',records)
    mutations=['same','different_value','bad_unit','bad_operator','missing_year','missing_locator','unknown_state','missing_batch','unknown_group','no_anchor','known_different_province','known_different_year','known_different_subject','uncertified_correction'];probes=[]
    for seed in [f for f in fixtures if f['scenario']=='missing_province']:
        for mutation in mutations:
            f=deepcopy(seed);v=f['fixture']['facts'][0];ids=f['inventory_ids'];expect='adopt' if mutation in {'same','known_different_province','known_different_year','known_different_subject'} else 'unresolved'
            if mutation=='different_value':v['min_score']=float(v['min_score'])-1
            elif mutation=='missing_year':v['admission_year']=None
            elif mutation=='missing_locator':v['locator']=None
            elif mutation=='unknown_state':v['evidence_state']='unknown'
            elif mutation=='missing_batch':v['batch_raw']=None
            elif mutation=='unknown_group':v['group_code']='new-group'
            elif mutation=='no_anchor':ids=[]
            elif mutation=='known_different_province':v['province']='安徽'
            elif mutation=='known_different_year':v['admission_year']=2024
            elif mutation=='known_different_subject':v['subject_track']='物理' if f['scope']['subject_track']=='历史' else '历史'
            elif mutation=='uncertified_correction':v['supersedes']=list(ids)
            for name,cls in [('original',EvidenceService),('invariance_v2',ScopeInvariantEvidenceService)]:
                service=cls(CandidateView(g,ids),fixture=f['fixture'])
                if mutation in {'bad_unit','bad_operator'}:
                    candidates=[service.candidate(fact,f['target']) for fact in service.facts.values()];unknown=next(c for c in candidates if c['evidence_id']==v['id']);unknown['assertion']['unit' if mutation=='bad_unit' else 'operator']='人' if mutation=='bad_unit' else '<=';raw=service.resolver.resolve(dict(target=f['target'],scope=f['scope']),candidates);d=dict(decision='adopt' if raw['status']=='resolved' else 'clarify' if raw['status']=='needs_scope' else 'unresolved',resolution=raw,selected_ids=raw['selected_ids'])
                else:d=service.resolve(f['target'],f['scope'])
                correct=d['decision']==expect and (expect!='adopt' or d['selected_ids']==f['inventory_ids']);probes.append(dict(id=f['id']+':'+mutation,mutation=mutation,mode=name,expected_action=expect,correct=correct,wrong_adoption=d['decision']=='adopt' and not correct,decision=d))
    jl(OUT/'conflict_counterexamples.jsonl',probes)
    summary={m:dict(regression_correct=sum(r['score']['strict_correct'] for r in records if r['mode']==m),regression_n=12,boundary_correct=sum(r['correct'] for r in probes if r['mode']==m),boundary_n=len(mutations)*3,wrong_adoptions=sum(r['wrong_adoption'] for r in probes if r['mode']==m),failed_boundary=[r['id'] for r in probes if r['mode']==m and not r['correct']]) for m in ['original','invariance_v2']}
    write(OUT/'conflict_report.json',dict(summary=summary,regression_is_not_new_test=True,controlled_counterexamples_are_AI_not_human=True));print(json.dumps(summary,ensure_ascii=False,indent=2))

def main():
    ap=argparse.ArgumentParser();ap.add_argument('stage',choices=['prepare','development','freeze','live','evaluate','conflict']);ap.add_argument('--split',choices=['development','frozen_expression_check'],default='development');a=ap.parse_args()
    if a.stage in {'live','evaluate'}:globals()[a.stage](a.split)
    else:globals()['conflict_regression' if a.stage=='conflict' else a.stage]()
if __name__=='__main__':main()

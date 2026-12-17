"""One frozen 24-question development stress run and bounded confirmation.

No fitting; diagnoses an algorithm prerequisite rather than claiming novelty.
"""
from pathlib import Path
import sys,json,time,random,hashlib,contextlib,io,argparse,collections
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
OUT=ROOT/'reports/propagation_pressure_20261211_01'
SYSTEMS=['native_model_plan','shared_frame_strong_rule','shared_frame_worklist']
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def lines(p):return [json.loads(s) for s in p.read_text(encoding='utf-8').splitlines() if s.strip()]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,x):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:json.dump(x,f,ensure_ascii=False,indent=2)
def jl(p,rows):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:
        for r in rows:f.write(json.dumps(r,ensure_ascii=False)+'\n')

def business_reference(ref):
    from src.evidence_gateway import get_evidence_gateway
    from src.evidence_adjudication import profile_entities
    g=get_evidence_gateway();tasks=[]
    for t in ref['expected']:
        scope=t['scope'];target=t['target'];ids=[]
        if t['action']=='clarify':action='clarify'
        elif target in {'admission_min','planned_count'}:
            mapping={'year':'admission_year','major':'major_norm'};kind='score' if target=='admission_min' else 'plan'
            fs=[f for f in g.facts.values() if f['kind']==kind and all(str(f.get(mapping.get(k,k)))==v for k,v in scope.items())]
            if len(fs)>1:raise ValueError('multiple comparison identities need explicit reference review: '+ref['id'])
            ids=[f['id'] for f in fs];action='adopt' if ids else 'unresolved'
        elif target=='policy':
            ids=['charter_'+scope['year']+(':'+('F016' if scope['year']=='2024' else 'F018'))];assert all(i in g.facts for i in ids);action='adopt'
        elif target=='major_profile':
            ids=[f['id'] for f in g.facts.values() if f['kind']=='major_profile' and scope['major'] in profile_entities(f)];assert len(ids)==1;action='adopt'
        else:action='unresolved'
        tasks.append(dict(target=target,scope=scope,action=action,required_ids=ids,missing_fields=t['missing_fields'],attributes={}))
    return dict(id=ref['id'],tasks=tasks)

def freeze():
    from propagation_pressure_data import build
    from src.evidence_gateway import DEFAULT_DB
    from src.utils.llm import llm
    qs,refs=build();assert len(qs)==24 and len({q['question'] for q in qs})==24
    biz=[business_reference(r) for r in refs]
    OUT.mkdir(exist_ok=False);jl(OUT/'inputs.jsonl',qs);jl(OUT/'references.jsonl',refs);jl(OUT/'business_references.jsonl',biz)
    files=[Path(__file__),ROOT/'scripts/propagation_pressure_data.py',ROOT/'scripts/propagation_pressure_diagnostics.py',ROOT/'tests/test_propagation_pressure_diagnostics.py',ROOT/'scripts/verify_phase4_tasks.py',ROOT/'reports/condition_graph_v1/natural/metrics.py',ROOT/'experiments/admissions_qa/algorithm/conflict_resolver.py',DEFAULT_DB]+list((ROOT/'src').rglob('*.py'))
    for pkg in ['condition_fragments_v1','condition_fragments_v2','condition_fragments_v3','condition_fragments_v4']:files+=list((ROOT/'reports'/pkg).glob('*.py'))
    files+=list(OUT.glob('*.jsonl'))
    protected={}
    for directory in [ROOT/'reports/condition_followup_20261211_01',ROOT/'reports/propagation_training_20261211_01']:
        for p in directory.rglob('*'):
            if p.is_file():protected[str(p)]=sha(p)
    write(OUT/'protocol.json',dict(date='2026-12-11',files={str(p):sha(p) for p in files},prior_results=protected,model=llm.model_name,temperature=llm.temperature,max_tokens=llm.max_tokens,timeout=60,max_retries=llm.max_retries,base_call_budget=96,confirmation_call_budget=8,total_budget=104,per_stage_question_limit=2,systems=SYSTEMS,shared_graph=True,no_training=True,random_order_seed=83,primary_task_metric='Explicit request order, canonical target/scope/action/missing-fields; multiset also reported, not used to hide swapped people.',candidate_diagnostic='Original graph plus all single attachment/source/mode/role/share edits or additions, cap512; never reads reference, no silent truncation, no added fragments/tasks. Oracle reference matching occurs after saved predictions; terminal feasibility does not certify semantic licensing.',cascade_definition='Same wrong field across origin and descendants linked by actual share paths, respecting overrides; record whether one relation/attachment edit restores those fields. Not accepted for genuine ambiguity/missing controls.',confirmation_rule='If eligible chains exist, independently rerun frozen fragment extractor once for up to four lexicographically first question IDs; max two physical calls each, no new native fallback. Save successes and failures; no method changes.',limits=['AI-authored development pressure set, not real consultation frequency','AI provisional references, no new human review','Not an independent publication test','No learned model retraining','Candidate feasibility only diagnostic; linguistic validity needs review','Strong-rule closure and worklist receive same frame; not independent semantic parsers']))
    print('frozen 24 AI development pressure questions; maximum104 calls including bounded confirmation')
def verify():
    p=read(OUT/'protocol.json');bad=[path for path,h in {**p['files'],**p['prior_results']}.items() if not Path(path).exists() or sha(Path(path))!=h]
    if bad:raise ValueError('frozen source/input/result changed: '+str(bad[:4]))
    return p

def callback_state(prior=()):
    from langchain_core.callbacks import BaseCallbackHandler
    calls=[];fatal=[];current={};p=read(OUT/'protocol.json')
    class Tracker(BaseCallbackHandler):
        raise_error=True
        def on_chat_model_start(self,serialized,messages,*,run_id,**kwargs):
            if len(prior)+len(calls)>=p['total_budget'] or sum(c['id']==current['id'] and c['stage']==current['stage'] for c in calls)>=2:raise RuntimeError('frozen model call budget')
            if not current['stage'].startswith('confirm') and len(calls)>=p['base_call_budget']:raise RuntimeError('base call budget')
            calls.append(dict(id=current['id'],stage=current['stage'],run_id=str(run_id),start=time.perf_counter()))
        def on_llm_end(self,response,*,run_id,**kwargs):
            c=next(c for c in calls if c['run_id']==str(run_id));m=response.generations[0][0].message;c.update(success=True,seconds=time.perf_counter()-c.pop('start'),usage=m.usage_metadata,reported_model=m.response_metadata.get('model_name'),finish_reason=m.response_metadata.get('finish_reason'),tool_calls=m.tool_calls,response_text=m.content)
        def on_llm_error(self,error,*,run_id,**kwargs):
            issue=dict(type=type(error).__name__,status=getattr(error,'status_code',None));fatal.append(issue);c=next((c for c in calls if c['run_id']==str(run_id)),None)
            if c:c.update(success=False,error=issue,seconds=time.perf_counter()-c.pop('start'))
    return Tracker(),calls,fatal,current

def live():
    p=verify()
    from src.utils.llm import llm
    from reports.condition_fragments_v4.upstream import extract
    from reports.condition_fragments_v3.fallback import native_plan
    from reports.condition_fragments_v1.schema import UnsupportedFrame
    from reports.condition_fragments_v1.core import infer
    from reports.condition_fragments_v1.adapter import to_contracts
    from verify_phase4_tasks import execute_native
    assert llm.model_name==p['model'] and llm.max_retries==0
    tracker,calls,fatal,current=callback_state();qs=lines(OUT/'inputs.jsonl');random.Random(83).shuffle(qs);done=0
    with (OUT/'predictions.jsonl').open('x',encoding='utf-8') as rf,(OUT/'model_calls.jsonl').open('x',encoding='utf-8') as cf:
        logged=0
        for index,q in enumerate(qs):
            current['id']=q['id'];row=dict(id=q['id'],systems={});frame=None;native=None
            try:
                # Both semantic planners receive only the question, never labels.
                order=['fragments','native'] if index%2 else ['native','fragments']
                with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
                    for stage in order:
                        current['stage']=stage;start=time.perf_counter()
                        if stage=='native':native=native_plan(q['question'],[tracker]);row['native_state']=native
                        else:
                            try:frame=extract(q['question'],[tracker]);row['frame']=frame
                            except (UnsupportedFrame,ValueError) as exc:row['fragment_failure']=str(exc)
                        row[stage+'_seconds']=time.perf_counter()-start
                    row['fallback']=frame is None
                    for system in SYSTEMS:
                        pred=None
                        if system=='native_model_plan' or frame is None:state=native
                        else:pred=infer(frame['graph'],'strong_rule' if system=='shared_frame_strong_rule' else 'proposed');state=to_contracts(frame['graph'],pred)
                        start=time.perf_counter();execution=execute_native(state,q['question']);row['systems'][system]=dict(state=state,prediction=pred,execution=execution,tool_seconds=time.perf_counter()-start)
                    row['status']='complete';done+=1
            except Exception as exc:row.update(status='failed',error=dict(type=type(exc).__name__,status=getattr(exc,'status_code',None)));fatal.append(row['error'])
            rf.write(json.dumps(row,ensure_ascii=False)+'\n');rf.flush()
            for c in calls[logged:]:cf.write(json.dumps(c,ensure_ascii=False)+'\n')
            cf.flush();logged=len(calls);print(json.dumps(dict(id=q['id'],status=row['status'],calls=len(calls),fallback=row.get('fallback')),ensure_ascii=False),flush=True)
            if fatal:break
    write(OUT/'run_status.json',dict(status='complete' if done==24 and not fatal else 'stopped',complete=done,planned=24,physical_calls=len(calls),fatal=fatal));verify()

def evaluate():
    verify()
    from propagation_pressure_diagnostics import diagnose,sequence_score,requested,tasks_from_state
    from reports.condition_graph_v1.natural.metrics import score
    preds={r['id']:r for r in lines(OUT/'predictions.jsonl')};refs={r['id']:r for r in lines(OUT/'references.jsonl')};biz={r['id']:r for r in lines(OUT/'business_references.jsonl')};scored=[];diagnostics=[]
    for q in lines(OUT/'inputs.jsonl'):
        row=preds.get(q['id'])
        if not row or row['status']!='complete':continue
        for system,item in row['systems'].items():
            actual=requested(item['prediction']) if item['prediction'] else tasks_from_state(item['state']);binding=sequence_score(actual,refs[q['id']]['expected']);business=score(item['state'],item['execution'],biz[q['id']]);scored.append(dict(id=q['id'],system=system,binding=binding,business=business))
        item=row['systems']['shared_frame_worklist'];d=diagnose(row['frame']['graph'],item['prediction'],refs[q['id']]['expected'],q.get('control')) if not row['fallback'] else dict(categories=['fragment_representation_or_validation_failure'],cascade_diagnostic_available=False,cascades=[],candidate_search_status='not_available_after_native_fallback',single_edit_terminal_reference_feasible=None)
        work=next(s for s in scored if s['id']==q['id'] and s['system']=='shared_frame_worklist')
        if work['binding']['ordered_exact'] and not work['business']['business_correct']:d['categories'].append('downstream_tool_or_evidence_guard_error')
        if not d['categories']:d['categories'].append('no_detected_failure')
        diagnostics.append(dict(id=q['id'],family=q['family'],question=q['question'],control=q.get('control'),fallback=row['fallback'],fragment_failure=row.get('fragment_failure'),binding=work['binding'],business=work['business'],diagnosis=d))
        print(json.dumps(dict(id=q['id'],diagnosed=True,eligible_chains=sum(c['eligible_for_learning_direction'] for c in d['cascades']),candidate_count=d.get('candidate_count')),ensure_ascii=False),flush=True)
    summary={}
    for system in SYSTEMS:
        rows=[r for r in scored if r['system']==system];summary[system]=dict(n=len(rows),ordered_condition_complete=sum(r['binding']['ordered_exact'] for r in rows),multiset_condition_complete=sum(r['binding']['multiset_exact'] for r in rows),native_evidence_action_complete=sum(r['business']['business_correct'] for r in rows),wrong_adoptions=sum(r['business']['wrong_adoptions'] for r in rows),inappropriate_clarifications=sum(r['business']['overclarifications'] for r in rows),failure_ids=[r['id'] for r in rows if not r['binding']['ordered_exact'] or not r['business']['business_correct']])
    eligible=[r['id'] for r in diagnostics if any(c['eligible_for_learning_direction'] for c in r['diagnosis']['cascades'])];categories=collections.Counter(c for r in diagnostics for c in r['diagnosis']['categories'])
    jl(OUT/'per_system_scores.jsonl',scored);jl(OUT/'error_audit.jsonl',diagnostics);write(OUT/'evaluation.json',dict(run_status=read(OUT/'run_status.json'),systems=summary,categories=dict(categories),valid_fragment_frames=sum(not r['fallback'] for r in diagnostics),eligible_chain_question_ids=eligible,questions_with_any_observed_chain=sum(bool(r['diagnosis']['cascades']) for r in diagnostics),single_edit_terminal_feasible=sum(r['diagnosis'].get('single_edit_terminal_reference_feasible') is True for r in diagnostics),AI_provisional_references=True,real_log_frequency_claim=False,semantic_candidate_validity_confirmed=False,new_training_performed=False));print(json.dumps(summary,ensure_ascii=False,indent=2));verify()

def confirm():
    p=verify();e=read(OUT/'evaluation.json');ids=sorted(e['eligible_chain_question_ids'])[:4];qs={q['id']:q for q in lines(OUT/'inputs.jsonl')};refs={r['id']:r for r in lines(OUT/'references.jsonl')}
    from reports.condition_fragments_v4.upstream import extract
    from reports.condition_fragments_v1.schema import UnsupportedFrame
    from reports.condition_fragments_v1.core import infer
    from propagation_pressure_diagnostics import diagnose
    prior=lines(OUT/'model_calls.jsonl');tracker,calls,fatal,current=callback_state(prior);rows=[]
    for id in ids:
        current.update(id=id,stage='confirm_fragments')
        try:
            with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):frame=extract(qs[id]['question'],[tracker])
            pred=infer(frame['graph']);d=diagnose(frame['graph'],pred,refs[id]['expected'],qs[id].get('control'));rows.append(dict(id=id,status='complete',frame=frame,diagnosis=d,reproduced_any_eligible_chain=any(c['eligible_for_learning_direction'] for c in d['cascades'])))
        except (UnsupportedFrame,ValueError) as exc:rows.append(dict(id=id,status='no_valid_frame',reason=str(exc),reproduced_any_eligible_chain=False))
        except Exception as exc:
            rows.append(dict(id=id,status='failed',error=dict(type=type(exc).__name__,status=getattr(exc,'status_code',None)),reproduced_any_eligible_chain=False));fatal.append(rows[-1]['error'])
        print(json.dumps(dict(id=id,confirmation=rows[-1]['status'],reproduced=rows[-1]['reproduced_any_eligible_chain']),ensure_ascii=False),flush=True)
        jl(OUT/('confirmation_'+id+'.jsonl'),[rows[-1]])
        if fatal:break
    jl(OUT/'confirmation_model_calls.jsonl',calls);write(OUT/'confirmation_summary.json',dict(selected_ids=ids,completed=len(rows),physical_calls=len(calls),fatal=fatal,reproduced_ids=[r['id'] for r in rows if r['reproduced_any_eligible_chain']],selection_was_prefrozen=True,no_training_started=True));verify()

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('stage',choices=['freeze','live','evaluate','confirm']);a=ap.parse_args();globals()[a.stage]()

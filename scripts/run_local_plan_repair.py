"""Frozen opt-in local repair, saved-response regression, then new-expression checks."""
from pathlib import Path
import sys,json,time,contextlib,io,random
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
import run_propagation_pressure as util
from propagation_pressure_diagnostics import sequence_score,requested,tasks_from_state
from reports.local_plan_repair_v1 import repair
from reports.condition_fragments_v1.core import infer
from reports.condition_fragments_v1.adapter import to_contracts
from reports.condition_graph_v1.natural.metrics import score
from verify_phase4_tasks import execute_native
OUT=ROOT/'reports/local_plan_repair_20261212_01';OLD=util.OUT
def transform(x):
    if isinstance(x,dict):return {k:transform(v) for k,v in x.items()}
    if isinstance(x,list):return [transform(v) for v in x]
    if isinstance(x,str):
        for a,b in [('小林','小吴'),('小周','小郑'),('小陈','小钱'),('最低分','最低录取分数'),('招生计划','招生计划人数'),('随后','接着'),('只按','仅按'),('第三项','第3项'),('第四项','第4项'),('回到','返回'),('还没决定','尚未决定'),('存档培养特点','存档中的培养特点')]:x=x.replace(a,b)
    return x
def freeze():
    from src.utils.llm import llm
    from reports.condition_fragments_v2.schema import validate
    qs=util.lines(OLD/'inputs.jsonl');refs=util.lines(OLD/'references.jsonl');newq=[];newr=[]
    for q,r in zip(qs,refs):
        q=transform(q);r=transform(r);q['id']=r['id']=q['id'].replace('PS','LR');q['source']='AI_paraphrase_same_patterns_and_sources_not_independent_human_test';g=validate(q['question'],r['frame']);r['graph']=g
        assert sequence_score(requested(infer(g)),r['expected'])['ordered_exact'];newq.append(q);newr.append(r)
    OUT.mkdir(exist_ok=False);util.jl(OUT/'inputs.jsonl',newq);util.jl(OUT/'references.jsonl',newr);util.jl(OUT/'business_references.jsonl',[util.business_reference(r) for r in newr])
    files=[ROOT/'reports/local_plan_repair_v1.py',Path(__file__),ROOT/'tests/test_local_plan_repair_v1.py']+list(OUT.glob('*.jsonl'))
    oldp=util.read(OLD/'protocol.json');files += [Path(p) for p in oldp['files']]
    protected={str(p):util.sha(p) for directory in [OLD,ROOT/'reports/condition_followup_20261211_01'] for p in directory.rglob('*') if p.is_file()}
    util.write(OUT/'protocol.json',dict(date='2026-12-12',files={str(p):util.sha(p) for p in files},prior_results=protected,model=llm.model_name,temperature=llm.temperature,max_tokens=llm.max_tokens,base_call_budget=96,total_budget=96,repair_before_new_predictions_frozen=True,comparison='Both versions use same original v4 extraction responses. Local repair adds no model request; native fallback shared if needed. Last physical Frame response is used for repair.',constraints=['No new tasks, roles, targets, values or source links','Repeated citation expansion only to unique existing target quote','Explicit policy year or unqualified archived profile projection; keep explicit restrictions','Indirect ambiguity requires exactly two named owners, two model sources, exact uncertain-field difference','No relaxation for uncertified repairs; unchanged native fallback'],limitations=['AI references, same patterns and evidence as development set','Not independent human testing','No publication or novelty claim','Native Plan compiler itself is not replaced']))
    print('frozen local repair and24 new expressions')
def verify():
    p=util.read(OUT/'protocol.json');bad=[f for f,h in {**p['files'],**p['prior_results']}.items() if util.sha(Path(f))!=h]
    if bad:raise ValueError('frozen file changed '+str(bad[:3]))
    return p
def evaluate_state(state,q,ref,biz):
    with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):execution=execute_native(state,q)
    return dict(binding=sequence_score(tasks_from_state(state),ref['expected']),business=score(state,execution,biz),state=state,execution=execution)
def raw_frame(calls,id):
    cs=[c for c in calls if c['id']==id and c.get('stage','fragments') in ['fragments','planning'] and c.get('tool_calls')]
    for c in reversed(cs):
        for t in c['tool_calls']:
            if t['name']=='Frame':return t['args']
    return None
def regression():
    verify();calls=util.lines(OLD/'model_calls.jsonl');refs={r['id']:r for r in util.lines(OLD/'references.jsonl')};biz={r['id']:r for r in util.lines(OLD/'business_references.jsonl')};qs={q['id']:q for q in util.lines(OLD/'inputs.jsonl')};rows=[]
    for row in util.lines(OLD/'predictions.jsonl'):
        id=row['id'];old=row['systems']['shared_frame_worklist'];state=old['state'];audit=[];error=None
        try:r=repair(qs[id]['question'],raw_frame(calls,id));state=to_contracts(r['graph'],infer(r['graph']));audit=r['audit']
        except ValueError as exc:error=str(exc)
        new=evaluate_state(state,qs[id]['question'],refs[id],biz[id]);original=evaluate_state(old['state'],qs[id]['question'],refs[id],biz[id]);rows.append(dict(id=id,old=original,new=new,repairs=audit,retained_old_on_failure=error))
    util.jl(OUT/'old24_regression.jsonl',rows);util.write(OUT/'old24_summary.json',dict(n=24,old_condition=sum(r['old']['binding']['ordered_exact'] for r in rows),new_condition=sum(r['new']['binding']['ordered_exact'] for r in rows),old_business=sum(r['old']['business']['business_correct'] for r in rows),new_business=sum(r['new']['business']['business_correct'] for r in rows),regressions=[r['id'] for r in rows if r['old']['business']['business_correct'] and not r['new']['business']['business_correct']],API_calls=0));print(json.dumps(util.read(OUT/'old24_summary.json'),ensure_ascii=False))
def live():
    p=verify();util.OUT=OUT
    from reports.condition_fragments_v4.upstream import extract
    from reports.condition_fragments_v3.fallback import native_plan
    from reports.condition_fragments_v1.schema import UnsupportedFrame
    tracker,calls,fatal,current=util.callback_state();qs=util.lines(OUT/'inputs.jsonl');random.Random(97).shuffle(qs);done=0
    with (OUT/'predictions.jsonl').open('x',encoding='utf-8') as rf,(OUT/'model_calls.jsonl').open('x',encoding='utf-8') as cf:
        logged=0
        for q in qs:
            id=q['id'];current.update(id=id,stage='fragments');row=dict(id=id);frame=None;fixed=None
            try:
                with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
                    try:frame=extract(q['question'],[tracker])
                    except (UnsupportedFrame,ValueError) as exc:row['baseline_failure']=str(exc)
                    try:fixed=repair(q['question'],raw_frame(calls,id))
                    except ValueError as exc:row['repair_failure']=str(exc)
                    if frame is None or fixed is None:current['stage']='native';native=native_plan(q['question'],[tracker])
                    row['systems']={}
                    for name,f in [('old',frame),('new',fixed)]:
                        state=to_contracts(f['graph'],infer(f['graph'])) if f else native
                        execution=execute_native(state,q['question']);row['systems'][name]=dict(state=state,execution=execution,fallback=f is None)
                    row['repair_audit']=fixed['audit'] if fixed else [];row['status']='complete';done+=1
            except Exception as exc:row.update(status='failed',error=dict(type=type(exc).__name__,status=getattr(exc,'status_code',None)));fatal.append(row['error'])
            rf.write(json.dumps(row,ensure_ascii=False)+'\n');rf.flush()
            for c in calls[logged:]:cf.write(json.dumps(c,ensure_ascii=False)+'\n')
            cf.flush();logged=len(calls);print(json.dumps(dict(id=id,status=row['status'],calls=len(calls)),ensure_ascii=False),flush=True)
            if fatal:break
    util.write(OUT/'run_status.json',dict(status='complete' if done==24 and not fatal else 'stopped',completed=done,planned=24,calls=len(calls),fatal=fatal));verify()
def evaluate():
    verify();refs={r['id']:r for r in util.lines(OUT/'references.jsonl')};biz={r['id']:r for r in util.lines(OUT/'business_references.jsonl')};rows=[]
    for r in util.lines(OUT/'predictions.jsonl'):
        if r['status']!='complete':continue
        scores={}
        for m,item in r['systems'].items():scores[m]=dict(binding=sequence_score(tasks_from_state(item['state']),refs[r['id']]['expected']),business=score(item['state'],item['execution'],biz[r['id']]),fallback=item['fallback'])
        rows.append(dict(id=r['id'],scores=scores,audit=r.get('repair_audit',[]),baseline_failure=r.get('baseline_failure'),repair_failure=r.get('repair_failure')))
    summary={m:dict(n=len(rows),condition_complete=sum(r['scores'][m]['binding']['ordered_exact'] for r in rows),business_complete=sum(r['scores'][m]['business']['business_correct'] for r in rows),wrong_adoptions=sum(r['scores'][m]['business']['wrong_adoptions'] for r in rows),overclarifications=sum(r['scores'][m]['business']['overclarifications'] for r in rows),fallback=sum(r['scores'][m]['fallback'] for r in rows)) for m in ['old','new']}
    util.jl(OUT/'new_expression_scores.jsonl',rows);util.write(OUT/'new_expression_summary.json',dict(systems=summary,regressions=[r['id'] for r in rows if r['scores']['old']['business']['business_correct'] and not r['scores']['new']['business']['business_correct']],improvements=[r['id'] for r in rows if not r['scores']['old']['business']['business_correct'] and r['scores']['new']['business']['business_correct']],remaining_failures=[r['id'] for r in rows if not r['scores']['new']['business']['business_correct']],AI_reference=True));print(json.dumps(util.read(OUT/'new_expression_summary.json'),ensure_ascii=False,indent=2));verify()
if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser();ap.add_argument('stage',choices=['freeze','regression','live','evaluate']);a=ap.parse_args();globals()[a.stage]()

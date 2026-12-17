"""Regression acceptance for repairs 1-3, NOT a new independent experiment."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
import json,hashlib,time,contextlib,io,argparse,random
OUT=ROOT/'reports/fragment_repairs_20261211_03';OLD=ROOT/'reports/fragment_validation_20261210_01'
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def lines(p):return [json.loads(s) for s in Path(p).read_text(encoding='utf-8').splitlines() if s.strip()]
def write(p,x):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:json.dump(x,f,ensure_ascii=False,indent=2)
def prepare():
    from src.utils.llm import llm
    old=read(OLD/'protocol.json');protected=dict(old['protected_hashes']);protected.update({str(p):sha(p) for p in (ROOT/'reports/fragment_repairs_20261211_01').rglob('*') if p.is_file()});protected.update({str(ROOT/k):v for k,v in old['source_hashes'].items()});protected.update({str(p):sha(p) for p in OLD.rglob('*') if p.is_file()})
    protected.update({str(p):sha(p) for p in (ROOT/'reports/fragment_repairs_20261211_02').rglob('*') if p.is_file()});files=list((ROOT/'reports/condition_fragments_v3').glob('*.py'))+[Path(__file__),ROOT/'src/fragment_repair_graph.py',ROOT/'scripts/consult_with_fragment_repairs.py',ROOT/'tests/test_fragment_v3_repairs.py']
    write(OUT/'protocol.json',dict(date='2026-12-11',request_budget=192,per_question_budget=4,questions=48,model=llm.model_name,max_retries=llm.max_retries,max_tokens=llm.max_tokens,temperature=llm.temperature,protected_hashes=protected,source_hashes={str(p):sha(p) for p in files},database_sha256=old['database_sha256'],claim='Exposed old48 regression; changed prompt and bounded feedback, no new algorithm or held-out test.',human_verified=0,new_training=0))
    write(OUT/'reference_review.json',dict(version='AI_review_v2_not_human',original_reference_file=str(OLD/'data/references.jsonl'),original_sha256=sha(OLD/'data/references.jsonl'),primary_exclusions=['FC028'],changes=[dict(id='FC028',status='ambiguous_pending_human',reason='原文既说计划也用同口径，又说不要额外新增查询；不武断裁定一种授权。',accepted_interpretations=['最低分一项','最低分及计划两项'],old_label_preserved=True),dict(id='FC042',status='equivalent_internal_split',rule='仅同父任务、同目标/原文/证据、采用动作一致且范围互相包含的冗余卡，可合并为最具体卡。保留旧结构分；不同来源或矛盾范围不能合并。')],interpretation='Old results unchanged. Both old and repaired executions scored with SAME revised rules; rule-only gains and execution gains separated. No label declared human.'))
    print('prepared regression 48; FC028 separately reviewed')
def verify():
    p=read(OUT/'protocol.json');bad=[f for f,h in dict(p['protected_hashes'],**p['source_hashes']).items() if not Path(f).exists() or sha(f)!=h]
    if sha(ROOT/'experiments/admissions_qa/evidence/official_knowledge.sqlite')!=p['database_sha256']:bad.append('database')
    if bad:raise ValueError('changed protected files:'+str(bad[:5]))
    return p
def run():
    p=verify()
    from reports.condition_fragments_v3.adapter import plan
    from verify_phase4_tasks import execute_native
    from langchain_core.callbacks import BaseCallbackHandler
    calls=[];fatal=[];current={};completed=0
    class Tracker(BaseCallbackHandler):
        raise_error=True
        def on_chat_model_start(self,serialized,messages,*,run_id,**kwargs):
            if len(calls)>=p['request_budget'] or sum(c['id']==current['id'] for c in calls)>=4:raise RuntimeError('budget exceeded')
            calls.append(dict(id=current['id'],run_id=str(run_id),start=time.perf_counter()))
        def on_llm_end(self,response,*,run_id,**kwargs):
            c=next(c for c in reversed(calls) if c['run_id']==str(run_id));m=response.generations[0][0].message;c.update(success=True,seconds=time.perf_counter()-c.pop('start'),tool_calls=m.tool_calls,response_text=m.content,usage=m.usage_metadata,reported_model=m.response_metadata.get('model_name'))
        def on_llm_error(self,error,*,run_id,**kwargs):
            e=dict(type=type(error).__name__,status=getattr(error,'status_code',None));fatal.append(e);c=next((c for c in reversed(calls) if c['run_id']==str(run_id)),None)
            if c:c.update(success=False,error=e,seconds=time.perf_counter()-c.pop('start'))
    tracker=Tracker();qs=lines(OLD/'data/inputs.jsonl');random.Random(29).shuffle(qs)
    with (OUT/'predictions.jsonl').open('x',encoding='utf-8') as rf,(OUT/'model_calls.jsonl').open('x',encoding='utf-8') as cf:
        logged=0
        for q in qs:
            current['id']=q['id'];start=time.perf_counter();row=dict(id=q['id'],question=q['question'])
            try:
                with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
                    result=plan(q['question'],[tracker]);row['planning_seconds']=time.perf_counter()-start;start=time.perf_counter();execution=execute_native(result['state'],q['question'])
                row.update(status='complete',result=result,execution=execution,tool_seconds=time.perf_counter()-start);completed+=1
            except Exception as exc:
                row.update(status='failed',error=dict(type=type(exc).__name__,status=getattr(exc,'status_code',None)));fatal.append(row['error'])
            rf.write(json.dumps(row,ensure_ascii=False)+'\n');rf.flush()
            for c in calls[logged:]:cf.write(json.dumps(c,ensure_ascii=False)+'\n')
            cf.flush();logged=len(calls);print(json.dumps(dict(id=q['id'],completed=completed,calls=len(calls),status=row['status'],fallback=row.get('result',{}).get('diagnostics',{}).get('fallback')),ensure_ascii=False),flush=True)
            if fatal:break
    write(OUT/'run_status.json',dict(completed=completed,planned=48,calls=len(calls),fatal=fatal));verify()
def evaluate():
    verify()
    from reports.condition_fragments_v2.evaluation import score
    refs={r['id']:r for r in lines(OLD/'data/references.jsonl')};old={r['id']:r for r in lines(OLD/'predictions.jsonl')};new={r['id']:r for r in lines(OUT/'predictions.jsonl')};rows=[]
    for id,ref in refs.items():
        prev=old[id]['modes']['proposed'];a=score(prev['state'],prev['execution'],ref);n=new.get(id,{})
        b=score(n['result']['state'],n['execution'],ref) if n.get('status')=='complete' else dict(business_correct=False,original_business_correct=False,wrong_adoptions=0,overclarifications=0,checks=[])
        rows.append(dict(id=id,ambiguous=id=='FC028',before=a,after=b,fallback=n.get('result',{}).get('diagnostics',{}).get('fallback')))
    main=[r for r in rows if not r['ambiguous']];report=dict(status=read(OUT/'run_status.json'),n=47,excluded_ambiguous=['FC028'],human_verified=0,independent_test=False,
        original_rule_before=sum(r['before']['original_business_correct'] for r in main),revised_rule_before=sum(r['before']['business_correct'] for r in main),revised_rule_after=sum(r['after']['business_correct'] for r in main),
        fixed=[r['id'] for r in main if not r['before']['business_correct'] and r['after']['business_correct']],regressions=[r['id'] for r in main if r['before']['business_correct'] and not r['after']['business_correct']],remaining=[r['id'] for r in main if not r['after']['business_correct']],
        before_wrong_adoptions=sum(r['before']['wrong_adoptions'] for r in main),after_wrong_adoptions=sum(r['after']['wrong_adoptions'] for r in main),before_overclarifications=sum(r['before']['overclarifications'] for r in main),after_overclarifications=sum(r['after']['overclarifications'] for r in main),fallback_count=sum(bool(r['fallback']) for r in rows),per_case=rows,
        interpretation='Same revised scorer applied to old/new executions. Exposed regression with different upstream generations, not fair independent algorithm superiority or human QA accuracy. Original strict scores retained, no old data overwritten.')
    write(OUT/'evaluation.json',report);print(json.dumps({k:v for k,v in report.items() if k!='per_case'},ensure_ascii=False,indent=2))
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('stage',choices=['prepare','run','evaluate','verify']);a=ap.parse_args();globals()[a.stage]()

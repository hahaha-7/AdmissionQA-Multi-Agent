"""Resume only after account recovery. Preserves completed predictions and failed calls."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
import argparse,json,time,random,contextlib,io,copy,shutil
import run_unified_eval as base

def resume(source,output_name):
    base.OUT=source;p=base.verify();oldrows={r['id']:r for r in base.lines(source/'predictions.jsonl')};oldcalls=base.lines(source/'model_calls.jsonl');out=source/output_name;out.mkdir(exist_ok=False)
    for name in ['protocol.json','inputs.jsonl','controlled_questions.jsonl','controlled_predictions.jsonl']:shutil.copyfile(source/name,out/name)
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
    g=get_evidence_gateway();rag=FlatRAG(g);calls=[];fatal=[];current={};merged=copy.deepcopy(oldrows)
    class Tracker(BaseCallbackHandler):
        raise_error=True
        def on_chat_model_start(self,serialized,messages,*,run_id,**kwargs):
            history=oldcalls+calls;same=[c for c in history if c['id']==current['id'] and c['stage']==current['stage'] and c.get('success',True)];limit=4 if current['stage']=='planning' else 1
            if len(history)>=p['request_budget'] or len(same)>=limit:raise RuntimeError('frozen API budget exceeded')
            calls.append(dict(id=current['id'],stage=current['stage'],run_id=str(run_id),start=time.perf_counter(),requested_model=llm.model_name))
        def on_llm_end(self,response,*,run_id,**kwargs):
            c=next(c for c in calls if c['run_id']==str(run_id));m=response.generations[0][0].message;c.update(success=True,seconds=time.perf_counter()-c.pop('start'),tool_calls=m.tool_calls,response_text=m.content,usage=m.usage_metadata,reported_model=m.response_metadata.get('model_name'))
        def on_llm_error(self,error,*,run_id,**kwargs):
            e=dict(type=type(error).__name__,status=getattr(error,'status_code',None));fatal.append(e);c=next((c for c in calls if c['run_id']==str(run_id)),None)
            if c:c.update(success=False,error=e,seconds=time.perf_counter()-c.pop('start'))
    tracker=Tracker();qs=base.lines(source/'inputs.jsonl');random.Random(p['random_order_seed']).shuffle(qs)
    base.write(out/'continuation_protocol.json',dict(source=str(source),reason='Manual account recovery after HTTP402; no automatic retry loop',completed_questions_reused=[id for id,r in oldrows.items() if r['status']=='complete'],frozen_model_and_prompt_unchanged=True,failed_API_calls_retained=True,remaining_physical_budget=p['request_budget']-len(oldcalls),resume_script_sha256=base.sha(Path(__file__))))
    with (out/'continuation_predictions.jsonl').open('x',encoding='utf-8') as rf,(out/'continuation_calls.jsonl').open('x',encoding='utf-8') as cf:
        logged=0
        for q in qs:
            previous=oldrows.get(q['id'])
            if previous and previous['status']=='complete':continue
            row=copy.deepcopy(previous) if previous else dict(id=q['id'],mechanisms={},systems={});row.pop('error',None);current.update(id=q['id'],stage='planning')
            try:
                with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
                    if len(row.get('mechanisms',{}))==len(base.MECHANISMS):row['resumed_saved_planning_and_tools']=True
                    else:
                        start=time.perf_counter()
                        try:frame=extract(q['question'],[tracker]);row.update(extraction=frame,fallback=False)
                        except (UnsupportedFrame,ValueError) as exc:row.update(fallback=True,fallback_reason=str(exc));shared=native_plan(q['question'],[tracker])
                        row['shared_planning_seconds']=time.perf_counter()-start;shared_execution=None
                        for mode in base.MECHANISMS:
                            start=time.perf_counter()
                            if row['fallback']:state=shared;pred=None
                            else:pred=infer(frame['graph'],mode);state=to_contracts(frame['graph'],pred)
                            bt=time.perf_counter()-start;start=time.perf_counter();execution=shared_execution if row['fallback'] and shared_execution is not None else execute_native(state,q['question'])
                            if row['fallback']:shared_execution=execution
                            row['mechanisms'][mode]=dict(prediction=pred,state=state,execution=execution,binding_seconds=bt,tool_seconds=time.perf_counter()-start)
                    order=list(base.SYSTEMS);random.Random(q['id']).shuffle(order)
                    for m in order:
                        if m in row.get('systems',{}):continue
                        start=time.perf_counter();pack=rag.retrieve(q['question'],p['basic_rag_top_k']) if m=='basic_RAG' else tool_pack(row['mechanisms'][m]['execution'],g);context=fit_context(pack,p['context_character_limit']);packtime=time.perf_counter()-start;current['stage']='reader:'+m;start=time.perf_counter();answer=read_answer(q['question'],context,[tracker]);row['systems'][m]=dict(context=context,answer=answer,pack_seconds=packtime,reader_seconds=time.perf_counter()-start,reader_valid=answer is not None)
                row['status']='complete'
            except Exception as exc:
                row.update(status='failed',error=dict(type=type(exc).__name__,status=getattr(exc,'status_code',None)));fatal.append(row['error'])
            merged[q['id']]=row;rf.write(json.dumps(row,ensure_ascii=False)+'\n');rf.flush()
            for c in calls[logged:]:cf.write(json.dumps(c,ensure_ascii=False)+'\n')
            cf.flush();logged=len(calls);print(json.dumps(dict(id=q['id'],status=row['status'],new_calls=len(calls),planning_reused=row.get('resumed_saved_planning_and_tools',False)),ensure_ascii=False),flush=True)
            if fatal:break
    complete=sum(r['status']=='complete' for r in merged.values());base.jl(out/'predictions.jsonl',[merged[q['id']] for q in qs if q['id'] in merged]);base.jl(out/'model_calls.jsonl',oldcalls+calls);base.write(out/'run_status.json',dict(completed=complete,planned=24,calls=len(oldcalls)+len(calls),fatal=fatal,status='complete' if complete==24 and not fatal else 'stopped',previous_failure_history=base.read(source/'run_status.json')));base.OUT=out;base.verify();print('continuation saved to '+str(out))

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--from-report',type=Path,default=base.OUT);ap.add_argument('--output-name',default='continuation_01');a=ap.parse_args()
    if Path(a.output_name).name!=a.output_name:ap.error('output-name must be a direct child name')
    resume(a.from_report.resolve(),a.output_name)

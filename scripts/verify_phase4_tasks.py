"""New live planning probes; shared-proposal dispatch comparison, not QA accuracy."""
from pathlib import Path
import json,time,io,contextlib
from collections import defaultdict
from src.task_contract import contract_key,advance
from src.evidence_adjudication import card_scope,canon

def normalized(card,route):
    target=card['target']
    if target in {'evidence_review','unsupported'} or target=='major_profile' and card['status']=='needs_review':target='review'
    scope={} if target=='review' else card_scope(card)
    return dict(target=target,route=route,scope=canon(scope),missing_fields=card.get('missing_fields',[]) if route=='guard' else [])
def sig(item):return json.dumps(item,ensure_ascii=False,sort_keys=True)
def score(predicted,expected,fallback=False):
    p={sig(x) for x in predicted};g={sig(x) for x in expected};tp=len(p&g)
    return dict(tp=tp,fp=len(p-g),fn=len(g-p),exact=(p==g and not fallback),
        precision=tp/len(p) if p else 0,recall=tp/len(g) if g else 0,
        F1=2*tp/(len(p)+len(g)) if p or g else 1,duplicate_signatures=len(predicted)-len(p))

def execute_native(row,question):
    from src.nodes.router import task_router
    from src.nodes.data_analyst import sql_generator_node,sql_executor_node
    from src.nodes.rag_expert import rag_expert_node
    from src.nodes.contract_guard import contract_guard_node
    from src.nodes.synthesizer import synthesizer_node
    from src.task_contract import active_card
    state=dict(row,past_steps=[],tool_evidence=[],contract_outcomes=[],evidence_decisions=[]);trace=[]
    while state['plan']:
        if len(trace)>60:raise ValueError('unexpected node loop')
        card=active_card(state);route=task_router(state)
        if route=='data_analyst':state.update(sql_generator_node(state));u=sql_executor_node(state)
        elif route=='rag_agent':u=rag_expert_node(state)
        elif route=='contract_guard':u=contract_guard_node(state)
        else:
            u=dict(**advance(state),contract_outcomes=[dict(contract_id=card['id'],contract_key=contract_key(card),action='review',message='本次实验不执行额外模型闲聊节点。',tool_executed=False)])
        trace.append(dict(contract_id=card['id'],route=route,outcomes=u.get('contract_outcomes',[])))
        for k,v in u.items():
            if k in {'past_steps','tool_evidence','contract_outcomes','evidence_decisions'}:state[k].extend(v)
            else:state[k]=v
    final=synthesizer_node(state)
    return dict(trace=trace,answer=final['messages'][0].content,decisions=state['evidence_decisions']+final.get('evidence_decisions',[]),
        claim='Native tool/decision execution on the saved new plan, not human-scored answer accuracy.')

def run(out):
    from verify_phase4 import verify,lines,write
    from src.nodes import planner
    from src.nodes.router import task_router
    from src.utils.llm import llm
    from langchain_core.callbacks import BaseCallbackHandler
    from langchain_core.messages import HumanMessage
    proto=verify(out);assert llm.model_name==proto['model']['requested_model'] and llm.max_retries==0
    questions=lines(out/'cases/task_inputs.jsonl');calls=[];fatal=[];current={};results=[]
    class Tracker(BaseCallbackHandler):
        raise_error=True
        def on_chat_model_start(self,serialized,messages,*,run_id,**kwargs):
            if len(calls)>=proto['request_budget'] or sum(c['id']==current['id'] for c in calls)>=2:
                fatal.append(dict(type='request_budget_exceeded'));raise RuntimeError('request budget')
            calls.append(dict(id=current['id'],run_id=str(run_id),start=time.time(),requested_model=llm.model_name))
        def on_llm_end(self,response,*,run_id,**kwargs):
            r=next(c for c in reversed(calls) if c['run_id']==str(run_id));m=response.generations[0][0].message
            r.update(success=True,wall_seconds=time.time()-r.pop('start'),response_text=m.content,tool_calls=m.tool_calls,
                usage=m.usage_metadata,reported_model=m.response_metadata.get('model_name'),finish_reason=m.response_metadata.get('finish_reason'))
        def on_llm_error(self,error,*,run_id,**kwargs):
            safe=dict(type=type(error).__name__,status=getattr(error,'status_code',None));fatal.append(safe)
            row=next((c for c in reversed(calls) if c['run_id']==str(run_id)),None)
            if row:row.update(success=False,error=safe)
    planner.planner_chain=planner.planner_chain.with_config(dict(callbacks=[Tracker()]))
    with (out/'results/task_model_calls.jsonl').open('x',encoding='utf-8') as cf,(out/'results/task_runs.jsonl').open('x',encoding='utf-8') as rf:
        logged=0
        for q in questions:
            current['id']=q['id']
            with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
                result=planner.planner_node(dict(messages=[HumanMessage(content=q['question'])]))
                cards=[c for c in result['task_contracts'].values() if c['role']=='requested' and c['status']!='skip']
                typed=[normalized(c,c['channel']) for c in cards]
                remap={'data_analyst':'sql','rag_agent':'text','contract_guard':'guard','chat_agent':'chat','synthesizer':'no_dispatch'}
                legacy=[normalized(c,remap[task_router(dict(plan=[c['source_text']]))]) for c in cards]
                execution=execute_native(result,q['question'])
            row=dict(id=q['id'],question=q['question'],compiled=result,typed_signatures=typed,legacy_signatures=legacy,native_execution=execution)
            results.append(row);rf.write(json.dumps(row,ensure_ascii=False)+'\n');rf.flush()
            for c in calls[logged:]:cf.write(json.dumps(c,ensure_ascii=False)+'\n')
            cf.flush();logged=len(calls)
            print(json.dumps(dict(id=q['id'],model_calls=sum(c['id']==q['id'] for c in calls),requested_cards=len(cards),remaining_issues=result['planning_validation']['remaining_issues']),ensure_ascii=False),flush=True)
            if fatal:break
    # References are opened after every live planning/tool call has completed.
    refs={r['id']:r['expected'] for r in lines(out/'cases/task_references.jsonl')};scores=[]
    for row in results:
        fallback=any(i.startswith('proposal_validation_failed:') for i in row['compiled']['planning_validation']['remaining_issues'])
        for c,key in [('legacy_keyword_on_same_compiled_tasks','legacy_signatures'),('typed_contract','typed_signatures')]:
            scores.append(dict(id=row['id'],config=c,score=score(row[key],refs[row['id']],fallback)))
    summary={}
    for config in ['legacy_keyword_on_same_compiled_tasks','typed_contract']:
        rs=[r for r in scores if r['config']==config];tp=sum(r['score']['tp'] for r in rs);fp=sum(r['score']['fp'] for r in rs);fn=sum(r['score']['fn'] for r in rs)
        summary[config]=dict(n=len(rs),exact_questions=sum(r['score']['exact'] for r in rs),micro_F1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None,
            tp=tp,fp=fp,fn=fn,failures=[r['id'] for r in rs if not r['score']['exact']])
    report=dict(status='complete' if len(results)==len(questions) and not fatal else 'stopped_on_model_failure',model_calls=len(calls),fatal_errors=fatal,
        questions_completed=len(results),questions_planned=len(questions),request_budget=proto['request_budget'],summary=summary,per_question=scores,
        human_verified=False,independent_test=False,full_QA_accuracy_reported=False,
        interpretation='Joint request/condition/dispatch signatures, with shared model proposals and compiled conditions. Legacy keyword routing is a diagnostic, not the historical whole system or a full RAG baseline.')
    write(out/'results/task_report.json',report);verify(out)
    print(json.dumps({k:v for k,v in report.items() if k!='per_question'},ensure_ascii=False))

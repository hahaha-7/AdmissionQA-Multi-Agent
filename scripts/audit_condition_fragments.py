"""Saved-proposal replay and original controlled evidence bridge. No API calls."""
from pathlib import Path
import sys,json,contextlib,io,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from verify_condition_fragments import OUT,read,lines,write,jl,verify
from reports.condition_fragments_v1.core import infer,MODES
from reports.condition_fragments_v1.adapter import to_contracts
from reports.condition_fragments_v1.schema import FIELDS,validate
from reports.condition_fragments_v1.evaluation import score

def convert_old(graph):
    """Mechanical conversion only: preserves old model refs and edges, never reads gold."""
    fragments=[dict(id='f_'+g['id'],quote=g['quote'],values=g['scope'],span=[g['start'],g['end']]) for g in graph['groups']];tasks=[];attach=[];shares=[];unknown=[]
    for task in graph['tasks']:
        tid=task['id'];tasks.append(dict(id=tid,quote=task['source_text'],span=[task['start'],task['end']],role=task['role'],target=task['target']))
        if task['refs']:attach.append(dict(id='a_'+tid,task_id=tid,fragment_ids=['f_'+i for i in task['refs']],fields=[],mode='assert',quote=task['source_text']))
        if task['local']:
            fid='local_'+tid;fragments.append(dict(id=fid,quote=task['source_text'],values=task['local'],span=[task['start'],task['end']]))
            attach.append(dict(id='local_attach_'+tid,task_id=tid,fragment_ids=[fid],fields=[],mode='override' if task['parent'] is not None else 'assert',quote=task['source_text']))
        if task['parent'] is not None and task['inherit_fields']:shares.append(dict(id='share_'+tid,source_task=graph['tasks'][task['parent']]['id'],target_task=tid,fields=task['inherit_fields'],quote=task['source_text']))
        if task['pending']:unknown.append(dict(id='pending_'+tid,task_id=tid,fields=list(task['required']),quote=task['source_text']))
    return dict(question=graph['question'],fragments=fragments,tasks=tasks,attachments=attach,shares=shares,unknowns=unknown,source='mechanical_conversion_of_saved_old_LLM_prediction_not_gold')

def replay():
    verify()
    from verify_phase4_tasks import execute_native
    folder=ROOT/'reports/natural_binding_20261210_01';rows=lines(folder/'predictions.jsonl');refs={x['id']:x for x in lines(folder/'data/references.jsonl')};qs={x['id']:x['question'] for x in lines(folder/'data/inputs.jsonl')};results=[]
    # Predictions/execution saved before references are used for scoring below.
    for row in rows:
        record=dict(id=row['id'],modes={},saved_upstream_only=True)
        if row.get('shared_extraction'):
            graph=convert_old(row['shared_extraction']['graph']);record['graph']=graph
            for mode in MODES:
                pred=infer(graph,mode);state=to_contracts(graph,pred)
                with contextlib.redirect_stdout(io.StringIO()):execution=execute_native(state,qs[row['id']])
                record['modes'][mode]=dict(prediction=pred,state=state,execution=execution)
        else:
            record['reused_old_native_fallback']=True;record['modes']={mode:{k:row['modes']['global_same_heads'][k] for k in ['state','execution']} for mode in MODES}
        results.append(record)
    jl(OUT/'old48_predictions.jsonl',results)
    scored=[dict(id=row['id'],mode=m,**score(result['state'],result['execution'],refs[row['id']])) for row in results for m,result in row['modes'].items()]
    write(OUT/'old48_regression.json',dict(n=48,API_calls=0,source='Saved old model output; no new raw-question understanding evaluation. All 48 exposed old probes are regression.',summary={m:dict(binding_exact=sum(s['binding_exact'] for s in scored if s['mode']==m),business_complete=sum(s['business_correct'] for s in scored if s['mode']==m),strict_complete=sum(s['strict_business_correct'] for s in scored if s['mode']==m),failures=[s['id'] for s in scored if s['mode']==m and not s['business_correct']]) for m in MODES},per_case=scored))
    print('old48 saved-proposal replay completed',flush=True)

def conflicts():
    verify()
    from src.evidence_gateway import get_evidence_gateway
    from src.evidence_adjudication import EvidenceService
    from phase4_comparison import CandidateView,score_decision
    folder=ROOT/'reports/phase4_validation_20261210_01';gold={x['id']:x['gold'] for x in lines(folder/'cases/decision_references.jsonl')};rows=lines(folder/'cases/decision_inputs.jsonl');gateway=get_evidence_gateway();results=[]
    for row in rows:
        # Explicit, structurally generated split inputs: not a natural-language test.
        fragments=[];clauses=[]
        for i,(field,value) in enumerate(row['scope'].items()):
            literal=str(value);clauses.append(literal);fragments.append(dict(id='f'+str(i),quote=literal,values={field:literal}))
        question='；'.join(clauses)+'；查'+('最低分' if row['target']=='admission_min' else '招生计划')
        frame=dict(fragments=fragments,tasks=[dict(id='task',quote=question,role='requested',target=row['target'])],attachments=[dict(id='attach',quote=question,task_id='task',fragment_ids=[f['id'] for f in fragments])],shares=[],unknowns=[])
        graph=validate(question,frame);service=EvidenceService(gateway=CandidateView(gateway,row['inventory_ids']),fixture=row['fixture']);direct=service.resolve(row['target'],row['scope']);item=dict(id=row['id'],controlled=bool(row['fixture']),direct_decision=direct,modes={})
        for mode in MODES:
            prediction=infer(graph,mode);task=prediction['tasks'][0];decision=service.resolve(row['target'],task['scope'])
            item['modes'][mode]=dict(scope=task['scope'],prediction=prediction,decision=decision,score=score_decision(decision,gold[row['id']]))
        item['unchanged_resolver_score']=score_decision(direct,gold[row['id']]);results.append(item)
    write(OUT/'conflict_bridge.json',dict(n=64,source='Existing real/marked controlled evidence inventories, structurally split query inputs, no new natural-language generalization or conflict algorithm claimed.',summary={m:sum(r['modes'][m]['score']['strict_correct'] for r in results) for m in MODES},unchanged_resolver_correct=sum(r['unchanged_resolver_score']['strict_correct'] for r in results),per_case=results))
    verify();print('conflict bridge completed',flush=True)

if __name__=='__main__':replay();conflicts()

"""Frozen sequence scoring and reference-free single-edit candidate diagnostics.

Candidate interventions are diagnostic hypotheses, not semantically certified
repairs. Oracle reference matching is performed only after predictions save.
"""
from copy import deepcopy
from collections import Counter,defaultdict
import json,re
from src.evidence_adjudication import canon
from reports.condition_fragments_v1.core import infer,seeds
from reports.condition_fragments_v1.schema import FIELDS,required

def signature(t):
    return json.dumps(dict(target=t['target'],scope=canon(t['scope']),action=t['action'],missing_fields=sorted(t.get('missing_fields',[]))),ensure_ascii=False,sort_keys=True)
def tasks_from_state(state):
    reverse={'ready':'execute','needs_clarification':'clarify','needs_review':'review','skip':'skip'}
    return [dict(id=c['id'],target=c['target'],role=c['role'],scope=canon(c['scope']),action=reverse.get(c['status'],'review'),missing_fields=c.get('missing_fields',[])) for c in state['task_contracts'].values() if c['role']=='requested']
def requested(pred):return [dict(t,scope=canon(t['scope'])) for t in pred['tasks'] if t['role']=='requested']
def sequence_score(actual,expected):
    """Keep explicit requested order. Also report an order-insensitive view."""
    n,m=len(actual),len(expected);gap=10
    dp=[[0]*(m+1) for _ in range(n+1)];back={}
    for i in range(1,n+1):dp[i][0]=i*gap;back[i,0]='extra'
    for j in range(1,m+1):dp[0][j]=j*gap;back[0,j]='missing'
    for i in range(1,n+1):
        for j in range(1,m+1):
            a,b=actual[i-1],expected[j-1];fields=set(a['scope'])|set(b['scope'])
            mismatch=sum(a['scope'].get(f)!=b['scope'].get(f) for f in fields)+int(a['action']!=b['action'])+len(set(a.get('missing_fields',[]))^set(b.get('missing_fields',[])))
            options=[(dp[i-1][j]+gap,'extra'),(dp[i][j-1]+gap,'missing')]
            if a['target']==b['target']:options.insert(0,(dp[i-1][j-1]+mismatch,'match'))
            dp[i][j],back[i,j]=min(options,key=lambda x:x[0])
    pairs=[];extras=[];missing=[];i,j=n,m
    while i or j:
        action=back[i,j]
        if action=='match':pairs.append((i-1,j-1));i-=1;j-=1
        elif action=='extra':extras.append(i-1);i-=1
        else:missing.append(j-1);j-=1
    pairs.reverse();errors=[]
    for aidx,eidx in pairs:
        a,b=actual[aidx],expected[eidx];bad=sorted(f for f in set(a['scope'])|set(b['scope']) if a['scope'].get(f)!=b['scope'].get(f))
        if signature(a)!=signature(b):errors.append(dict(predicted_task_id=a['id'],expected_task_index=eidx,actual_index=aidx,field_errors=bad,action_error=a['action']!=b['action'],missing_field_error=set(a.get('missing_fields',[]))!=set(b.get('missing_fields',[])),actual_scope=a['scope'],expected_scope=b['scope']))
    exact=[signature(a) for a in actual]==[signature(b) for b in expected]
    return dict(ordered_exact=exact,multiset_exact=Counter(map(signature,actual))==Counter(map(signature,expected)),request_count_exact=n==m,pairs=pairs,errors=errors,extra_indices=sorted(extras),missing_indices=sorted(missing),field_error_count=sum(len(e['field_errors']) for e in errors),sequence_distance=dp[n][m])

def candidates(graph,limit=512):
    """No reference input. No gold injection or silent search truncation."""
    specs=[dict(kind='original')];ts=graph['tasks'];ids=[t['id'] for t in ts]
    for a in graph['attachments']:
        specs.append(dict(kind='remove_attachment',id=a['id']))
        for index,fid in enumerate(a['fragment_ids']):
            for fragment in graph['fragments']:
                if fragment['id'] not in a['fragment_ids']:specs.append(dict(kind='attachment_fragment',id=a['id'],index=index,fragment_id=fragment['id']))
        for tid in ids:
            if tid!=a['task_id']:specs.append(dict(kind='attachment_owner',id=a['id'],task_id=tid))
        for mode in ['assert','alternative','override']:
            if mode!=a['mode'] and (mode!='override' or re.search(r'改|换|更正|实际|只用|不用|按',a['quote'])):specs.append(dict(kind='attachment_mode',id=a['id'],mode=mode))
    for s in graph['shares']:
        specs.append(dict(kind='remove_share',id=s['id']))
        for tid in ids:
            if tid not in {s['source_task'],s['target_task']}:specs.append(dict(kind='share_source',id=s['id'],source_task=tid))
    for task in ts:
        for role in ['requested','modifier','background','negated']:
            if role!=task['role'] and not (role=='requested' and task['target']=='unsupported'):specs.append(dict(kind='task_role',id=task['id'],role=role))
        attached={fid for a in graph['attachments'] if a['task_id']==task['id'] for fid in a['fragment_ids']}
        for f in graph['fragments']:
            if f['id'] not in attached:specs.append(dict(kind='add_attachment',task_id=task['id'],fragment_id=f['id']))
        existing={s['source_task'] for s in graph['shares'] if s['target_task']==task['id'] and set(s['fields'])==set(required(task['target']))}
        for tid in ids:
            if tid!=task['id'] and tid not in existing:specs.append(dict(kind='add_share',source_task=tid,target_task=task['id'],fields=required(task['target'])))
    if len(specs)>limit:return dict(status='over_search_limit',estimated_count=len(specs),candidates=[],limit=limit)
    result=[]
    for num,spec in enumerate(specs):
        g=deepcopy(graph);kind=spec['kind']
        if kind=='attachment_owner':next(a for a in g['attachments'] if a['id']==spec['id'])['task_id']=spec['task_id']
        elif kind=='attachment_fragment':next(a for a in g['attachments'] if a['id']==spec['id'])['fragment_ids'][spec['index']]=spec['fragment_id']
        elif kind=='attachment_mode':next(a for a in g['attachments'] if a['id']==spec['id'])['mode']=spec['mode']
        elif kind=='remove_attachment':g['attachments']=[a for a in g['attachments'] if a['id']!=spec['id']]
        elif kind=='remove_share':g['shares']=[a for a in g['shares'] if a['id']!=spec['id']]
        elif kind=='share_source':next(s for s in g['shares'] if s['id']==spec['id'])['source_task']=spec['source_task']
        elif kind=='task_role':next(t for t in g['tasks'] if t['id']==spec['id'])['role']=spec['role']
        elif kind=='add_attachment':g['attachments'].append(dict(id='diagA'+str(num),task_id=spec['task_id'],fragment_ids=[spec['fragment_id']],fields=[],mode='assert',quote=g['question'],span=[0,len(g['question'])]))
        elif kind=='add_share':g['shares'].append(dict(id='diagS'+str(num),source_task=spec['source_task'],target_task=spec['target_task'],fields=spec['fields'],quote=g['question'],span=[0,len(g['question'])]))
        p=infer(g);result.append(dict(edit=spec,graph=g,prediction=p))
    return dict(status='complete',estimated_count=len(specs),candidates=result,limit=limit)

def diagnose(graph,prediction,expected,control=None):
    actual=requested(prediction);base=sequence_score(actual,expected);pool=candidates(graph);literals={f:set() for f in FIELDS}
    for fragment in graph['fragments']:
        for f,v in fragment['values'].items():literals[f].add(v)
    unavailable=[dict(expected_task_index=i,field=f,value=v) for i,t in enumerate(expected) for f,v in t['scope'].items() if v not in literals[f]]
    # Oracle metrics are diagnostics only. These candidates are never executed
    # or promoted automatically just because they match terminal references.
    evaluated=[]
    for c in pool['candidates']:
        s=sequence_score(requested(c['prediction']),expected);evaluated.append((s,c))
    exact=[c for s,c in evaluated if s['ordered_exact']];best=min(evaluated,key=lambda sc:(sc[0]['sequence_distance'],len(sc[0]['missing_indices'])+len(sc[0]['extra_indices']))) if evaluated else None
    by_task={actual[i]['id']:expected[j] for i,j in base['pairs']};errors={e['predicted_task_id']:e for e in base['errors']};_,overrides=seeds(graph);witnesses=[]
    for origin,error in errors.items():
        for field in error['field_errors']:
            edges=defaultdict(list)
            for s in graph['shares']:
                if field in s['fields'] and (s['target_task'],field) not in overrides:edges[s['source_task']].append((s['target_task'],s['id']))
            todo=[(target,[edge]) for target,edge in edges[origin]];seen={origin};desc=[]
            while todo:
                tid,path=todo.pop()
                if tid in seen:continue
                seen.add(tid)
                if tid in errors and field in errors[tid]['field_errors'] and errors[tid]['actual_scope'].get(field)==error['actual_scope'].get(field):desc.append(dict(task_id=tid,edge_path=path))
                todo.extend((target,path+[edge]) for target,edge in edges[tid] if target not in seen)
            if not desc:continue
            impacted=[origin]+[d['task_id'] for d in desc];repair=None
            for score,c in evaluated:
                if c['edit']['kind'] in {'original','task_role'}:continue
                pt={t['id']:t for t in c['prediction']['tasks']}
                if all(tid in by_task and pt[tid]['role']=='requested' and pt[tid]['scope'].get(field)==by_task[tid]['scope'].get(field) for tid in impacted):repair=dict(edit=c['edit'],terminal_reference_exact=score['ordered_exact']);break
            witnesses.append(dict(origin_task=origin,field=field,wrong_value=error['actual_scope'].get(field),affected_task_ids=impacted,observed_share_paths=desc,single_edit_field_repair=repair,annotation_verified_by_human=False,eligible_for_learning_direction=bool(repair and not control)))
    categories=[]
    if base['missing_indices']:categories.append('requested_task_omission')
    if base['extra_indices']:categories.append('extra_request_or_role_error')
    if unavailable:categories.append('required_literal_candidate_missing')
    if any(e['field_errors'] for e in base['errors']):categories.append('condition_binding_or_relevance_error')
    if any(e['action_error'] or e['missing_field_error'] for e in base['errors']):categories.append('action_or_uncertainty_handling_error')
    if control:categories.append('explicit_control:'+control)
    if witnesses:categories.append('observed_shared_field_error_chain')
    return dict(sequence=base,literal_candidates_complete=not unavailable,literal_candidates_unavailable=unavailable,candidate_search_status=pool['status'],candidate_count=pool['estimated_count'],single_edit_terminal_reference_feasible=bool(exact) if pool['status']=='complete' else None,feasible_edit_examples=[c['edit'] for c in exact[:4]],best_single_edit=dict(edit=best[1]['edit'],score=best[0]) if best else None,cascades=witnesses,categories=categories,candidate_semantics_certified=False,notes='Terminal-reference feasibility is necessary only; semantic licensing needs separate review. Gold is never supplied to candidate generation.')

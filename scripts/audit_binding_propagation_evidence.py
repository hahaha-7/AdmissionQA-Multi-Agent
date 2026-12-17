"""Read-only audit of prior actual LLM extractions; AI provisional references.

Find whether observed field errors also occur downstream on the actual share
graph. This is error analysis, not a new independent experiment or causal proof.
"""
from pathlib import Path
import sys,json,collections
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
import run_propagation_training_v1 as run
from src.evidence_adjudication import canon
from scipy.optimize import linear_sum_assignment

def normalize(t):return dict(t,scope=canon(t['scope']))
def difference(a,b):
    if a['target']!=b['target']:return 10000
    fields=set(a['scope'])|set(b['scope'])
    return sum(a['scope'].get(f)!=b['scope'].get(f) for f in fields)+int(a['action']!=b['action'])+len(set(a['missing_fields'])^set(b['missing_fields']))

def main():
    run.verify();base=ROOT/'reports/condition_followup_20261211_01';rows=[]
    for split in ['development','frozen_expression_check']:
        refs={r['id']:r for r in run.lines(base/(split+'_references.jsonl'))};ev=run.read(base/(split+'_live/evaluation.json'))
        for row in run.lines(base/(split+'_live/predictions.jsonl')):
            item=row['modes']['proposed'];prediction=item['prediction'];graph=(row.get('frame') or {}).get('graph');expected=[normalize(t) for t in refs[row['id']]['expected']]
            if prediction is None:
                reverse={'ready':'execute','needs_clarification':'clarify','needs_review':'review','skip':'skip'}
                actual=[normalize(dict(id=c['id'],target=c['target'],scope=c['scope'],action=reverse.get(c['status'],'review'),missing_fields=c.get('missing_fields',[]))) for c in item['state']['task_contracts'].values() if c['role']=='requested']
            else:actual=[normalize(t) for t in prediction['tasks'] if t['role']=='requested']
            import numpy as np
            matrix=np.array([[difference(a,b) for b in expected] for a in actual]);indices=linear_sum_assignment(matrix) if matrix.size else ([],[]);errors=[];matched_actual=set();matched_gold=set()
            for i,j in zip(*indices):
                a,b=actual[int(i)],expected[int(j)];matched_actual.add(int(i));matched_gold.add(int(j))
                if difference(a,b):
                    bad=[f for f in set(a['scope'])|set(b['scope']) if a['scope'].get(f)!=b['scope'].get(f)]
                    literals={f:set() for f in ['year','province','subject_track','major']}
                    if graph:
                        for frag in graph['fragments']:
                            for f,v in frag['values'].items():literals[f].add(v)
                    errors.append(dict(task_id=a['id'],target=a['target'],fields=sorted(bad),actual_scope=a['scope'],expected_scope=b['scope'],literal_value_candidate_missing=[f for f in bad if f in b['scope'] and graph and b['scope'][f] not in literals[f]],action_error=a['action']!=b['action']))
            extras=[actual[i] for i in range(len(actual)) if i not in matched_actual];omitted=[expected[i] for i in range(len(expected)) if i not in matched_gold];cascades=[]
            if graph and errors:
                # The inference engine blocks all inherited edges into explicit
                # overrides; use the same barrier definition for reachability.
                from reports.condition_fragments_v1.core import seeds
                _,overrides=seeds(graph)
                for error in errors:
                    for field in error['fields']:
                        edges=collections.defaultdict(list)
                        for s in graph['shares']:
                            if field in s['fields'] and (s['target_task'],field) not in overrides:edges[s['source_task']].append(s['target_task'])
                        todo=list(edges[error['task_id']]);seen=set()
                        while todo:
                            node=todo.pop()
                            if node in seen:continue
                            seen.add(node);todo+=edges[node]
                        downstream=[e['task_id'] for e in errors if e['task_id'] in seen and field in e['fields'] and e['actual_scope'].get(field)==error['actual_scope'].get(field)]
                        if downstream:cascades.append(dict(source_task=error['task_id'],field=field,observed_downstream_wrong_tasks=downstream))
            business=next(x['business'] for x in ev['per_question'] if x['id']==row['id'] and x['mode']=='proposed')
            rows.append(dict(id=row['id'],question=row['question'],fallback=row['fallback'],binding_exact=not errors and not extras and not omitted,field_or_action_errors=errors,extra_requests=extras,omitted_requests=omitted,observed_shared_field_error_cascades=cascades,business_complete=business['business_correct'],evidence_action_checks=business['checks']))
    run.jl(run.OUT/'prior48_actual_extraction_audit.jsonl',rows)
    summary=dict(n=48,canonical_binding_exact=sum(r['binding_exact'] for r in rows),native_evidence_action_complete=sum(r['business_complete'] for r in rows),binding_failure_ids=[r['id'] for r in rows if not r['binding_exact']],business_failure_ids=[r['id'] for r in rows if not r['business_complete']],questions_with_observed_error_cascade=sum(bool(r['observed_shared_field_error_cascades']) for r in rows),reference_source='Prior AI provisional graph annotations, not new human verification',not_a_general_absence_claim=True,interpretation='This sample does not demonstrate enough natural extraction propagation failures to justify claiming downstream-cost training effectiveness. Candidate omission/entity boundary and downstream guards need separate treatment.')
    run.write(run.OUT/'prior48_actual_extraction_audit_summary.json',summary);run.verify();print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=='__main__':main()

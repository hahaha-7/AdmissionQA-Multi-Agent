"""Transparent deterministic reference checks; not human semantic answer grading."""
import revision_cycle as r
from decimal import Decimal,InvalidOperation
from collections import Counter
import json,sys

def num(x):
    try:return Decimal(str(x))
    except InvalidOperation:return None

def main():
    r.verify();g=r.get_evidence_gateway();references={x['id']:x for x in r.lines(r.O/'cases/generation_references.jsonl')};cases={x['id']:x for x in r.lines(r.O/'cases/generation_inputs.jsonl')}
    rows=r.lines(r.O/'results/generation_runs.jsonl')+r.lines(r.O/'results/generation_resume.jsonl');assert len(rows)==36
    results=[]
    for row in rows:
        gold=references[row['id']];case=cases[row['id']];p=row.get('parsed') or {};claims=p.get('claims',[]);mapping={v:k for k,v in row['id_mapping'].items()};ev={e['id']:e for e in row['context']['evidence']}
        annotated=set(gold.get('required_evidence_ids',gold.get('decision_gold',{}).get('allowed_evidence_ids',[])))
        checks=[];unsupported=0;adopted_ids=set();numeric_ok=True;citation_valid=True
        for claim in claims:
            ids=claim.get('evidence_ids',[]);actual={mapping[x] for x in ids if x in mapping};quote=claim.get('quote','');valid=bool(ids and quote) and all(x in ev for x in ids) and any(quote in ev[x]['text'] for x in ids if x in ev)
            # A reference citation must support its own task type and requested scope.
            task=next((t for t in case['tasks'] if t['id']==claim.get('task')),None);supported=valid and task is not None and bool(actual) and actual<=annotated
            if task and task['target'] in {'admission_min','planned_count'}:
                key='min_score' if task['target']=='admission_min' else 'planned_count';unit='分' if key=='min_score' else '人'
                facts=list(g.facts.values())+(case.get('fixture') or {}).get('facts',[]);byid={f['id']:f for f in facts}
                value=gold.get('decision_gold',{}).get('assertion',{}).get('value')
                if value is None:value=next((byid[id].get(key) for id in actual&annotated if byid.get(id,{}).get(key) is not None),None)
                correct_number=value is not None and num(claim.get('value'))==num(value) and claim.get('unit')==unit
                supported=supported and correct_number;numeric_ok=numeric_ok and correct_number
            if not supported:unsupported+=1
            if supported:adopted_ids.update(actual)
            citation_valid=citation_valid and valid;checks.append(dict(task=claim.get('task'),citation_valid=valid,reference_supported=supported,actual_ids=sorted(actual)))
        action_ok=p.get('action')==gold['action']
        if gold['action']=='answer':
            expected_tasks={t['id'] for t in case['tasks']};covered={c['task'] for c in checks if c['reference_supported']};strict=action_ok and expected_tasks<=covered and not unsupported
        elif gold['action']=='clarify':strict=action_ok and set(p.get('clarification_fields',[]))==set(gold['decision_gold']['missing_fields']) and not claims
        else:strict=action_ok and not claims
        results.append(dict(id=row['id'],config=row['config'],controlled=case['controlled'],action=p.get('action'),expected_action=gold['action'],action_correct=action_ok,strict_reference_check=bool(strict),unsupported_claims=unsupported,claim_count=len(claims),citation_valid=citation_valid,checks=checks,seconds=row['elapsed_seconds']))
    r.jl(r.O/'results/generation_scores.jsonl',results)
    summaries={}
    for config in ['sparse_RAG','naive_dual','revised']:
        rs=[x for x in results if x['config']==config];positive=[x for x in rs if x['expected_action']=='answer'];negative=[x for x in rs if x['expected_action']!='answer']
        summaries[config]=dict(n=len(rs),strict_reference_checks=sum(x['strict_reference_check'] for x in rs),action_correct=sum(x['action_correct'] for x in rs),answerable_total=len(positive),answerable_complete=sum(x['strict_reference_check'] for x in positive),nonanswerable_total=len(negative),nonanswerable_correct=sum(x['strict_reference_check'] for x in negative),unsupported_claims=sum(x['unsupported_claims'] for x in rs),claims=sum(x['claim_count'] for x in rs),mean_generation_seconds=sum(x['seconds'] for x in rs)/len(rs),failures=[x['id'] for x in rs if not x['strict_reference_check']])
    fresh=[];refs={x['id']:x for x in r.lines(r.O/'cases/fresh_references.jsonl')}
    for row in r.lines(r.O/'results/fresh_runs.jsonl'):
        gold=refs[row['id']];cards=[c for c in row['compiled']['task_contracts'].values() if c['role']=='requested'];targets=[c['target'] for c in cards if c['target']!='evidence_metadata'];targets_ok=Counter(targets)==Counter(gold['targets']);ds=row['execution']['decisions'];scenario=gold['scenario']
        if scenario=='metadata':
            attrs=[d for d in ds if d['status']=='evidence_attributes'];ok=bool(attrs) and all(all(a['values'].get(f) is not None for f in gold['fields']) for d in attrs for a in d.get('attributes',[])) and not any(c['target']=='evidence_review' for c in cards)
        elif scenario in {'missing','missing_reference'}:ok=any(set(c['missing_fields'])==set(gold['fields']) and c['status']=='needs_clarification' for c in cards)
        elif scenario=='review':ok=bool(ds) and all(d['decision']=='unresolved' for d in ds)
        else:ok=bool(ds) and all(d['decision']=='adopt' for d in ds)
        fresh.append(dict(id=row['id'],scenario=scenario,targets_correct=targets_ok,business_action_passed=targets_ok and ok,statuses=[d['status'] for d in ds],limitations='AI reference compatibility, not independent semantic accuracy'))
    r.jl(r.O/'results/fresh_scores.jsonl',fresh)
    report=dict(generation=summaries,fresh=dict(n=len(fresh),targets_correct=sum(x['targets_correct'] for x in fresh),business_actions_passed=sum(x['business_action_passed'] for x in fresh),failures=[x['id'] for x in fresh if not x['business_action_passed']]),model_calls=len(rows)+r.read(r.O/'results/fresh_status.json')['calls'],human_labels=0,independent_test=False,known_limitations=['Same oracle tasks for common reader; planning measured separately.','AI-authored labels; exact quote and numeric checks do not establish free-text semantic correctness.','Controlled URN source names contain scenario hints, visible equally to methods. Controlled generator outcomes are illustrative, not a blind conflict benchmark.','Scorer implemented after raw outputs, follows frozen metric intent; no method, labels or outputs were revised.','One serialization-only amendment before remaining six calls; earlier 30 calls retained.','New-year grade and unspecified room-type failures retained without tuning.'])
    r.write(r.O/'results/cycle_report.json',report);print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=='__main__':sys.stdout.reconfigure(encoding='utf-8');main()

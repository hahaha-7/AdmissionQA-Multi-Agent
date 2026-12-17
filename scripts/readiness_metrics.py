"""Versioned deterministic reference checks; no judge model or human attribution."""
from collections import Counter
from decimal import Decimal,InvalidOperation
import json
from src.evidence_adjudication import canon,card_scope

def target_name(target):return 'review' if target in {'unsupported','evidence_review'} else target
def sig(target,scope):return json.dumps(dict(target=target_name(target),scope=canon(scope)),sort_keys=True,ensure_ascii=False)

def native_score(compiled,execution,reference):
    cards=[c for c in compiled['task_contracts'].values() if c['role']=='requested' and c['status']!='skip'];refs=reference['tasks']
    predicted=Counter(sig(c['target'],{} if c['target'] in {'unsupported','evidence_review','evidence_metadata'} else card_scope(c)) for c in cards)
    expected=Counter(sig(t['target'],t['scope']) for t in refs);tp=sum((predicted&expected).values())
    # Match task-by-task; an unrelated adopted policy cannot satisfy an omitted numeric task.
    ds={d['contract_id']:d for d in execution['decisions'] if 'contract_id' in d};outcomes={o['contract_id']:o for step in execution['trace'] for o in step.get('outcomes',[])}
    available=list(cards);checks=[]
    for gold in refs:
        key=sig(gold['target'],gold['scope']);index=next((i for i,c in enumerate(available) if sig(c['target'],{} if c['target'] in {'unsupported','evidence_review','evidence_metadata'} else card_scope(c))==key),None)
        if index is None:checks.append(dict(correct=False,reason='missing_or_wrong_condition_task',target=gold['target']));continue
        c=available.pop(index);d=ds.get(c['id']);o=outcomes.get(c['id'],{});action=d['decision'] if d else ('unresolved' if o.get('action')=='review' else o.get('action'))
        ok=action==gold['action'];selected=set(d.get('selected_ids',[])) if d else set()
        if gold['action']=='adopt':ok=ok and bool(selected) and set(gold['required_ids'])<=selected
        if gold['action']=='clarify':ok=ok and set((d or o).get('missing_fields',[]))==set(gold['missing_fields'])
        checks.append(dict(correct=bool(ok),target=gold['target'],action=action,expected_action=gold['action'],selected_ids=sorted(selected)))
    exact=predicted==expected;return dict(binding_exact=exact,binding_tp=tp,binding_fp=sum(predicted.values())-tp,binding_fn=sum(expected.values())-tp,business_correct=exact and all(x['correct'] for x in checks),checks=checks)

def decimal(value):
    if isinstance(value,bool):return None
    try:
        n=Decimal(str(value));return n if n.is_finite() else None
    except (InvalidOperation,ValueError):return None

def reader_score(parsed,context,mapping,reference):
    if not isinstance(parsed,dict):return dict(correct=False,reason='invalid_JSON_object',unsupported=0)
    action=parsed.get('action');claims=parsed.get('claims',[])
    if action not in {'answer','clarify','unresolved'} or not isinstance(claims,list):return dict(correct=False,reason='invalid_schema',unsupported=0)
    expected=reference['action'];ok=action==expected;ev={e['id']:e for e in context['evidence']};rev={v:k for k,v in mapping.items()};gold={t['id']:t for t in reference.get('tasks',[])};covered=set();unsupported=0
    for claim in claims:
        if not isinstance(claim,dict):unsupported+=1;continue
        t=gold.get(claim.get('task'));ids=claim.get('evidence_ids',[]);quote=claim.get('quote','')
        support=t is not None and isinstance(ids,list) and bool(ids) and isinstance(quote,str) and bool(quote) and all(x in ev for x in ids)
        actual={rev[x] for x in ids if x in rev}
        support=support and actual<=set(t['allowed_ids'] if t else []) and any(quote in ev[x]['text'] for x in ids if x in ev)
        if support:
            # Every cited item must be of the right type and match all declared query dimensions.
            for eid in ids:
                fields=ev[eid]['fields'];scope={k:fields.get({'year':'admission_year','major':'major_norm'}.get(k,k)) for k in t['scope']}
                if any(scope[k] is not None and canon({k:scope[k]})[k]!=v for k,v in canon(t['scope']).items()):support=False
                if t['kind'] not in {'charter_clause','major_profile'} and fields.get('kind')!=t['kind']:support=False
                if t['kind'] in {'charter_clause','major_profile'} and fields.get('kind')!=t['kind']:support=False
        if t and t.get('value') is not None:support=support and decimal(claim.get('value'))==decimal(t['value']) and claim.get('unit')==t['unit']
        if support:covered.add(t['id'])
        else:unsupported+=1
    if expected=='answer':ok=ok and set(gold)<=covered and unsupported==0
    elif expected=='clarify':ok=ok and not claims and set(parsed.get('clarification_fields',[]))==set(reference.get('missing_fields',[]))
    else:ok=ok and not claims
    return dict(correct=bool(ok),action_correct=action==expected,unsupported=unsupported,covered=sorted(covered),expected_action=expected,predicted_action=action)

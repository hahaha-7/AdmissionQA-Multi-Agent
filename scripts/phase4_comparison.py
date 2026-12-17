"""Experiment-only comparisons. The production service is never modified.

Candidate-given adjudication isolates decision mechanisms from retrieval.
All variants receive the identical inventory, query and trusted registry.
"""
from copy import deepcopy
from collections import defaultdict
from decimal import Decimal
import math
from src.evidence_adjudication import EvidenceService,canon,outcome
from experiments.admissions_qa.algorithm.conflict_resolver import ConflictResolver,canonical_assertion,RANK,ADOPTABLE

CONFIGS={
    'four_field_latest':dict(description='四字段精确匹配、来源优先、同级取唯一最新；不检查附加身份或更正授权'),
    'no_scope':dict(description='取消适配器已知范围排除、选科/专业组预检及底层范围匹配/身份分组；保留必需输入及断言schema验证'),
    'no_source_priority':dict(description='仅将可采信来源视为同级；其他检查和更正授权不变'),
    'no_corrections':dict(description='仅取消显式更正关系处理；保留范围、来源、未知及冲突未决'),
    'no_selection_guard':dict(description='仅取消额外选科差异和单侧专业组未知的预检；底层批次/类别分组不变'),
    'latest_on_conflict':dict(description='先执行完整核验；仅对同口径冲突按唯一最新发布日期选值，日期同级仍未决'),
    'full':dict(description='冻结的第三阶段原生EvidenceService.resolve，不做实验性修改')}

class CandidateView:
    def __init__(self,gateway,ids):
        self.base=gateway;self.facts={id:deepcopy(gateway.facts[id]) for id in ids}
        self.sources=gateway.sources;self.snapshot_sha256=gateway.snapshot_sha256
    def check_snapshot(self):return self.base.check_snapshot()
    def evidence(self,id):return self.base.evidence(id)

def signature(d):
    raw=d.get('resolution') or {};assertion=raw.get('assertion')
    return dict(decision=d['decision'],status=d['status'],selected_ids=sorted(d['selected_ids']),
        missing_fields=sorted(d['missing_fields']),assertion=assertion)

def pack(service,target,scope,candidates,raw):
    result=outcome(raw['status'],'adopt' if raw['status']=='resolved' else 'clarify' if raw['status']=='needs_scope' else 'unresolved',
        target=target,query_scope=scope,resolution=raw,controlled=service.controlled,
        evidence=[service.evidence(c['evidence_id']) for c in candidates],conditions=[c['scope'] for c in candidates if c['evidence_id'] in raw['selected_ids']])
    result['selected_ids']=raw['selected_ids']
    if raw['status']=='needs_scope':
        keys=set().union(*(a.get('scope',{}).keys() for a in raw.get('alternatives',[])))
        result['missing_fields']=[k for k in sorted(keys) if k not in scope and len({a['scope'].get(k) for a in raw['alternatives']})>1]
    return result

def adapter(service,target,scope,*,use_scope=True,use_priority=True,use_corrections=True,use_selection=True):
    """Matches native resolve for score/plan before altering one named mechanism."""
    service.gateway.check_snapshot();scope=canon(scope)
    missing=[k for k in ['year','province','subject_track','major'] if k not in scope]
    if missing:
        d=outcome('query_scope_missing','clarify');d['missing_fields']=missing;return d
    cs=[]
    for f in service.facts.values():
        c=service.candidate(f,target)
        if c is None:continue
        if use_scope and any(c['scope'].get(k) is not None and c['scope'][k]!=v for k,v in scope.items()):continue
        cs.append(c)
    if use_scope and use_selection and len(cs)>1:
        for field in ['subject_requirement','group_code']:
            if field in scope:continue
            values={c['scope'].get(field) for c in cs};known=values-{None}
            if len(known)>1:
                d=outcome('different_comparison_scopes','clarify');d['missing_fields']=[field];return d
            if known and None in values:return outcome('unresolved_metadata',reason='comparison_identity_incomplete:'+field,controlled=service.controlled)
    engine=ConflictResolver(service.registry,use_applicability=use_scope,use_source_priority=use_priority,use_corrections=use_corrections)
    return pack(service,target,scope,cs,engine.resolve(dict(target=target,scope=scope),cs))

def latest(service,target,scope):
    scope=canon(scope);required=['year','province','subject_track','major']
    missing=[k for k in required if k not in scope]
    if missing:
        d=outcome('query_scope_missing','clarify');d['missing_fields']=missing;return d
    eligible=[];unknown=[]
    for f in service.facts.values():
        c=service.candidate(f,target)
        if c is None:continue
        src=service.registry.get(c['provenance']['source_id'],{})
        if src.get('role') not in ADOPTABLE or any(c['provenance'].get(k)!=src.get(k) for k in ['url','document_sha256']):continue
        if any(c['scope'].get(k) is not None and c['scope'][k]!=scope[k] for k in required):continue
        rank=RANK[src['role']]
        if any(k not in c['scope'] for k in required) or not c['provenance'].get('locator') or c['state']!='snapshot':unknown.append(rank);continue
        try:key=canonical_assertion(target,c['assertion'])
        except (TypeError,ValueError,KeyError):unknown.append(rank);continue
        eligible.append((rank,c,key))
    top=max((r for r,c,k in eligible),default=-1)
    if any(r>=top for r in unknown):return outcome('unresolved_metadata')
    if not eligible:return outcome('no_evidence')
    cs=[c for r,c,k in eligible if r==top]
    if any(not c['provenance'].get('published_date') for c in cs):return outcome('unresolved_metadata')
    date=max(c['provenance']['published_date'] for c in cs);cs=[c for c in cs if c['provenance']['published_date']==date]
    keys={canonical_assertion(target,c['assertion']) for c in cs}
    if len(keys)!=1:
        grouped=defaultdict(list)
        for c in cs:grouped[canonical_assertion(target,c['assertion'])].append(c['evidence_id'])
        raw=dict(status='unresolved_conflict',selected_ids=[],assertion=None,
            alternatives=[dict(assertion=dict(value=k[0],unit=k[1],operator=k[2]),evidence_ids=ids) for k,ids in grouped.items()])
        return pack(service,target,scope,cs,raw)
    key=next(iter(keys));raw=dict(status='resolved',selected_ids=[c['evidence_id'] for c in cs],assertion=dict(value=key[0],unit=key[1],operator=key[2]),alternatives=[])
    return pack(service,target,scope,cs,raw)

def run_variant(service,target,scope,config):
    if config=='full':return service.resolve(target,scope)
    if config=='four_field_latest':return latest(service,target,scope)
    if config=='no_scope':return adapter(service,target,scope,use_scope=False,use_selection=False)
    if config=='no_source_priority':return adapter(service,target,scope,use_priority=False)
    if config=='no_corrections':return adapter(service,target,scope,use_corrections=False)
    if config=='no_selection_guard':return adapter(service,target,scope,use_selection=False)
    if config=='latest_on_conflict':
        result=service.resolve(target,scope)
        if result['status']!='unresolved_conflict':return result
        ids={id for a in result['resolution']['alternatives'] for id in a['evidence_ids']}
        cs=[service.candidate(service.facts[id],target) for id in ids]
        if any(not c['provenance'].get('published_date') for c in cs):return result
        date=max(c['provenance']['published_date'] for c in cs);winners=[c for c in cs if c['provenance']['published_date']==date]
        if len({canonical_assertion(target,c['assertion']) for c in winners})!=1:return result
        key=canonical_assertion(target,winners[0]['assertion']);raw=dict(status='resolved',selected_ids=[c['evidence_id'] for c in winners],assertion=dict(value=key[0],unit=key[1],operator=key[2]),alternatives=[])
        return pack(service,target,canon(scope),cs,raw)
    raise ValueError(config)

def family(d):
    if d['decision']=='adopt':return 'adopt'
    if d['decision']=='clarify':return 'clarify'
    return 'conflict' if d['status']=='unresolved_conflict' else 'insufficient_evidence'

def score_decision(d,gold):
    correct=d['decision']==gold['decision'];fam=family(d)==gold['family']
    if gold['decision']=='adopt':
        a=(d.get('resolution') or {}).get('assertion') or {}
        expected=gold['assertion']
        try:value=Decimal(str(a.get('value')))==Decimal(str(expected['value']))
        except Exception:value=False
        correct=correct and value and a.get('unit')==expected['unit'] and a.get('operator')==expected['operator']
        correct=correct and bool(d['selected_ids']) and set(d['selected_ids'])<=set(gold['allowed_evidence_ids'])
    elif gold['decision']=='clarify':correct=correct and set(d['missing_fields'])==set(gold['missing_fields'])
    return dict(action_correct=d['decision']==gold['decision'],strict_correct=correct and fam,family_correct=fam,
        predicted_adopt=d['decision']=='adopt',wrong_adoption=d['decision']=='adopt' and not (correct and fam),
        expected_adopt=gold['decision']=='adopt',expected_conflict=gold['family']=='conflict',predicted_conflict=family(d)=='conflict')

def aggregate(rows):
    n=len(rows);adopt=sum(r['score']['predicted_adopt'] for r in rows);wrong=sum(r['score']['wrong_adoption'] for r in rows)
    expected=sum(r['score']['expected_adopt'] for r in rows);correct_adopt=sum(r['score']['predicted_adopt'] and r['score']['strict_correct'] for r in rows)
    return dict(n=n,strict_correct=sum(r['score']['strict_correct'] for r in rows),action_correct=sum(r['score']['action_correct'] for r in rows),
        adopted=adopt,wrong_adoptions=wrong,adoption_precision=(adopt-wrong)/adopt if adopt else None,
        adoption_coverage=adopt/n if n else None,expected_adoptable=expected,correct_adoption_recall=correct_adopt/expected if expected else None,
        correct_adoption_coverage=correct_adopt/n if n else None,
        true_conflict_detected=sum(r['score']['expected_conflict'] and r['score']['predicted_conflict'] for r in rows),
        false_conflict_detected=sum(not r['score']['expected_conflict'] and r['score']['predicted_conflict'] for r in rows))

def retrieval_metrics(ids,relevant,k=5):
    ids=ids[:k];gold=set(relevant);hits=[i for i,id in enumerate(ids,1) if id in gold]
    return dict(recall_at_5=len(set(ids)&gold)/len(gold) if gold else None,MRR=1/hits[0] if hits else 0.,
        precision_at_5=len(set(ids)&gold)/k,context_precision=len(set(ids)&gold)/len(ids) if ids else 0.,returned=len(ids))

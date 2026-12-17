"""Explicit experiment-only mutations. Never loaded by the native service factory."""
from copy import deepcopy
import hashlib,json
from src.evidence_gateway import get_evidence_gateway
from src.evidence_adjudication import EvidenceService

BASE='scores_2024_attachment_11:F013'
SCOPE=dict(year='2024',province='安徽',subject_track='历史',major='英语')

def controlled_fixture(name):
    g=get_evidence_gateway();parent=g.facts['charter_2026:F019'] if name=='room_variation' else g.facts[BASE]
    f=deepcopy(parent);fid='phase3:'+name;f.update(id=fid,source_id=fid,source_url='urn:controlled:'+name,
        synthetic_controlled=True,verification='controlled_derivative_not_official_fact',
        derived_from=dict(fact_id=parent['id'],source_url=parent['source_url'],source_sha256=parent['source_sha256'],locator=parent['locator']),
        locator=dict(controlled_fixture=name))
    omit=[];relations=[]
    if name in {'same_scope_conflict','newer_same_priority','certified_correction','uncertified_correction','different_batch','lower_priority_cache'}:
        f['min_score']=490.;f['max_score']=490.
    if name in {'certified_correction','uncertified_correction','newer_same_priority','lower_priority_cache'}:f['published_date']='2025-06-02'
    if name=='unknown_province':f['province']=None;omit=[BASE]
    if name=='different_batch':f['batch_raw']='提前批'
    if name=='different_requirement':f['subject_req_raw']='历史+政治'
    if name=='known_unknown_group':f['group_code']='01'
    if name=='bad_range':f['min_score']=490.;f['max_score']=487.;omit=[BASE]
    if name=='bad_provenance':omit=[BASE]
    if name=='room_variation':f['text']=f['text'].replace('5\n人间','6\n人间').replace('1200','1300')
    if name in {'certified_correction','uncertified_correction'}:f['supersedes']=[BASE]
    if name=='certified_correction':relations=[['supersede',fid,BASE]]
    # Digest identifies a generated fixture record, not an official document.
    f.pop('source_sha256',None)
    digest=hashlib.sha256(json.dumps(f,sort_keys=True,ensure_ascii=False).encode()).hexdigest();f['source_sha256']=digest
    source=dict(url=f['source_url'],document_sha256=digest,role='verified_official_cache' if name=='lower_priority_cache' else 'university_official',
        issuer='南京师范大学中北学院',authorized_relations=relations,authority_assumed_only_in_controlled_test=True)
    if name=='bad_provenance':source['document_sha256']='0'*64
    if name in {'certified_correction','uncertified_correction'}:
        f['correction_basis']=dict(source_id=fid,url=f['source_url'],document_sha256=digest,locator=dict(controlled_fixture=name,relation='supersede'))
    log=[dict(field=k,before=parent.get(k),after=f.get(k)) for k in sorted(set(parent)|set(f)) if parent.get(k)!=f.get(k)]
    return dict(name=name,synthetic_controlled=True,facts=[f],sources={fid:source},omit_ids=omit,mutation_log=log,
        warning='Generated fixture, assumed authority/correction for testing only; not an observed official conflict.')

def controlled_service(name):return EvidenceService(fixture=controlled_fixture(name))

"""Predeclared AI development probes; source-backed, never human references."""
from copy import deepcopy
from collections import Counter
from datetime import date,timedelta
from pathlib import Path
import hashlib,json
from src.evidence_gateway import get_evidence_gateway
from src.evidence_adjudication import canon

FAMILIES=['clean','duplicate_equal','different_year','different_province','different_subject','missing_province','missing_batch',
    'different_batch','different_requirement','same_scope_conflict','certified_correction','uncertified_correction',
    'lower_priority_cache','missing_user_province','known_unknown_group','bad_provenance']

def digest(value):return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
def scope_of(f):return canon(dict(year=f['admission_year'],province=f['province'],subject_track=f['subject_track'],major=f['major_norm']))
def assertion(f):return dict(value=str(f['min_score'] if f['kind']=='score' else f['planned_count']),unit='分' if f['kind']=='score' else '人',operator='=')

def anchors():
    g=get_evidence_gateway();result=[]
    for kind in ['score','plan']:
        all_f=[f for f in g.facts.values() if f['kind']==kind]
        counts=Counter(tuple(f.get(k) for k in ['admission_year','province','subject_track','major_norm']) for f in all_f)
        eligible=[f for f in all_f if all(f.get(k) is not None for k in ['admission_year','province','subject_track','major_norm','category_family','batch_raw','subject_req_raw'])
            and f['subject_track'] in {'历史','物理'} and f['category_family']=='普通' and not f.get('group_code')
            and f['major_norm'] not in {'英语','工商管理','计算机科学与技术'}
            and counts[tuple(f[k] for k in ['admission_year','province','subject_track','major_norm'])]==1]
        eligible.sort(key=lambda f:hashlib.sha256(('phase4-20261210:'+f['id']).encode()).hexdigest())
        chosen=[]
        for f in eligible:
            if any(p['major_norm']==f['major_norm'] for p in chosen):continue
            chosen.append(f)
            if len(chosen)==2:break
        if len(chosen)!=2:raise ValueError('not enough predeclared eligible anchors')
        result.extend(chosen)
    return result

def decision_cases():
    rows=[]
    for index,base in enumerate(anchors(),1):
        for scenario in FAMILIES:
            id=f'D4-{index:02d}-{scenario}';q=scope_of(base);target='admission_min' if base['kind']=='score' else 'planned_count'
            gold=dict(decision='adopt',family='adopt',assertion=assertion(base),allowed_evidence_ids=[base['id']],missing_fields=[])
            fixture=None
            if scenario=='missing_user_province':
                q.pop('province');gold.update(decision='clarify',family='clarify',missing_fields=['province'])
            elif scenario!='clean':
                f=deepcopy(base);newid='phase4:'+id
                f.update(id=newid,source_id=newid,source_url='urn:controlled:'+id,synthetic_controlled=True,
                    verification='controlled_derivative_not_official_fact',locator=dict(phase4_case=id),
                    derived_from=dict(fact_id=base['id'],source_url=base['source_url'],source_sha256=base['source_sha256'],locator=base['locator']))
                f['published_date']=(date.fromisoformat(base['published_date'])+timedelta(days=10)).isoformat()
                value_key='min_score' if target=='admission_min' else 'planned_count'
                if scenario not in {'duplicate_equal','missing_province','missing_batch','bad_provenance','known_unknown_group'}:
                    f[value_key]=float(base[value_key])+7 if target=='admission_min' else int(base[value_key])+3
                    if target=='admission_min':f['max_score']=max(float(base.get('max_score') or 0),f[value_key])
                if scenario=='different_year':f['admission_year']=base['admission_year']+1
                if scenario=='different_province':f['province']=next(p for p in ['江苏','安徽','浙江'] if p!=base['province'])
                if scenario=='different_subject':
                    f['subject_track']='物理' if base['subject_track']=='历史' else '历史';f['subject_req_raw']=f['subject_track']+'+不限';f['category_raw']=f['subject_track']+'类'
                if scenario=='missing_province':f['province']=None
                if scenario=='missing_batch':f['batch_raw']=None
                if scenario=='different_batch':f['batch_raw']='提前批' if '提前' not in base['batch_raw'] else '本科批'
                if scenario=='different_requirement':f['subject_req_raw']=base['subject_track']+('+政治' if '不限' in base['subject_req_raw'] else '+不限')
                if scenario=='known_unknown_group':f['group_code']='99'
                if scenario in {'certified_correction','uncertified_correction'}:f['supersedes']=[base['id']]
                f.pop('source_sha256',None);sha=digest(f);f['source_sha256']=sha
                source=dict(url=f['source_url'],document_sha256=sha,role='verified_official_cache' if scenario=='lower_priority_cache' else 'university_official',
                    issuer='南京师范大学中北学院',authorized_relations=[],authority_assumed_only_in_controlled_test=True)
                if scenario in {'certified_correction','uncertified_correction'}:
                    f['correction_basis']=dict(source_id=newid,url=f['source_url'],document_sha256=sha,locator=dict(phase4_case=id,relation='supersede'))
                    if scenario=='certified_correction':source['authorized_relations']=[['supersede',newid,base['id']]]
                if scenario=='bad_provenance':source['document_sha256']='0'*64
                fixture=dict(facts=[f],sources={newid:source},omit_ids=[base['id']] if scenario in {'missing_province','missing_batch','bad_provenance'} else [],
                    mutation_log=[dict(field=k,before=base.get(k),after=f.get(k)) for k in sorted(set(base)|set(f)) if base.get(k)!=f.get(k)],
                    warning='Generated controlled record and authority assumptions, not observed official conflicts.')
                if scenario=='duplicate_equal':gold['allowed_evidence_ids'].append(newid)
                elif scenario=='certified_correction':gold.update(assertion=assertion(f),allowed_evidence_ids=[newid])
                elif scenario in {'missing_province','missing_batch','uncertified_correction','known_unknown_group','bad_provenance'}:gold.update(decision='unresolved',family='insufficient_evidence')
                elif scenario=='same_scope_conflict':gold.update(decision='unresolved',family='conflict')
                elif scenario in {'different_batch','different_requirement'}:gold.update(decision='clarify',family='clarify',missing_fields=['batch' if scenario=='different_batch' else 'subject_requirement'])
            rows.append(dict(id=id,panel='candidate_given_decisions',source='AI_authored_provisional_reference',human_verified=False,
                anchor_id=base['id'],inventory_ids=[base['id']],scenario=scenario,target=target,scope=q,fixture=fixture,gold=gold,
                controlled=fixture is not None))
    return rows

def retrieval_cases():
    rows=[]
    def add(id,q,fid,year=None,major=None):
        scope=dict(year=str(year)) if year else dict(major=major)
        rows.append(dict(id=id,panel='retrieval',source='AI_authored_source_linked_reference',human_verified=False,
            card=dict(id=id,target='policy' if year else 'major_profile',source_text=q,question=q,scope=scope),relevant_ids=[fid]))
    add('R4-01','按2024年章程说明分省分专业招生计划如何确定及公布。','charter_2024:F008',2024)
    add('R4-02','2025年分省分专业招生计划的制定和公布责任是什么？','charter_2025:F007',2025)
    add('R4-03','2026年章程如何确定各省各专业招生计划，由谁公布？','charter_2026:F007',2026)
    add('R4-04','2025年预留计划比例允许的上限是多少？','charter_2025:F008',2025)
    add('R4-05','请给出2026年预留计划的比例限制。','charter_2026:F008',2026)
    add('R4-06','2024年招生章程中住宿费标准是多少？','charter_2024:F017',2024)
    add('R4-07','2025年学校住宿费每生每学年多少元？','charter_2025:F019',2025)
    add('R4-08','请说明2026年住宿费标准及房型限定。','charter_2026:F019',2026)
    add('R4-09','2024年新生入校后复查怎样安排？','charter_2024:F016',2024)
    add('R4-10','2025级新生的入学复查要求是什么？','charter_2025:F018',2025)
    add('R4-11','2026年新生入学资格审查和身体复查怎样规定？','charter_2026:F018',2026)
    add('R4-12','按存档介绍说明计算机科学与技术的培养方向。','professional_i25800:F001',major='计算机科学与技术')
    add('R4-13','英语专业的存档介绍谈了什么培养目标？','professional_i25721:F001',major='英语')
    add('R4-14','工商管理存档专业介绍中的培养方向是什么？','professional_i25794:F001',major='工商管理')
    add('R4-15','请按存档页面说明金融学的培养定位。','professional_i25727:F001',major='金融学')
    add('R4-16','2026级学生入校后如何核查资格与健康状况？','charter_2026:F018',2026)
    add('R4-17','2025年录取以后学校还会再次检查学生的身体状况吗？','charter_2025:F018',2025)
    add('R4-18','2026年用于调节各地生源不平衡的机动名额占比最多多少？','charter_2026:F008',2026)
    return rows

def hybrid_cases(retrieval):
    refs=[retrieval[i] for i in [0,1,2,3,4,5,6,7,9,11,15,17]];a=anchors();rows=[]
    for i,text in enumerate(refs):
        f=a[i%len(a)]
        rows.append(dict(id=f'H4-{i+1:02d}',panel='heterogeneous_evidence',source='AI_authored_oracle_subtask_reference',human_verified=False,
            numeric_task=dict(target='admission_min' if f['kind']=='score' else 'planned_count',scope=scope_of(f)),text_task=text['card'],
            question=str(f['admission_year'])+'年'+f['province']+f['subject_track']+'类'+f['major_norm']+('最低分' if f['kind']=='score' else '计划人数')+'是多少？另外，'+text['card']['source_text'],
            required_evidence_ids=[f['id'],*text['relevant_ids']],oracle_tasks_given=True))
    return rows

def task_cases():
    rows=[]
    def s(target,route,scope=None,missing=None):return dict(target=target,route=route,scope=canon(scope or {}),missing_fields=missing or [])
    ah=dict(year='2024',province='安徽',subject_track='历史',major='英语')
    cs=dict(year='2026',province='安徽',subject_track='物理',major='计算机科学与技术')
    def add(i,q,expected):rows.append(dict(id=f'T4-{i:02d}',question=q,source='AI_authored_provisional_task_reference',human_verified=False,expected=expected))
    add(1,'请分别给出2024年和2025年安徽历史类英语最低分，不要只返回一个年度。',[s('admission_min','sql',ah),s('admission_min','sql',dict(ah,year='2025'))])
    add(2,'2026年安徽物理类计算机科学与技术计划招多少人？再说明同年章程的新生复查规定。',[s('planned_count','sql',cs),s('policy','text',{'year':'2026'})])
    add(3,'不要查询2024年安徽历史类英语最低分，那只是背景；请说明2026年新生住宿费。',[s('policy','text',{'year':'2026'})])
    add(4,'请查2025年物理类计算机科学与技术本科批最低分，我还没有提供省份。',[s('admission_min','guard',dict(year='2025',subject_track='物理',major='计算机科学与技术',batch='本科批'),['province'])])
    add(5,'2024年安徽历史类英语的计划招生人数和最低分请分别查询。',[s('planned_count','sql',ah),s('admission_min','sql',ah)])
    add(6,'查询2024年安徽历史类英语最低分，随后请介绍这个专业的培养目标，并保留介绍页面的存档日期。',[s('admission_min','sql',ah),s('major_profile','text',{'major':'英语'})])
    add(7,'2025年安徽历史类英语和工商管理最低分各是多少？请分别列出。',[s('admission_min','sql',dict(ah,year='2025')),s('admission_min','sql',dict(ah,year='2025',major='工商管理'))])
    add(8,'两条记录涉及不同省份，暂不要判断冲突；请查2024年安徽历史类英语最低分。',[s('admission_min','sql',ah)])
    add(9,'请查2024年安徽历史类英语本科批最低分，具体选科要求明确按历史+不限。',[s('admission_min','sql',dict(ah,batch='本科批',subject_requirement='历史+不限'))])
    add(10,'2026年招生计划由谁确定、由谁发布？不查询具体招生人数。',[s('policy','text',{'year':'2026'})])
    add(11,'能根据省份元数据缺失的最低分记录，确定2024年安徽历史类英语最低分吗？不要求另查数据库。',[s('review','guard')])
    add(12,'2024年安徽历史类英语和工商管理分数都查一下，然后说明该专业介绍。我没有说明该专业指哪一个。',
        [s('admission_min','sql',ah),s('admission_min','sql',dict(ah,major='工商管理')),s('review','guard')])
    return rows
